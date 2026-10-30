"""Umumiy ranglar va qayta ishlatiladigan vidjetlar."""
import os
from tkinter import filedialog, ttk

import customtkinter as ctk

ACCENT = "#2F6BFF"
ACCENT_HOVER = "#2457D6"
GREEN = "#1FAA6B"
GREEN_HOVER = "#178A56"
AMBER = "#E3A008"
RED = "#E5484D"
RED_HOVER = "#C23A3F"
GRAY = "#8B93A7"
PURPLE = "#8B5CF6"
MUTED = ("#6B7280", "#8B93A7")
TEXT = ("#111827", "#E5E7EB")
BG = ("#F3F5F9", "#11141B")
CARD = ("#FFFFFF", "#1B1F2A")
BORDER = ("#E3E7EF", "#2A3040")
SOFT = ("#E8ECF4", "#232938")
SOFT_HOVER = ("#DCE2EE", "#2C3346")
SIDEBAR = ("#E9EDF5", "#0D1016")

STATUS_COLORS = {"bor": GREEN, "yuklandi": ACCENT, "yuklanadi": AMBER, "fayl yo'q": AMBER, "xato": RED,
                 "o'tkazildi": GRAY}
STATUS_LABELS = {"bor": "Mavjud", "yuklandi": "Yuklandi", "yuklanadi": "Yuklanishi kerak",
                 "fayl yo'q": ".project yo'q", "xato": "Xato", "o'tkazildi": "O'tkazildi"}


def font(size=13, weight="normal", family=None):
    return ctk.CTkFont(size=size, weight=weight, family=family) if family else ctk.CTkFont(size=size, weight=weight)


class Card(ctk.CTkFrame):
    def __init__(self, master, title: str = "", subtitle: str = "", wrap: int = 520, **kw):
        super().__init__(master, corner_radius=14, fg_color=CARD, border_width=1, border_color=BORDER, **kw)
        if title:
            ctk.CTkLabel(self, text=title, font=font(15, "bold"), anchor="w").pack(fill="x", padx=18, pady=(14, 0))
        if subtitle:
            ctk.CTkLabel(self, text=subtitle, font=font(12), anchor="w", text_color=MUTED, wraplength=wrap,
                         justify="left").pack(fill="x", padx=18)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=18, pady=(10, 16))


class StatTile(ctk.CTkFrame):
    def __init__(self, master, label: str, color: str):
        super().__init__(master, corner_radius=14, fg_color=CARD, border_width=1, border_color=BORDER)
        ctk.CTkFrame(self, width=6, height=38, corner_radius=3, fg_color=color).pack(side="left", padx=(14, 10), pady=16)
        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(side="left", fill="both", expand=True, pady=10)
        self.value = ctk.CTkLabel(box, text="0", font=font(26, "bold"), anchor="w")
        self.value.pack(fill="x")
        ctk.CTkLabel(box, text=label, font=font(12), anchor="w", text_color=MUTED).pack(fill="x")

    def set(self, v) -> None:
        self.value.configure(text=str(v))


def soft_button(master, text, command, **kw):
    kw.setdefault("height", 36)
    return ctk.CTkButton(master, text=text, command=command, corner_radius=10, fg_color=SOFT,
                         text_color=TEXT, hover_color=SOFT_HOVER, **kw)


def primary_button(master, text, command, color=ACCENT, hover=ACCENT_HOVER, **kw):
    kw.setdefault("height", 40)
    return ctk.CTkButton(master, text=text, command=command, corner_radius=10, fg_color=color,
                         hover_color=hover, font=font(13, "bold"), **kw)


def labeled_entry(parent, label, value="", show=None, placeholder=""):
    ctk.CTkLabel(parent, text=label, font=font(12), anchor="w").pack(fill="x")
    e = ctk.CTkEntry(parent, height=36, corner_radius=10, show=show, placeholder_text=placeholder)
    if value:
        e.insert(0, str(value))
    e.pack(fill="x", pady=(2, 8))
    return e


def path_entry(parent, label, value=""):
    ctk.CTkLabel(parent, text=label, font=font(12), anchor="w").pack(fill="x")
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=(2, 8))
    e = ctk.CTkEntry(row, height=36, corner_radius=10, placeholder_text="D:\\...")
    if value:
        e.insert(0, value)
    e.pack(side="left", fill="x", expand=True)

    def browse():
        d = filedialog.askdirectory(initialdir=e.get() or None)
        if d:
            set_entry(e, os.path.normpath(d))
    soft_button(row, "📁", browse, width=40).pack(side="left", padx=(6, 0))
    return e


def set_entry(e: ctk.CTkEntry, value) -> None:
    e.delete(0, "end")
    if value not in (None, ""):
        e.insert(0, str(value))


def style_tree(widget) -> None:
    style = ttk.Style(widget)
    style.theme_use("clam")
    dark = ctk.get_appearance_mode() == "Dark"
    bg, fg, head_bg, sel = (("#1B1F2A", "#E5E7EB", "#232938", "#2A3550") if dark
                            else ("#FFFFFF", "#111827", "#EEF1F7", "#DCE6FF"))
    style.configure("Eman.Treeview", background=bg, fieldbackground=bg, foreground=fg, rowheight=30,
                    borderwidth=0, relief="flat", font=("Segoe UI", 10))
    style.layout("Eman.Treeview", [("Eman.Treeview.treearea", {"sticky": "nswe"})])
    style.configure("Eman.Treeview.Heading", background=head_bg, foreground=fg, relief="flat",
                    font=("Segoe UI Semibold", 10), padding=(8, 6))
    style.map("Eman.Treeview", background=[("selected", sel)])
    style.map("Eman.Treeview.Heading", background=[("active", head_bg)])


def make_tree(parent, columns: list[tuple[str, str, int]], stretch: str):
    """columns: (id, sarlavha, kenglik). Scrollbar bilan Treeview qaytaradi."""
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", style="Eman.Treeview")
    for col, text, w in columns:
        tree.heading(col, text=text, anchor="w")
        tree.column(col, width=w, anchor="w", stretch=col == stretch)
    sb = ctk.CTkScrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, tree
