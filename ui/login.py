"""Kirish oynasi: birinchi ishga tushishda bosh admin yaratish, keyin login/parol. Ekran bloki ham shu yerda."""
import customtkinter as ctk

from core.auth import AuthError, User, Users
from core.i18n import LANGS, _, get_lang
from core.paths import APP_NAME, COPYRIGHT
from ui import theme as T


def _logo(parent, size=58):
    f = ctk.CTkFrame(parent, width=size, height=size, corner_radius=size // 4, fg_color=T.ACCENT)
    f.pack_propagate(False)
    ctk.CTkLabel(f, text="ES", font=T.font(size // 3 + 2, "bold"), text_color="white").pack(expand=True)
    return f


def _password_entry(parent, width):
    """Parol maydoni + "ko'rsatish" tugmasi (👁)."""
    row = ctk.CTkFrame(parent, fg_color="transparent")
    e = ctk.CTkEntry(row, width=width - 44, height=40, corner_radius=10, show="•")
    e.pack(side="left")

    def toggle():
        e.configure(show="" if e.cget("show") else "•")
    ctk.CTkButton(row, text="👁", width=38, height=40, corner_radius=10, fg_color=T.SOFT, hover_color=T.SOFT_HOVER,
                  text_color=T.TEXT, command=toggle).pack(side="left", padx=(6, 0))
    return row, e


class LoginView(ctk.CTkFrame):
    """on_success(user, created: bool); on_lang(lang) — til tanlanganda."""

    def __init__(self, master, users: Users, on_success, on_lang=None):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.users, self.on_success = users, on_success
        self.setup = not users.owner_exists()
        if on_lang:
            lang_sw = ctk.CTkSegmentedButton(self, values=list(LANGS.values()),
                                             command=lambda v: on_lang(next(k for k, n in LANGS.items() if n == v)))
            lang_sw.set(LANGS[get_lang()])
            lang_sw.place(relx=0.98, rely=0.03, anchor="ne")
        box = T.Card(self)
        box.place(relx=0.5, rely=0.48, anchor="center")
        inner = box.body
        _logo(inner).pack(pady=(6, 0))
        ctk.CTkLabel(inner, text=APP_NAME, font=T.font(24, "bold")).pack(pady=(12, 0))
        sub = (_("Birinchi ishga tushirish — bosh admin akkauntini yarating.") + "\n" +
               _("U foydalanuvchilarni qo'shadi va sozlamalarni boshqaradi.")
               if self.setup else _("Davom etish uchun tizimga kiring"))
        ctk.CTkLabel(inner, text=sub, text_color=T.MUTED, justify="center").pack(pady=(4, 16), padx=20)
        self.login_e = self._entry(inner, _("Login"))
        self.name_e = self._entry(inner, _("Ism (ixtiyoriy)")) if self.setup else None
        self.pw_e = self._pw(inner, _("Parol"))
        self.pw2_e = self._pw(inner, _("Parolni takrorlang")) if self.setup else None
        self.err = ctk.CTkLabel(inner, text="", text_color=T.RED, wraplength=300)
        self.err.pack(pady=(2, 0))
        self.btn = T.primary_button(inner, _("Yaratish va kirish") if self.setup else _("Kirish"), self.submit,
                                    width=320, height=42)
        self.btn.pack(pady=(6, 4))
        for e in (self.login_e, self.pw_e, self.pw2_e):
            if e:
                e.bind("<Return>", lambda _e: self.submit())
        ctk.CTkLabel(self, text=_(COPYRIGHT), font=T.font(10), text_color=T.MUTED).place(relx=0.5, rely=0.97, anchor="s")
        self.after(150, self.login_e.focus_set)

    @staticmethod
    def _entry(parent, label):
        ctk.CTkLabel(parent, text=label, font=T.font(12), anchor="w", width=320).pack(padx=20, pady=(4, 0))
        e = ctk.CTkEntry(parent, width=320, height=40, corner_radius=10)
        e.pack(pady=(2, 4), padx=20)
        return e

    @staticmethod
    def _pw(parent, label):
        ctk.CTkLabel(parent, text=label, font=T.font(12), anchor="w", width=320).pack(padx=20, pady=(4, 0))
        row, e = _password_entry(parent, 320)
        row.pack(pady=(2, 4), padx=20)
        return e

    def submit(self):
        login, pw = self.login_e.get().strip(), self.pw_e.get()
        try:
            if self.setup:
                if pw != self.pw2_e.get():
                    raise AuthError("Parollar mos emas")
                user = self.users.create(login, pw, role="owner", name=self.name_e.get())
            else:
                user = self.users.authenticate(login, pw)
        except AuthError as e:
            self.err.configure(text=_(str(e)))
            self.pw_e.delete(0, "end")
            return
        self.on_success(user, self.setup)


class LockOverlay(ctk.CTkFrame):
    """Ekran bloki: oyna ustini qoplaydi; fon ishlari (navbat, avto, bot) to'xtamaydi."""

    def __init__(self, master, users: Users, user: User, on_unlock):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.users, self.user, self.on_unlock = users, user, on_unlock
        box = T.Card(self)
        box.place(relx=0.5, rely=0.46, anchor="center")
        _logo(box.body, 52).pack(pady=(6, 0))
        ctk.CTkLabel(box.body, text="🔒  " + _("Ekran bloklangan"), font=T.font(20, "bold")).pack(pady=(12, 0))
        ctk.CTkLabel(box.body, text=f"{user.display} ({_(user.role_title)}) — " + _("ochish uchun parolni kiriting.") + "\n" +
                     _("Admin o'z login/paroli bilan ham ochishi mumkin."),
                     text_color=T.MUTED, justify="center").pack(pady=(4, 14), padx=20)
        ctk.CTkLabel(box.body, text=_("Login"), font=T.font(12), anchor="w", width=300).pack(padx=20)
        self.login_e = ctk.CTkEntry(box.body, width=300, height=40, corner_radius=10)
        self.login_e.insert(0, user.login)
        self.login_e.pack(pady=(2, 4), padx=20)
        ctk.CTkLabel(box.body, text=_("Parol"), font=T.font(12), anchor="w", width=300).pack(padx=20)
        row, self.pw_e = _password_entry(box.body, 300)
        row.pack(pady=(2, 4), padx=20)
        self.pw_e.bind("<Return>", lambda e: self.submit())
        self.err = ctk.CTkLabel(box.body, text="", text_color=T.RED)
        self.err.pack()
        T.primary_button(box.body, _("Ochish"), self.submit, width=300, height=40).pack(pady=(4, 6))
        self.status = ctk.CTkLabel(self, text="", text_color=T.MUTED)
        self.status.place(relx=0.5, rely=0.94, anchor="s")
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        self.after(150, self.pw_e.focus_set)

    def set_background_status(self, text: str):
        self.status.configure(text=text)

    def submit(self):
        login = self.login_e.get().strip()
        try:
            u = self.users.authenticate(login, self.pw_e.get())
            if u.id != self.user.id and not u.is_admin:
                raise AuthError("Faqat shu foydalanuvchi yoki admin ocha oladi")
        except AuthError as e:
            self.err.configure(text=_(str(e)))
            self.pw_e.delete(0, "end")
            return
        self.destroy()
        self.on_unlock(u)
