"""Tarix testlari: v1 → v2 migratsiya, amallar tarixi, filtrlar, Excel eksport.

Ishga tushirish:  python tests/test_history.py
"""
import os
import sqlite3
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import db as dbmod                 # noqa: E402
from core import history as H                # noqa: E402


def check(cond, msg):
    print(("  ✔ " if cond else "  ✖ ") + msg)
    if not cond:
        raise SystemExit(1)


def main():
    print("Migratsiya v1 → v2 (mavjud F1 bazasi)")
    path = os.path.join(TMP, "old.db")
    con = sqlite3.connect(path)
    con.executescript(dbmod._SCHEMA_V1 + "PRAGMA user_version=1;")
    con.execute("INSERT INTO stanoks(name) VALUES('Asosiy')")
    con.execute("INSERT INTO history_crm(stanok, order_id, status, detail) VALUES('Asosiy', '421242', 'yuklandi', 'a.project')")
    con.commit()
    con.close()
    db = dbmod.Database(path)
    check(db.query_one("PRAGMA user_version")[0] == dbmod.SCHEMA_VERSION, "versiya oxirgisiga ko'tarildi")
    check(db.query_one("SELECT name FROM stanoks")["name"] == "Asosiy", "eski stanoklar saqlandi")
    check(db.query_one("SELECT COUNT(*) FROM history_crm")[0] == 1, "eski CRM tarixi saqlandi")

    print("Amallar tarixi va filtrlar")
    audit = H.Audit(db)
    audit.log("Dastur ochildi", source="system")
    audit.log("Stanok qo'shildi", "Sverleniya | CRM → D:\\sv")
    audit.log("CRM'dan yuklash tugadi", "Sverleniya: yuklandi 2")
    db.execute("INSERT INTO history_crm(stanok, order_id, status, detail, source) VALUES('Sverleniya', '421300', 'xato', 'timeout', 'bot')")
    db.execute("INSERT INTO history_crm(ts, stanok, order_id, status) VALUES('2020-01-01 10:00:00', 'Asosiy', '100', 'yuklandi')")
    db.execute("INSERT INTO history_pp(stanok, order_id, status, files, seconds) VALUES('Sverleniya', '421242', 'Jo''natildi', 3, 12.34)")

    check(len(H.query(db, "audit", "Bugun")) == 3, "bugungi amallar: 3")
    check(len(H.query(db, "audit", "Bugun", text="Sverleniya")) == 2, "amallarda matn bo'yicha qidiruv")
    check(len(H.query(db, "audit", "Bugun", status="Dastur ochildi")) == 1, "amal turi bo'yicha filtr")
    check(len(H.query(db, "crm", "7 kun")) == 2 and len(H.query(db, "crm", "Hammasi")) == 3, "davr filtri (eski yozuv faqat 'Hammasi'da)")
    check([r["order_id"] for r in H.query(db, "crm", "Hammasi", stanok="Sverleniya")] == ["421300"], "stanok filtri")
    check([r["order_id"] for r in H.query(db, "crm", "Hammasi", text="4212")] == ["421242"], "ID qidiruvi")
    check(H.query(db, "crm", "Hammasi", status="xato")[0]["source"] == "bot", "holat filtri va manba")
    check(H.distinct(db, "audit", "action")[0] == "CRM'dan yuklash tugadi", "filtr ro'yxati (distinct)")

    print("Excel eksport")
    out = os.path.join(TMP, "pp.csv")
    H.export_csv(H.query(db, "pp", "Hammasi"), "pp", out)
    raw = open(out, "rb").read()
    text = raw.decode("utf-8-sig")
    check(raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM (Excel kirillni to'g'ri ochadi)")
    check(text.splitlines()[0].startswith("Vaqt;Stanok;Buyurtma ID") and ";12.3;" in text, "sarlavha, ';' va soniya formati")
    check(H.display("source", "bot") == "Telegram bot", "manba nomi o'zbekcha")
    print("TARIX TESTLARI O'TDI")


if __name__ == "__main__":
    main()
