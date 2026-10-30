"""Stanok profillari: nomi, CRM'dan yuklash va stanokka jo'natish sozlamalari."""
import json
import os
from dataclasses import dataclass, field, fields

from core.db import Database

DEFAULT_SKIP_STATUSES = ["Готово", "На складе", "Завершен", "Отменен"]
NAME_MODES = ("original", "prefix", "id")
# GibLab postprotsessoridagi ma'lum stanoklar (ro'yxatda tanlash uchun; boshqasini yozish ham mumkin)
KNOWN_MACHINES = ["EXCITECH", "CENTATEQ_310", "DRILLTEQ_HOMAG_H230"]


@dataclass
class Stanok:
    name: str
    crm_compare_dir: str = ""
    crm_target_dir: str = ""
    crm_skip_statuses: list[str] = field(default_factory=lambda: list(DEFAULT_SKIP_STATUSES))
    crm_only_services: list[str] = field(default_factory=list)
    crm_name_mode: str = "prefix"
    crm_id_subfolder: bool = False
    pp_machine: str = ""
    pp_output_dir: str = ""
    overwrite: bool = False
    in_auto: bool = True
    active: bool = True
    sort: int = 0
    id: int | None = None

    _JSON = ("crm_skip_statuses", "crm_only_services")
    _BOOL = ("crm_id_subfolder", "overwrite", "in_auto", "active")

    @classmethod
    def from_row(cls, row) -> "Stanok":
        data = {f.name: row[f.name] for f in fields(cls)}
        for k in cls._JSON:
            data[k] = json.loads(data[k] or "[]")
        for k in cls._BOOL:
            data[k] = bool(data[k])
        return cls(**data)

    def to_db(self) -> dict:
        data = {f.name: getattr(self, f.name) for f in fields(self) if f.name != "id"}
        for k in self._JSON:
            data[k] = json.dumps(data[k], ensure_ascii=False)
        for k in self._BOOL:
            data[k] = int(data[k])
        return data

    def validate(self, giblab_root: str = "") -> list[str]:
        """Saqlashdan oldingi tekshiruv; xatolar ro'yxati (bo'sh — hammasi joyida)."""
        errors = []
        if not self.name.strip():
            errors.append("Stanok nomini kiriting")
        if not self.crm_compare_dir.strip():
            errors.append("CRM: solishtiriladigan papkani ko'rsating")
        if not self.crm_target_dir.strip():
            errors.append("CRM: yuklanadigan papkani ko'rsating")
        if self.crm_name_mode not in NAME_MODES:
            errors.append("Fayl nomi rejimi noto'g'ri")
        if giblab_root and self.pp_machine and self.crm_target_dir and not is_inside(self.crm_target_dir, giblab_root):
            errors.append("Stanokka jo'natish uchun CRM yuklash papkasi GibLab loyihalar papkasi ichida bo'lishi kerak:\n"
                          f"{giblab_root}")
        return errors


def is_inside(path: str, root: str) -> bool:
    try:
        p, r = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(root))
        return os.path.commonpath([p, r]) == r
    except ValueError:  # boshqa disk
        return False


class StanokRepo:
    def __init__(self, db: Database):
        self.db = db

    def list(self, only_active: bool = False) -> list[Stanok]:
        sql = "SELECT * FROM stanoks" + (" WHERE active=1" if only_active else "") + " ORDER BY sort, name"
        return [Stanok.from_row(r) for r in self.db.query(sql)]

    def get(self, stanok_id: int) -> Stanok | None:
        row = self.db.query_one("SELECT * FROM stanoks WHERE id=?", (stanok_id,))
        return Stanok.from_row(row) if row else None

    def by_name(self, name: str) -> Stanok | None:
        row = self.db.query_one("SELECT * FROM stanoks WHERE name=?", (name,))
        return Stanok.from_row(row) if row else None

    def save(self, st: Stanok) -> Stanok:
        data = st.to_db()
        clash = self.by_name(st.name)
        if clash and clash.id != st.id:
            raise ValueError(f"\"{st.name}\" nomli stanok allaqachon bor")
        if st.id is None:
            cols = ", ".join(data)
            st.id = self.db.execute(f"INSERT INTO stanoks({cols}) VALUES({', '.join('?' * len(data))})",
                                    tuple(data.values()))
        else:
            sets = ", ".join(f"{k}=?" for k in data)
            self.db.execute(f"UPDATE stanoks SET {sets} WHERE id=?", (*data.values(), st.id))
        return st

    def delete(self, stanok_id: int) -> None:
        self.db.execute("DELETE FROM stanoks WHERE id=?", (stanok_id,))
