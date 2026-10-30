"""Kirish oynasi: birinchi ishga tushishda bosh admin yaratish, keyin login/parol. Ekran bloki ham shu yerda."""
import customtkinter as ctk

from core.auth import AuthError, User, Users
from core.paths import APP_NAME, COPYRIGHT
from ui import theme as T


def _logo(parent, size=58):
    f = ctk.CTkFrame(parent, width=size, height=size, corner_radius=size // 4, fg_color=T.ACCENT)
    f.pack_propagate(False)
    ctk.CTkLabel(f, text="ES", font=T.font(size // 3 + 2, "bold"), text_color="white").pack(expand=True)
    return f


class LoginView(ctk.CTkFrame):
    """on_success(user, created: bool)"""

    def __init__(self, master, users: Users, on_success):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.users, self.on_success = users, on_success
        self.setup = not users.owner_exists()
        box = T.Card(self)
        box.place(relx=0.5, rely=0.48, anchor="center")
        inner = box.body
        _logo(inner).pack(pady=(6, 0))
        ctk.CTkLabel(inner, text=APP_NAME, font=T.font(24, "bold")).pack(pady=(12, 0))
        sub = ("Birinchi ishga tushirish — bosh admin akkauntini yarating.\nU foydalanuvchilarni qo'shadi va sozlamalarni boshqaradi."
               if self.setup else "Davom etish uchun tizimga kiring")
        ctk.CTkLabel(inner, text=sub, text_color=T.MUTED, justify="center").pack(pady=(4, 16), padx=20)
        self.login_e = self._entry(inner, "Login")
        self.name_e = self._entry(inner, "Ism (ixtiyoriy)") if self.setup else None
        self.pw_e = self._entry(inner, "Parol", show="•")
        self.pw2_e = self._entry(inner, "Parolni takrorlang", show="•") if self.setup else None
        self.err = ctk.CTkLabel(inner, text="", text_color=T.RED, wraplength=300)
        self.err.pack(pady=(2, 0))
        self.btn = T.primary_button(inner, "Yaratish va kirish" if self.setup else "Kirish", self.submit, width=320, height=42)
        self.btn.pack(pady=(6, 4))
        for e in (self.login_e, self.pw_e, self.pw2_e):
            if e:
                e.bind("<Return>", lambda _e: self.submit())
        ctk.CTkLabel(self, text=COPYRIGHT, font=T.font(10), text_color=T.MUTED).place(relx=0.5, rely=0.97, anchor="s")
        self.after(150, self.login_e.focus_set)

    @staticmethod
    def _entry(parent, label, show=None):
        ctk.CTkLabel(parent, text=label, font=T.font(12), anchor="w", width=320).pack(padx=20, pady=(4, 0))
        e = ctk.CTkEntry(parent, width=320, height=40, corner_radius=10, show=show)
        e.pack(pady=(2, 4), padx=20)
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
            self.err.configure(text=str(e))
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
        ctk.CTkLabel(box.body, text="🔒  Ekran bloklangan", font=T.font(20, "bold")).pack(pady=(12, 0))
        ctk.CTkLabel(box.body, text=f"{user.display} ({user.role_title}) — ochish uchun parolni kiriting.\n"
                                    "Admin o'z login/paroli bilan ham ochishi mumkin.",
                     text_color=T.MUTED, justify="center").pack(pady=(4, 14), padx=20)
        ctk.CTkLabel(box.body, text="Login", font=T.font(12), anchor="w", width=300).pack(padx=20)
        self.login_e = ctk.CTkEntry(box.body, width=300, height=40, corner_radius=10)
        self.login_e.insert(0, user.login)
        self.login_e.pack(pady=(2, 4), padx=20)
        ctk.CTkLabel(box.body, text="Parol", font=T.font(12), anchor="w", width=300).pack(padx=20)
        self.pw_e = ctk.CTkEntry(box.body, width=300, height=40, corner_radius=10, show="•")
        self.pw_e.pack(pady=(2, 4), padx=20)
        self.pw_e.bind("<Return>", lambda e: self.submit())
        self.err = ctk.CTkLabel(box.body, text="", text_color=T.RED)
        self.err.pack()
        T.primary_button(box.body, "Ochish", self.submit, width=300, height=40).pack(pady=(4, 6))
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
            self.err.configure(text=str(e))
            self.pw_e.delete(0, "end")
            return
        self.destroy()
        self.on_unlock(u)
