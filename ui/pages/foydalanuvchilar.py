"""Foydalanuvchilar sahifasi (faqat admin): qo'shish, parolni yangilash, bloklash, rol."""
from tkinter import messagebox

import customtkinter as ctk

from core.auth import AuthError
from core.i18n import _
from core.paths import APP_NAME
from ui import theme as T
from ui.dialogs import NewUserDialog, PasswordDialog


class FoydalanuvchilarPage(ctk.CTkFrame):
    def __init__(self, master, ctx):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        T.primary_button(bar, "＋  " + _("Yangi foydalanuvchi"), lambda: NewUserDialog(self.ctx, self.refresh),
                         width=200).pack(side="left")
        self.pw_btn = T.soft_button(bar, "🔑  " + _("Parolni yangilash"), self.reset_password, width=170, height=40)
        self.pw_btn.pack(side="left", padx=8)
        self.block_btn = T.soft_button(bar, "⛔  " + _("Bloklash / ochish"), self.toggle_active, width=170, height=40)
        self.block_btn.pack(side="left")
        self.role_btn = T.soft_button(bar, "⇅  " + _("Admin / foydalanuvchi"), self.toggle_role, width=190, height=40)
        self.role_btn.pack(side="left", padx=8)
        self.unbind_btn = T.soft_button(bar, "✂  " + _("Telegramni uzish"), self.unbind, width=160, height=40)
        self.unbind_btn.pack(side="left")
        self.extra = ctk.CTkFrame(bar, fg_color="transparent")   # EmanStudioPro: "Klon yaratish" shu yerga
        self.extra.pack(side="right")

        card = T.Card(self, _("Foydalanuvchilar"), _("Bir xil login/parol desktop dasturda va Telegram botda ishlaydi. "
                                                     "Oddiy foydalanuvchiga boshqaruv bo'limlari ko'rinmaydi."), wrap=900)
        card.pack(fill="both", expand=True)
        ctk.CTkLabel(card.body, text=_("Qatorni ikki marta bosing — parolni yangilash"), text_color=T.MUTED,
                     font=T.font(11), anchor="w").pack(fill="x", pady=(0, 4))
        frame, self.tree = T.make_tree(card.body, [("login", _("Login"), 150), ("name", _("Ism"), 200),
                                                   ("role", _("Rol"), 130), ("tg", _("Telegram"), 140),
                                                   ("state", _("Holat"), 110), ("created", _("Yaratilgan"), 160)], "name")
        frame.pack(fill="both", expand=True)
        self.tree.tag_configure("off", foreground=T.GRAY)
        self.tree.tag_configure("owner", foreground=T.ACCENT)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._update_buttons())
        self.tree.bind("<Double-1>", lambda e: self.reset_password())
        self._update_buttons()

    def on_show(self):
        self.refresh()

    def refresh(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for u in self.ctx.users.list():
            tag = "off" if not u.active else ("owner" if u.role == "owner" else "")
            self.tree.insert("", "end", iid=str(u.id), tags=(tag,) if tag else (),
                             values=(u.login, u.name, _(u.role_title), "✔ " + _("bog'langan") if u.telegram_id else "—",
                                     _("Faol") if u.active else _("Bloklangan"), u.created))
        for s in sel:
            if self.tree.exists(s):
                self.tree.selection_set(s)
        self._update_buttons()

    def _update_buttons(self):
        u = self._current()
        me = self.ctx.user
        manageable = bool(u) and u.id != me.id and (me.role == "owner" or u.role == "user")
        self.pw_btn.configure(state="normal" if u and (u.id == me.id or manageable) else "disabled")
        self.block_btn.configure(state="normal" if manageable else "disabled")
        self.role_btn.configure(state="normal" if me.role == "owner" and u and u.role != "owner" else "disabled")
        self.unbind_btn.configure(state="normal" if u and u.telegram_id and (manageable or u.id == me.id) else "disabled")

    def _current(self):
        sel = self.tree.selection()
        return self.ctx.users.get(int(sel[0])) if sel else None

    def _selected(self):
        u = self._current()
        if not u:
            messagebox.showinfo(APP_NAME, _("Avval foydalanuvchini tanlang"))
        return u

    def reset_password(self):
        u = self._selected()
        if u:
            PasswordDialog(self.ctx, u, self.refresh)

    def _act(self, fn, action, detail):
        try:
            fn()
        except AuthError as e:
            messagebox.showwarning(APP_NAME, _(str(e)))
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
