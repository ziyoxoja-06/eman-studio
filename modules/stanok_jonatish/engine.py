"""Stanokka fayl jo'natish: .project fayllarni GibLab postprotsessori orqali stanok papkasiga yuboradi.

Har buyurtma: loyihani ochish → XNC → Постпроцессор → "Выделить все" → stanok → Ok →
stanok papkasida yangi fayllar paydo bo'lishini kutish → PP va loyihani yopish.
(GibLabPP' mantig'i; "Файлы созданы успешно" oynasi endi avtomatik yopiladi va tugash belgisi sifatida ishlatiladi.)
"""
import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field

from core.db import Database
from core.stanoks import Stanok, is_inside
from core.notify import notify
from modules.stanok_jonatish import js_steps as JS
from modules.stanok_jonatish.izdeliya import IzdeliyaError, describe, invalid_names
from modules.stanok_jonatish.cdp import Cdp, CdpError

SUCCESS_TEXT = "созданы успешно"
EXISTS_TEXT = "уже существуют"


@dataclass
class PpResult:
    stanok: str
    order_id: str
    status: str            # jo'natildi | diqqat | xato | o'tkazildi | mavjud
    detail: str = ""
    files: int | None = None
    seconds: float | None = None
    file: str = ""


@dataclass
class PpReport:
    stanok: str
    sent: int = 0
    warn: int = 0
    errors: int = 0
    skipped: int = 0
    results: list[PpResult] = field(default_factory=list)


def order_id_of(path: str) -> str:
    """Fayl nomidan buyurtma ID si: '421242.project', '421242_Klient.project' → '421242'."""
    m = re.match(r"\d{4,}", os.path.basename(path))
    return m.group(0) if m else os.path.splitext(os.path.basename(path))[0]


def giblab_paths(file_path: str, root: str) -> list[str]:
    """GibLab ichidagi yo'l bo'laklari: ['/2026/', '/2026/Октябрь/', ..., '/2026/.../421464.project']."""
    rel = os.path.relpath(os.path.abspath(file_path), os.path.abspath(root)).replace("\\", "/")
    parts = rel.split("/")
    paths, acc = [], "/"
    for i, part in enumerate(parts):
        acc += part + ("/" if i < len(parts) - 1 else "")
        paths.append(acc)
    return paths


def output_exists(output_dir: str, file_path: str) -> bool:
    """Stanok papkasida shu loyiha uchun fayllar allaqachon bormi (bot oldindan so'rashi uchun)."""
    d = os.path.join(output_dir, os.path.splitext(os.path.basename(file_path))[0])
    try:
        return os.path.isdir(d) and any(files for _, _, files in os.walk(d))
    except OSError:
        return False


class OutputWatcher:
    """Stanok papkasining Ok'dan oldingi holatini eslaydi va yangi/o'zgargan fayllarni sanaydi."""

    def __init__(self, output_dir: str, job_id: str):
        self.out = output_dir
        self.d0 = os.path.join(output_dir, job_id)
        self.reachable = bool(output_dir) and os.path.isdir(output_dir)
        self.before: dict[str, float] = {}
        if self.reachable:
            try:
                for d in self._dirs():
                    self.before["DIR:" + os.path.normcase(d)] = 0
                for f in self._files(self.d0):
                    self.before[os.path.normcase(f)] = os.path.getmtime(f)
            except OSError:
                pass

    def _dirs(self):
        return [os.path.join(self.out, n) for n in os.listdir(self.out) if os.path.isdir(os.path.join(self.out, n))]

    @staticmethod
    def _files(d):
        if not os.path.isdir(d):
            return []
        return [os.path.join(cur, f) for cur, _, files in os.walk(d) for f in files]

    def _new_dirs(self):
        return [d for d in self._dirs() if "DIR:" + os.path.normcase(d) not in self.before]

    def changed(self) -> int:
        """Ok'dan keyin yangi paydo bo'lgan yoki o'zgargan fayllar soni (avval OUT\\ID, bo'lmasa yangi papkalar)."""
        if not self.reachable:
            return -1
        try:
            dirs = [self.d0] if os.path.isdir(self.d0) else self._new_dirs()
            n = 0
            for d in dirs:
                for f in self._files(d):
                    old = self.before.get(os.path.normcase(f))
                    if old is None or old != os.path.getmtime(f):
                        n += 1
            return n
        except OSError:
            return 0

    def delete_new(self) -> int:
        """Xato bo'lganda: shu urinishda paydo bo'lgan fayllarni o'chiradi (oldingilariga tegmaydi)."""
        if not self.reachable:
            return 0
        n = 0
        try:
            dirs = self._new_dirs()
            if os.path.isdir(self.d0) and os.path.normcase(self.d0) not in map(os.path.normcase, dirs):
                dirs.append(self.d0)
            for d in dirs:
                for f in self._files(d):
                    if os.path.normcase(f) not in self.before:
                        try:
                            os.remove(f)
                            n += 1
                        except OSError:
                            pass
                if "DIR:" + os.path.normcase(d) not in self.before and not self._files(d):
                    shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass
        return n


