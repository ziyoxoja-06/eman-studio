"""Eman Studio asosiy oynasi: kirish, yon menyu (rolga qarab), sahifalar, til, litsenziya va ekran bloki."""
import queue
import threading
import time
from tkinter import messagebox

import customtkinter as ctk

from bot.telegram_bot import EmanBot, TelegramError
from core import license as lic
from core.auth import User, Users
from core.db import Database
from core.history import Audit
from core.i18n import LANGS, _, get_lang, set_lang
from core.jobs import JobRunner
from core.paths import APP_NAME, APP_VERSION, COPYRIGHT
from core.scheduler import AutoScheduler
from core.settings import Settings
from core.stanoks import StanokRepo
from ui import theme as T
from ui.dialogs import LicenseDialog, PasswordDialog
from ui.login import LockOverlay, LoginView
from ui.pages.boshqaruv import BoshqaruvPage
from ui.pages.foydalanuvchilar import FoydalanuvchilarPage
from ui.pages.sozlamalar import SozlamalarPage
from ui.pages.stanoklar import StanoklarPage
from ui.pages.tarix import TarixPage

# (kalit, belgi, menyu nomi, sahifa, faqat admin)
PAGES = [
    ("boshqaruv", "🏠", "Boshqaruv", BoshqaruvPage, False),
    ("stanoklar", "🛠", "Stanoklar", StanoklarPage, True),
    ("tarix", "🕘", "Tarix", TarixPage, False),
    ("foydalanuvchilar", "👥", "Foydalanuvchilar", FoydalanuvchilarPage, True),
    ("sozlamalar", "⚙", "Sozlamalar", SozlamalarPage, True),
]
LANG_CODES = {"uz": "UZ", "ru": "RU", "en": "EN"}


