"""F1 testlari: baza, stanok profillari, eski sozlamalarni ko'chirish, CRM'dan yuklash (soxta CRM bilan).

Ishga tushirish:  python tests/test_f1.py
"""
import base64
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP          # haqiqiy %APPDATA% ga tegmaslik uchun — importlardan oldin
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.db import Database                         # noqa: E402
from core.migrate_old import import_autosync          # noqa: E402
from core.settings import Settings                    # noqa: E402
from core.stanoks import Stanok, StanokRepo, is_inside  # noqa: E402
from modules.crm_yuklash import crm as crm_mod        # noqa: E402
from modules.crm_yuklash.engine import CrmYuklash     # noqa: E402

HEAD = ('<table><thead><tr><th>#</th><th>ID</th><th>Тип услуг</th><th>Статус</th></tr></thead><tbody>')


def row(oid, services, status):
    sv = "".join(f"<span>{s} - 27.10.2026</span><br>" for s in services)
    return (f'<tr><td>1</td><td><a href="/orders/view?id={oid}">{oid}</a></td>'
            f'<td>{sv}</td><td>{status}</td></tr>')


PAGE = (HEAD + row(100, ["Распил", "Сверление"], "Обрабатывается") + row(200, ["Сверление"], "Проверка")
        + row(300, ["Фрезеровка"], "Новый") + row(400, ["Сверление", "Фрезеровка"], "На складе")
        + row(500, ["Фрезеровка"], "Подтвержден") + "</tbody></table>")