class StanokJonatish:
    def __init__(self, giblab_url: str, projects_root: str, db: Database | None = None, show_browser: bool = False,
                 timeout_sec: int = 90, log=print, on_result=None, should_stop=lambda: False,
                 source: str = "manual", job_id: int | None = None, cdp_factory=None, user: str = "",
                 notifier=notify):
        self.url = giblab_url.rstrip("/")
        self.root = projects_root
        self.db = db
        self.show = show_browser
        self.timeout = max(15, int(timeout_sec))
        self.log = log
        self.on_result = on_result or (lambda r: None)
        self.should_stop = should_stop
        self.source = source
        self.job_id = job_id
        self.user = user
        self.notifier = notifier
        self.cdp_factory = cdp_factory or (lambda: Cdp(log=log))

    # ---------- asosiy ----------
    def run(self, stanok: Stanok, files: list[str], overwrite: bool | None = None, dry_run: bool = False) -> PpReport:
        rep = PpReport(stanok.name)
        if not files:
            return rep
        if not stanok.pp_machine:
            raise ValueError(f"{stanok.name}: GibLab stanok nomi ko'rsatilmagan")
        overwrite = stanok.overwrite if overwrite is None else overwrite
        bad = [f for f in files if not is_inside(f, self.root)]
        for f in bad:
            self._emit(rep, PpResult(stanok.name, order_id_of(f), "xato", "Fayl GibLab loyihalar papkasidan tashqarida", file=f), dry_run)
        files = [f for f in files if f not in bad]
        files = [f for f in files if self._izdeliya_ok(rep, stanok, f, dry_run)]
        if not files:
            return rep

        self.log(f"── {stanok.name}: {len(files)} ta fayl stanokka ({stanok.pp_machine}) ──")
        with self.cdp_factory() as cdp:
            try:
                cdp.start(self.url, self.show)
                cdp.run("await G.until(()=>document.querySelector('td.num')||G.byTitle('Домой')||G.byTitle('Закрыть проект'),60000,'GibLab yuklanishi');return 1;", 70)
            except Exception as e:
                raise RuntimeError(f"GibLab'ga ulanib bo'lmadi: {e} (GibLabLocal ishga tushganini tekshiring)")
            self.log("GibLab'ga ulandi" + ("  [SINOV — stanokka hech narsa yuborilmaydi]" if dry_run else ""))
            if stanok.pp_output_dir and not os.path.isdir(stanok.pp_output_dir) and not dry_run:
                self.log(f"⚠ Stanok papkasi ochilmadi ({stanok.pp_output_dir}) — natijani tekshirib bo'lmaydi")
            for path in files:
                if self.should_stop():
                    self.log("To'xtatildi.")
                    break
                self._emit(rep, self._one(cdp, stanok, path, overwrite, dry_run), dry_run)
        self.log(f"✔ {stanok.name}: jo'natildi {rep.sent}, diqqat {rep.warn}, xato {rep.errors}, o'tkazildi {rep.skipped}")
        return rep

    def _izdeliya_ok(self, rep: PpReport, st: Stanok, path: str, dry_run: bool) -> bool:
        """Izdeliya nomlari qoidaga mos bo'lmasa fayl stanokka yuborilmaydi va kompyuterga bildirishnoma chiqadi."""
        oid = order_id_of(path)
        try:
            bad = invalid_names(path)
        except IzdeliyaError as e:
            self._emit(rep, PpResult(st.name, oid, "xato", str(e), file=path), dry_run)
            return False
        if not bad:
            return True
        detail = describe(bad)
        self.log(f"{oid}: {detail}")
        self._emit(rep, PpResult(st.name, oid, "xato", detail, file=path), dry_run)
        if not dry_run:
            self.notifier(f"Eman Studio — izdeliya xatosi (#{oid})",
                          f"{st.name}: {', '.join(bad[:3])} — nomda faqat harf, raqam va _ bo'lsin. Stanokka yuborilmadi.")
        return False

    def _emit(self, rep: PpReport, r: PpResult, dry_run: bool):
        rep.results.append(r)
        if r.status == "jo'natildi":
            rep.sent += 1
        elif r.status == "diqqat":
            rep.warn += 1
        elif r.status == "xato":
            rep.errors += 1
        else:
            rep.skipped += 1
        self.on_result(r)
        if self.db and not dry_run:
            self.db.execute("INSERT INTO history_pp(job_id, source, user, stanok, order_id, status, files, seconds, detail) "
                            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (self.job_id, self.source, self.user, r.stanok, r.order_id, r.status, r.files, r.seconds,
                             f"{os.path.basename(r.file)} — {r.detail}" if r.file else r.detail))

    def _one(self, cdp: Cdp, st: Stanok, path: str, overwrite: bool, dry_run: bool) -> PpResult:
        t0 = time.time()
        oid = order_id_of(path)
        secs = lambda: round(time.time() - t0, 1)
        try:
            paths = giblab_paths(path, self.root)
            try:
                cdp.run(JS.CLOSE_PROJECT, 40)
                r = cdp.run("const PATHS=" + json.dumps(paths, ensure_ascii=False) + ";" + JS.OPEN_PROJECT, 150)
            except CdpError as e1:
                self.log(f"{oid}: ochilmadi ({e1}) — sahifa yangilanib qayta urinilmoqda…")
                cdp.run("setTimeout(()=>location.reload(),50);return 1;", 10)
                time.sleep(1.5)
                cdp.run(JS.CLOSE_PROJECT, 60)
                r = cdp.run("const PATHS=" + json.dumps(paths, ensure_ascii=False) + ";" + JS.OPEN_PROJECT, 150)
            if int(r.get("xnc", 0)) == 0:
                cdp.run(JS.CLOSE_PROJECT, 40)
                return PpResult(st.name, oid, "o'tkazildi", "XNC operatsiya yo'q", 0, secs(), path)
            r = cdp.run("const MACHINE=" + json.dumps(st.pp_machine, ensure_ascii=False) + ";" + JS.PREPARE_PP, 60)
            ops = int(r.get("ops", 0))
            if not r.get("uniform"):
                raise CdpError("Hamma operatsiyalar belgilanmadi")
            if dry_run:
                cdp.run(JS.CANCEL_PP, 20)
                cdp.run(JS.CLOSE_PROJECT, 40)
                return PpResult(st.name, oid, "o'tkazildi", f"Sinov OK — {ops} operatsiya, jo'natilmadi", 0, secs(), path)
            state, detail, files = self._send_and_wait(cdp, st, path, overwrite)
            cdp.run(JS.CANCEL_PP, 20)
            cdp.run(JS.CLOSE_PROJECT, 40)
            if state == "jo'natildi":
                detail = f"{ops} operatsiya {st.pp_machine}'ga jo'natildi"
            self.log(f"{oid}: {detail} ({files if files is not None else '?'} fayl, {secs()} s)")
            return PpResult(st.name, oid, state, detail, files, secs(), path)
        except Exception as e:
            self.log(f"{oid}: XATO: {e}")
            try:
                cdp.run(JS.CLOSE_PROJECT, 40)
            except Exception:
                pass
            return PpResult(st.name, oid, "xato", str(e), None, secs(), path)

    def _send_and_wait(self, cdp: Cdp, st: Stanok, path: str, overwrite: bool):
        """Ok bosadi va natijani kutadi. (holat, tafsilot, fayllar soni)."""
        watch = OutputWatcher(st.pp_output_dir, os.path.splitext(os.path.basename(path))[0])
        cdp.dialogs.clear()
        cdp.run(JS.CLICK_OK, 20)
        seen, error_text, skipped_existing = set(), None, False
        last, stable, success_at, pp_closed_at = -1, 0, None, None
        t0 = time.time()
        while time.time() - t0 < self.timeout:
            time.sleep(0.5)
            s = cdp.run(JS.STATUS, 20)
            alerts = cdp.run("return (window.__esAlerts||[]).splice(0);", 10).get("value") or []
            for text in list(cdp.dialogs) + list(alerts):
                if SUCCESS_TEXT in text and success_at is None:
                    success_at = time.time()
                    self.log("  GibLab: " + text)
            cdp.dialogs.clear()
            pops = s.get("pops") or []
            if pops:
                stable = 0
                for p in pops:
                    text, btns = p.get("text", ""), p.get("btns", [])
                    if text not in seen:
                        seen.add(text)
                        self.log(f"  GibLab xabari: {text}  [{' / '.join(btns)}]")
                    if EXISTS_TEXT in text:
                        names = ["Перезаписать", "Да", "Ok"] if overwrite else ["Отмена", "Нет"]
                        skipped_existing = skipped_existing or not overwrite
                    elif SUCCESS_TEXT in text:
                        names = ["Ok", "OK", "Закрыть"]
                        success_at = success_at or time.time()
                    else:
                        error_text = error_text or text   # boshqa har qanday xabar — xato
                        names = ["Отмена", "Нет", "Закрыть", "Ok", "OK"]
                    if btns:
                        cdp.run("const MATCH=" + json.dumps(text[:40], ensure_ascii=False) + ";const NAMES=" +
                                json.dumps(names, ensure_ascii=False) + ";" + JS.CLICK_POPUP, 20)
                continue
            if error_text:
                cdp.run(JS.CANCEL_PP, 20)
                time.sleep(2)
                deleted = watch.delete_new()
                if deleted:
                    self.log(f"  xato sababli stanok papkasidan {deleted} ta yangi fayl o'chirildi")
                return "xato", "Yuborilmadi: " + error_text[:120], 0
            if skipped_existing:
                return "mavjud", "Fayllar stanokda bor — qayta yozilmadi", None
            c = watch.changed()
            if c > 0:
                if c == last:
                    stable += 1
                    # muvaffaqiyat oynasi chiqqan bo'lsa barqarorlikni uzoq kutmaymiz
                    if stable >= (1 if success_at else 3):
                        return "jo'natildi", "", c
                else:
                    last, stable = c, 0
                continue
            if not watch.reachable:
                if success_at:
                    return "jo'natildi", "", None
                if time.time() - t0 > 8:
                    return "diqqat", "Jo'natildi (stanok papkasini tekshirib bo'lmadi)", None
            if not s.get("pp"):
                pp_closed_at = pp_closed_at or time.time()
                if time.time() - pp_closed_at > 8:   # tarmoq papkasi kechikishi mumkin
                    break
        if success_at:
            return "diqqat", "GibLab 'Файлы созданы успешно' dedi, lekin stanok papkasida fayl ko'rinmadi", 0
        return "diqqat", "Stanok papkasida yangi fayl ko'rinmadi", 0
