"""F3 testlari: foydalanuvchilar/rollar, litsenziya (umumiy kodlar), litsenziyasiz navbat bloki.

Ishga tushirish:  python tests/test_f3.py
"""
import json
import os
import sys
import tempfile
import time
from datetime import date

TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import auth as A                                    # noqa: E402
from core import licensing as L                               # noqa: E402
from core.db import Database                                  # noqa: E402
from core.history import Audit                                # noqa: E402
from core.jobs import Job, JobRunner                          # noqa: E402
from core.settings import Settings                            # noqa: E402
from core.stanoks import Stanok, StanokRepo                   # noqa: E402


def check(cond, msg):
    print(("  ✔ " if cond else "  ✖ ") + msg)
    if not cond:
        raise SystemExit(1)


def raises(fn, text=""):
    try:
        fn()
    except A.AuthError as e:
        return text in str(e)
    return False


def test_auth(db):
    print("Foydalanuvchilar va rollar")
    users = A.Users(db)
    check(not users.owner_exists(), "boshida bosh admin yo'q (birinchi ishga tushirish oynasi)")
    check(raises(lambda: users.create("boss", "123", "owner"), "6 belgi"), "qisqa parol rad etildi")
    check(raises(lambda: users.create("bo ss", "parol123", "owner"), "Login"), "noto'g'ri login rad etildi")
    owner = users.create("boss", "parol123", "owner", "Ziyoxo'ja")
    check(users.owner_exists() and owner.role_title == "Bosh admin", "bosh admin yaratildi")
    check(raises(lambda: users.create("boss2", "parol123", "owner"), "allaqachon"), "ikkinchi bosh admin yaratib bo'lmaydi")
    check("pbkdf2$" in db.query_one("SELECT pw_hash FROM users")[0] and "parol123" not in db.query_one("SELECT pw_hash FROM users")[0],
          "parol ochiq saqlanmaydi (PBKDF2)")
    admin = users.create("admin1", "admin123", "admin", actor=owner)
    user = users.create("ali", "ali12345", "user", "Ali", actor=admin)
    check(raises(lambda: users.create("xx2", "parol123", "admin", actor=admin), "faqat bosh admin"), "admin boshqa admin yarata olmaydi")
    check(raises(lambda: users.create("xx3", "parol123", "user", actor=user), "faqat admin"), "oddiy foydalanuvchi user yarata olmaydi")
    check(raises(lambda: users.create("ALI", "parol123", actor=owner), "band"), "login katta-kichik harfsiz takrorlanmaydi")

    print("Kirish va parollar")
    check(users.authenticate("ali", "ali12345").id == user.id, "to'g'ri parol bilan kirish")
    for _ in range(A.MAX_LOGIN_FAILS):
        raises(lambda: users.authenticate("ali", "xato"))
    check(raises(lambda: users.authenticate("ali", "ali12345"), "Juda ko'p"), f"{A.MAX_LOGIN_FAILS} xatodan keyin vaqtincha blok")
    users._fails.clear()
    check(raises(lambda: users.change_password(user, "yangi123", user, "xato"), "Joriy parol"), "o'z parolini eski parolsiz o'zgartirib bo'lmaydi")
    users.change_password(user, "yangi123", user, "ali12345")
    check(users.authenticate("ali", "yangi123").id == user.id, "o'z parolini o'zgartirdi")
    users.change_password(user, "admin-qoydi", admin)
    check(users.authenticate("ali", "admin-qoydi").id == user.id, "admin foydalanuvchi parolini yangiladi")
    check(raises(lambda: users.change_password(owner, "buzaman1", admin), "Bosh admin"), "admin bosh admin parolini o'zgartira olmaydi")
    check(raises(lambda: users.change_password(admin, "buzaman1", user), "faqat admin"), "foydalanuvchi boshqaning parolini o'zgartira olmaydi")

    print("Bloklash, rol, Telegram")
    users.bind_telegram(user, 555)
    check(users.by_telegram(555).id == user.id, "Telegram ID bog'landi")
    users.set_active(user, False, admin)
    check(raises(lambda: users.authenticate("ali", "admin-qoydi"), "bloklangan"), "bloklangan foydalanuvchi kira olmaydi")
    check(users.by_telegram(555) is None, "bloklanganda Telegram bog'lanishi uzildi")
    check(raises(lambda: users.set_active(owner, False, owner), "O'zingizni"), "o'zini bloklay olmaydi")
    check(raises(lambda: users.set_role(user, "admin", admin), "faqat bosh admin"), "rolni faqat bosh admin o'zgartiradi")
    users.set_role(users.get(user.id), "admin", owner)
    check(users.get(user.id).is_admin, "bosh admin rolni o'zgartirdi")


