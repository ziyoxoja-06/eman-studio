"""Foydalanuvchilar, rollar va parollar (desktop va Telegram bot uchun umumiy akkauntlar).

Rollar:
  owner — bosh admin (birinchi ishga tushirishda yaratiladi, bitta)
  admin — foydalanuvchilarni qo'shadi/bloklaydi, parollarini yangilaydi, sozlamalarni o'zgartiradi
  user  — ishga tushirish va tarixni ko'rish
"""
import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass

from core.db import Database

ROLES = {"owner": "Bosh admin", "admin": "Admin", "user": "Foydalanuvchi"}
_ITER = 200_000
MAX_LOGIN_FAILS = 5
LOGIN_LOCK_SEC = 60
LOGIN_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return f"pbkdf2${_ITER}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, it, salt, dk = stored.split("$")
        if algo != "pbkdf2":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), dk)
    except (ValueError, TypeError):
        return False


def check_password_strength(password: str) -> str | None:
    if len(password) < 6:
        return "Parol kamida 6 belgidan iborat bo'lsin"
    return None


@dataclass
class User:
    id: int
    login: str
    name: str
    role: str
    telegram_id: int | None
    active: bool
    created: str

    @property
    def is_admin(self) -> bool:
        return self.role in ("owner", "admin")

    @property
    def role_title(self) -> str:
        return ROLES.get(self.role, self.role)

    @property
    def display(self) -> str:
        return self.name or self.login


class AuthError(Exception):
    pass


class Users:
    def __init__(self, db: Database):
        self.db = db
        self._fails: dict[str, tuple[int, float]] = {}   # login -> (xatolar, blok tugash vaqti)

    @staticmethod
    def _user(row) -> User:
        return User(row["id"], row["login"], row["name"], row["role"], row["telegram_id"], bool(row["active"]), row["created"])

    # ---------- o'qish ----------
    def list(self) -> list[User]:
        order = "CASE role WHEN 'owner' THEN 0 WHEN 'admin' THEN 1 ELSE 2 END, login"
        return [self._user(r) for r in self.db.query(f"SELECT * FROM users ORDER BY {order}")]

    def get(self, user_id: int) -> User | None:
        r = self.db.query_one("SELECT * FROM users WHERE id=?", (user_id,))
        return self._user(r) if r else None

    def by_login(self, login: str) -> User | None:
        r = self.db.query_one("SELECT * FROM users WHERE login=?", (login.strip(),))
        return self._user(r) if r else None

    def by_telegram(self, telegram_id: int) -> User | None:
        r = self.db.query_one("SELECT * FROM users WHERE telegram_id=? AND active=1", (telegram_id,))
        return self._user(r) if r else None

    def owner_exists(self) -> bool:
        return self.db.query_one("SELECT 1 FROM users WHERE role='owner'") is not None

    # ---------- kirish ----------
    def authenticate(self, login: str, password: str, alternatives: tuple[str, ...] = ()) -> User:
        key = login.strip().lower()
        fails, until = self._fails.get(key, (0, 0.0))
        if until > time.time():
            raise AuthError(f"Juda ko'p xato urinish. {int(until - time.time()) + 1} soniyadan so'ng qayta urinib ko'ring")
        row = self.db.query_one("SELECT * FROM users WHERE login=?", (login.strip(),))
        if not row or not any(verify_password(p, row["pw_hash"]) for p in (password, *alternatives)):
            fails += 1
            self._fails[key] = (0, time.time() + LOGIN_LOCK_SEC) if fails >= MAX_LOGIN_FAILS else (fails, 0.0)
            raise AuthError("Login yoki parol noto'g'ri")
        if not row["active"]:
            raise AuthError("Akkaunt bloklangan — adminga murojaat qiling")
        self._fails.pop(key, None)
        return self._user(row)

    # ---------- o'zgartirish ----------
    def create(self, login: str, password: str, role: str = "user", name: str = "", actor: User | None = None) -> User:
        login = login.strip()
        if not LOGIN_RE.match(login):
            raise AuthError("Login 3–32 ta lotin harf, raqam, _ . - belgilaridan iborat bo'lsin")
        if role not in ROLES:
            raise AuthError("Noto'g'ri rol")
        if role == "owner" and self.owner_exists():
            raise AuthError("Bosh admin allaqachon bor")
        if actor is not None:
            self._require_admin(actor)
            if role == "admin" and actor.role != "owner":
                raise AuthError("Admin yaratishni faqat bosh admin qila oladi")
        weak = check_password_strength(password)
        if weak:
            raise AuthError(weak)
        if self.by_login(login):
            raise AuthError(f"\"{login}\" logini band")
        uid = self.db.execute("INSERT INTO users(login, name, role, pw_hash) VALUES(?, ?, ?, ?)",
                              (login, name.strip(), role, hash_password(password)))
        return self.get(uid)

    def change_password(self, target: User, new_password: str, actor: User, old_password: str | None = None) -> None:
        """O'z parolini — eski parol bilan; boshqaning parolini — faqat admin (admin bosh adminnikini emas)."""
        weak = check_password_strength(new_password)
        if weak:
            raise AuthError(weak)
        if target.id == actor.id:
            row = self.db.query_one("SELECT pw_hash FROM users WHERE id=?", (actor.id,))
            if old_password is None or not verify_password(old_password, row["pw_hash"]):
                raise AuthError("Joriy parol noto'g'ri")
        else:
            self._require_can_manage(actor, target)
        self.db.execute("UPDATE users SET pw_hash=? WHERE id=?", (hash_password(new_password), target.id))

    def set_active(self, target: User, active: bool, actor: User) -> None:
        self._require_can_manage(actor, target)
        if target.id == actor.id:
            raise AuthError("O'zingizni bloklay olmaysiz")
        self.db.execute("UPDATE users SET active=? WHERE id=?", (int(active), target.id))
        if not active:
            self.db.execute("UPDATE users SET telegram_id=NULL WHERE id=?", (target.id,))

    def set_role(self, target: User, role: str, actor: User) -> None:
        if actor.role != "owner":
            raise AuthError("Rolni faqat bosh admin o'zgartira oladi")
        if target.role == "owner" or role not in ("admin", "user"):
            raise AuthError("Bosh admin rolini o'zgartirib bo'lmaydi")
        self.db.execute("UPDATE users SET role=? WHERE id=?", (role, target.id))

    def bind_telegram(self, user: User, telegram_id: int | None) -> None:
        if telegram_id is not None:
            self.db.execute("UPDATE users SET telegram_id=NULL WHERE telegram_id=?", (telegram_id,))
        self.db.execute("UPDATE users SET telegram_id=? WHERE id=?", (telegram_id, user.id))

    # ---------- huquqlar ----------
    @staticmethod
    def _require_admin(actor: User) -> None:
        if not actor.is_admin:
            raise AuthError("Bu amal faqat admin uchun")

    def _require_can_manage(self, actor: User, target: User) -> None:
        self._require_admin(actor)
        if target.role == "owner" and actor.role != "owner":
            raise AuthError("Bosh admin akkauntini faqat o'zi boshqaradi")
        if target.role == "admin" and actor.role != "owner" and target.id != actor.id:
            raise AuthError("Boshqa adminni faqat bosh admin boshqaradi")
