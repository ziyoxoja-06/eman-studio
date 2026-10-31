"""Stanoklar sahifasi: profillarni qo'shish, nusxalash, tahrirlash, o'chirish."""
from tkinter import messagebox

import customtkinter as ctk

from core.i18n import _
from core.paths import APP_NAME
from core.stanoks import KNOWN_MACHINES, Stanok
from modules.crm_yuklash.crm import ORDER_STATUSES, SERVICE_TYPES
from ui import theme as T

NAME_MODES = [
    ("original", "Asl nomi bilan", "WOODSHARK Эзоза - ПроектСУМ.project"),
    ("prefix", "Nomiga ID qo'shib", "421242_WOODSHARK Эзоза - ПроектСУМ.project"),
    ("id", "Faqat ID bilan", "421242.project"),
]


class StanoklarPage(ctk.CTkFrame):
    def __init__(self, master, ctx):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        self.current: Stanok | None = None
        # EmanStudioPro klonida stanoklar admin sozlagandek qoladi — faqat ko'rish
        self.readonly = bool(getattr(ctx, "stanoks_locked", False))

        left = T.Card(self, _("Stanoklar"), _("Har bir stanok — alohida papkalar va CRM filtri. Nomlari Telegram botda "
                                              "tugma bo'ladi."), wrap=300)
        left.configure(width=360)
        left.pack(side="left", fill="y", padx=(0, 16))
        left.pack_propagate(False)
        frame, self.tree = T.make_tree(left.body, [("name", _("Nomi"), 140), ("machine", _("GibLab stanok"), 170)], "name")
        frame.pack(fill="both", expand=True)
        self.tree.tag_configure("off", foreground=T.GRAY)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        btns = ctk.CTkFrame(left.body, fg_color="transparent")
        btns.pack(fill="x", pady=(10, 0))
        self.new_btn = T.primary_button(btns, "＋  " + _("Yangi stanok"), self.new)
        self.new_btn.pack(side="left", fill="x", expand=True)
        self.copy_btn = T.soft_button(btns, "⧉  " + _("Nusxa"), self.duplicate, width=100, height=40)
        self.copy_btn.pack(side="left", padx=(8, 0))

        right = ctk.CTkFrame(self, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)
        bar = ctk.CTkFrame(right, fg_color="transparent")
        bar.pack(side="bottom", fill="x", pady=(10, 0))
        self.save_btn = T.primary_button(bar, "💾  " + _("Saqlash"), self.save, width=180)
        self.save_btn.pack(side="left")
        self.del_btn = ctk.CTkButton(bar, text="🗑  " + _("O'chirish"), height=40, corner_radius=10, fg_color=T.SOFT,
                                     text_color=T.RED, hover_color=T.SOFT_HOVER, command=self.delete, width=140)
        self.del_btn.pack(side="left", padx=10)
        if self.readonly:
            for b in (self.save_btn, self.del_btn, self.new_btn, self.copy_btn):
                b.configure(state="disabled")
            ctk.CTkLabel(bar, text="🔒  " + _("Stanoklarni faqat admin o'zgartira oladi"), text_color=T.MUTED).pack(side="left", padx=10)
        self.form = ctk.CTkScrollableFrame(right, fg_color="transparent")
        self.form.pack(side="top", fill="both", expand=True)
        self._build_form()
        self.refresh()

    # ---------- forma ----------
    def _build_form(self):
        f = self.form
        c = T.Card(f, _("Umumiy"))
        c.pack(fill="x", pady=(0, 12))
        self.name_e = T.labeled_entry(c.body, _("Stanok nomi"), placeholder=_("masalan: Sverleniya"))
        row = ctk.CTkFrame(c.body, fg_color="transparent")
        row.pack(fill="x")
        self.active_v = ctk.BooleanVar(value=True)
        self.auto_v = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(row, text=_("Faol"), variable=self.active_v, fg_color=T.ACCENT).pack(side="left", padx=(0, 20))
        ctk.CTkCheckBox(row, text=_("Avtomatik rejimda ishtirok etadi"), variable=self.auto_v,
                        fg_color=T.ACCENT).pack(side="left")

        c = T.Card(f, "📥  " + _("CRM'dan fayl yuklash"),
                   _("Qaysi papka bilan solishtirilsin, yo'q buyurtmalar qayerga yuklansin va qaysi filtr bilan"))
        c.pack(fill="x", pady=(0, 12))
        self.compare_e = T.path_entry(c.body, _("Solishtiriladigan papka (ID papkalar)"))
        self.target_e = T.path_entry(c.body, _("Yuklanadigan papka (GibLab loyihalar papkasi ichida bo'lgani ma'qul)"))
        self.subfolder_v = ctk.BooleanVar()
        ctk.CTkCheckBox(c.body, text=_("Har bir ID uchun alohida papka ochish"), variable=self.subfolder_v,
                        fg_color=T.ACCENT).pack(anchor="w", pady=(0, 10))

        ctk.CTkLabel(c.body, text=_("Fayl nomi"), font=T.font(13, "bold"), anchor="w").pack(fill="x", pady=(4, 0))
        self.mode_v = ctk.StringVar(value="prefix")
        for value, title, example in NAME_MODES:
            r = ctk.CTkFrame(c.body, fg_color="transparent")
            r.pack(fill="x")
            ctk.CTkRadioButton(r, text=_(title), variable=self.mode_v, value=value, fg_color=T.ACCENT,
                               width=190).pack(side="left", pady=3)
            ctk.CTkLabel(r, text=example, text_color=T.MUTED, font=T.font(11, family="Consolas")).pack(side="left")

        cols = ctk.CTkFrame(c.body, fg_color="transparent")
        cols.pack(fill="x", pady=(12, 0))
        cols.grid_columnconfigure((0, 1), weight=1)
        st_box = ctk.CTkFrame(cols, fg_color="transparent")
        st_box.grid(row=0, column=0, sticky="nw")
        ctk.CTkLabel(st_box, text=_("Bu statuslar yuklanmaydi"), font=T.font(13, "bold"), anchor="w").pack(fill="x")
        self.status_vars = {}
        for s in ORDER_STATUSES:
            v = ctk.BooleanVar()
            ctk.CTkCheckBox(st_box, text=s, variable=v, fg_color=T.RED, hover_color=T.RED_HOVER,
                            checkbox_width=20, checkbox_height=20, font=T.font(12)).pack(anchor="w", pady=2)
            self.status_vars[s] = v
        sv_box = ctk.CTkFrame(cols, fg_color="transparent")
        sv_box.grid(row=0, column=1, sticky="nw")
        ctk.CTkLabel(sv_box, text=_("Faqat shu kategoriyalar (bo'sh — hammasi)"), font=T.font(13, "bold"),
                     anchor="w").pack(fill="x")
        self.service_vars = {}
        for s in SERVICE_TYPES:
            v = ctk.BooleanVar()
            ctk.CTkCheckBox(sv_box, text=s, variable=v, fg_color=T.GREEN, hover_color=T.GREEN_HOVER,
                            checkbox_width=20, checkbox_height=20, font=T.font(12)).pack(anchor="w", pady=2)
            self.service_vars[s] = v

        c = T.Card(f, "🛠  " + _("Stanokka fayl jo'natish"),
                   _("GibLab postprotsessorida tanlanadigan stanok va tayyor fayllar tushadigan papka"))
        c.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(c.body, text=_("GibLab stanok nomi (Постпроцессор → Станки)"), font=T.font(12), anchor="w").pack(fill="x")
        self.machine_cb = ctk.CTkComboBox(c.body, values=KNOWN_MACHINES, height=36, corner_radius=10)
        self.machine_cb.pack(fill="x", pady=(2, 8))
        self.output_e = T.path_entry(c.body, _("Natija papkasi (stanok papkasi, masalan \\\\kroy-chil\\EXITECH)"))
        self.overwrite_v = ctk.BooleanVar()
        ctk.CTkCheckBox(c.body, text=_("Mavjud fayllar ustidan yozish (avto/qo'lda; botda foydalanuvchidan so'raladi)"),
                        variable=self.overwrite_v, fg_color=T.ACCENT).pack(anchor="w")

    def _fill(self, st: Stanok):
        T.set_entry(self.name_e, st.name)
        self.active_v.set(st.active)
        self.auto_v.set(st.in_auto)
        T.set_entry(self.compare_e, st.crm_compare_dir)
        T.set_entry(self.target_e, st.crm_target_dir)
        self.subfolder_v.set(st.crm_id_subfolder)
        self.mode_v.set(st.crm_name_mode)
        for s, v in self.status_vars.items():
            v.set(s in st.crm_skip_statuses)
        for s, v in self.service_vars.items():
            v.set(s in st.crm_only_services)
        self.machine_cb.set(st.pp_machine)
        T.set_entry(self.output_e, st.pp_output_dir)
        self.overwrite_v.set(st.overwrite)
        if not self.readonly:
            self.del_btn.configure(state="normal" if st.id else "disabled")
            self.copy_btn.configure(state="normal" if st.id else "disabled")

    def _read(self) -> Stanok:
        base = self.current or Stanok(name="")
        return Stanok(
            id=base.id, sort=base.sort, name=self.name_e.get().strip(),
            active=self.active_v.get(), in_auto=self.auto_v.get(),
            crm_compare_dir=self.compare_e.get().strip(), crm_target_dir=self.target_e.get().strip(),
            crm_id_subfolder=self.subfolder_v.get(), crm_name_mode=self.mode_v.get(),
            crm_skip_statuses=[s for s, v in self.status_vars.items() if v.get()],
            crm_only_services=[s for s, v in self.service_vars.items() if v.get()],
            pp_machine=self.machine_cb.get().strip(), pp_output_dir=self.output_e.get().strip(),
            overwrite=self.overwrite_v.get(),
        )

    # ---------- amallar ----------
    def refresh(self, select_id: int | None = None):
        self.tree.delete(*self.tree.get_children())
        stanoks = self.ctx.stanoks.list()
        for st in stanoks:
            self.tree.insert("", "end", iid=str(st.id), values=(st.name, st.pp_machine or "—"),
                             tags=() if st.active else ("off",))
        target = select_id or (self.current.id if self.current and self.current.id else None)
        if target and self.tree.exists(str(target)):
            self.tree.selection_set(str(target))
        elif stanoks:
            self.tree.selection_set(str(stanoks[0].id))
        elif not self.readonly:
            self.new()

    def _on_select(self, _e=None):
        sel = self.tree.selection()
        if sel:
            self.current = self.ctx.stanoks.get(int(sel[0]))
            if self.current:
                self._fill(self.current)

    def new(self):
        self.tree.selection_remove(self.tree.selection())
        self.current = None
        self._fill(Stanok(name=""))
        self.name_e.focus_set()

    def duplicate(self):
        """Tanlangan stanokdan nusxa: barcha sozlamalar ko'chiriladi, nomi va papkasini o'zgartirasiz."""
        if not self.current:
            return
        st = self._read()
        st.id, st.name = None, f"{st.name} ({_('nusxa')})"
        self.tree.selection_remove(self.tree.selection())
        self.current = None
        self._fill(st)
        self.name_e.focus_set()
        self.ctx.toast("Nusxa tayyor — nomini o'zgartirib saqlang")

    def save(self):
        st = self._read()
        errors = st.validate(self.ctx.settings.get("giblab_projects_root"))
        if errors:
            messagebox.showwarning(APP_NAME, "\n".join(_(e) for e in errors))
            return
        is_new = st.id is None
        try:
            self.ctx.stanoks.save(st)
        except ValueError as e:
            messagebox.showwarning(APP_NAME, _(str(e)))
            return
        self.ctx.audit.log("Stanok qo'shildi" if is_new else "Stanok tahrirlandi",
                           f"{st.name} | CRM → {st.crm_target_dir} | kategoriya: {', '.join(st.crm_only_services) or 'hammasi'}"
                           f" | GibLab: {st.pp_machine or '—'} → {st.pp_output_dir or '—'}")
        self.current = st
        self.refresh(st.id)
        self.ctx.notify_stanoks_changed()
        self.ctx.toast(_(f"Saqlandi: {st.name}"))

    def delete(self):
        if not self.current or not self.current.id:
            return
        if messagebox.askyesno(APP_NAME, _(f"\"{self.current.name}\" stanogi o'chirilsinmi?")):
            self.ctx.stanoks.delete(self.current.id)
            self.ctx.audit.log("Stanok o'chirildi", self.current.name)
            self.current = None
            self.refresh()
            self.ctx.notify_stanoks_changed()
