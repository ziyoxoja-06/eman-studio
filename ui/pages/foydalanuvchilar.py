"""Foydalanuvchilar sahifasi (faqat admin): qo'shish, parolni yangilash, bloklash, rol."""
from tkinter import messagebox

import customtkinter as ctk

from core.auth import AuthError
from core.paths import APP_NAME
from ui import theme as T
from ui.dialogs import NewUserDialog, PasswordDialog


class FoydalanuvchilarPage(ctk.CTkFrame):
    def __init__(self, master, ctx):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        T.primary_button(bar, "＋  Yangi foydalanuvchi", lambda: NewUserDialog(self.ctx, self.refresh), width=200).pack(side="left")
        T.soft_button(bar, "🔑  Parolni yangilash", self.reset_password, width=170, height=40).pack(side="left", padx=8)
        self.block_btn = T.soft_button(bar, "⛔  Bloklash / ochish", self.toggle_active, width=170, height=40)
        self.block_btn.pack(side="left")
        self.role_btn = T.soft_button(bar, "⇅  Admin / foydalanuvchi", self.toggle_role, width=190, height=40)
        self.role_btn.pack(side="left", padx=8)
        self.unbind_btn = T.soft_button(bar, "✂  Telegramni uzish", self.unbind, width=160, height=40)
        self.unbind_btn.pack(side="left")

        card = T.Card(self, "Foydalanuvchilar", "Bir xil login/parol desktop dasturda va Telegram botda ishlaydi. "
                                                "Oddiy foydalanuvchiga boshqaruv bo'limlari ko'rinmaydi.", wrap=900)
        card.pack(fill="both", expand=True)
        frame, self.tree = T.make_tree(card.body, [("login", "Login", 150), ("name", "Ism", 200), ("role", "Rol", 130),
                                                   ("tg", "Telegram", 140), ("state", "Holat", 110),
                                                   ("created", "Yaratilgan", 160)], "name")
        frame.pack(fill="both", expand=True)
        self.tree.tag_configure("off", foreground=T.GRAY)
        self.tree.tag_configure("owner", foreground=T.ACCENT)

    def on_show(self):
        self.refresh()
        self.role_btn.configure(state="normal" if self.ctx.user.role == "owner" else "disabled")

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for u in self.ctx.users.list():
            tag = "off" if not u.active else ("owner" if u.role == "owner" else "")
            self.tree.insert("", "end", iid=str(u.id), tags=(tag,) if tag else (),
                             values=(u.login, u.name, u.role_title, "✔ bog'langan" if u.telegram_id else "—",
                                     "Faol" if u.active else "Bloklangan", u.created))

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo(APP_NAME, "Avval foydalanuvchini tanlang")
            return None
        return self.ctx.users.get(int(sel[0]))

    def reset_password(self):
        u = self._selected()
        if u:
            PasswordDialog(self.ctx, u, self.refresh)

    def _act(self, fn, action, detail):
        try:
            fn()
        except AuthError as e:
            messagebox.showwarning(APP_NAME, str(e))
            return
        self.ctx.audit.log(action, detail)
        self.refresh()

    def toggle_active(self):
        u = self._selected()
        if u:
            self._act(lambda: self.ctx.users.set_active(u, not u.active, self.ctx.user),
                      "Foydalanuvchi ochildi" if not u.active else "Foydalanuvchi bloklandi", u.login)

    def toggle_role(self):
        u = self._selected()
        if u:
            new = "user" if u.role == "admin" else "admin"
            self._act(lambda: self.ctx.users.set_role(u, new, self.ctx.user), "Rol o'zgartirildi", f"{u.login} → {new}")

    def unbind(self):
        u = self._selected()
        if u and u.telegram_id:
            self._act(lambda: self.ctx.users.bind_telegram(u, None), "Telegram uzildi", u.login)
