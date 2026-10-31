"""Navbat: avto, qo'lda va bot buyruqlari bitta ishchi orqali ketma-ket bajariladi.

Ish turlari:
  crm   — CRM'dan fayl yuklash
  pp    — stanokka fayl jo'natish (navbatdagi yoki tanlangan fayllar)
  chain — zanjir: CRM'dan yuklash → shu stanoklarga jo'natish
"""
import os
import queue
import threading
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from core import license as lic
from core.db import Database
from core.history import Audit
from core.settings import Settings
from core.stanoks import Stanok, StanokRepo
from modules.crm_yuklash.engine import CrmYuklash
from modules.stanok_jonatish.engine import StanokJonatish, order_id_of

KIND_TITLES = {"crm": "CRM'dan fayl yuklash", "pp": "Stanokka fayl jo'natish", "chain": "Zanjir (CRM → stanok)",
               "order": "Buyurtmani CRM'dan olish"}
MAX_PP_ATTEMPTS = 3          # xato bergan fayl necha marta qayta uriniladi
PENDING_DAYS = 14            # shuncha kundan eski yuklangan fayllar avtomatik jo'natilmaydi


@dataclass
class Job:
    kind: str                          # crm | pp | chain | order (bitta buyurtma, bot)
    source: str = "manual"             # manual | auto | bot
    stanok_ids: list[int] = field(default_factory=list)
    dry_run: bool = False
    files: list[str] | None = None     # pp: aniq fayllar (bo'lmasa — navbatdagilar)
    overwrite: bool | None = None      # None — stanok sozlamasi
    user: str = ""
    on_finish: object = None           # callable(job) — bot javobi uchun
    order_id: str | None = None        # order: buyurtma ID
    result: object = None              # order: OrderResult (yuklangan fayl yo'llari bilan)
    id: int | None = None
    status: str = "queued"
    summary: str = ""
    error: str = ""

    @property
    def title(self) -> str:
        title = KIND_TITLES[self.kind] + (" (tekshiruv)" if self.dry_run else "")
        return f"{title} #{self.order_id}" if self.order_id else title


def pending_files(db: Database, stanok: Stanok) -> list[str]:
    """Shu dastur CRM'dan yuklagan, lekin hali stanokka jo'natilmagan fayllar (eski fayllarga tegilmaydi)."""
    since = (datetime.now() - timedelta(days=PENDING_DAYS)).strftime("%Y-%m-%d")
    rows = db.query("SELECT order_id, paths FROM history_crm WHERE stanok=? AND status='yuklandi' AND paths<>'' "
                    "AND ts>=? ORDER BY id", (stanok.name, since))
    done = {r[0] for r in db.query("SELECT DISTINCT order_id FROM history_pp WHERE stanok=? "
                                   "AND status IN ('jo''natildi', 'mavjud')", (stanok.name,))}
    fails = {r[0]: r[1] for r in db.query("SELECT order_id, COUNT(*) FROM history_pp WHERE stanok=? AND status='xato' "
                                          "GROUP BY order_id", (stanok.name,))}
    out, seen = [], set()
    for r in rows:
        for p in r["paths"].split("\n"):
            oid = order_id_of(p)
            if p and p not in seen and os.path.exists(p) and oid not in done and fails.get(oid, 0) < MAX_PP_ATTEMPTS:
                seen.add(p)
                out.append(p)
    return out


