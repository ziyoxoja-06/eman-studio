"""Tarix: CRM'dan yuklash, stanokka jo'natish va barcha amallar — yozish, filtrlash, Excel'ga eksport."""
import csv
from dataclasses import dataclass
from datetime import date, timedelta

from core.db import Database

PERIODS = {"Bugun": 0, "7 kun": 7, "30 kun": 30, "Hammasi": None}


@dataclass
class HistoryKind:
    table: str
    columns: list[tuple[str, str, int]]   # (ustun, sarlavha, kenglik)
    search_cols: tuple[str, ...]
    has_stanok: bool = True


KINDS = {
    "crm": HistoryKind("history_crm", [("ts", "Vaqt", 150), ("stanok", "Stanok", 130), ("order_id", "Buyurtma ID", 100),
                                       ("status", "Holat", 100), ("source", "Kim/qayerdan", 100), ("detail", "Fayl / tafsilot", 380)],
                       ("order_id", "detail")),
    "pp": HistoryKind("history_pp", [("ts", "Vaqt", 150), ("stanok", "Stanok", 130), ("order_id", "Buyurtma ID", 100),
                                     ("status", "Holat", 100), ("files", "Fayllar", 70), ("seconds", "Soniya", 70),
                                     ("source", "Kim/qayerdan", 100), ("detail", "Tafsilot", 300)],
                      ("order_id", "detail")),
    "audit": HistoryKind("audit", [("ts", "Vaqt", 150), ("user", "Foydalanuvchi", 110), ("source", "Qayerdan", 90),
                                   ("action", "Amal", 200), ("detail", "Tafsilot", 440)],
                         ("action", "detail", "user"), has_stanok=False),
}

SOURCE_LABELS = {"manual": "Qo'lda", "auto": "Avto", "bot": "Telegram bot", "system": "Tizim"}


class Audit:
    """Barcha amallar tarixiga yozish. Hech qachon xato tashlamaydi — asosiy ishni to'xtatmasin."""

    def __init__(self, db: Database):
        self.db = db
        self.user = ""   # F3: kirgan foydalanuvchi

    def log(self, action: str, detail: str = "", source: str = "manual", user: str | None = None) -> None:
        try:
            self.db.execute("INSERT INTO audit(user, source, action, detail) VALUES(?, ?, ?, ?)",
                            (self.user if user is None else user, source, action, detail))
        except Exception:
            pass


def query(db: Database, kind: str, period: str = "7 kun", stanok: str = "", status: str = "",
          text: str = "", limit: int = 5000) -> list[dict]:
    k = KINDS[kind]
    where, params = [], []
    days = PERIODS.get(period)
    if days is not None:
        where.append("ts >= ?")
        params.append((date.today() - timedelta(days=days)).isoformat())
    if stanok and k.has_stanok:
        where.append("stanok = ?")
        params.append(stanok)
    if status:
        where.append(("action" if kind == "audit" else "status") + " = ?")
        params.append(status)
    if text:
        where.append("(" + " OR ".join(f"{c} LIKE ?" for c in k.search_cols) + ")")
        params.extend([f"%{text}%"] * len(k.search_cols))
    sql = f"SELECT * FROM {k.table}" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ?"
    return [dict(r) for r in db.query(sql, (*params, limit))]


def distinct(db: Database, kind: str, column: str) -> list[str]:
    return [r[0] for r in db.query(f"SELECT DISTINCT {column} FROM {KINDS[kind].table} ORDER BY {column}") if r[0]]


def export_csv(rows: list[dict], kind: str, path: str) -> None:
    """Excel to'g'ri ochishi uchun: UTF-8 BOM va ';' ajratgich."""
    cols = KINDS[kind].columns
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([title for _, title, _ in cols])
        for r in rows:
            w.writerow([display(c, r.get(c)) for c, _, _ in cols])


def display(column: str, value) -> str:
    if value is None:
        return ""
    if column == "source":
        return SOURCE_LABELS.get(value, value)
    if column == "seconds" and isinstance(value, float):
        return f"{value:.1f}"
    return str(value)
