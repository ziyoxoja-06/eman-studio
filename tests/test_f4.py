"""F4 testlari: Telegram bot (soxta Telegram API + soxta CRM + soxta GibLab bilan to'liq oqim).

Ishga tushirish:  python tests/test_f4.py
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer

TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot.telegram_bot import BTN_ADD_USER, BTN_LOGOUT, BTN_PASSWORD, BTN_USERS, EmanBot   # noqa: E402
from core.auth import Users                                     # noqa: E402
from core.db import Database                                    # noqa: E402
from core.history import Audit                                  # noqa: E402
from core.jobs import JobRunner                                 # noqa: E402
from core.settings import Settings                              # noqa: E402
from core.stanoks import Stanok, StanokRepo                     # noqa: E402
from modules.crm_yuklash import crm as crm_mod                  # noqa: E402
from modules.stanok_jonatish import engine as pp_mod            # noqa: E402
from tests.fakes import FakeCdp                                 # noqa: E402

ORDERS = {"500001": ("Распил", "Новый"), "500002": ("Распил", "На складе"), "500003": ("Фрезеровка", "Новый")}


def check(cond, msg):
    print(("  ✔ " if cond else "  ✖ ") + msg)
    if not cond:
        raise SystemExit(1)


# ---------------- soxta Telegram ----------------
class Tg:
    updates: list = []
    sent: list = []
    deleted: list = []
    lock = threading.Lock()
    next_id = 1
    polling = 0        # bir vaqtdagi getUpdates so'rovlari (haqiqiy Telegram kabi 2-si "Conflict")
    conflicts = 0


class FakeTelegram(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        method = self.path.rsplit("/", 1)[-1]
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        result = True
        if method == "getMe":
            result = {"id": 1, "username": "eman_test_bot"}
        elif method == "getUpdates":
            with Tg.lock:
                Tg.polling += 1
                clash = Tg.polling > 1
                if clash:
                    Tg.conflicts += 1
            if clash:
                with Tg.lock:
                    Tg.polling -= 1
                data = json.dumps({"ok": False, "error_code": 409,
                                   "description": "Conflict: terminated by other getUpdates request"}).encode()
                self.send_response(409)
                self.end_headers()
                self.wfile.write(data)
                return
            t = time.time()
            while time.time() - t < 0.5:
                with Tg.lock:
                    pending = [u for u in Tg.updates if u["update_id"] >= body.get("offset", 0)]
                if pending:
                    break
                time.sleep(0.05)
            result = pending
            with Tg.lock:
                Tg.polling -= 1
        elif method == "sendMessage":
            with Tg.lock:
                Tg.sent.append(body)
            result = {"message_id": len(Tg.sent) + 1000}
        elif method == "deleteMessage":
            Tg.deleted.append(body["message_id"])
        data = json.dumps({"ok": True, "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)


def push(tg_id, text=None, callback=None):
    with Tg.lock:
        uid = Tg.next_id
        Tg.next_id += 1
        if callback:
            Tg.updates.append({"update_id": uid, "callback_query": {
                "id": str(uid), "data": callback, "from": {"id": tg_id}, "message": {"chat": {"id": tg_id}}}})
        else:
            Tg.updates.append({"update_id": uid, "message": {
                "message_id": uid, "text": text, "from": {"id": tg_id}, "chat": {"id": tg_id, "type": "private"}}})
    return uid


def wait_msg(tg_id, needle, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        with Tg.lock:
            for m in Tg.sent:
                if m["chat_id"] == tg_id and needle in m["text"] and not m.get("_seen"):
                    m["_seen"] = True
                    return m
        time.sleep(0.05)
    with Tg.lock:
        last = [m["text"] for m in Tg.sent if m["chat_id"] == tg_id][-3:]
    raise AssertionError(f"'{needle}' kelmadi. Oxirgilar: {last}")


def keyboard_texts(m):
    return [b for row in m.get("reply_markup", {}).get("keyboard", []) for b in row]


# ---------------- soxta CRM ----------------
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
            oid = p.split("OrderSearch%5Bid%5D=")[1] if "OrderSearch" in p else None
            rows = "".join(f'<tr><td><a href="/orders/view?id={i}">{i}</a></td><td><span>{s} - 1</span></td><td>{st}</td></tr>'
                           for i, (s, st) in ORDERS.items() if i == oid)
            return self._send(f"<table><tr><th>ID</th><th>Тип услуг</th><th>Статус</th></tr>{rows}</table>")
        if p.startswith("/orders/view"):
            oid = p.split("id=")[1]
            return self._send(f'<a href="/uploads/{oid}.project">{oid}.project</a>')
        return self._send(b'<?xml version="1.0" encoding="UTF-8"?><project><good typeId="product" id="1" name="Kuxnya_1"/></project>')

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self._send("", 302, {"Location": "/", "Set-Cookie": "sid=ok; Path=/"})


def main():
    tg = ThreadingHTTPServer(("127.0.0.1", 0), FakeTelegram)
    crm = HTTPServer(("127.0.0.1", 0), FakeCrm)
    for s in (tg, crm):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    orig = crm_mod.CrmClient.__init__
    crm_mod.CrmClient.__init__ = lambda self, base_url=None, timeout=10: orig(self, f"http://127.0.0.1:{crm.server_port}", timeout)
    pp_mod.Cdp = FakeCdp
    out = os.path.join(TMP, "stanok")
    os.makedirs(out)
    FakeCdp.output_dir = out

    db = Database(os.path.join(TMP, "bot.db"))
    settings, repo, users, audit = Settings(db), StanokRepo(db), Users(db), Audit(db)
    root = os.path.join(TMP, "giblab")
    settings.update({"crm_username": "u", "crm_password": "p", "giblab_projects_root": root})
    repo.save(Stanok(name="Raskroy", crm_compare_dir=TMP, crm_target_dir=os.path.join(root, "ex"), crm_name_mode="id",
                     crm_only_services=["Распил"], pp_machine="EXCITECH", pp_output_dir=out))
    repo.save(Stanok(name="Faqat CRM", crm_compare_dir=TMP, crm_target_dir=os.path.join(root, "x")))  # pp yo'q — botda ko'rinmaydi
    owner = users.create("boss", "parol123", "owner", "Boss")
    users.create("ali", "ali12345", "user", "Ali", actor=owner)
    JobRunner.license_status = staticmethod(lambda: type("S", (), {"allowed": True, "message": ""})())
    runner = JobRunner(db, settings, repo, audit, lambda e, p: None)
    bot = EmanBot("TEST", db, users, repo, runner, audit, api_base=f"http://127.0.0.1:{tg.server_port}", poll_timeout=1)
    check(bot.check() == "eman_test_bot", "token tekshiruvi (getMe)")
    bot.start()

    print("Kirish")
    ALI, BOSS = 111, 222
    push(ALI, "/start")
    wait_msg(ALI, "Choose language")
    push(ALI, callback="lang:uz")
    wait_msg(ALI, "loginni yozing")
    push(ALI, "ali")
    wait_msg(ALI, "Parolni yozing")
    bad = push(ALI, "xato-parol")
    wait_msg(ALI, "noto'g'ri")
    check(bad in Tg.deleted, "parol yozilgan xabar chatdan o'chirildi")
    push(ALI, "ali")
    wait_msg(ALI, "Parolni yozing")
    push(ALI, "Ali12345")              # telefon birinchi harfni katta qildi
    menu = wait_msg(ALI, "Xush kelibsiz")
    check(True, "telefon katta qilgan birinchi harf bilan ham kirdi (Ali12345 → ali12345)")
    kb = keyboard_texts(menu)
    check(users.by_login("ali").telegram_id == ALI, "Telegram akkauntga bog'landi")
    check("Raskroy" in kb and "Faqat CRM" not in kb, "menyuda faqat stanokka jo'natish sozlangan stanoklar")
    check(BTN_USERS not in kb and BTN_ADD_USER not in kb, "oddiy foydalanuvchida admin tugmalari yo'q")

    print("Buyurtma → stanok")
    push(ALI, "Raskroy")
    wait_msg(ALI, "Buyurtma ID")
    push(ALI, "abc")
    wait_msg(ALI, "faqat raqamlardan")
    push(ALI, "500001")
    wait_msg(ALI, "qabul qilindi")
    done = wait_msg(ALI, "tashlandi")
    check("Raskroy stanogiga" in done["text"] and os.path.isdir(os.path.join(out, "500001")), "fayl stanokka tashlandi va xabar keldi")
    push(ALI, "Raskroy")
    wait_msg(ALI, "Buyurtma ID")
    push(ALI, "500002")
    check("tashlandi" in wait_msg(ALI, "#500002")["text"] or wait_msg(ALI, "tashlandi"), "botda status filtri qo'llanmadi (На складе)")

    print("Stanokda fayl bor — so'rov")
    push(ALI, "Raskroy")
    wait_msg(ALI, "Buyurtma ID")
    push(ALI, "500001")
    ask = wait_msg(ALI, "Ustidan yozilsinmi")
    btns = [b["callback_data"] for row in ask["reply_markup"]["inline_keyboard"] for b in row]
    push(ALI, callback=btns[1])
    wait_msg(ALI, "bekor qilindi")
    push(ALI, "Raskroy")
    wait_msg(ALI, "Buyurtma ID")
    push(ALI, "500001")
    ask = wait_msg(ALI, "Ustidan yozilsinmi")
    push(ALI, callback=[b["callback_data"] for row in ask["reply_markup"]["inline_keyboard"] for b in row][0])
    check("tashlandi" in wait_msg(ALI, "tashlandi")["text"], "\"Ha\" — ustidan yozib qayta tashlandi")

    print("Kategoriya va topilmagan buyurtma")
    push(ALI, "Raskroy")
    wait_msg(ALI, "Buyurtma ID")
    push(ALI, "500003")
    check("Распил" in wait_msg(ALI, "xizmati yo'q")["text"], "kategoriya mos emas — stanokka yuborilmadi")
    push(ALI, "Raskroy")
    wait_msg(ALI, "Buyurtma ID")
    push(ALI, "999999")
    wait_msg(ALI, "topilmadi")
    check(True, "CRM'da yo'q buyurtma haqida xabar")

    print("Parollar va admin menyusi")
    push(ALI, BTN_PASSWORD)
    wait_msg(ALI, "Joriy parolingizni")
    push(ALI, "ali12345")
    wait_msg(ALI, "Yangi parolni")
    push(ALI, "ali-yangi1")
    wait_msg(ALI, "o'zgartirildi")
    check(users.authenticate("ali", "ali-yangi1").login == "ali", "o'z parolini bot orqali o'zgartirdi")

    push(BOSS, "/start")
    wait_msg(BOSS, "Choose language")
    push(BOSS, callback="lang:ru")
    check("логин" in wait_msg(BOSS, "логин")["text"], "bot: rus tilini tanladi — xabarlar ruscha")
    push(BOSS, "boss")
    wait_msg(BOSS, "пароль")
    push(BOSS, "parol123")
    m = wait_msg(BOSS, "Добро пожаловать")
    check("👥 Пользователи" in keyboard_texts(m), "rus tilida menyu tugmalari")
    push(BOSS, callback="lang:uz")
    m = wait_msg(BOSS, "Til o'zgartirildi")
    check(users.by_login("boss") and db.query_one("SELECT lang FROM users WHERE login='boss'")[0] == "uz",
          "tanlangan til akkauntga saqlandi")
    check(BTN_USERS in keyboard_texts(m) and BTN_ADD_USER in keyboard_texts(m), "bosh adminda admin tugmalari bor")
    push(BOSS, BTN_ADD_USER)
    wait_msg(BOSS, "logini")
    push(BOSS, "operator")
    wait_msg(BOSS, "Ismini")
    push(BOSS, "Operator")
    wait_msg(BOSS, "Rolini")
    push(BOSS, callback="role:admin")
    wait_msg(BOSS, "Parolini yozing")
    push(BOSS, "oper1234")
    wait_msg(BOSS, "yaratildi")
    check(users.by_login("operator").role == "admin", "bosh admin bot orqali admin yaratdi")
    ali = users.by_login("ali")
    push(BOSS, callback=f"pw:{ali.id}")
    wait_msg(BOSS, "yangi parolni")
    push(BOSS, "boss-berdi1")
    wait_msg(BOSS, "yangilandi")
    check(users.authenticate("ali", "boss-berdi1").login == "ali", "admin bot orqali boshqa foydalanuvchi parolini yangiladi")
    push(BOSS, callback=f"blk:{ali.id}")
    wait_msg(BOSS, "👤 ali")
    check(not users.by_login("ali").active and users.by_login("ali").telegram_id is None, "bot orqali bloklandi va Telegram uzildi")
    push(ALI, "Raskroy")
    wait_msg(ALI, "loginni")
    check(True, "bloklangan foydalanuvchi botdan foydalana olmaydi")
    push(BOSS, BTN_LOGOUT)
    wait_msg(BOSS, "Chiqdingiz")
    check(users.by_login("boss").telegram_id is None, "chiqish — Telegram uzildi")
    check(db.query_one("SELECT COUNT(*) FROM audit WHERE source='bot'")[0] >= 8, "bot amallari tarixga yozildi")
    check(db.query_one("SELECT COUNT(*) FROM history_pp WHERE source='bot'")[0] >= 3, "bot jo'natishlari stanok tarixida")

    print("Bitta bot nusxasi (Conflict)")
    base = f"http://127.0.0.1:{tg.server_port}"
    bot.stop(wait=True)
    check(not bot._thread.is_alive(), "stop(wait=True) — eski bot oqimi to'liq to'xtadi")
    Tg.conflicts = 0
    bot2 = EmanBot("TEST", db, users, repo, runner, audit, api_base=base, poll_timeout=1)
    bot2.start()
    time.sleep(2.5)
    check(Tg.conflicts == 0, "eski to'xtagach yangi bot ziddiyatsiz ishladi")
    bot3 = EmanBot("TEST", db, users, repo, runner, audit, api_base=base, poll_timeout=1)
    bot3.start()                       # ataylab ikkinchi nusxa
    time.sleep(3)
    check(Tg.conflicts > 0 and not bot3.last_error, "ikki nusxa — Conflict aniqlandi, qisqa muddatda xato ko'rsatilmaydi")
    bot3.stop(wait=True)
    push(BOSS, "/start")
    check("loginni" in wait_msg(BOSS, "loginni")["text"], "ortiqcha nusxa to'xtagach bot yana javob beryapti")
    bot2.stop(wait=True)
    print("F4 TESTLARI O'TDI")


if __name__ == "__main__":
    main()
