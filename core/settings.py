"""Umumiy sozlamalar (kalit-qiymat, bazada)."""
import base64
import json

from core.db import Database

DEFAULTS = {
    "crm_username": "",
    "crm_password": "",       # base64 (ochiq matn emas)
    "crm_max_pages": 3,
    "giblab_url": "http://127.0.0.1:8081",
    "giblab_projects_root": r"D:\GibLabLocal\projects",
    "auto_interval_min": 0,   # 0 — avto rejim bir marta ishlaydi va o'chadi
    "pp_show_browser": False, # GibLab brauzer oynasini ko'rsatish (nosozlikni kuzatish uchun)
    "pp_timeout_sec": 90,     # bitta buyurtma uchun stanok papkasida fayl kutish vaqti
    "theme": "dark",
    "bot_token": "",          # base64 (ochiq matn emas)
    "bot_enabled": False,
}
SECRET_KEYS = ("crm_password", "bot_token")


class Settings:
    def __init__(self, db: Database):
        self.db = db

    def get(self, key: str):
        row = self.db.query_one("SELECT value FROM settings WHERE key=?", (key,))
        if row is None:
            return DEFAULTS.get(key)
        value = json.loads(row["value"])
        if key in SECRET_KEYS and value:
            try:
                return base64.b64decode(value).decode()
            except ValueError:
                return ""
        return value

    def set(self, key: str, value) -> None:
        if key in SECRET_KEYS:
            value = base64.b64encode(str(value).encode()).decode() if value else ""
        self.db.execute("INSERT INTO settings(key, value) VALUES(?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, json.dumps(value, ensure_ascii=False)))

    def update(self, values: dict) -> None:
        for k, v in values.items():
            self.set(k, v)