class App(ctk.CTk):
    """Sahifalar uchun umumiy kontekst ham: db, settings, stanoks, users, user, audit, runner, toast, set_status."""

    def __init__(self, db: Database, startup_note: str | None = None):
        super().__init__()
        self.db = db
        self.settings = Settings(db)
        set_lang(self.settings.get("lang") or "uz")
        self.stanoks = StanokRepo(db)
        self.users = Users(db)
        self.audit = Audit(db)
        self.license = lic.manager()
        self.lic_status = None
        self.user: User | None = None
        self.startup_note = startup_note
        self.lock: LockOverlay | None = None
        self.events: queue.Queue = queue.Queue()
        self.runner = JobRunner(db, self.settings, self.stanoks, self.audit, lambda e, p: self.events.put((e, p)))
        self.scheduler = AutoScheduler(self.runner, self.settings, self.stanoks)
        self.audit.log("Dastur ochildi", source="system")
        self.bot: EmanBot | None = None
        self._bot_lock = threading.Lock()
        self.restart_bot_async()   # internet sekin bo'lsa ham oyna kutib qolmasin
        ctk.set_appearance_mode("light" if self.settings.get("theme") == "light" else "dark")

        self.title(f"{APP_NAME} {APP_VERSION}")
        w = min(1320, self.winfo_screenwidth() - 40)
        h = min(820, self.winfo_screenheight() - 90)
        self.geometry(f"{w}x{h}+20+10")
        self.minsize(min(1080, w), min(620, h))
        self.configure(fg_color=T.BG)
        T.style_tree(self)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all("<Control-l>", lambda e: self.user and self.lock_screen())
        self.bind_all("<Control-L>", lambda e: self.user and self.lock_screen())
        self._toast = None
        self.pages: dict = {}
        self.current_page = "boshqaruv"
        self.login_view = LoginView(self, self.users, self._on_login, self.change_language)
        self.login_view.pack(fill="both", expand=True)

    # ---------- kirish ----------
    def _on_login(self, user: User, created: bool):
        self.user = user
        self.audit.user = user.login
        self.audit.log("Bosh admin yaratildi" if created else "Tizimga kirildi", f"{user.login} ({user.role_title})")
        self.login_view.destroy()
        self._build_main()
        self.after(100, self._drain_events)
        self.after(1000, self._tick)
        self.after(400, self.refresh_license)
        if self.startup_note:
            self.after(900, lambda: self.toast(_(self.startup_note), ms=4000))

    def _build_main(self):
        self.shell = ctk.CTkFrame(self, fg_color="transparent")
        self.shell.pack(fill="both", expand=True)
        self._build_sidebar(self.shell)
        main = ctk.CTkFrame(self.shell, fg_color="transparent")
        main.pack(side="left", fill="both", expand=True, padx=22, pady=(16, 18))
        self._build_header(main)
        self.banner = ctk.CTkFrame(main, corner_radius=12)
        self.banner_lbl = ctk.CTkLabel(self.banner, text="", text_color="white", font=T.font(13, "bold"), anchor="w")
        self.banner_lbl.pack(side="left", fill="x", expand=True, padx=16, pady=10)
        ctk.CTkButton(self.banner, text=_("Kodni kiritish"), width=130, height=32, corner_radius=10, fg_color="white",
                      text_color="#111827", hover_color="#E5E7EB", command=lambda: LicenseDialog(self)).pack(side="right", padx=10)
        self.content = ctk.CTkFrame(main, fg_color="transparent")
        self.content.pack(fill="both", expand=True)
        self.pages = {key: cls(self.content, self) for key, _i, _l, cls, admin in PAGES if self._allowed(admin)}
        self.show(self.current_page if self.current_page in self.pages else "boshqaruv")

    def _allowed(self, admin_only: bool) -> bool:
        return not admin_only or self.user.is_admin

    # ---------- til ----------
    def change_language(self, lang: str):
        """Tilni almashtiradi va oynani qayta quradi (navbat, avto rejim va bot to'xtamaydi)."""
        if lang == get_lang():
            return
        set_lang(lang)
        self.settings.set("lang", lang)
        if self.user is None:   # kirish oynasida
            self.login_view.destroy()
            self.login_view = LoginView(self, self.users, self._on_login, self.change_language)
            self.login_view.pack(fill="both", expand=True)
            return
        self.audit.log("Til o'zgartirildi", LANGS[lang])
        self.shell.destroy()
        self._build_main()
        self.refresh_license()

    # ---------- UI ----------
    def _build_sidebar(self, parent):
        side = ctk.CTkFrame(parent, width=230, corner_radius=0, fg_color=T.SIDEBAR)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        head = ctk.CTkFrame(side, fg_color="transparent")
        head.pack(fill="x", padx=18, pady=(20, 24))
        logo = ctk.CTkFrame(head, width=44, height=44, corner_radius=12, fg_color=T.ACCENT)
        logo.pack(side="left")
        logo.pack_propagate(False)
        ctk.CTkLabel(logo, text="ES", font=T.font(17, "bold"), text_color="white").pack(expand=True)
        t = ctk.CTkFrame(head, fg_color="transparent")
        t.pack(side="left", padx=10)
        ctk.CTkLabel(t, text=APP_NAME, font=T.font(17, "bold"), anchor="w").pack(fill="x")
        ctk.CTkLabel(t, text=_("CRM → GibLab → Stanok"), font=T.font(11), text_color=T.MUTED, anchor="w").pack(fill="x")

        self.nav = {}
        for key, icon, label, _cls, admin in PAGES:
            if not self._allowed(admin):
                continue
            b = ctk.CTkButton(side, text=f"{icon}  {_(label)}", anchor="w", height=40, corner_radius=10, font=T.font(14),
                              fg_color="transparent", text_color=T.TEXT, hover_color=T.SOFT_HOVER,
                              command=lambda k=key: self.show(k))
            b.pack(fill="x", padx=12, pady=2)
            self.nav[key] = b

        foot = ctk.CTkFrame(side, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=16, pady=14)
        self.lang_sw = ctk.CTkSegmentedButton(foot, values=list(LANG_CODES.values()),
                                              command=lambda v: self.change_language(
                                                  next(k for k, c in LANG_CODES.items() if c == v)))
        self.lang_sw.set(LANG_CODES[get_lang()])
        self.lang_sw.pack(fill="x", pady=(0, 8))
        self._theme_values = [_("Qorong'i"), _("Yorug'")]
        self.theme_sw = ctk.CTkSegmentedButton(foot, values=self._theme_values, command=self._set_theme)
        self.theme_sw.set(self._theme_values[1] if ctk.get_appearance_mode() == "Light" else self._theme_values[0])
        self.theme_sw.pack(fill="x", pady=(0, 10))
        # mualliflik belgisi — ko'rinadigan, lekin e'tiborni tortmaydigan joyda
        ctk.CTkLabel(foot, text=f"v{APP_VERSION}\n{_(COPYRIGHT)}", font=T.font(10), text_color=T.MUTED,
                     justify="left", anchor="w", wraplength=200).pack(fill="x")

    def _build_header(self, parent):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.pack(fill="x", pady=(0, 14))
        self.page_title = ctk.CTkLabel(head, text="", font=T.font(22, "bold"), anchor="w")
        self.page_title.pack(side="left")
        pill = dict(height=32, corner_radius=14, fg_color=T.SOFT, hover_color=T.SOFT_HOVER, text_color=T.TEXT,
                    font=T.font(12, "bold"))
        ctk.CTkButton(head, text="🔒  " + _("Bloklash"), command=self.lock_screen, width=110, **pill).pack(side="right")
        ctk.CTkButton(head, text=f"👤  {self.user.display} · {_(self.user.role_title)}", width=10,
                      command=lambda: PasswordDialog(self, self.user), **pill).pack(side="right", padx=8)
        self.lic_btn = ctk.CTkButton(head, text="🔑  " + _("Litsenziya"), command=lambda: LicenseDialog(self), width=10, **pill)
        self.lic_btn.pack(side="right")
        self.status_pill = ctk.CTkLabel(head, text="●  " + _("Tayyor"), corner_radius=14, height=32, fg_color=T.SOFT,
                                        font=T.font(12, "bold"))
        self.status_pill.pack(side="right", ipadx=10, padx=8)

    def show(self, key: str):
        if key not in self.pages:
            return
        self.current_page = key
        if hasattr(self.pages[key], "on_show"):
            self.pages[key].on_show()
        for k, page in self.pages.items():
            page.pack_forget()
            self.nav[k].configure(fg_color="transparent", text_color=T.TEXT)
        self.pages[key].pack(fill="both", expand=True)
        self.nav[key].configure(fg_color=T.ACCENT, text_color="white")
        self.page_title.configure(text=_(next(lbl for k, _i, lbl, _c, _a in PAGES if k == key)))

    def _set_theme(self, value):
        mode = "light" if value == self._theme_values[1] else "dark"
        ctk.set_appearance_mode(mode)
        self.settings.set("theme", mode)
        T.style_tree(self)

    # ---------- litsenziya ----------
    def refresh_license(self):
        st = self.lic_status = self.license.status()
        self._lic_checked = time.time()
        color = {"active": T.GREEN, "grace": T.AMBER}.get(st.state, T.RED)
        label = {"active": "Faol", "grace": "To'lov kutilmoqda"}.get(st.state, "Faol emas")
        self.lic_btn.configure(text=f"🔑  {_('Litsenziya')} · {_(label)}", text_color=color)
        if st.warn or not st.allowed:
            self.banner.configure(fg_color=T.AMBER if st.allowed else T.RED)
            self.banner_lbl.configure(text=("⚠  " if st.allowed else "⛔  ") + _(st.message))
            self.banner.pack(fill="x", pady=(0, 12), before=self.content)
        else:
            self.banner.pack_forget()
        return st

    # ---------- Telegram bot ----------
    def restart_bot(self) -> str:
        """Sozlamalarga ko'ra botni (qayta) ishga tushiradi; holat matnini qaytaradi (o'zbekcha — ko'rsatishda o'giriladi).

        Bir vaqtda faqat BITTA bot Telegram'dan xabar o'qishi shart (aks holda "Conflict" va xabarlar
        ikki nusxa orasida bo'linib ketadi). Shuning uchun: qulf, eski nusxa to'liq to'xtaguncha kutish.
        Odatda orqa oqimda chaqiriladi (restart_bot_async).
        """
        with self._bot_lock:
            old, self.bot = self.bot, None
            if old:
                old.stop(wait=True)
            token = self.settings.get("bot_token")
            if not (self.settings.get("bot_enabled") and token):
                return "O'chiq"
            bot = EmanBot(token, self.db, self.users, self.stanoks, self.runner, self.audit,
                          log=lambda m: self.events.put(("log", m)))
            try:
                name = bot.check()
            except TelegramError as e:
                self.audit.log("Telegram bot ishga tushmadi", str(e), source="system")
                return f"Xato: {e}"
            bot.start()
            self.bot = bot
        self.audit.log("Telegram bot ishga tushdi", f"@{name}", source="system")
        return f"Ishlayapti: @{name}"

    def restart_bot_async(self, on_done=None) -> None:
        def work():
            status = self.restart_bot()
            if on_done:
                self.after(0, lambda: on_done(status))
        threading.Thread(target=work, daemon=True, name="BotRestart").start()

    def bot_status(self) -> str:
        if not self.bot:
            return "O'chiq"
        if self.bot.last_error:
            return f"Ulanish xatosi: {self.bot.last_error}"
        return f"Ishlayapti: @{self.bot.username}" if self.bot.running else "To'xtagan"

    # ---------- ekran bloki ----------
    def lock_screen(self):
        if self.lock:
            return
        self.audit.log("Ekran bloklandi")
        self.lock = LockOverlay(self, self.users, self.user, self._on_unlock)

    def _on_unlock(self, by: User):
        self.lock = None
        self.audit.log("Ekran ochildi", by.login if by.id != self.user.id else "")

    # ---------- kontekst ----------
    def set_status(self, text: str, color=None):
        self.status_pill.configure(text=f"●  {_(text)}", text_color=color or T.TEXT)
        if self.lock:
            self.lock.set_background_status(_(text))

    def notify_stanoks_changed(self):
        self.pages["boshqaruv"].refresh_stanoks()

    def toast(self, text: str, ms: int = 1800, error: bool = False):
        if self._toast:
            self._toast.destroy()
        self._toast = ctk.CTkLabel(self, text=_(text), fg_color=T.RED if error else T.GREEN, text_color="white",
                                   corner_radius=10, height=36, font=T.font(13, "bold"))
        self._toast.place(relx=0.58, rely=0.96, anchor="s")
        t = self._toast
        self.after(ms, lambda: t.winfo_exists() and t.destroy())

    def _drain_events(self):
        try:
            for _i in range(200):
                event, payload = self.events.get_nowait()
                self.pages["boshqaruv"].on_event(event, payload)
        except queue.Empty:
            pass
        self.after(100, self._drain_events)

    def _tick(self):
        if time.time() - getattr(self, "_lic_checked", 0) > 3600:
            self.refresh_license()
        self.scheduler.tick()
        self.pages["boshqaruv"].tick()
        self.after(1000, self._tick)

    def _on_close(self):
        if self.user and self.runner.busy() and not messagebox.askyesno(
                APP_NAME, _("Hozir ish bajarilmoqda. Baribir yopilsinmi? (joriy ish to'xtatiladi)")):
            return
        self.runner.stop_current()
        if self.bot:
            self.bot.stop()
        self.audit.log("Dastur yopildi", source="system")
        self.destroy()
