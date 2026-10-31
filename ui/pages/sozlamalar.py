"""Sozlamalar sahifasi: CRM hisobi, GibLab ulanishi, Telegram bot — har biri uchun ulanishni tekshirish."""
import threading
import urllib.request
from tkinter import messagebox

import customtkinter as ctk

from core.i18n import _
from core.paths import APP_NAME
from ui import theme as T


class SozlamalarPage(ctk.CTkScrollableFrame):
    def __init__(self, master, ctx):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        s = ctx.settings
        # EmanStudioPro klonida bot tokenini o'zgartirib bo'lmaydi (faqat tekshirish)
        self.token_locked = bool(getattr(ctx, "bot_token_locked", False))

        c = T.Card(self, _("CRM hisobi"), _("crm.eman.uz ga kirish ma'lumotlari (barcha stanoklar uchun umumiy)"))
        c.pack(fill="x", pady=(0, 12))
        self.user_e = T.labeled_entry(c.body, _("Login"), s.get("crm_username"))
        self.pass_e = T.labeled_entry(c.body, _("Parol"), s.get("crm_password"), show="•")
        self.pages_e = T.labeled_entry(c.body, _("CRM buyurtmalar ro'yxatidan nechta sahifa o'qilsin (har biri 50 ta)"),
                                       s.get("crm_max_pages"))
        self.crm_lbl = self._check_row(c.body, self.check_crm)

        c = T.Card(self, _("GibLab"), _("Stanokka fayl jo'natish moduli GibLabLocal bilan shu manzil orqali ishlaydi"))
        c.pack(fill="x", pady=(0, 12))
        self.url_e = T.labeled_entry(c.body, _("GibLabLocal manzili"), s.get("giblab_url"))
        self.root_e = T.path_entry(c.body, _("GibLab loyihalar papkasi"), s.get("giblab_projects_root"))
        self.timeout_e = T.labeled_entry(c.body, _("Har bir buyurtma uchun stanok papkasida fayl kutish vaqti (soniya)"),
                                         s.get("pp_timeout_sec"))
        self.show_v = ctk.BooleanVar(value=bool(s.get("pp_show_browser")))
        ctk.CTkCheckBox(c.body, text=_("GibLab brauzer oynasini ko'rsatish (odatda yashirin ishlaydi)"),
                        variable=self.show_v, fg_color=T.ACCENT).pack(anchor="w", pady=(0, 8))
        self.gib_lbl = self._check_row(c.body, self.check_giblab)

        c = T.Card(self, _("Telegram bot"), _("@BotFather'dan olingan token. Bot faqat shu dastur ochiq turganda ishlaydi; "
                                              "foydalanuvchilar botga shu dasturdagi login/parol bilan kiradi."))
        c.pack(fill="x", pady=(0, 12))
        self.token_e = T.labeled_entry(c.body, _("Bot tokeni"), s.get("bot_token"), show="•")
        row = ctk.CTkFrame(c.body, fg_color="transparent")
        row.pack(fill="x")
        self.bot_v = ctk.BooleanVar(value=bool(s.get("bot_enabled")))
        self.bot_cb = ctk.CTkCheckBox(row, text=_("Botni yoqish"), variable=self.bot_v, fg_color=T.ACCENT)
        self.bot_cb.pack(side="left")
        T.soft_button(row, _("Tekshirish"), self.check_bot, width=110, height=32).pack(side="left", padx=12)
        self.bot_lbl = ctk.CTkLabel(row, text="", text_color=T.MUTED)
        self.bot_lbl.pack(side="left")
        if self.token_locked:
            self.token_e.configure(state="disabled")
            self.bot_cb.configure(state="disabled")
            ctk.CTkLabel(c.body, text="🔒  " + _("Bot tokenini faqat admin kompyuterida o'zgartirish mumkin"),
                         text_color=T.MUTED, anchor="w").pack(fill="x", pady=(6, 0))

        T.primary_button(self, "💾  " + _("Saqlash"), self.save, width=180).pack(anchor="w", pady=(4, 0))

    # ---------- tekshirish ----------
    def _check_row(self, parent, command):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        T.soft_button(row, "🔌  " + _("Ulanishni tekshirish"), command, width=180, height=32).pack(side="left")
        lbl = ctk.CTkLabel(row, text="", text_color=T.MUTED)
        lbl.pack(side="left", padx=12)
        return lbl

    def _bg(self, label, work):
        """Tekshiruv orqa fonda (oyna qotmasin); natija (ok, matn) yorliqqa yoziladi."""
        label.configure(text=_("Tekshirilmoqda…"), text_color=T.MUTED)

        def run():
            try:
                ok, text = work()
            except Exception as e:
                ok, text = False, str(e)
            self.after(0, lambda: label.configure(text=("✔ " if ok else "✖ ") + _(text),
                                                  text_color=T.GREEN if ok else T.RED))
        threading.Thread(target=run, daemon=True).start()

    def check_crm(self):
        user, pw = self.user_e.get().strip(), self.pass_e.get()

        def work():
            from modules.crm_yuklash.crm import CrmClient
            CrmClient(timeout=15).login(user, pw)
            return True, "CRM'ga kirildi"
        self._bg(self.crm_lbl, work)

    def check_giblab(self):
        url = self.url_e.get().strip().rstrip("/")

        def work():
            try:
                with urllib.request.urlopen(url, timeout=5) as r:
                    return r.status < 500, f"GibLab javob berdi ({r.status})"
            except OSError:
                return False, "GibLabLocal ochiq emas yoki manzil noto'g'ri"
        self._bg(self.gib_lbl, work)

    def on_show(self):
        status = self.ctx.bot_status()
        self.bot_lbl.configure(text=_(status), text_color=T.GREEN if status.startswith("Ishlayapti") else
                               (T.MUTED if status == "O'chiq" else T.RED))

    def check_bot(self):
        token = self.token_e.get().strip()
        if not token:
            self.bot_lbl.configure(text=_("Token kiritilmagan"), text_color=T.RED)
            return

        def work():
            from bot.telegram_bot import EmanBot
            name = EmanBot(token, None, None, None, None, None).check()
            return True, f"Token to'g'ri: @{name}"
        self._bg(self.bot_lbl, work)

    # ---------- saqlash ----------
    def save(self):
        try:
            pages = max(1, int(self.pages_e.get()))
            timeout = max(15, int(self.timeout_e.get()))
        except ValueError:
            messagebox.showwarning(APP_NAME, _("Sahifalar soni va kutish vaqti butun son bo'lishi kerak"))
            return
        new = {
            "crm_username": self.user_e.get().strip(),
            "crm_password": self.pass_e.get(),
            "crm_max_pages": pages,
            "giblab_url": self.url_e.get().strip().rstrip("/"),
            "giblab_projects_root": self.root_e.get().strip(),
            "pp_timeout_sec": timeout,
            "pp_show_browser": self.show_v.get(),
        }
        if not self.token_locked:
            new.update(bot_token=self.token_e.get().strip(), bot_enabled=self.bot_v.get())
        labels = {"crm_username": "CRM login", "crm_password": "CRM paroli", "crm_max_pages": "CRM sahifalar soni",
                  "giblab_url": "GibLab manzili", "giblab_projects_root": "GibLab loyihalar papkasi",
                  "pp_timeout_sec": "Kutish vaqti", "pp_show_browser": "Brauzerni ko'rsatish",
                  "bot_token": "Bot tokeni", "bot_enabled": "Bot yoqilgan"}
        changed = []
        for k, v in new.items():
            if self.ctx.settings.get(k) != v:
                # parol va token qiymati tarixga yozilmaydi
                changed.append(labels[k] if k in ("crm_password", "bot_token") else f"{labels[k]}: {v}")
        self.ctx.settings.update(new)
        if changed:
            self.ctx.audit.log("Sozlamalar o'zgartirildi", "; ".join(changed))
        if any(x.startswith(("Bot tokeni", "Bot yoqilgan")) for x in changed):
            self.bot_lbl.configure(text=_("Bot qayta ishga tushirilmoqda…"), text_color=T.MUTED)
            self.ctx.restart_bot_async(lambda status: self.bot_lbl.configure(
                text=_(status), text_color=T.GREEN if status.startswith("Ishlayapti") else T.RED))
        self.ctx.toast("Sozlamalar saqlandi")
