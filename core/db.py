"""SQLite baza: sxema, migratsiyalar va oqimlar uchun xavfsiz kirish."""
import os
import sqlite3
import threading

from core.paths import DB_PATH

SCHEMA_VERSION = 5

_SCHEMA_V1 = """
CREATE TABLE settings(
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE stanoks(
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT NOT NULL UNIQUE COLLATE NOCASE,
    crm_compare_dir   TEXT NOT NULL DEFAULT '',
    crm_target_dir    TEXT NOT NULL DEFAULT '',
    crm_skip_statuses TEXT NOT NULL DEFAULT '[]',   -- JSON ro'yxat
    crm_only_services TEXT NOT NULL DEFAULT '[]',   -- JSON ro'yxat
    crm_name_mode     TEXT NOT NULL DEFAULT 'prefix',
    crm_id_subfolder  INTEGER NOT NULL DEFAULT 0,
    pp_machine        TEXT NOT NULL DEFAULT '',     -- GibLab postprotsessor stanok nomi
    pp_output_dir     TEXT NOT NULL DEFAULT '',
    overwrite         INTEGER NOT NULL DEFAULT 0,
    in_auto           INTEGER NOT NULL DEFAULT 1,
    active            INTEGER NOT NULL DEFAULT 1,
    sort              INTEGER NOT NULL DEFAULT 0,
    created           TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE users(
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    login       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name        TEXT NOT NULL DEFAULT '',
    role        TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'user')),
    pw_hash     TEXT NOT NULL,
    telegram_id INTEGER UNIQUE,
    active      INTEGER NOT NULL DEFAULT 1,
    created     TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE jobs(
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    kind      TEXT NOT NULL,              -- crm | pp | chain
    source    TEXT NOT NULL,              -- auto | manual | bot
    stanok_id INTEGER,
    order_id  TEXT,
    user_id   INTEGER,
    status    TEXT NOT NULL,              -- queued | running | done | error | waiting_user | cancelled
    detail    TEXT NOT NULL DEFAULT '',
    created   TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    started   TEXT,
    finished  TEXT
);
CREATE TABLE history_crm(
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    job_id   INTEGER,
    source   TEXT NOT NULL DEFAULT 'manual',
    stanok   TEXT NOT NULL,
    order_id TEXT NOT NULL,
    status   TEXT NOT NULL,
    detail   TEXT NOT NULL DEFAULT ''
);
CREATE TABLE history_pp(
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    job_id   INTEGER,
    source   TEXT NOT NULL DEFAULT 'manual',
    stanok   TEXT NOT NULL,
    order_id TEXT NOT NULL,
    status   TEXT NOT NULL,
    files    INTEGER,
    seconds  REAL,
    detail   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_history_crm_ts ON history_crm(ts);
CREATE INDEX ix_history_crm_order ON history_crm(order_id);
CREATE INDEX ix_history_pp_ts ON history_pp(ts);
CREATE INDEX ix_history_pp_order ON history_pp(order_id);
"""

# v2: barcha amallar tarixi (kim, qayerdan, nima qildi)
_SCHEMA_V2 = """
CREATE TABLE audit(
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    user   TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual',   -- manual | auto | bot | system
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_audit_ts ON audit(ts);
"""

# v3: CRM'dan yuklangan fayllarning to'liq yo'llari (zanjir ularni stanokka jo'natadi)
_SCHEMA_V3 = """
ALTER TABLE history_crm ADD COLUMN paths TEXT NOT NULL DEFAULT '';
CREATE INDEX ix_history_pp_stanok_order ON history_pp(stanok, order_id);
"""

# v4: tarixda buyruq bergan foydalanuvchi
_SCHEMA_V4 = """
ALTER TABLE history_crm ADD COLUMN user TEXT NOT NULL DEFAULT '';
ALTER TABLE history_pp ADD COLUMN user TEXT NOT NULL DEFAULT '';
"""

# v5: foydalanuvchining Telegram bot tili
_SCHEMA_V5 = """
ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT '';
"""

_MIGRATIONS = {1: _SCHEMA_V1, 2: _SCHEMA_V2, 3: _SCHEMA_V3, 4: _SCHEMA_V4, 5: _SCHEMA_V5}


class Database:
    """Bitta ulanish + qulf: UI, navbat ishchisi va bot oqimlari birga ishlatadi."""

    def __init__(self, path: str = DB_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._lock = threading.RLock()
        self._con = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self) -> None:
        with self._lock:
            current = self._con.execute("PRAGMA user_version").fetchone()[0]
            for version in range(current + 1, SCHEMA_VERSION + 1):
                self._con.executescript("BEGIN;" + _MIGRATIONS[version] + f"PRAGMA user_version={version};COMMIT;")

    def execute(self, sql: str, params=()) -> int:
        """O'zgartiruvchi so'rov; yangi qator id sini qaytaradi."""
        with self._lock:
            return self._con.execute(sql, params).lastrowid

    def query(self, sql: str, params=()) -> list[sqlite3.Row]:
        with self._lock:
            return self._con.execute(sql, params).fetchall()

    def query_one(self, sql: str, params=()) -> sqlite3.Row | None:
        with self._lock:
            return self._con.execute(sql, params).fetchone()

    def close(self) -> None:
        with self._lock:
            self._con.close()
