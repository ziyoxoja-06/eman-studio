"""Tarix sahifasi: CRM'dan yuklangan fayllar, stanokka jo'natilgan fayllar va barcha amallar."""
import webbrowser
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import history as H
from core.i18n import _
from core.paths import APP_NAME
from ui import theme as T
from ui.datepicker import DatePicker

TABS = [("crm", "📥", "CRM'dan yuklangan fayllar"), ("pp", "🛠", "Stanokka jo'natilgan fayllar"),
        ("audit", "📋", "Barcha amallar")]
ALL_STANOKS, ALL_STATUS, ALL_ACTIONS = "Barcha stanoklar", "Barcha holatlar", "Barcha amallar"
STATUS_TAGS = {"yuklandi": T.ACCENT, "fayl yo'q": T.AMBER, "xato": T.RED, "jo'natildi": T.GREEN,
               "o'tkazildi": T.GRAY, "diqqat": T.AMBER, "mavjud": T.GRAY}


class TarixPage(ctk.CTkFrame):
    def __init__(self, master, ctx):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        self.kind = "crm"
        self.rows: list[dict] = []
        self._status_map: dict[str, str] = {}   # ko'rinadigan nom -> bazadagi qiymat

        self.tab_labels = {k: f"{i}  {_(t)}" for k, i, t in TABS}
        self.tab_sw = ctk.CTkSegmentedButton(self, values=list(self.tab_labels.values()), command=self._on_tab, height=36,
                                             selected_color=T.ACCENT, selected_hover_color=T.ACCENT_HOVER,
                                             font=T.font(13))
        self.tab_sw.set(self.tab_labels["crm"])
        self.tab_sw.pack(anchor="w")

        bar = T.Card(self)
        bar.pack(fill="x", pady=12)
        row = ctk.CTkFrame(bar.body, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkLabel(row, text=_("Sana:"), font=T.font(13, "bold")).pack(side="left", padx=(0, 8))
        self.from_e = DatePicker(row, date.today() - timedelta(days=6), command=lambda _d: self.refresh())
        self.from_e.pack(side="left")
        ctk.CTkLabel(row, text="—", text_color=T.MUTED).pack(side="left", padx=8)
        self.to_e = DatePicker(row, date.today(), command=lambda _d: self.refresh())
        self.to_e.pack(side="left")
        T.soft_button(row, _("Bugun"), self._today, width=74, height=32).pack(side="left", padx=(12, 0))
        T.soft_button(row, _("Hammasi"), self._all, width=84, height=32).pack(side="left", padx=(6, 0))
        T.soft_button(row, "📤  " + _("Excel'ga saqlash"), self.export, width=160, height=32).pack(side="right")
        T.soft_button(row, "⟳", self.refresh, width=36, height=32).pack(side="right", padx=6)

        row2 = ctk.CTkFrame(bar.body, fg_color="transparent")
        row2.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(row2, text=_("Filtr:"), font=T.font(13, "bold")).pack(side="left", padx=(0, 8))
        self.stanok_cb = ctk.CTkComboBox(row2, values=[_(ALL_STANOKS)], width=180, height=32, state="readonly",
                                         command=lambda _: self.refresh())
        self.stanok_cb.pack(side="left")
        self.status_cb = ctk.CTkComboBox(row2, values=[_(ALL_STATUS)], width=210, height=32, state="readonly",
                                         command=lambda _: self.refresh())
        self.status_cb.pack(side="left", padx=(8, 0))
        self.search_e = ctk.CTkEntry(row2, width=220, height=32, corner_radius=10, placeholder_text="🔍  " + _("ID, fayl yoki foydalanuvchi"))
        self.search_e.pack(side="left", padx=(8, 0))
        self.search_e.bind("<Return>", lambda e: self.refresh())
        self.search_e.bind("<KeyRelease>", self._search_later)
        self.count_lbl = ctk.CTkLabel(row2, text="", text_color=T.MUTED)
        self.count_lbl.pack(side="right")

        box = T.Card(self)
        box.pack(fill="both", expand=True)
        self.hint = ctk.CTkLabel(box.body, text=_("Qatorni ikki marta bosing — to'liq ma'lumot"), text_color=T.MUTED,
                                 font=T.font(11), anchor="w")
        self.hint.pack(fill="x", pady=(0, 4))
        self.trees = {}
        for kind, _i, _t in TABS:
            cols = [(c, _(title), w) for c, title, w in H.KINDS[kind].columns]
            frame, tree = T.make_tree(box.body, cols, "detail")
            for tag, color in STATUS_TAGS.items():
                tree.tag_configure(tag, foreground=color)
            tree.bind("<Double-1>", self._show_details)
            self.trees[kind] = (frame, tree)
        self._search_job = None
        self._on_tab(self.tab_labels["crm"])

    # ---------- sana ----------
    def _today(self):
        self.from_e.set_date(date.today())
        self.to_e.set_date(date.today())
        self.refresh()

    def _all(self):
        self.from_e.set_date(date(2020, 1, 1))
        self.to_e.set_date(date.today())
        self.refresh()

    def _search_later(self, _e=None):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(400, self.refresh)

    # ---------- filtrlar ----------
    def on_show(self):
        self.refresh(reload_filters=True)

    def _on_tab(self, label):
        self.kind = next(k for k, t in self.tab_labels.items() if t == label)
        for _k, (frame, _t) in self.trees.items():
            frame.pack_forget()
        self.trees[self.kind][0].pack(fill="both", expand=True)
        if H.KINDS[self.kind].has_stanok:
            self.stanok_cb.pack(side="left", before=self.status_cb)
        else:
            self.stanok_cb.pack_forget()
        self.stanok_cb.set(_(ALL_STANOKS))
        self.status_cb.set(_(ALL_ACTIONS) if self.kind == "audit" else _(ALL_STATUS))
        self.refresh(reload_filters=True)

    def _reload_filters(self):
        if H.KINDS[self.kind].has_stanok:
            names = sorted({s.name for s in self.ctx.stanoks.list()} | set(H.distinct(self.ctx.db, self.kind, "stanok")))
            self.stanok_cb.configure(values=[_(ALL_STANOKS)] + names)
        if self.kind == "audit":
            values = H.distinct(self.ctx.db, "audit", "action")
            self._status_map = {_(v): v for v in values}
            self.status_cb.configure(values=[_(ALL_ACTIONS)] + list(self._status_map))
        else:
            raw = H.distinct(self.ctx.db, self.kind, "status")
            self._status_map = {_(H.STATUS_TITLES.get(v, v)): v for v in raw}
            self.status_cb.configure(values=[_(ALL_STATUS)] + list(self._status_map))

    def refresh(self, reload_filters: bool = False):
        self._search_job = None
        if reload_filters:
            self._reload_filters()
        stanok = "" if self.stanok_cb.get() == _(ALL_STANOKS) else self.stanok_cb.get()
        status = self._status_map.get(self.status_cb.get(), "")
        d1, d2 = sorted((self.from_e.get_date(), self.to_e.get_date()))
        self.rows = H.query(self.ctx.db, self.kind, d1, d2, stanok, status, self.search_e.get().strip())
        tree = self.trees[self.kind][1]
        tree.delete(*tree.get_children())
        cols = [c for c, _, _ in H.KINDS[self.kind].columns]
        for i, r in enumerate(self.rows):
            tag = (r.get("status") or "").casefold()
            tree.insert("", "end", iid=str(i), values=[_(H.display(c, r.get(c))) for c in cols],
                        tags=(tag,) if tag in STATUS_TAGS else ())
        period = f"{d1:%d.%m.%Y}" if d1 == d2 else f"{d1:%d.%m.%Y} — {d2:%d.%m.%Y}"
        self.count_lbl.configure(text=_(f"{len(self.rows)} ta yozuv") + f"  •  {period}")

    # ---------- amallar ----------
    def export(self):
        if not self.rows:
            messagebox.showinfo(APP_NAME, _("Saqlash uchun yozuv yo'q"))
            return
        name = {"crm": "CRM_yuklash", "pp": "Stanokka_jonatish", "audit": "Amallar"}[self.kind]
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("Excel (CSV)", "*.csv")],
                                            initialfile=f"{name}_tarixi_{datetime.now():%Y-%m-%d}.csv")
        if path:
            H.export_csv(self.rows, self.kind, path)
            self.ctx.audit.log("Tarix Excel'ga saqlandi", f"{name}: {len(self.rows)} ta yozuv → {path}")
            self.ctx.toast("Saqlandi")

    def _show_details(self, _e):
        tree = self.trees[self.kind][1]
        sel = tree.selection()
        if sel:
            DetailDialog(self, self.kind, self.rows[int(sel[0])])


