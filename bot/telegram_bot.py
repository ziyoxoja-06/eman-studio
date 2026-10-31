"""Eman Studio Telegram boti.

Foydalanuvchi login/parol bilan kiradi (admin yaratgan akkaunt), stanok tugmasini tanlaydi va buyurtma ID sini
yozadi → dastur buyurtmani CRM'dan oladi (stanok kategoriya filtri bilan) → stanokda fayl bo'lsa so'raydi →
stanokka jo'natadi → natijani yozadi. Dastur band bo'lsa ish navbatda kutadi.
Adminlar: foydalanuvchi qo'shish, parolini yangilash, bloklash. Har kim o'z parolini o'zgartira oladi.
Til: har foydalanuvchi /start da (keyin "🌐 Til" tugmasi bilan) o'zbek/rus/ingliz tilini tanlaydi —
matnlar kodda o'zbekcha, `send()` ularni foydalanuvchi tiliga o'giradi, kelgan tugma matni esa o'zbekchaga qaytariladi.
"""
import re
import secrets
import threading
import time

import requests

from core.auth import ROLES, AuthError, User, Users
from core.db import Database
from core.history import Audit
from core.i18n import LANGS, tr
from core.jobs import Job, JobRunner
from core.stanoks import StanokRepo
from modules.stanok_jonatish.engine import output_exists

API = "https://api.telegram.org"
BTN_QUEUE, BTN_PASSWORD, BTN_USERS, BTN_ADD_USER, BTN_LOGOUT, BTN_CANCEL, BTN_LANG = (
    "📋 Navbat", "🔑 Parolim", "👥 Foydalanuvchilar", "➕ Foydalanuvchi qo'shish", "🚪 Chiqish", "❌ Bekor qilish", "🌐 Til")
BUTTONS = (BTN_QUEUE, BTN_PASSWORD, BTN_USERS, BTN_ADD_USER, BTN_LOGOUT, BTN_CANCEL, BTN_LANG)
LANG_BUTTONS = [[{"text": "🇺🇿 O'zbekcha", "callback_data": "lang:uz"}, {"text": "🇷🇺 Русский", "callback_data": "lang:ru"},
                 {"text": "🇬🇧 English", "callback_data": "lang:en"}]]
ORDER_RE = re.compile(r"^\d{4,10}$")


class TelegramError(Exception):
    pass


class TelegramApi:
    def __init__(self, token: str, base: str = API, timeout: int = 35):
        self.url = f"{base.rstrip('/')}/bot{token}/"
        self.timeout = timeout
        self.session = requests.Session()

    def call(self, method: str, **params):
        try:
            r = self.session.post(self.url + method, json=params, timeout=self.timeout)
            data = r.json()
        except (requests.RequestException, ValueError) as e:
            raise TelegramError(f"Telegram'ga ulanib bo'lmadi: {e}")
        if not data.get("ok"):
            raise TelegramError(data.get("description", "Telegram xatosi"))
        return data.get("result")


