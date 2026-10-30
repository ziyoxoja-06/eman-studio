"""Boshqaruv sahifasi: zanjir, qo'lda ishga tushirish, avto rejim, natijalar va jurnal."""
import webbrowser
from datetime import datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.jobs import Job
from core.paths import APP_NAME
from core.stanoks import is_inside
from ui import theme as T

PP_COLORS = {"jo'natildi": T.GREEN, "diqqat": T.AMBER, "xato": T.RED, "o'tkazildi": T.GRAY, "mavjud": T.GRAY}
PP_LABELS = {"jo'natildi": "✔ Jo'natildi", "diqqat": "Diqqat", "xato": "Xato", "o'tkazildi": "O'tkazildi",
             "mavjud": "Stanokda bor"}
MAX_ROWS = 3000


class BoshqaruvPage(ctk.CTkFrame):
    def __init__(self, master, ctx):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        self.stanok_vars: dict[int, ctk.BooleanVar] = {}
        self.counts = {}

        tiles = ctk.CTkFrame(self, fg_color="transparent")
        tiles.pack(fill="x")
        self.tiles = {}
        spec = [("yuklandi", "CRM'dan yuklandi", T.ACCENT), ("bor", "Papkada mavjud", T.PURPLE),
                ("jo'natildi", "Stanokka jo'natildi", T.GREEN), ("xato", "Xato / diqqat", T.RED),
                ("o'tkazildi", "O'tkazildi", T.GRAY)]
        for i, (key, label, color) in enumerate(spec):
            t = T.StatTile(tiles, label, color)
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == len(spec) - 1 else 6))
            tiles.grid_columnconfigure(i, weight=1)
            self.tiles[key] = t

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", pady=12)
        row.grid_columnconfigure(0, weight=3)
        row.grid_columnconfigure(1, weight=1)
        ctl = T.Card(row, "Ishga tushirish", "Stanoklarni tanlang va amalni bosing — ishlar navbat bilan bajariladi")
        ctl.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.chips = ctk.CTkFrame(ctl.body, fg_color="transparent")
        self.chips.pack(fill="x")
        b1 = ctk.CTkFrame(ctl.body, fg_color="transparent")
        b1.pack(fill="x", pady=(12, 0))
        T.primary_button(b1, "▶  To'liq zanjir (CRM → stanok)", lambda: self.submit("chain"),
                         color=T.GREEN, hover=T.GREEN_HOVER, width=230).pack(side="left")
        T.primary_button(b1, "📥  Faqat CRM'dan yuklash", lambda: self.submit("crm"), width=190).pack(side="left", padx=8)
        T.primary_button(b1, "🛠  Faqat stanokka jo'natish", lambda: self.submit("pp"), color=T.PURPLE,
                         hover="#7445E0", width=200).pack(side="left")
        b2 = ctk.CTkFrame(ctl.body, fg_color="transparent")
        b2.pack(fill="x", pady=(8, 0))
        T.soft_button(b2, "🔍  Tekshirish (yuklamasdan)", lambda: self.submit("crm", dry_run=True), width=200).pack(side="left")
        T.soft_button(b2, "📂  Fayllarni tanlab jo'natish", self.pick_files, width=210).pack(side="left", padx=8)
        ctk.CTkButton(b2, text="■  To'xtatish", height=36, corner_radius=10, fg_color=T.SOFT, text_color=T.RED,
                      hover_color=T.SOFT_HOVER, command=self.ctx.runner.stop_current, width=120).pack(side="left")
        self.queue_lbl = ctk.CTkLabel(b2, text="", text_color=T.MUTED)
        self.queue_lbl.pack(side="left", padx=12)
        self.progress = ctk.CTkProgressBar(ctl.body, height=6, progress_color=T.ACCENT, mode="determinate")
        self.progress.pack(fill="x", pady=(12, 0))
        self.progress.set(0)

        auto = T.Card(row, "Avto rejim", "Faqat \"avto rejimda ishtirok\" belgilangan stanoklar", wrap=230)
        auto.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        ctk.CTkLabel(auto.body, text="Oraliq, daqiqa (0 — bir marta)", font=T.font(12), anchor="w").pack(fill="x")
        self.interval_e = ctk.CTkEntry(auto.body, height=36, corner_radius=10)
        self.interval_e.insert(0, str(self.ctx.settings.get("auto_interval_min") or 0))
        self.interval_e.pack(fill="x", pady=(2, 8))
        self.auto_btn = T.primary_button(auto.body, "▶  Avto rejimni yoqish", self.toggle_auto,
                                         color=T.GREEN, hover=T.GREEN_HOVER)
        self.auto_btn.pack(fill="x")
        self.next_lbl = ctk.CTkLabel(auto.body, text="O'chiq", text_color=T.MUTED)
        self.next_lbl.pack(pady=(6, 0))

        tabs = ctk.CTkTabview(self, corner_radius=14, fg_color=T.CARD, segmented_button_selected_color=T.ACCENT,
                              segmented_button_selected_hover_color=T.ACCENT_HOVER)
        tabs.pack(fill="both", expand=True)
        frame, self.tree = T.make_tree(tabs.add("Natijalar"), [
            ("module", "Modul", 80), ("stanok", "Stanok", 130), ("id", "Buyurtma ID", 100),
            ("status", "Holat", 130), ("detail", "Tafsilot", 420), ("time", "Vaqt", 80)], "detail")
        frame.pack(fill="both", expand=True, padx=4, pady=4)
        for st, color in {**T.STATUS_COLORS, **{f"pp_{k}": v for k, v in PP_COLORS.items()}}.items():
            self.tree.tag_configure(st, foreground=color)
        self.tree.bind("<Double-1>", self._open_order)
        self.log_box = ctk.CTkTextbox(tabs.add("Jurnal"), font=T.font(12, family="Consolas"),
                                      fg_color=("#F7F8FB", "#141821"), corner_radius=10)
        self.log_box.pack(fill="both", expand=True, padx=4, pady=4)
        self.log_box.configure(state="disabled")

        self.refresh_stanoks()
        self._reset_counts()

    # ---------- stanok tanlash ----------
    def refresh_stanoks(self):
        for w in self.chips.winfo_children():
            w.destroy()
        old = {k: v.get() for k, v in self.stanok_vars.items()}
        self.stanok_vars = {}
        stanoks = self.ctx.stanoks.list(only_active=True)
        if not stanoks:
            ctk.CTkLabel(self.chips, text="Hali stanok yo'q — \"Stanoklar\" bo'limida qo'shing",
                         text_color=T.MUTED).pack(anchor="w")
            return
        for i, st in enumerate(stanoks):
            v = ctk.BooleanVar(value=old.get(st.id, True))
            ctk.CTkCheckBox(self.chips, text=st.name, variable=v, fg_color=T.ACCENT).grid(
                row=i // 5, column=i % 5, sticky="w", padx=(0, 18), pady=3)
            self.stanok_vars[st.id] = v

    def selected_ids(self) -> list[int]:
        return [i for i, v in self.stanok_vars.items() if v.get()]

    # ---------- amallar ----------
    def submit(self, kind: str, dry_run: bool = False, files: list[str] | None = None, ids: list[int] | None = None):
        ids = ids or self.selected_ids()
        if not ids:
            messagebox.showwarning(APP_NAME, "Kamida bitta stanokni tanlang")
            return
        if kind in ("pp", "chain") and not dry_run:
            no_machine = [s.name for s in (self.ctx.stanoks.get(i) for i in ids) if s and not s.pp_machine]
            if kind == "pp" and len(no_machine) == len(ids):
                messagebox.showwarning(APP_NAME, "Tanlangan stanoklarda GibLab stanok nomi ko'rsatilmagan "
                                                 "(Stanoklar → Stanokka fayl jo'natish)")
                return
        if not self.ctx.runner.busy():
            self.tree.delete(*self.tree.get_children())
            self._reset_counts()
        job = Job(kind, source="manual", stanok_ids=ids, dry_run=dry_run, files=files, user=self.ctx.audit.user)
        pos = self.ctx.runner.submit(job)
        if pos:
            self.ctx.toast(f"Navbatga qo'yildi ({pos}-o'rin)")

    def pick_files(self):
        ids = self.selected_ids()
        if len(ids) != 1:
            messagebox.showwarning(APP_NAME, "Fayllarni tanlab jo'natish uchun bitta stanokni belgilang")
            return
        root = self.ctx.settings.get("giblab_projects_root")
        st = self.ctx.stanoks.get(ids[0])
        files = filedialog.askopenfilenames(title=f"{st.name} — stanokka jo'natiladigan .project fayllar",
                                            initialdir=st.crm_target_dir or root, filetypes=[("GibLab loyiha", "*.project")])
        if not files:
            return
        outside = [f for f in files if not is_inside(f, root)]
        if outside:
            messagebox.showwarning(APP_NAME, f"Fayllar GibLab loyihalar papkasi ichida bo'lishi kerak:\n{root}")
            return
        self.submit("pp", files=list(files), ids=ids)

    def toggle_auto(self):
        sch = self.ctx.scheduler
        if sch.enabled:
            sch.stop()
            self.ctx.audit.log("Avto rejim o'chirildi")
            self._auto_ui()
            return
        try:
            interval = max(0, int(self.interval_e.get() or 0))
        except ValueError:
            messagebox.showwarning(APP_NAME, "Oraliq butun son bo'lishi kerak (0 — bir marta)")
            return
        if not any(s.in_auto for s in self.ctx.stanoks.list(only_active=True)):
            messagebox.showwarning(APP_NAME, "Avto rejimda ishtirok etadigan faol stanok yo'q")
            return
        self.ctx.settings.set("auto_interval_min", interval)
        how = sch.start()
        self.ctx.audit.log("Avto rejim yoqildi", how)
        self._auto_ui()

    def _auto_ui(self):
        if self.ctx.scheduler.enabled:
            self.auto_btn.configure(text="■  Avto rejimni o'chirish", fg_color=T.RED, hover_color=T.RED_HOVER)
        else:
            self.auto_btn.configure(text="▶  Avto rejimni yoqish", fg_color=T.GREEN, hover_color=T.GREEN_HOVER)
            self.next_lbl.configure(text="O'chiq")

    def tick(self):
        """App har soniyada chaqiradi."""
        left = self.ctx.scheduler.seconds_left()
        if left is not None:
            self.next_lbl.configure(text=f"Keyingi ishga tushish: {left // 60:02d}:{left % 60:02d}")
        elif not self.ctx.scheduler.enabled:
            self._auto_ui()

    # ---------- navbat hodisalari (App uzatadi) ----------
    def on_event(self, event: str, payload):
        if event == "log":
            self._log(payload)
        elif event == "crm_result":
            self._add_crm(payload)
        elif event == "pp_result":
            self._add_pp(payload)
        elif event == "job_started":
            self._log(f"▶ {payload.title} — {'avto' if payload.source == 'auto' else payload.source}")
            self._busy(True, payload.title + "…")
        elif event == "job_finished":
            ok = payload.status == "done"
            self._log(("✔ " if ok else "✖ ") + payload.title + (": " + payload.summary if ok else ": " + payload.error))
            if not self.ctx.runner.busy():
                self._busy(False, ("Oxirgi ish: " if ok else "Xato: ") + datetime.now().strftime("%H:%M"),
                           None if ok else T.RED)
            if not ok and payload.source == "manual":
                messagebox.showerror(APP_NAME, payload.error)
        elif event == "queue":
            self.queue_lbl.configure(text=f"Navbatda: {payload}" if payload else "")

    def _reset_counts(self):
        self.counts = {k: 0 for k in self.tiles}
        for t in self.tiles.values():
            t.set(0)

    def _bump(self, key):
        if key in self.counts:
            self.counts[key] += 1
            self.tiles[key].set(self.counts[key])

    def _insert(self, values, tag, important: bool):
        children = self.tree.get_children()
        if len(children) >= MAX_ROWS:
            self.tree.delete(children[-1])
        self.tree.insert("", 0 if important else "end", values=values, tags=(tag,))

    def _add_crm(self, r):
        self._bump({"yuklanadi": "yuklandi", "fayl yo'q": "xato"}.get(r.status, r.status))
        self._insert(("CRM", r.stanok, r.order_id, T.STATUS_LABELS.get(r.status, r.status), r.detail,
                      datetime.now().strftime("%H:%M:%S")), r.status, r.status not in ("bor", "o'tkazildi"))

    def _add_pp(self, r):
        self._bump({"diqqat": "xato", "mavjud": "o'tkazildi"}.get(r.status, r.status))
        files = f" — {r.files} fayl" if r.files else ""
        self._insert(("Stanok", r.stanok, r.order_id, PP_LABELS.get(r.status, r.status), r.detail + files,
                      datetime.now().strftime("%H:%M:%S")), f"pp_{r.status}", True)

    def _log(self, msg: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{datetime.now():%H:%M:%S}] {msg}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _busy(self, busy: bool, text: str, color=None):
        if busy:
            self.progress.configure(mode="indeterminate")
            self.progress.start()
        else:
            self.progress.stop()
            self.progress.configure(mode="determinate")
            self.progress.set(1)
        self.ctx.set_status(text, color or (T.AMBER if busy else None))

    def _open_order(self, _e):
        sel = self.tree.selection()
        if sel:
            oid = self.tree.item(sel[0], "values")[2]
            if str(oid).isdigit():
                webbrowser.open(f"https://crm.eman.uz/orders/view?id={oid}")

    def is_busy(self) -> bool:
        return self.ctx.runner.busy()