class DetailDialog(ctk.CTkToplevel):
    """Tarix yozuvining to'liq ma'lumoti (uzun tafsilot ham to'liq ko'rinadi)."""

    def __init__(self, master, kind: str, row: dict):
        super().__init__(master)
        self.title(_("Tarix yozuvi") + f" №{row.get('n')}")
        self.geometry("560x540")
        self.transient(master.winfo_toplevel())
        self.configure(fg_color=T.BG)
        card = T.Card(self)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        grid = ctk.CTkFrame(card.body, fg_color="transparent")
        grid.pack(fill="x")
        for i, (col, title, _w) in enumerate(c for c in H.KINDS[kind].columns if c[0] not in ("n", "detail")):
            ctk.CTkLabel(grid, text=_(title), text_color=T.MUTED, anchor="w").grid(row=i, column=0, sticky="w", pady=2)
            ctk.CTkLabel(grid, text=_(H.display(col, row.get(col))) or "—", anchor="w", font=T.font(13, "bold")).grid(
                row=i, column=1, sticky="w", padx=(14, 0), pady=2)
        ctk.CTkLabel(card.body, text=_("Tafsilot"), text_color=T.MUTED, anchor="w").pack(fill="x", pady=(10, 2))
        box = ctk.CTkTextbox(card.body, height=110, corner_radius=10, wrap="word", fg_color=("#F7F8FB", "#141821"))
        box.pack(fill="both", expand=True)
        box.insert("end", _(row.get("detail") or "—"))
        box.configure(state="disabled")
        btns = ctk.CTkFrame(card.body, fg_color="transparent")
        btns.pack(fill="x", pady=(10, 0))
        oid = str(row.get("order_id") or "")
        if oid.isdigit():
            T.primary_button(btns, "🌐  " + _("CRM'da ochish"), lambda: webbrowser.open(f"https://crm.eman.uz/orders/view?id={oid}"),
                             width=160, height=34).pack(side="left")
        T.soft_button(btns, _("Yopish"), self.destroy, width=90).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(100, self.focus_force)