def test_license():
    print("Litsenziya: umumiy kodlar (Eman AutoSync / GibLabPP bilan)")
    master = os.urandom(32)
    table = L.build_hash_table(master, "2026-10", count=3)
    code_oct = L.monthly_code(master, "2026-10")
    auto_dir, gib_dir = os.path.join(TMP, "EmanAutoSync"), os.path.join(TMP, "GibLabPP")
    os.makedirs(auto_dir)
    os.makedirs(gib_dir)
    shared = (os.path.join(auto_dir, "activation.json"), os.path.join(gib_dir, "activation.json"))
    with open(shared[1], "w") as f:
        json.dump({"codes": {"2026-10": code_oct}}, f)          # kod GibLabPP'da kiritilgan
    today = lambda: date(2026, 10, 30)
    lm = L.LicenseManager(os.path.join(TMP, "studio"), table, today=today, version=L.HASH_VERSION, shared_paths=shared)
    check(lm.status().allowed, "GibLabPP'da kiritilgan kod Eman Studio'da taniladi")
    lm2 = L.LicenseManager(os.path.join(TMP, "studio2"), table, today=today, version=L.HASH_VERSION,
                           shared_paths=(shared[0], os.path.join(TMP, "yoq", "activation.json")))
    check(not lm2.status().allowed, "kod bo'lmasa — bloklangan")
    lm2.activate(L.format_code(L.monthly_code(master, "2026-11")))
    saved = json.load(open(shared[0]))
    check(saved["codes"].get("2026-11") and lm2.status().allowed, "Studio'da kiritilgan kod Eman AutoSync'ga ham yozildi")
    check(not os.path.exists(os.path.join(TMP, "yoq")), "o'rnatilmagan dastur papkasi yaratilmadi")
    bad = L.LicenseManager(os.path.join(TMP, "s3"), table, today=today, version="")
    check(not bad.status().allowed and "eski versiya" in bad.status().message, "eski versiyadagi hash fayli taniladi")


def test_runner_blocked(db):
    print("Litsenziyasiz navbat")
    settings, repo = Settings(db), StanokRepo(db)
    st = repo.save(Stanok(name="S", crm_compare_dir=TMP, crm_target_dir=TMP))
    JobRunner.license_status = staticmethod(lambda: L.LicenseStatus("locked", "Oktabr 2026 uchun kod kiritilmagan", "2026-10"))
    runner = JobRunner(db, settings, repo, Audit(db), lambda e, p: None)
    job = Job("chain", source="auto", stanok_ids=[st.id])
    runner.submit(job)
    t = time.time()
    while runner.busy() and time.time() - t < 10:
        time.sleep(0.1)
    check(job.status == "error" and "Litsenziya faol emas" in job.error, "litsenziyasiz ish bajarilmadi (avto rejimda ham)")
    check(db.query_one("SELECT COUNT(*) FROM audit WHERE action LIKE '%xato bilan%'")[0] == 1, "amallar tarixiga yozildi")


def main():
    test_auth(Database(os.path.join(TMP, "a.db")))
    test_license()
    test_runner_blocked(Database(os.path.join(TMP, "r.db")))
    print("F3 TESTLARI O'TDI")


if __name__ == "__main__":
    main()