class FakeCrm(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, code=200, headers=None):
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode() if isinstance(body, str) else body)

    def do_GET(self):
        p = self.path
        if p.startswith("/login"):
            return self._send('<input type="hidden" name="_csrf" value="T"><input name="LoginForm[password]">')
        if "sid=ok" not in (self.headers.get("Cookie") or ""):
            return self._send("", 302, {"Location": "/login"})
        if p == "/":
            return self._send("ok")
        if p.startswith("/orders/index"):
            return self._send(PAGE if "page=1&" in p else "")
        if p.startswith("/orders/view"):
            oid = p.split("id=")[1]
            if oid == "500":
                return self._send("<a href='/uploads/x.pdf'>x.pdf</a>")
            return self._send(f'<a href="/uploads/{oid}.project">Klient {oid}.project</a>')
        if p.startswith("/uploads/"):
            return self._send(b"PROJECT")
        self._send("", 404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if "password%5D=good" in body:
            return self._send("", 302, {"Location": "/", "Set-Cookie": "sid=ok; Path=/"})
        self._send('<input name="LoginForm[password]">')


def check(cond, msg):
    print(("  ✔ " if cond else "  ✖ ") + msg)
    if not cond:
        raise SystemExit(1)


def main():
    srv = HTTPServer(("127.0.0.1", 0), FakeCrm)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    orig = crm_mod.CrmClient.__init__
    crm_mod.CrmClient.__init__ = lambda self, base_url=None, timeout=10: orig(self, f"http://127.0.0.1:{srv.server_port}", timeout)

    print("Baza va stanoklar")
    db = Database(os.path.join(TMP, "t.db"))
    settings, repo = Settings(db), StanokRepo(db)
    settings.set("crm_password", "sir")
    check(settings.get("crm_password") == "sir", "parol base64 bilan saqlanib qaytdi")
    check(settings.get("crm_max_pages") == 3, "standart sozlama")
    root = os.path.join(TMP, "giblab")
    sv = repo.save(Stanok(name="Sverleniya", crm_compare_dir=os.path.join(TMP, "cmp"),
                          crm_target_dir=os.path.join(root, "sv"), crm_only_services=["Сверление"],
                          pp_machine="DRILLTEQ_HOMAG_H230"))
    fr = repo.save(Stanok(name="Frezerovka", crm_compare_dir=os.path.join(TMP, "cmp"),
                          crm_target_dir=os.path.join(root, "fr"), crm_only_services=["Фрезеровка"],
                          crm_name_mode="id"))
    os.makedirs(os.path.join(TMP, "cmp", "100 Ivanov"))
    check(len(repo.list()) == 2 and repo.get(sv.id).crm_only_services == ["Сверление"], "profil saqlandi va o'qildi")
    try:
        repo.save(Stanok(name="sverleniya", crm_compare_dir="x", crm_target_dir="y"))
        check(False, "takroriy nom rad etildi")
    except ValueError:
        check(True, "takroriy nom (katta-kichik harfsiz) rad etildi")
    check(is_inside(os.path.join(root, "a", "b"), root) and not is_inside(TMP, root), "is_inside")
    bad = Stanok(name="X", crm_compare_dir="a", crm_target_dir=os.path.join(TMP, "tashqarida"), pp_machine="EXCITECH")
    check(any("GibLab" in e for e in bad.validate(root)), "GibLab papkasidan tashqari yuklash papkasi ogohlantiriladi")

    print("CRM'dan fayl yuklash (2 stanok)")
    eng = CrmYuklash("u", "good", 2, db=db, log=lambda m: None)
    reps = {r.stanok: r for r in eng.run([sv, fr])}
    sv_files = sorted(os.listdir(sv.crm_target_dir))
    fr_files = sorted(os.listdir(fr.crm_target_dir))
    # Sverleniya: 100 (papkada bor), 200 yuklanadi, 400 "На складе" — o'tkaziladi, 300/500 kategoriya
    check(sv_files == ["200_Klient 200.project"], f"Sverleniya fayllari {sv_files}")
    check((reps["Sverleniya"].present, reps["Sverleniya"].skipped) == (1, 3), "Sverleniya: 1 mavjud, 3 o'tkazildi")
    # Frezerovka: 300 yuklanadi (faqat ID), 500 — .project yo'q, 400 — На складе
    check(fr_files == ["300.project"], f"Frezerovka fayllari {fr_files}")
    check(reps["Frezerovka"].no_file == 1 and len(reps["Frezerovka"].new_files) == 1, "Frezerovka: 1 fayl yo'q, 1 yangi")
    hist = db.query("SELECT stanok, order_id, status FROM history_crm ORDER BY id")
    check({(h["stanok"], h["order_id"], h["status"]) for h in hist} ==
          {("Sverleniya", "200", "yuklandi"), ("Frezerovka", "300", "yuklandi"), ("Frezerovka", "500", "fayl yo'q")},
          "tarixga faqat haqiqiy natijalar yozildi")
    again = {r.stanok: r for r in CrmYuklash("u", "good", 2, db=db, log=lambda m: None).run([sv, fr])}
    check(again["Sverleniya"].downloaded == 0 and again["Frezerovka"].downloaded == 0, "qayta ishga tushirishda qayta yuklanmaydi")
    try:
        CrmYuklash("u", "yomon", 2, log=lambda m: None).run([sv])
        check(False, "noto'g'ri parol")
    except crm_mod.CrmError:
        check(True, "noto'g'ri CRM paroli rad etildi")

    print("Eski Eman AutoSync sozlamalarini ko'chirish")
    old_dir = os.path.join(TMP, "EmanAutoSync")
    os.makedirs(old_dir, exist_ok=True)
    with open(os.path.join(old_dir, "config.json"), "w", encoding="utf-8") as f:
        json.dump({"username": "test_operator", "password": base64.b64encode(b"p@ss").decode(), "compare_dir": "D:\\ids",
                   "target_dir": "D:\\out", "name_mode": "id", "only_services": ["Сверление"], "skip_statuses": ["Отменен"],
                   "max_pages": 4}, f)
    db2 = Database(os.path.join(TMP, "t2.db"))
    s2, r2 = Settings(db2), StanokRepo(db2)
    name = import_autosync(s2, r2)
    st = r2.by_name("Asosiy")
    check(name == "Asosiy" and st.crm_name_mode == "id" and st.crm_skip_statuses == ["Отменен"], "stanok profili ko'chirildi")
    check(s2.get("crm_username") == "test_operator" and s2.get("crm_password") == "p@ss" and s2.get("crm_max_pages") == 4,
          "CRM hisobi ko'chirildi")
    check(import_autosync(s2, r2) is None and len(r2.list()) == 1, "ikkinchi marta ko'chirilmaydi")
    print("F1 TESTLARI O'TDI")


if __name__ == "__main__":
    main()
