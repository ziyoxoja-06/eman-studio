"""F2 testlari: stanokka jo'natish (alert tuzatishi haqiqiy Chrome'da), navbat, zanjir, avto rejim.

Ishga tushirish:  python tests/test_f2.py
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
REAL_LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.db import Database                                   # noqa: E402
from core.history import Audit                                 # noqa: E402
from core.jobs import Job, JobRunner, pending_files            # noqa: E402
from core.scheduler import AutoScheduler                       # noqa: E402
from core.settings import Settings                             # noqa: E402
from core.stanoks import Stanok, StanokRepo                    # noqa: E402
from modules.crm_yuklash import crm as crm_mod                 # noqa: E402
from modules.stanok_jonatish import engine as pp_mod           # noqa: E402
from modules.stanok_jonatish import js_steps as JS             # noqa: E402
from modules.stanok_jonatish.cdp import Cdp                    # noqa: E402
from tests.fakes import FakeCdp, make_project               # noqa: E402


def check(cond, msg):
    print(("  ✔ " if cond else "  ✖ ") + msg)
    if not cond:
        raise SystemExit(1)


# ---------------- 1. Haqiqiy Chrome: tizim oynalari qotirmasligi ----------------
class Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write("<html><body><h1>GibLab sinov</h1></body></html>".encode())


def test_real_chrome():
    print("Haqiqiy Chrome: \"Файлы созданы успешно\" oynasi")
    srv = HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"
    os.environ["LOCALAPPDATA"] = TMP          # alohida brauzer profili
    try:
        with Cdp(port=9444) as cdp:
            cdp.start(url, show=False)
            t = time.time()
            n = cdp.run("setTimeout(()=>alert('Файлы созданы успешно'),200);await G.sleep(700);"
                        "return (window.__esAlerts||[]).length;", 15).get("value")
            check(n == 1 and time.time() - t < 10, "alert() sahifani to'xtatmadi va matni ushlandi")
            ok = cdp.run("setTimeout(()=>{window.__c=confirm('Davom etilsinmi?')},200);await G.sleep(900);"
                         "return window.__c;", 15).get("value")
            check(ok is True and "Davom etilsinmi?" in cdp.dialogs, "tizim oynasi (confirm) CDP orqali avtomatik yopildi")
            cdp.run("location.reload();return 1;", 10)
            time.sleep(1.5)
            n = cdp.run("alert('qayta');return (window.__esAlerts||[]).length;", 10).get("value")
            check(n == 1, "sahifa yangilangandan keyin ham himoya ishlaydi")
    finally:
        os.environ["LOCALAPPDATA"] = REAL_LOCALAPPDATA
        srv.shutdown()


# ---------------- 2. Soxta GibLab (CDP o'rniga) ----------------
def test_engine(db):
    print("Stanokka jo'natish mantig'i")
    root = os.path.join(TMP, "giblab")
    out = os.path.join(TMP, "stanok_out")
    os.makedirs(out)
    FakeCdp.output_dir = out
    st = Stanok(name="Raskroy", crm_compare_dir="x", crm_target_dir=root, pp_machine="EXCITECH", pp_output_dir=out)
    files = [make_project(root, r"2026\Октябрь\30\421001.project"), make_project(root, r"2026\Октябрь\30\421003_err.project"),
             make_project(root, r"2026\Октябрь\30\421004_noxnc.project")]
    check(pp_mod.giblab_paths(files[0], root) == ["/2026/", "/2026/Октябрь/", "/2026/Октябрь/30/",
                                                  "/2026/Октябрь/30/421001.project"], "GibLab ichidagi yo'l")
    logs = []
    eng = pp_mod.StanokJonatish("http://x", root, db=db, log=logs.append, cdp_factory=lambda: FakeCdp())
    rep = eng.run(st, files)
    by = {r.order_id: r for r in rep.results}
    check(by["421001"].status == "jo'natildi" and by["421001"].files == 3, "muvaffaqiyat: 3 fayl, alert tugash belgisi")
    check(any("Файлы созданы успешно" in m for m in logs), "\"Файлы созданы успешно\" jurnalga yozildi")
    check(by["421003"].status == "xato" and not os.path.exists(os.path.join(out, "421003_err")),
          "xato: chala fayl va bo'sh qolgan papka stanokdan o'chirildi")
    check(by["421004"].status == "o'tkazildi", "XNC yo'q — o'tkazildi")
    check(pp_mod.output_exists(out, files[0]), "stanokda mavjudligini oldindan aniqlash (bot uchun)")
    rep2 = eng.run(st, files[:1], overwrite=False)
    check(rep2.results[0].status == "mavjud", "ustidan yozish o'chiq — qayta yozilmadi")
    rep3 = eng.run(st, files[:1], overwrite=True)
    check(rep3.results[0].status == "jo'natildi", "ustidan yozish yoqiq — qayta yozildi")
    notes = []
    eng_n = pp_mod.StanokJonatish("http://x", root, db=db, log=logs.append, cdp_factory=lambda: FakeCdp(),
                                  notifier=lambda t, b: notes.append((t, b)), user="ali")
    bad_files = [make_project(root, r"2026\Октябрь\30\421010.project", products=("Pod TV", "Kuxnya_1")),
                 make_project(root, r"2026\Октябрь\30\421011.project", products=("SHKOF.2",))]
    rb = eng_n.run(st, bad_files)
    check(all(r.status == "xato" and "Izdeliya nomi xato" in r.detail for r in rb.results), "izdeliya nomi xato — stanokka yuborilmadi")
    check(not os.path.exists(os.path.join(out, "421010")), "xato izdeliyali fayl GibLab'ga ochilmadi ham")
    check(len(notes) == 2 and "Pod TV" in notes[0][1], "kompyuterga bildirishnoma yuborildi")
    good = make_project(root, r"2026\Октябрь\30\421012.project", products=("Изделие1", "shkaf_2tali"))
    check(eng_n.run(st, [good]).results[0].status == "jo'natildi", "kirill harfli va _ li nomlar o'tadi")
    check(db.query_one("SELECT user FROM history_pp WHERE order_id='421012'")[0] == "ali", "tarixga kim buyurgani yozildi")
    outside = eng.run(st, [os.path.join(TMP, "boshqa.project")])
    check(outside.results[0].status == "xato", "GibLab papkasidan tashqaridagi fayl rad etildi")
    check(db.query_one("SELECT COUNT(*) FROM history_pp")[0] == len(rep.results) + 6, "har natija tarixga yozildi")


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
            return self._send('<input type="hidden" name="_csrf" value="T">')
        if p == "/":
            return self._send("ok")
        if p.startswith("/orders/index"):
            return self._send('<table><tr><th>ID</th><th>Тип услуг</th><th>Статус</th></tr>'
                              '<tr><td><a href="/orders/view?id=500001">500001</a></td><td><span>Распил - 1</span></td><td>Новый</td></tr>'
                              '<tr><td><a href="/orders/view?id=500002">500002</a></td><td><span>Распил - 1</span></td><td>Новый</td></tr>'
                              '</table>' if "page=1&" in p else "")
        if p.startswith("/orders/view"):
            oid = p.split("id=")[1]
            return self._send(f'<a href="/uploads/{oid}.project">{oid}.project</a>')
        return self._send(b'<?xml version="1.0" encoding="UTF-8"?><project><good typeId="product" id="1" name="Kuxnya_1"/></project>')

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self._send("", 302, {"Location": "/", "Set-Cookie": "sid=ok; Path=/"})


def test_runner(db):
    print("Navbat, zanjir va avto rejim")
    srv = HTTPServer(("127.0.0.1", 0), FakeCrm)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    orig = crm_mod.CrmClient.__init__
    crm_mod.CrmClient.__init__ = lambda self, base_url=None, timeout=10: orig(self, f"http://127.0.0.1:{srv.server_port}", timeout)
    pp_mod.Cdp = FakeCdp                                   # StanokJonatish standart fabrikasi
    out = os.path.join(TMP, "stanok2")
    os.makedirs(out)
    FakeCdp.output_dir = out
    settings, repo = Settings(db), StanokRepo(db)
    root = os.path.join(TMP, "giblab2")
    settings.update({"crm_username": "u", "crm_password": "p", "giblab_projects_root": root, "crm_max_pages": 1})
    st = repo.save(Stanok(name="Raskroy2", crm_compare_dir=TMP, crm_target_dir=os.path.join(root, "ex"),
                          crm_name_mode="id", pp_machine="EXCITECH", pp_output_dir=out))
    events = []
    JobRunner.license_status = staticmethod(lambda: type("S", (), {"allowed": True, "message": ""})())
    runner = JobRunner(db, settings, repo, Audit(db), lambda e, p: events.append((e, p)))

    def wait_idle(timeout=30):
        t = time.time()
        while runner.busy() and time.time() - t < timeout:
            time.sleep(0.1)
        time.sleep(0.2)

    old_file = make_project(root, r"ex\499999.project")      # eski fayl (eski GibLabPP davridan) — tegilmasligi kerak
    j1 = Job("chain", stanok_ids=[st.id])
    j2 = Job("pp", stanok_ids=[st.id])
    check(runner.submit(j1) == 0 and runner.submit(j2) == 1, "navbatdagi o'rin to'g'ri qaytdi (0, 1)")
    wait_idle()
    check(j1.status == "done" and "jo'natildi 2" in j1.summary, f"zanjir: 2 ta yangi fayl stanokka ({j1.summary})")
    check(j2.status == "done" and "yangi fayl yo'q" in j2.summary, "ikkinchi ish: jo'natilmagan fayl qolmagan")
    check(not os.path.isdir(os.path.join(out, "499999")), "eski (dastur yuklamagan) fayl stanokka ketmadi")
    check([e for e, _ in events].count("job_finished") == 2, "ishlar ketma-ket bajarildi")
    check(db.query_one("SELECT COUNT(*) FROM jobs WHERE status='done'")[0] == 2, "navbat tarixi bazada")
    check(len(pending_files(db, st)) == 0, "pending_files bo'sh")

    jf = Job("pp", stanok_ids=[st.id], files=[old_file])
    runner.submit(jf)
    wait_idle()
    check(os.path.isdir(os.path.join(out, "499999")), "tanlangan fayl qo'lda jo'natildi")

    clock = [1000.0]
    sch = AutoScheduler(runner, settings, repo, clock=lambda: clock[0])
    settings.set("auto_interval_min", 0)
    check(sch.start() == "bir marta" and sch.tick() is not None and not sch.enabled, "oraliq 0 — bir marta ishlab o'chdi")
    wait_idle()
    settings.set("auto_interval_min", 5)
    sch.start()
    check(sch.tick() is not None and sch.seconds_left() == 300, "oraliq 5 daqiqa — keyingisi 300 s dan keyin")
    check(sch.tick() is None, "vaqti kelmasdan qayta qo'yilmaydi")
    wait_idle()
    clock[0] += 301
    check(sch.tick() is not None, "5 daqiqadan keyin yana navbatga qo'yildi")
    wait_idle()
    sch.stop()
    srv.shutdown()


def main():
    test_real_chrome()
    db = Database(os.path.join(TMP, "f2.db"))
    test_engine(db)
    test_runner(Database(os.path.join(TMP, "f2b.db")))
    print("F2 TESTLARI O'TDI")


if __name__ == "__main__":
    main()
