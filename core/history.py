"""Tarix: CRM'dan yuklash, stanokka jo'natish va barcha amallar — yozish, filtrlash, Excel'ga eksport."""
import csv
from dataclasses import dataclass
from datetime import date, timedelta

from core.db import Database



@dataclass
class HistoryKind:
    table: str
    columns: list[tuple[str, str, int]]   # (ustun, sarlavha, kenglik)
    search_cols: tuple[str, ...]
    has_stanok: bool = True


KINDS = {
    "crm": HistoryKind("history_crm", [("n", "№", 50), ("ts", "Vaqt", 140), ("stanok", "Stanok", 120),
                                       ("order_id", "Buyurtma ID", 110), ("status", "Holat", 110), ("user", "Kim buyurdi", 110),
                                       ("source", "Qayerdan", 100), ("detail", "Fayl / tafsilot", 330)],
                       ("order_id", "detail", "user")),
    "pp": HistoryKind("history_pp", [("n", "№", 50), ("ts", "Vaqt", 140), ("stanok", "Stanok", 120),
                                     ("order_id", "Buyurtma ID", 110), ("status", "Holat", 110), ("user", "Kim buyurdi", 110),
                                     ("source", "Qayerdan", 100), ("files", "Fayllar", 65), ("seconds", "Soniya", 65),
                                     ("detail", "Tafsilot", 260)],
                      ("order_id", "detail", "user")),
    "audit": HistoryKind("audit", [("n", "№", 50), ("ts", "Vaqt", 140), ("user", "Foydalanuvchi", 110),
                                   ("source", "Qayerdan", 90), ("action", "Amal", 200), ("detail", "Tafsilot", 420)],
                         ("action", "detail", "user"), has_stanok=False),
}

SOURCE_LABELS = {"manual": "Qo'lda", "auto": "Avto", "bot": "Telegram bot", "system": "Tizim"}
STATUS_TITLES = {"yuklandi": "Yuklandi", "fayl yo'q": ".project yo'q", "xato": "Xato", "jo'natildi": "✔ Jo'natildi",
                 "diqqat": "Diqqat", "o'tkazildi": "O'tkazildi", "mavjud": "Stanokda bor", "bor": "Mavjud"}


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


def query(db: Database, kind: str, date_from: date | None = None, date_to: date | None = None, stanok: str = "",
          status: str = "", text: str = "", limit: int = 5000) -> list[dict]:
    """date_from/date_to — kalendardan tanlangan oraliq (ikkalasi ham kiradi); None — chegara yo'q."""
    k = KINDS[kind]
    where, params = [], []
    if date_from:
        where.append("ts >= ?")
        params.append(date_from.isoformat())
    if date_to:
        where.append("ts < ?")
        params.append((date_to + timedelta(days=1)).isoformat())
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
    rows = [dict(r) for r in db.query(sql, (*params, limit))]
    for i, r in enumerate(rows, 1):   # tartib raqami: eng yangisi — 1
        r["n"] = i
    return rows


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
    if column == "user" and not value:
        return "—"
    if column == "status":
        return STATUS_TITLES.get(value, value)
    if column == "seconds" and isinstance(value, float):
        return f"{value:.1f}"
    return str(value)


def today_summary(db: Database, day: date | None = None) -> list[dict]:
    """Kun bo'yicha har stanok: stanokka tashlangan va CRM'dan yuklangan UNIKAL buyurtmalar
    (bitta buyurtma qayta-qayta tashlansa ham bir marta sanaladi), xatolar va oxirgi tashlash vaqti."""
    d = (day or date.today()).isoformat()
    rows: dict[str, dict] = {}

    def row(stanok):
        return rows.setdefault(stanok, {"stanok": stanok, "sent": 0, "crm": 0, "errors": 0, "last": ""})

    for r in db.query("SELECT stanok, COUNT(DISTINCT order_id) n, MAX(ts) last FROM history_pp "
                      "WHERE substr(ts, 1, 10)=? AND status='jo''natildi' GROUP BY stanok", (d,)):
        row(r["stanok"]).update(sent=r["n"], last=r["last"][11:16])
    for r in db.query("SELECT stanok, COUNT(DISTINCT order_id) n FROM history_crm "
                      "WHERE substr(ts, 1, 10)=? AND status='yuklandi' GROUP BY stanok", (d,)):
        row(r["stanok"])["crm"] = r["n"]
    # xato: bugun xato bergan va keyin muvaffaqiyatli tashlanmagan buyurtmalar
    for r in db.query("SELECT stanok, COUNT(DISTINCT order_id) n FROM history_pp e WHERE substr(ts, 1, 10)=? "
                      "AND status IN ('xato', 'diqqat') AND NOT EXISTS (SELECT 1 FROM history_pp o WHERE "
                      "o.stanok=e.stanok AND o.order_id=e.order_id AND o.status='jo''natildi' AND substr(o.ts, 1, 10)=?) "
                      "GROUP BY stanok", (d, d)):
        row(r["stanok"])["errors"] = r["n"]
    return sorted(rows.values(), key=lambda x: (-x["sent"], x["stanok"]))
