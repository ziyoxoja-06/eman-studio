"""Kichik oynalar: litsenziya kodi, parolni o'zgartirish, yangi foydalanuvchi."""
from tkinter import messagebox

import customtkinter as ctk

from core.auth import ROLES, AuthError, User
from core.i18n import _
from core.licensing import month_title
from core.paths import APP_NAME
from ui import theme as T


class _Dialog(ctk.CTkToplevel):
    def __init__(self, app, title: str, size: str):
        super().__init__(app)
        self.app = app
        self.title(_(title))
        self.geometry(size)
        self.resizable(False, False)
        self.transient(app)
        self.configure(fg_color=T.BG)
        self.box = T.Card(self)
        self.box.pack(fill="both", expand=True, padx=16, pady=16)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(120, self._grab)

    def _grab(self):
        try:
            self.grab_set()
        except Exception:
            pass

    def entry(self, label, show=None, value=""):
        ctk.CTkLabel(self.box.body, text=_(label), anchor="w", font=T.font(12)).pack(fill="x", padx=10)
        e = ctk.CTkEntry(self.box.body, height=38, corner_radius=10, show=show)
        if value:
            e.insert(0, value)
        e.pack(fill="x", padx=10, pady=(2, 8))
        return e


class LicenseDialog(_Dialog):
    def __init__(self, app):
        super().__init__(app, "Litsenziya", "440x400")
        b = self.box.body
        icon = ctk.CTkFrame(b, width=58, height=58, corner_radius=16, fg_color=T.ACCENT)
        icon.pack(pady=(8, 0))
        icon.pack_propagate(False)
        ctk.CTkLabel(icon, text="🔑", font=T.font(26)).pack(expand=True)
        ctk.CTkLabel(b, text=_("Oylik aktivatsiya"), font=T.font(20, "bold")).pack(pady=(10, 0))
        ctk.CTkLabel(b, text=_("Kodni to'lovdan so'ng administrator beradi"), text_color=T.MUTED, font=T.font(12)).pack()
        self.status_lbl = ctk.CTkLabel(b, text="", wraplength=360, font=T.font(13, "bold"))
        self.status_lbl.pack(pady=12)
        self.code_e = ctk.CTkEntry(b, height=48, corner_radius=10, placeholder_text=_("8 xonali kod"), show="●",
                                   font=T.font(24, family="Consolas"), justify="center")
        self.code_e.pack(fill="x", padx=30, pady=(0, 10))
        self.code_e.bind("<Return>", lambda e: self.activate())
        self.btn = T.primary_button(b, _("Faollashtirish"), self.activate, height=44)
        self.btn.pack(fill="x", padx=30)
        self._show()
        self.after(150, self.code_e.focus_set)

    def _show(self):
        st = self.app.refresh_license()
        self.status_lbl.configure(text=_(st.message), text_color={"active": T.GREEN, "grace": T.AMBER}.get(st.state, T.RED))

    def activate(self):
        self.btn.configure(state="disabled", text=_("Tekshirilmoqda…"))
        self.update_idletasks()
        try:
            month = self.app.license.activate(self.code_e.get())
            st = self.app.refresh_license()
            self.app.audit.log("Litsenziya faollashtirildi", month_title(month))
            self.code_e.delete(0, "end")
            messagebox.showinfo(APP_NAME, _(f"{month_title(month)} kodi qabul qilindi.") + "\n\n" + _(st.message), parent=self)
        except ValueError as e:
            self.app.audit.log("Litsenziya: noto'g'ri kod kiritildi")
            messagebox.showerror(APP_NAME, _(str(e)), parent=self)
        self.btn.configure(state="normal", text=_("Faollashtirish"))
        self._show()


class PasswordDialog(_Dialog):
    """target — kimning paroli; o'z paroli bo'lsa joriy parol so'raladi."""

    def __init__(self, app, target: User, on_done=None):
        own = target.id == app.user.id
        super().__init__(app, "Parolni o'zgartirish", "420x" + ("380" if own else "310"))
        self.target, self.own, self.on_done = target, own, on_done
        ctk.CTkLabel(self.box.body, text=(_("O'z parolingiz") if own else _(f"{target.display} paroli")),
                     font=T.font(16, "bold")).pack(pady=(4, 10))
        self.old_e = self.entry("Joriy parol", show="•") if own else None
        self.new_e = self.entry("Yangi parol", show="•")
        self.new2_e = self.entry("Yangi parolni takrorlang", show="•")
        T.primary_button(self.box.body, _("Saqlash"), self.save).pack(fill="x", padx=10, pady=(6, 0))
        self.after(150, (self.old_e or self.new_e).focus_set)

    def save(self):
        if self.new_e.get() != self.new2_e.get():
            messagebox.showwarning(APP_NAME, _("Yangi parollar mos emas"), parent=self)
            return
        try:
            self.app.users.change_password(self.target, self.new_e.get(), self.app.user,
                                           self.old_e.get() if self.old_e else None)
        except AuthError as e:
            messagebox.showwarning(APP_NAME, _(str(e)), parent=self)
            return
        self.app.audit.log("Parol o'zgartirildi", "o'z paroli" if self.own else f"{self.target.login} paroli")
        self.app.toast("Parol saqlandi")
        if self.on_done:
            self.on_done()
        self.destroy()


class NewUserDialog(_Dialog):
    def __init__(self, app, on_done=None):
        super().__init__(app, "Yangi foydalanuvchi", "420x500")
        self.on_done = on_done
        ctk.CTkLabel(self.box.body, text=_("Yangi foydalanuvchi"), font=T.font(16, "bold")).pack(pady=(4, 10))
        self.login_e = self.entry("Login (lotin harflar, raqam)")
        self.name_e = self.entry("Ism")
        roles = ["user"] + (["admin"] if app.user.role == "owner" else [])
        ctk.CTkLabel(self.box.body, text=_("Rol"), anchor="w", font=T.font(12)).pack(fill="x", padx=10)
        self._role_titles = {_(ROLES[r]): r for r in roles}
        self.role_v = ctk.StringVar(value=_(ROLES["user"]))
        ctk.CTkSegmentedButton(self.box.body, values=list(self._role_titles), variable=self.role_v).pack(
            fill="x", padx=10, pady=(2, 8))
        self.pw_e = self.entry("Parol", show="•")
        self.pw2_e = self.entry("Parolni takrorlang", show="•")
        T.primary_button(self.box.body, _("Yaratish"), self.save).pack(fill="x", padx=10, pady=(6, 0))
        self.after(150, self.login_e.focus_set)

    def save(self):
        if self.pw_e.get() != self.pw2_e.get():
            messagebox.showwarning(APP_NAME, _("Parollar mos emas"), parent=self)
            return
        role = self._role_titles[self.role_v.get()]
        try:
            u = self.app.users.create(self.login_e.get(), self.pw_e.get(), role, self.name_e.get(), actor=self.app.user)
        except AuthError as e:
            messagebox.showwarning(APP_NAME, _(str(e)), parent=self)
            return
        self.app.audit.log("Foydalanuvchi qo'shildi", f"{u.login} ({u.role_title})")
        self.app.toast(_(f"Yaratildi: {u.login}"))
        if self.on_done:
            self.on_done()
        self.destroy()