class JobRunner:
    def __init__(self, db: Database, settings: Settings, stanoks: StanokRepo, audit: Audit, emit):
        """emit(event, payload) — istalgan oqimdan chaqiriladi (UI o'z navbatiga qo'yadi)."""
        self.db, self.settings, self.stanoks, self.audit = db, settings, stanoks, audit
        self.emit = emit
        self._q: queue.Queue[Job] = queue.Queue()
        self._pending: list[Job] = []
        self._lock = threading.Lock()
        self.current: Job | None = None
        self.stop_flag = threading.Event()
        threading.Thread(target=self._loop, daemon=True, name="JobRunner").start()

    # ---------- tashqi ----------
    def submit(self, job: Job) -> int:
        """Ishni navbatga qo'yadi; navbatdagi o'rnini qaytaradi (0 — darhol bajariladi)."""
        job.id = self.db.execute("INSERT INTO jobs(kind, source, stanok_id, status, detail) VALUES(?, ?, ?, 'queued', ?)",
                                 (job.kind, job.source, job.stanok_ids[0] if len(job.stanok_ids) == 1 else None,
                                  ",".join(map(str, job.stanok_ids))))
        with self._lock:
            position = len(self._pending) + (1 if self.current else 0)
            self._pending.append(job)
        self._q.put(job)
        self.emit("queue", self.queue_size())
        return position

    # testlarda almashtiriladi
    license_status = staticmethod(lic.status)

    def queue_size(self) -> int:
        with self._lock:
            return len(self._pending)

    def busy(self) -> bool:
        return self.current is not None or self.queue_size() > 0

    def has_auto_job(self) -> bool:
        with self._lock:
            return any(j.source == "auto" for j in self._pending) or bool(self.current and self.current.source == "auto")

    def stop_current(self) -> None:
        self.stop_flag.set()

    # ---------- ishchi ----------
    def _loop(self):
        while True:
            job = self._q.get()
            with self._lock:
                if job in self._pending:
                    self._pending.remove(job)
                self.current = job
            self.stop_flag.clear()
            job.status = "running"
            self.db.execute("UPDATE jobs SET status='running', started=datetime('now','localtime') WHERE id=?", (job.id,))
            self.emit("job_started", job)
            self.audit.log(f"{job.title} boshlandi", self._names(job), source=job.source, user=job.user or None)
            try:
                job.summary = self._execute(job)
                job.status = "done"
                self.audit.log(f"{job.title} tugadi", job.summary, source=job.source, user=job.user or None)
            except Exception as e:
                job.status, job.error = "error", str(e)
                self.emit("log", f"✖ Xato: {e}")
                self.audit.log(f"{job.title} xato bilan to'xtadi", str(e), source=job.source, user=job.user or None)
                if not isinstance(e, (ValueError, RuntimeError, PermissionError)):
                    self.emit("log", traceback.format_exc(limit=3))
            self.db.execute("UPDATE jobs SET status=?, detail=?, finished=datetime('now','localtime') WHERE id=?",
                            (job.status, job.summary or job.error, job.id))
            with self._lock:
                self.current = None
            self.emit("job_finished", job)
            self.emit("queue", self.queue_size())
            if callable(job.on_finish):
                try:
                    job.on_finish(job)
                except Exception:
                    pass

    def _names(self, job: Job) -> str:
        names = [s.name for s in (self.stanoks.get(i) for i in job.stanok_ids) if s]
        extra = f" | {len(job.files)} ta tanlangan fayl" if job.files else ""
        return ", ".join(names) + extra

    def _stanoks(self, job: Job) -> list[Stanok]:
        out = [s for s in (self.stanoks.get(i) for i in job.stanok_ids) if s and s.active]
        if not out:
            raise ValueError("Tanlangan faol stanok yo'q")
        return out

    def _log(self, m):
        self.emit("log", m)

    def _crm(self, job: Job) -> CrmYuklash:
        s = self.settings
        return CrmYuklash(s.get("crm_username"), s.get("crm_password"), int(s.get("crm_max_pages") or 3), db=self.db,
                          log=self._log, on_result=lambda r: self.emit("crm_result", r),
                          should_stop=self.stop_flag.is_set, source=job.source, job_id=job.id, user=job.user)

    def _pp(self, job: Job) -> StanokJonatish:
        s = self.settings
        return StanokJonatish(s.get("giblab_url"), s.get("giblab_projects_root"), db=self.db,
                              show_browser=bool(s.get("pp_show_browser")), timeout_sec=int(s.get("pp_timeout_sec") or 90),
                              log=self._log, on_result=lambda r: self.emit("pp_result", r),
                              should_stop=self.stop_flag.is_set, source=job.source, job_id=job.id, user=job.user)

    def _execute(self, job: Job) -> str:
        st = self.license_status()
        if not st.allowed:
            raise PermissionError(f"Litsenziya faol emas: {st.message}")
        stanoks = self._stanoks(job)
        if job.kind == "order":
            job.result = self._crm(job).download_order(stanoks[0], job.order_id)
            r = job.result
            return f"{r.stanok} / {r.order_id}: {r.status} — {r.detail}"
        parts = []
        if job.kind in ("crm", "chain"):
            for r in self._crm(job).run(stanoks, dry_run=job.dry_run):
                parts.append(f"{r.stanok}: yuklandi {r.downloaded}, mavjud {r.present}, fayl yo'q {r.no_file}, "
                             f"o'tkazildi {r.skipped}, xato {r.errors}")
        if job.kind in ("pp", "chain") and not (job.kind == "chain" and job.dry_run):
            pp = self._pp(job)
            job.result = []   # PpResult lar (bot javobi uchun)
            for st in stanoks:
                if self.stop_flag.is_set():
                    break
                if not st.pp_machine:
                    if job.kind == "pp":
                        parts.append(f"{st.name}: GibLab stanok nomi ko'rsatilmagan — jo'natilmadi")
                    continue
                files = job.files if job.files is not None else pending_files(self.db, st)
                if not files:
                    parts.append(f"{st.name}: stanokka jo'natiladigan yangi fayl yo'q")
                    self._log(f"{st.name}: stanokka jo'natiladigan yangi fayl yo'q")
                    continue
                r = pp.run(st, files, overwrite=job.overwrite, dry_run=job.dry_run)
                job.result.extend(r.results)
                parts.append(f"{st.name} → stanok: jo'natildi {r.sent}, diqqat {r.warn}, xato {r.errors}, "
                             f"o'tkazildi {r.skipped}")
        return " | ".join(parts)
