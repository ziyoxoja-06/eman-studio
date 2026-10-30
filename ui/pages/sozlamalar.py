"""Sozlamalar sahifasi: CRM hisobi va GibLab ulanishi."""
from tkinter import messagebox

import customtkinter as ctk

from core.paths import APP_NAME
from ui import theme as T


class SozlamalarPage(ctk.CTkScrollableFrame):
    def __init__(self, master, ctx):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        s = ctx.settings

        c = T.Card(self, "CRM hisobi", "crm.eman.uz ga kirish ma'lumotlari (barcha stanoklar uchun umumiy)")
        c.pack(fill="x", pady=(0, 12))
        self.user_e = T.labeled_entry(c.body, "Login", s.get("crm_username"))
        self.pass_e = T.labeled_entry(c.body, "Parol", s.get("crm_password"), show="•")
        self.pages_e = T.labeled_entry(c.body, "CRM buyurtmalar ro'yxatidan nechta sahifa o'qilsin (har biri 50 ta)",
                                       s.get("crm_max_pages"))

        c = T.Card(self, "GibLab", "Stanokka fayl jo'natish moduli GibLabLocal bilan shu manzil orqali ishlaydi")
        c.pack(fill="x", pady=(0, 12))
        self.url_e = T.labeled_entry(c.body, "GibLabLocal manzili", s.get("giblab_url"))
        self.root_e = T.path_entry(c.body, "GibLab loyihalar papkasi", s.get("giblab_projects_root"))
        self.timeout_e = T.labeled_entry(c.body, "Har bir buyurtma uchun stanok papkasida fayl kutish vaqti (soniya)",
                                         s.get("pp_timeout_sec"))
        self.show_v = ctk.BooleanVar(value=bool(s.get("pp_show_browser")))
        ctk.CTkCheckBox(c.body, text="GibLab brauzer oynasini ko'rsatish (odatda yashirin ishlaydi)",
                        variable=self.show_v, fg_color=T.ACCENT).pack(anchor="w")

        c = T.Card(self, "Telegram bot", "@BotFather'dan olingan token. Bot faqat shu dastur ochiq turganda ishlaydi; "
                                         "foydalanuvchilar botga shu dasturdagi login/parol bilan kiradi.")
        c.pack(fill="x", pady=(0, 12))
        self.token_e = T.labeled_entry(c.body, "Bot tokeni", s.get("bot_token"), show="•")
        row = ctk.CTkFrame(c.body, fg_color="transparent")
        row.pack(fill="x")
        self.bot_v = ctk.BooleanVar(value=bool(s.get("bot_enabled")))
        ctk.CTkCheckBox(row, text="Botni yoqish", variable=self.bot_v, fg_color=T.ACCENT).pack(side="left")
        T.soft_button(row, "Tekshirish", self.check_bot, width=110, height=32).pack(side="left", padx=12)
        self.bot_lbl = ctk.CTkLabel(row, text="", text_color=T.MUTED)
        self.bot_lbl.pack(side="left")

        T.primary_button(self, "💾  Saqlash", self.save, width=180).pack(anchor="w", pady=(4, 0))

    def on_show(self):
        self.bot_lbl.configure(text=self.ctx.bot_status())

    def check_bot(self):
        from bot.telegram_bot import EmanBot, TelegramError
        token = self.token_e.get().strip()
        if not token:
            self.bot_lbl.configure(text="Token kiritilmagan", text_color=T.RED)
            return
        try:
            name = EmanBot(token, None, None, None, None, None).check()
            self.bot_lbl.configure(text=f"✔ Token to'g'ri: @{name}", text_color=T.GREEN)
        except TelegramError as e:
            self.bot_lbl.configure(text=f"✖ {e}", text_color=T.RED)

    def save(self):
        try:
            pages = max(1, int(self.pages_e.get()))
            timeout = max(15, int(self.timeout_e.get()))
        except ValueError:
            messagebox.showwarning(APP_NAME, "Sahifalar soni va kutish vaqti butun son bo'lishi kerak")
            return
        new = {
            "crm_username": self.user_e.get().strip(),
            "crm_password": self.pass_e.get(),
            "crm_max_pages": pages,
            "giblab_url": self.url_e.get().strip().rstrip("/"),
            "giblab_projects_root": self.root_e.get().strip(),
            "pp_timeout_sec": timeout,
            "pp_show_browser": self.show_v.get(),
            "bot_token": self.token_e.get().strip(),
            "bot_enabled": self.bot_v.get(),
        }
        labels = {"crm_username": "CRM login", "crm_password": "CRM paroli", "crm_max_pages": "CRM sahifalar soni",
                  "giblab_url": "GibLab manzili", "giblab_projects_root": "GibLab loyihalar papkasi",
                  "pp_timeout_sec": "Kutish vaqti", "pp_show_browser": "Brauzerni ko'rsatish",
                  "bot_token": "Bot tokeni", "bot_enabled": "Bot yoqilgan"}
        changed = []
        for k, v in new.items():
            if self.ctx.settings.get(k) != v:
                # parol qiymati tarixga yozilmaydi
                changed.append(labels[k] if k in ("crm_password", "bot_token") else f"{labels[k]}: {v}")
        self.ctx.settings.update(new)
        if changed:
            self.ctx.audit.log("Sozlamalar o'zgartirildi", "; ".join(changed))
        if any(x.startswith(("Bot tokeni", "Bot yoqilgan")) for x in changed):
            status = self.ctx.restart_bot()
            self.bot_lbl.configure(text=status, text_color=T.GREEN if status.startswith("Ishlayapti") else T.RED)
        self.ctx.toast("Sozlamalar saqlandi")
