"""Tarix sahifasi: CRM'dan yuklangan fayllar, stanokka jo'natilgan fayllar va barcha amallar."""
import webbrowser
from datetime import datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import history as H
from core.paths import APP_NAME
from ui import theme as T

TABS = [("crm", "📥  CRM'dan yuklangan fayllar"), ("pp", "🛠  Stanokka jo'natilgan fayllar"),
        ("audit", "📋  Barcha amallar")]
ALL = "Hammasi"
STATUS_TAGS = {"yuklandi": T.ACCENT, "fayl yo'q": T.AMBER, "xato": T.RED, "jo'natildi": T.GREEN,
               "o'tkazildi": T.GRAY, "diqqat": T.AMBER, "mavjud": T.GRAY}


class TarixPage(ctk.CTkFrame):
    def __init__(self, master, ctx):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        self.kind = "crm"
        self.rows: list[dict] = []

        self.tab_sw = ctk.CTkSegmentedButton(self, values=[t for _, t in TABS], command=self._on_tab, height=36,
                                             selected_color=T.ACCENT, selected_hover_color=T.ACCENT_HOVER,
                                             font=T.font(13))
        self.tab_sw.set(TABS[0][1])
        self.tab_sw.pack(anchor="w")

        bar = T.Card(self)
        bar.pack(fill="x", pady=12)
        row = bar.body
        self.period_sw = ctk.CTkSegmentedButton(row, values=list(H.PERIODS), command=lambda _: self.refresh())
        self.period_sw.set("7 kun")
        self.period_sw.pack(side="left")
        self.stanok_cb = ctk.CTkComboBox(row, values=[ALL], width=170, height=32, command=lambda _: self.refresh())
        self.stanok_cb.pack(side="left", padx=(10, 0))
        self.status_cb = ctk.CTkComboBox(row, values=[ALL], width=190, height=32, command=lambda _: self.refresh())
        self.status_cb.pack(side="left", padx=(10, 0))
        self.search_e = ctk.CTkEntry(row, width=200, height=32, corner_radius=10, placeholder_text="🔍  ID yoki matn")
        self.search_e.pack(side="left", padx=(10, 0))
        self.search_e.bind("<Return>", lambda e: self.refresh())
        T.soft_button(row, "📤  Excel'ga saqlash", self.export, width=150, height=32).pack(side="right")
        T.soft_button(row, "⟳", self.refresh, width=36, height=32).pack(side="right", padx=6)
        self.count_lbl = ctk.CTkLabel(row, text="", text_color=T.MUTED)
        self.count_lbl.pack(side="right", padx=10)

        box = T.Card(self)
        box.pack(fill="both", expand=True)
        self.trees = {}
        for kind, _ in TABS:
            spec = H.KINDS[kind]
            frame, tree = T.make_tree(box.body, spec.columns, "detail")
            for tag, color in STATUS_TAGS.items():
                tree.tag_configure(tag, foreground=color)
            tree.bind("<Double-1>", self._open_order)
            self.trees[kind] = (frame, tree)
        self._on_tab(TABS[0][1])

    # ---------- ---------- ----------
    def on_show(self):
        self.refresh(reload_filters=True)

    def _on_tab(self, label):
        self.kind = next(k for k, t in TABS if t == label)
        for k, (frame, _) in self.trees.items():
            frame.pack_forget()
        self.trees[self.kind][0].pack(fill="both", expand=True)
        has_stanok = H.KINDS[self.kind].has_stanok
        self.stanok_cb.configure(state="normal" if has_stanok else "disabled")
        self.stanok_cb.set(ALL)
        self.status_cb.set(ALL)
        self.refresh(reload_filters=True)

    def _reload_filters(self):
        if H.KINDS[self.kind].has_stanok:
            names = sorted({s.name for s in self.ctx.stanoks.list()} | set(H.distinct(self.ctx.db, self.kind, "stanok")))
            self.stanok_cb.configure(values=[ALL] + names)
        col = "action" if self.kind == "audit" else "status"
        self.status_cb.configure(values=[ALL] + H.distinct(self.ctx.db, self.kind, col))

    def refresh(self, reload_filters: bool = False):
        if reload_filters:
            self._reload_filters()
        pick = lambda cb: "" if cb.get() == ALL else cb.get()
        self.rows = H.query(self.ctx.db, self.kind, self.period_sw.get(), pick(self.stanok_cb),
                            pick(self.status_cb), self.search_e.get().strip())
        tree = self.trees[self.kind][1]
        tree.delete(*tree.get_children())
        cols = [c for c, _, _ in H.KINDS[self.kind].columns]
        for r in self.rows:
            tag = (r.get("status") or "").casefold()
            tree.insert("", "end", values=[H.display(c, r.get(c)) for c in cols],
                        tags=(tag,) if tag in STATUS_TAGS else ())
        self.count_lbl.configure(text=f"{len(self.rows)} ta yozuv")

    def export(self):
        if not self.rows:
            messagebox.showinfo(APP_NAME, "Saqlash uchun yozuv yo'q")
            return
        name = {"crm": "CRM_yuklash", "pp": "Stanokka_jonatish", "audit": "Amallar"}[self.kind]
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("Excel (CSV)", "*.csv")],
                                            initialfile=f"{name}_tarixi_{datetime.now():%Y-%m-%d}.csv")
        if path:
            H.export_csv(self.rows, self.kind, path)
            self.ctx.audit.log("Tarix Excel'ga saqlandi", f"{name}: {len(self.rows)} ta yozuv → {path}")
            self.ctx.toast("Saqlandi")

    def _open_order(self, _e):
        if self.kind == "audit":
            return
        tree = self.trees[self.kind][1]
        sel = tree.selection()
        if sel:
            oid = tree.item(sel[0], "values")[2]
            if str(oid).isdigit():
                webbrowser.open(f"https://crm.eman.uz/orders/view?id={oid}")
