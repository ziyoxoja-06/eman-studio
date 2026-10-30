"""Offline oylik litsenziya (Eman Studio, Eman AutoSync va GibLabPP bilan umumiy kodlar): barcha mijozlar uchun umumiy 8 xonali oylik kod (6 yil = 72 oy).

Admin ("Eman Kalit") kodlarni maxfiy master kalitdan chiqaradi:
    kod = HMAC-SHA256(master, "YYYY-MM") -> 8 ta raqam
Mijoz dasturida kodlarning o'zi emas, faqat 4 bosqichli hashlari saqlanadi (license_hashes.py):
    1) SHA3-256  2) PBKDF2-HMAC-SHA256  3) scrypt  4) kalitli BLAKE2b
Hashdan kodni qaytarib bo'lmaydi; 8 xonali kodni terib topish har urinishda ~0.5 soniya oladi
(bitta oy kodini topish uchun bir yadroda o'rtacha ~9 oy). Dasturda 5 ta xato urinishdan keyin
10 daqiqalik blok qo'yiladi.
"""
import base64
import calendar
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from datetime import date

LICENSE_MONTHS = 72   # 6 yil
CODE_DIGITS = 8
GRACE_DAYS = 3        # yangi oyning birinchi kunlarida kod kiritilmasa ham ishlab turadi
WARN_DAYS = 3         # oy tugashiga shuncha kun qolganda ogohlantiradi
_PEPPER = b"EmanAutoSync/license/v2"
_PBKDF2_ROUNDS = 300_000
_SCRYPT = dict(n=2 ** 15, r=8, p=1, dklen=32, maxmem=128 * 1024 * 1024)
# hash sozlamalari o'zgarsa shu ham o'zgaradi — eski license_hashes.py tanilmaydi
HASH_VERSION = f"v3-{_PBKDF2_ROUNDS}-{_SCRYPT['n']}"
MAX_FAILS = 5
LOCKOUT_SEC = 600


# ---------- Oylar ----------
def month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def month_add(month: str, n: int) -> str:
    y, m = map(int, month.split("-"))
    idx = y * 12 + (m - 1) + n
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def month_range(start: str, count: int = LICENSE_MONTHS) -> list[str]:
    return [month_add(start, i) for i in range(count)]


UZ_MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust",
             "Sentabr", "Oktabr", "Noyabr", "Dekabr"]


def month_title(month: str) -> str:
    y, m = map(int, month.split("-"))
    return f"{UZ_MONTHS[m - 1]} {y}"


# ---------- Kodlar ----------
def monthly_code(master: bytes, month: str) -> str:
    digest = hmac.new(master, f"code|{month}".encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(digest[:8], 'big') % 10 ** CODE_DIGITS:0{CODE_DIGITS}d}"


def format_code(code: str) -> str:
    return f"{code[:4]} {code[4:]}"


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code if ch.isdigit())


def hash_code(code: str, month: str, salt: bytes) -> bytes:
    """4 bosqichli hash. Har bosqich oldingisining natijasini oladi."""
    s1 = hashlib.sha3_256(f"{normalize_code(code)}|{month}".encode() + _PEPPER).digest()
    s2 = hashlib.pbkdf2_hmac("sha256", s1, salt, _PBKDF2_ROUNDS)
    s3 = hashlib.scrypt(s2, salt=salt[::-1] + month.encode(), **_SCRYPT)
    return hashlib.blake2b(s3, key=hashlib.sha256(_PEPPER + salt).digest(), digest_size=32,
                           person=month.encode()[:16]).digest()


def build_hash_table(master: bytes, start: str, count: int = LICENSE_MONTHS, progress=None) -> list[list[str]]:
    """Admin tomonda: [[oy, salt_b64, hash_b64], ...] — kodlarning o'zi ichida yo'q."""
    table = []
    for i, m in enumerate(month_range(start, count)):
        salt = secrets.token_bytes(16)
        h = hash_code(monthly_code(master, m), m, salt)
        table.append([m, base64.b64encode(salt).decode(), base64.b64encode(h).decode()])
        if progress:
            progress(i + 1, count)
    return table


def write_hash_module(table: list[list[str]], path: str) -> None:
    lines = ['"""Eman Kalit yozgan oylik kod hashlari (kodlarning o\'zi yo\'q). Tahrirlamang."""',
             f'VERSION = "{HASH_VERSION}"',
             "HASHES = ["]
    lines += [f'    ("{m}", "{s}", "{h}"),' for m, s, h in table]
    lines.append("]")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# ---------- Mijoz tomoni ----------
@dataclass
class LicenseStatus:
    state: str          # "active" | "grace" | "locked" | "no_license"
    message: str
    current_month: str
    active_until: str = ""   # oxirgi faollashtirilgan oy (YYYY-MM)
    days_left: int = 0
    warn: bool = False

    @property
    def allowed(self) -> bool:
        return self.state in ("active", "grace")