class EmanBot:
    def __init__(self, token: str, db: Database, users: Users, stanoks: StanokRepo, runner: JobRunner, audit: Audit,
                 api_base: str = API, log=lambda m: None, poll_timeout: int = 10):
        self.api = TelegramApi(token, api_base)
        self.db, self.users, self.stanoks, self.runner, self.audit = db, users, stanoks, runner, audit
        self.log = log
        self.poll_timeout = poll_timeout
        self.states: dict[int, dict] = {}            # chat_id -> suhbat holati
        self.pending: dict[str, dict] = {}           # ustidan yozish so'rovlari
        self.chat_lang: dict[int, str] = {}          # chat_id -> til (kirishdan oldin ham)
        self.lang_chosen: set[int] = set()           # tilni o'zi tanlagan (yoki akkauntida saqlangan) chatlar
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.username = ""
        self.last_error = ""

    # ---------- ishga tushirish ----------
    def check(self) -> str:
        me = self.api.call("getMe")
        self.username = me.get("username", "")
        return self.username

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="EmanBot")
        self._thread.start()

    def stop(self, wait: bool = False) -> None:
        """wait=True — joriy getUpdates so'rovi tugab, oqim to'xtaguncha kutadi (ikki nusxa bo'lmasin)."""
        self._stop.set()
        if wait and self._thread and self._thread is not threading.current_thread():
            self._thread.join(self.poll_timeout + 10)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    def _loop(self):
        offset = None
        while not self._stop.is_set():
            try:
                params = {"timeout": self.poll_timeout, "allowed_updates": ["message", "callback_query"]}
                if offset is not None:
                    params["offset"] = offset
                updates = self.api.call("getUpdates", **params)
                self.last_error = ""
            except TelegramError as e:
                if "Conflict" in str(e):
                    # boshqa nusxa hali so'rov yuboryapti (masalan qayta ishga tushirish paytida) — biroz kutamiz
                    conflicts = getattr(self, "_conflicts", 0) + 1
                    self._conflicts = conflicts
                    self.last_error = ("Bu token bilan boshqa dastur ham ishlayapti — botni boshqa joyda o'chiring"
                                       if conflicts >= 6 else "")
                    self._stop.wait(3)
                    continue
                self.last_error = str(e)
                self._stop.wait(5)
                continue
            self._conflicts = 0
            for u in updates or []:
                offset = u["update_id"] + 1
                try:
                    self.handle(u)
                except Exception as e:   # bitta xabar butun botni to'xtatmasin
                    self.log(f"Bot xatosi: {e}")

    # ---------- til ----------
    def lang(self, chat_id: int) -> str:
        if chat_id in self.chat_lang:
            return self.chat_lang[chat_id]
        row = self.db.query_one("SELECT lang FROM users WHERE telegram_id=?", (chat_id,)) if self.db else None
        if row and row["lang"]:
            self.lang_chosen.add(chat_id)
        lang = (row["lang"] if row else "") or "uz"
        self.chat_lang[chat_id] = lang
        return lang

    def set_lang(self, chat_id: int, lang: str) -> None:
        self.chat_lang[chat_id] = lang if lang in LANGS else "uz"
        self.lang_chosen.add(chat_id)
        if self.db:
            self.db.execute("UPDATE users SET lang=? WHERE telegram_id=?", (self.chat_lang[chat_id], chat_id))

    def canon(self, chat_id: int, text: str) -> str:
        """Foydalanuvchi tilidagi tugma matnini o'zbekcha asl nomiga qaytaradi."""
        lang = self.lang(chat_id)
        return next((b for b in BUTTONS if tr(b, lang) == text), text)

    # ---------- yuborish ----------
    def send(self, chat_id: int, text: str, keyboard=None, inline=None):
        lang = self.lang(chat_id)
        params = {"chat_id": chat_id, "text": tr(text, lang)}
        if inline is not None:
            params["reply_markup"] = {"inline_keyboard": [[dict(b, text=tr(b["text"], lang)) for b in row] for row in inline]}
        elif keyboard is not None:
            params["reply_markup"] = {"keyboard": [[tr(b, lang) for b in row] for row in keyboard], "resize_keyboard": True}
        try:
            return self.api.call("sendMessage", **params)
        except TelegramError as e:
            self.log(f"Bot: xabar yuborilmadi: {e}")

    def _delete(self, chat_id: int, message_id: int):
        try:
            self.api.call("deleteMessage", chat_id=chat_id, message_id=message_id)
        except TelegramError:
            pass

    def menu(self, user: User) -> list:
        names = [s.name for s in self.stanoks.list(only_active=True) if s.pp_machine]
        rows = [names[i:i + 2] for i in range(0, len(names), 2)]
        rows.append([BTN_QUEUE, BTN_PASSWORD])
        if user.is_admin:
            rows.append([BTN_USERS, BTN_ADD_USER])
        rows.append([BTN_LANG, BTN_LOGOUT])
        return rows

    def show_menu(self, chat_id: int, user: User, text: str = None):
        self.states.pop(chat_id, None)
        names = [s.name for s in self.stanoks.list(only_active=True) if s.pp_machine]
        hint = "Stanokni tanlang — so'ng buyurtma ID sini yozasiz." if names else "Hali stanok sozlanmagan (desktop dastur → Stanoklar)."
        self.send(chat_id, text or f"👋 {user.display} ({tr(user.role_title, self.lang(chat_id))})\n{tr(hint, self.lang(chat_id))}",
                  keyboard=self.menu(user))

    # ---------- qabul qilish ----------
    def handle(self, update: dict):
        if "callback_query" in update:
            return self._callback(update["callback_query"])
        msg = update.get("message") or {}
        chat = msg.get("chat") or {}
        if chat.get("type") != "private" or "text" not in msg:
            return
        chat_id, tg_id, text = chat["id"], msg["from"]["id"], msg["text"].strip()
        user = self.users.by_telegram(tg_id)
        state = self.states.get(chat_id, {})
        if state.get("step") not in ("password", "own_old", "own_new", "set_pw", "add_pw", "add_login", "add_name"):
            text = self.canon(chat_id, text)

        if user is None:
            return self._login_flow(chat_id, tg_id, msg, text, state)
        if text in ("/start", "/menu", BTN_CANCEL):
            return self.show_menu(chat_id, user)
        step = state.get("step")
        if step:
            return self._continue(chat_id, user, msg, text, state)
        if text == BTN_QUEUE:
            return self._queue_info(chat_id)
        if text == BTN_LANG:
            return self.send(chat_id, "🌐 Tilni tanlang:", inline=LANG_BUTTONS)
        if text == BTN_PASSWORD:
            self.states[chat_id] = {"step": "own_old"}
            return self.send(chat_id, "🔑 Joriy parolingizni yozing:", keyboard=[[BTN_CANCEL]])
        if text == BTN_LOGOUT:
            self.users.bind_telegram(user, None)
            self.audit.log("Botdan chiqildi", user.login, source="bot", user=user.login)
            return self.send(chat_id, "🚪 Chiqdingiz. Qayta kirish uchun /start", keyboard=[["/start"]])
        if user.is_admin and text == BTN_USERS:
            return self._users_list(chat_id, user)
        if user.is_admin and text == BTN_ADD_USER:
            self.states[chat_id] = {"step": "add_login"}
            return self.send(chat_id, "➕ Yangi foydalanuvchi logini (lotin harf, raqam):", keyboard=[[BTN_CANCEL]])
        st = next((s for s in self.stanoks.list(only_active=True) if s.name == text and s.pp_machine), None)
        if st:
            self.states[chat_id] = {"step": "order_id", "stanok_id": st.id}
            return self.send(chat_id, f"🛠 {st.name}\nBuyurtma ID sini yozing (masalan 421242):", keyboard=[[BTN_CANCEL]])
        self.show_menu(chat_id, user, "Menyudan tanlang 👇")

    def _login_flow(self, chat_id, tg_id, msg, text, state):
        if state.get("step") == "password":
            self._delete(chat_id, msg["message_id"])          # parol chatda qolmasin
            try:
                # telefon klaviaturasi birinchi harfni avtomatik katta qiladi — shu variant ham tekshiriladi
                alt = (text[0].lower() + text[1:],) if text[:1].isupper() else ()
                user = self.users.authenticate(state["login"], text, alternatives=alt)
            except AuthError as e:
                self.states[chat_id] = {"step": "login", "lang_chosen": True}
                return self.send(chat_id, f"❌ {tr(str(e), self.lang(chat_id))}\n{tr('Loginni qayta yozing:', self.lang(chat_id))}")
            self.users.bind_telegram(user, tg_id)
            if chat_id in self.lang_chosen:
                self.set_lang(chat_id, self.lang(chat_id))   # tanlangan til akkauntga saqlanadi
            self.audit.log("Botga kirildi", f"{user.login} (Telegram {tg_id})", source="bot", user=user.login)
            return self.show_menu(chat_id, self.users.get(user.id), f"✅ Xush kelibsiz, {user.display}!")
        if state.get("step") == "login" and text != "/start":
            self.states[chat_id] = {"step": "password", "login": text}
            return self.send(chat_id, "🔒 Parolni yozing (xabar darhol o'chiriladi).\n"
                                      "Telefon birinchi harfni avtomatik katta qilmasligiga e'tibor bering.")
        if text == "/start" and chat_id not in self.lang_chosen:
            self.states[chat_id] = {"step": "choose_lang"}
            return self.send(chat_id, "🌐 Tilni tanlang / Выберите язык / Choose language:", inline=LANG_BUTTONS)
        self.states[chat_id] = {"step": "login", "lang_chosen": True}
        self.send(chat_id, "Eman Studio boti.\nKirish uchun admin bergan loginni yozing:", keyboard=[])

    def _continue(self, chat_id, user: User, msg, text, state):
        step = state["step"]
        if step == "order_id":
            if not ORDER_RE.match(text):
                return self.send(chat_id, "Buyurtma ID faqat raqamlardan iborat bo'lsin (masalan 421242):")
            st = self.stanoks.get(state["stanok_id"])
            self.states.pop(chat_id, None)
            if not st or not st.active:
                return self.show_menu(chat_id, user, "Bu stanok o'chirilgan.")
            return self._submit_order(chat_id, user, st, text)

        if step in ("own_old", "own_new", "set_pw", "add_pw"):
            self._delete(chat_id, msg["message_id"])
        if step == "own_old":
            self.states[chat_id] = {"step": "own_new", "old": text}
            return self.send(chat_id, "Yangi parolni yozing (kamida 6 belgi):")
        if step == "own_new":
            try:
                self.users.change_password(user, text, user, state["old"])
            except AuthError as e:
                self.states.pop(chat_id, None)
                return self.show_menu(chat_id, user, f"❌ {tr(str(e), self.lang(chat_id))}")
            self.audit.log("Parol o'zgartirildi", "o'z paroli (bot)", source="bot", user=user.login)
            return self.show_menu(chat_id, user, "✅ Parolingiz o'zgartirildi.")
        if step == "set_pw":
            target = self.users.get(state["target"])
            try:
                self.users.change_password(target, text, user)
            except AuthError as e:
                return self.show_menu(chat_id, user, f"❌ {tr(str(e), self.lang(chat_id))}")
            self.audit.log("Parol o'zgartirildi", f"{target.login} paroli (bot)", source="bot", user=user.login)
            return self.show_menu(chat_id, user, f"✅ {target.login} paroli yangilandi.")
        if step == "add_login":
            self.states[chat_id] = {"step": "add_name", "login": text}
            return self.send(chat_id, "Ismini yozing:")
        if step == "add_name":
            state.update(step="add_role", name=text)
            if user.role != "owner":
                state.update(step="add_pw", role="user")
                return self.send(chat_id, "Parolini yozing (kamida 6 belgi):")
            return self.send(chat_id, "Rolini tanlang:", inline=[[{"text": ROLES["user"], "callback_data": "role:user"},
                                                                 {"text": ROLES["admin"], "callback_data": "role:admin"}]])
        if step == "add_pw":
            try:
                u = self.users.create(state["login"], text, state.get("role", "user"), state.get("name", ""), actor=user)
            except AuthError as e:
                return self.show_menu(chat_id, user, f"❌ {tr(str(e), self.lang(chat_id))}")
            self.audit.log("Foydalanuvchi qo'shildi", f"{u.login} ({u.role_title}) — bot orqali", source="bot", user=user.login)
            return self.show_menu(chat_id, user, f"✅ {u.login} ({u.role_title}) yaratildi.\n"
                                                 f"U botga shu login va parol bilan kiradi.")
        self.show_menu(chat_id, user)

    # ---------- buyurtma oqimi ----------
    def _queue_info(self, chat_id):
        cur = self.runner.current
        n = self.runner.queue_size()
        text = (f"⚙️ Hozir: {cur.title}" if cur else "✅ Dastur bo'sh") + f"\nNavbatda: {n} ta ish"
        self.send(chat_id, text)

    def _submit_order(self, chat_id, user: User, st, order_id: str):
        job = Job("order", source="bot", stanok_ids=[st.id], order_id=order_id, user=user.login,
                  on_finish=lambda j: self._after_crm(chat_id, user, st.id, j))
        pos = self.runner.submit(job)
        self.send(chat_id, f"⏳ #{order_id} → {st.name} qabul qilindi."
                           + (f"\nDastur band — navbatda {pos}-o'rin, kutib turing." if pos else "\nCRM'dan olinmoqda…"),
                  keyboard=self.menu(user))

    def _after_crm(self, chat_id, user: User, stanok_id: int, job: Job):
        if job.status != "done":
            return self.send(chat_id, f"❌ #{job.order_id}: {job.error}")
        r = job.result
        if r.status not in ("yuklandi", "bor") or not r.paths:
            icon = "⚠️" if r.status == "o'tkazildi" else "❌"
            return self.send(chat_id, f"{icon} #{r.order_id}: {r.detail}\nStanokka hech narsa yuborilmadi.")
        st = self.stanoks.get(stanok_id)
        if any(output_exists(st.pp_output_dir, p) for p in r.paths if st.pp_output_dir):
            token = secrets.token_hex(4)
            self.pending[token] = {"user_id": user.id, "chat_id": chat_id, "stanok_id": stanok_id,
                                   "paths": r.paths, "order_id": r.order_id, "ts": time.time()}
            return self.send(chat_id, f"📁 #{r.order_id}: bu buyurtma fayllari {st.name} stanogida allaqachon bor.\n"
                                      "Ustidan yozilsinmi?",
                             inline=[[{"text": "✅ Ha, ustidan yoz", "callback_data": f"ow:{token}:1"},
                                      {"text": "❌ Yo'q, bekor qil", "callback_data": f"ow:{token}:0"}]])
        self._submit_pp(chat_id, user, st, r.paths, r.order_id, overwrite=None)

    def _submit_pp(self, chat_id, user: User, st, paths, order_id, overwrite):
        job = Job("pp", source="bot", stanok_ids=[st.id], files=list(paths), overwrite=overwrite, user=user.login,
                  order_id=order_id, on_finish=lambda j: self._after_pp(chat_id, st.name, j))
        pos = self.runner.submit(job)
        self.send(chat_id, f"🛠 #{order_id} stanokka jo'natilmoqda…" + (f" (navbatda {pos}-o'rin)" if pos else ""))

    def _after_pp(self, chat_id, stanok_name: str, job: Job):
        if job.status != "done":
            return self.send(chat_id, f"❌ #{job.order_id}: {job.error}")
        results = job.result or []
        if not results:
            return self.send(chat_id, f"⚠️ #{job.order_id}: {job.summary or 'natija yo`q'}")
        lines = []
        for r in results:
            if r.status == "jo'natildi":
                lines.append(f"✅ #{r.order_id} fayl {stanok_name} stanogiga tashlandi"
                             + (f" ({r.files} fayl, {r.seconds:.0f} s)" if r.files else ""))
            elif r.status == "mavjud":
                lines.append(f"📁 #{r.order_id}: fayllar stanokda bor — qayta yozilmadi")
            else:
                icon = "⚠️" if r.status in ("diqqat", "o'tkazildi") else "❌"
                lines.append(f"{icon} #{r.order_id}: {r.detail}")
        self.send(chat_id, "\n".join(lines))

    # ---------- tugmalar (inline) ----------
    def _callback(self, cq: dict):
        data, tg_id = cq.get("data", ""), cq["from"]["id"]
        chat_id = cq["message"]["chat"]["id"]
        try:
            self.api.call("answerCallbackQuery", callback_query_id=cq["id"])
        except TelegramError:
            pass
        kind, _, rest = data.partition(":")
        if kind == "lang":
            self.set_lang(chat_id, rest)
            user = self.users.by_telegram(tg_id)
            if user:
                return self.show_menu(chat_id, user, "✅ Til o'zgartirildi.")
            self.states[chat_id] = {"step": "login", "lang_chosen": True}
            return self.send(chat_id, "Eman Studio boti.\nKirish uchun admin bergan loginni yozing:", keyboard=[])
        user = self.users.by_telegram(tg_id)
        if user is None:
            return self.send(chat_id, "Avval /start orqali kiring.")
        if kind == "ow":
            token, _, answer = rest.partition(":")
            p = self.pending.pop(token, None)
            if not p or p["user_id"] != user.id:
                return self.send(chat_id, "Bu so'rov eskirgan.")
            if answer != "1":
                return self.send(chat_id, f"❌ #{p['order_id']}: bekor qilindi, stanokka hech narsa yuborilmadi.")
            st = self.stanoks.get(p["stanok_id"])
            return self._submit_pp(chat_id, user, st, p["paths"], p["order_id"], overwrite=True)
        if kind == "role" and self.states.get(chat_id, {}).get("step") == "add_role":
            self.states[chat_id].update(step="add_pw", role="admin" if rest == "admin" and user.role == "owner" else "user")
            return self.send(chat_id, "Parolini yozing (kamida 6 belgi):")
        if not user.is_admin:
            return
        target = self.users.get(int(rest)) if rest.isdigit() else None
        if target is None:
            return
        if kind == "pw":
            self.states[chat_id] = {"step": "set_pw", "target": target.id}
            return self.send(chat_id, f"🔑 {target.login} uchun yangi parolni yozing:", keyboard=[[BTN_CANCEL]])
        if kind == "blk":
            try:
                self.users.set_active(target, not target.active, user)
            except AuthError as e:
                return self.send(chat_id, f"❌ {tr(str(e), self.lang(chat_id))}")
            self.audit.log("Foydalanuvchi ochildi" if not target.active else "Foydalanuvchi bloklandi",
                           f"{target.login} (bot)", source="bot", user=user.login)
            return self._users_list(chat_id, user)

    def _users_list(self, chat_id, admin: User):
        for u in self.users.list():
            state = "✅ faol" if u.active else "⛔ bloklangan"
            tg = " · 📱 Telegram" if u.telegram_id else ""
            buttons = []
            if u.id != admin.id and not (u.role == "owner") and (admin.role == "owner" or u.role == "user"):
                buttons = [[{"text": "🔑 Parol", "callback_data": f"pw:{u.id}"},
                            {"text": "✅ Ochish" if not u.active else "⛔ Bloklash", "callback_data": f"blk:{u.id}"}]]
            self.send(chat_id, f"👤 {u.login} — {u.display}\n{u.role_title} · {state}{tg}", inline=buttons or None)
