"""Dastur uslubidagi sana tanlagich: tugma (📅 25.10.2026) → ochiladigan kalendar oynasi."""
from datetime import date

import customtkinter as ctk
from tkcalendar import Calendar

from core.i18n import _, get_lang
from ui import theme as T


def _calendar_colors() -> dict:
    dark = ctk.get_appearance_mode() == "Dark"
    if dark:
        bg, fg, head, muted, other, sel, border = "#1B1F2A", "#E5E7EB", "#232938", "#8B93A7", "#151922", T.ACCENT, "#2A3040"
    else:
        bg, fg, head, muted, other, sel, border = "#FFFFFF", "#111827", "#EEF1F7", "#6B7280", "#F7F8FB", T.ACCENT, "#E3E7EF"
    return dict(background=head, foreground=fg, bordercolor=border, headersbackground=head, headersforeground=muted,
                normalbackground=bg, normalforeground=fg, weekendbackground=bg, weekendforeground="#E5484D",
                othermonthbackground=other, othermonthforeground=muted, othermonthwebackground=other,
                othermonthweforeground=muted, selectbackground=sel, selectforeground="white",
                disabledbackground=bg, tooltipbackground=head)


class DatePicker(ctk.CTkFrame):
    """get_date() / set_date(d); command(d) — sana tanlanganda."""

    def __init__(self, master, value: date | None = None, command=None, width: int = 140):
        super().__init__(master, fg_color="transparent")
        self._date = value or date.today()
        self.command = command
        self._popup = None
        self.btn = ctk.CTkButton(self, text="", width=width, height=32, corner_radius=10, fg_color=T.SOFT,
                                 hover_color=T.SOFT_HOVER, text_color=T.TEXT, font=T.font(13), anchor="w",
                                 border_width=1, border_color=T.BORDER, command=self.open)
        self.btn.pack()
        self._render()

    def _render(self):
        self.btn.configure(text=f"  📅  {self._date:%d.%m.%Y}")

    def get_date(self) -> date:
        return self._date

    def set_date(self, d: date) -> None:
        self._date = d
        self._render()

    def open(self):
        if self._popup and self._popup.winfo_exists():
            self._popup.destroy()
            return
        top = self._popup = ctk.CTkToplevel(self)
        top.overrideredirect(True)
        top.configure(fg_color=T.BORDER)
        x, y = self.btn.winfo_rootx(), self.btn.winfo_rooty() + self.btn.winfo_height() + 4
        top.geometry(f"+{x}+{y}")
        inner = ctk.CTkFrame(top, corner_radius=0, fg_color=T.CARD)
        inner.pack(padx=1, pady=1)
        cal = Calendar(inner, selectmode="day", year=self._date.year, month=self._date.month, day=self._date.day,
                       locale={"ru": "ru_RU", "en": "en_US"}.get(get_lang(), "uz_Latn_UZ"), firstweekday="monday", showweeknumbers=False, font=("Segoe UI", 11),
                       borderwidth=0, cursor="hand2", **_calendar_colors())
        cal.pack(padx=8, pady=(8, 4))
        row = ctk.CTkFrame(inner, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=(0, 8))
        T.soft_button(row, _("Bugun"), lambda: self._pick(date.today()), width=80, height=28).pack(side="left")
        T.soft_button(row, _("Yopish"), top.destroy, width=80, height=28).pack(side="right")
        cal.bind("<<CalendarSelected>>", lambda _e: self._pick(cal.selection_get()))
        top.bind("<Escape>", lambda _e: top.destroy())
        top.after(50, top.focus_force)
        top.bind("<FocusOut>", lambda e: top.after(150, self._close_if_unfocused))

    def _close_if_unfocused(self):
        top = self._popup
        if top and top.winfo_exists():
            focused = top.focus_get()
            if focused is None or not str(focused).startswith(str(top)):
                top.destroy()

    def _pick(self, d: date):
        self.set_date(d)
        if self._popup and self._popup.winfo_exists():
            self._popup.destroy()
        if self.command:
            self.command(d)