class LicenseManager:
    def __init__(self, data_dir: str, hashes: list | tuple | None, today=date.today,
                 version: str = HASH_VERSION, shared_paths: tuple[str, ...] = ()):
        """shared_paths — boshqa dasturlarning activation.json fayllari: ulardagi kodlar ham taniladi,
        bu yerda kiritilgan kod esa ularga ham yoziladi (bitta kod — hamma dasturda)."""
        self.today = today
        self.shared_paths = tuple(shared_paths)
        self.version_ok = version == HASH_VERSION
        self.data_dir = data_dir
        self.state_path = os.path.join(data_dir, "activation.json")
        self.table = {m: (base64.b64decode(s), base64.b64decode(h)) for m, s, h in (hashes or [])}
        self._verified: dict[tuple[str, str], bool] = {}  # og'ir hashni qayta hisoblamaslik uchun

    def _load(self) -> dict:
        return self._read(self.state_path)

    @staticmethod
    def _read(path: str) -> dict:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _all_codes(self, st: dict) -> dict:
        codes = {}
        for path in self.shared_paths:
            codes.update({k: str(v) for k, v in (self._read(path).get("codes") or {}).items()})
        codes.update(st.get("codes") or {})
        return codes

    def _mirror(self, month: str, code: str) -> None:
        for path in self.shared_paths:
            if not os.path.isdir(os.path.dirname(path)):
                continue   # u dastur bu kompyuterda o'rnatilmagan
            try:
                data = self._read(path)
                data.setdefault("codes", {})[month] = code
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=1)
                os.replace(tmp, path)
            except OSError:
                pass

    def _save(self, data: dict) -> None:
        os.makedirs(self.data_dir, exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, self.state_path)

    def _code_ok(self, month: str, code: str) -> bool:
        code = normalize_code(code)
        key = (month, code)
        if key not in self._verified:
            entry = self.table.get(month)
            if not entry or len(code) != CODE_DIGITS:
                return False
            salt, expected = entry
            self._verified[key] = hmac.compare_digest(hash_code(code, month, salt), expected)
        return self._verified[key]

    def activate(self, code: str) -> str:
        """Kodni joriy, keyingi va o'tgan oy uchun tekshiradi. Faollashgan oyni qaytaradi."""
        if not self.version_ok:
            raise ValueError("Kod hashlari eski versiyada yozilgan — dasturni yangilash kerak")
        st = self._load()
        wait = int(st.get("locked_until", 0) - time.time())
        if wait > 0:
            raise ValueError(f"Juda ko'p xato urinish. {wait // 60 + 1} daqiqadan so'ng qayta urinib ko'ring")
        cur = month_key(self.today())
        for m in (cur, month_add(cur, 1), month_add(cur, -1)):
            if self._code_ok(m, code):
                st.setdefault("codes", {})[m] = normalize_code(code)
                st["fails"] = 0
                self._save(st)
                self._mirror(m, normalize_code(code))
                return m
        st["fails"] = st.get("fails", 0) + 1
        if st["fails"] >= MAX_FAILS:
            st["fails"] = 0
            st["locked_until"] = time.time() + LOCKOUT_SEC
        self._save(st)
        raise ValueError("Kod noto'g'ri yoki bu oy uchun emas")

    def status(self) -> LicenseStatus:
        today = self.today()
        cur = month_key(today)
        if not self.table:
            return LicenseStatus("no_license", "Dasturga oylik kodlar joylanmagan", cur)
        if not self.version_ok:
            return LicenseStatus("no_license", "Kod hashlari eski versiyada — Eman Kalit'da qayta yozib, "
                                               "dasturni yangilang", cur)

        st = self._load()
        last_seen = st.get("last_seen", "")
        if last_seen and today.isoformat() < last_seen:
            return LicenseStatus("locked", "Kompyuter sanasi orqaga surilgan — to'g'ri sanani o'rnating", cur)
        if today.isoformat() != last_seen:
            st["last_seen"] = today.isoformat()
            self._save(st)

        # har bir tekshiruv ~0.5s, shuning uchun faqat kerakli 3 oy tekshiriladi (natija keshlanadi)
        codes = self._all_codes(st)
        nearby = (month_add(cur, -1), cur, month_add(cur, 1))
        activated = [m for m in nearby if m in codes and self._code_ok(m, codes[m])]
        until = activated[-1] if activated else ""
        nxt = month_add(cur, 1)
        # keyingi oy kodi kiritilgan bo'lsa (oldindan to'lov), joriy oy ham ochiq
        if cur in activated or nxt in activated:
            left = calendar.monthrange(today.year, today.month)[1] - today.day + 1
            if nxt in activated:
                return LicenseStatus("active", f"{month_title(nxt)} oxirigacha faol", cur, until, left)
            warn = left <= WARN_DAYS
            msg = f"{month_title(cur)} uchun faol."
            if warn:
                msg += f" {left} kundan so'ng to'lov kerak — {month_title(nxt)} kodini oling."
            return LicenseStatus("active", msg, cur, until, left, warn)
        if month_add(cur, -1) in activated and today.day <= GRACE_DAYS:
            left = GRACE_DAYS - today.day + 1
            return LicenseStatus("grace", f"{month_title(cur)} uchun to'lov qilinmagan! "
                                          f"{left} kundan so'ng dastur to'xtaydi.", cur, until, left, True)
        if cur not in self.table:
            return LicenseStatus("locked", "Kodlar muddati tugagan — dasturni yangilash kerak", cur, until)
        return LicenseStatus("locked", f"{month_title(cur)} uchun aktivatsiya kodi kiritilmagan", cur, until)
