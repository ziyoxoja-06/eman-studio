"""3 til testlari: lug'at to'liqligi, andozalar, dinamik xabarlar tarjimasi.

Ishga tushirish:  python tests/test_i18n.py
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import i18n                                     # noqa: E402
from core.i18n import tr                                  # noqa: E402
from core.i18n_data import TRANSLATIONS                   # noqa: E402
from tools.collect_strings import collect                 # noqa: E402

# tarjimasi o'zi bilan bir xil bo'lishi mumkin bo'lgan nomlar
SAME_OK = {"CENTATEQ_310", "DRILLTEQ_HOMAG_H230", "EXCITECH", "GibLab", "Telegram", "Eman Studio", "CRM", "№",
           "🇬🇧 English", "🇷🇺 Русский", "🇺🇿 O'zbekcha"}
GENERIC = {k for k in TRANSLATIONS if not re.search(r"[A-Za-zА-Яа-я]", k.replace("{}", ""))}


def check(cond, msg):
    print(("  ✔ " if cond else "  ✖ ") + msg)
    if not cond:
        raise SystemExit(1)


def covered(s: str) -> bool:
    if s in TRANSLATIONS or s in SAME_OK:
        return True
    for rx, key in i18n._compiled():
        if key not in GENERIC and rx.match(s):
            return True
    return False


def main():
    print("Lug'at")
    bad_ph = [k for k, (ru, en) in TRANSLATIONS.items() if not (k.count("{}") == ru.count("{}") + ru.count("{0}") + ru.count("{1}") + ru.count("{2}")
                                                              == en.count("{}") + en.count("{0}") + en.count("{1}") + en.count("{2}"))]
    check(not bad_ph, f"andoza o'rinlari mos ({len(TRANSLATIONS)} ta yozuv)" + (f": {bad_ph[:5]}" if bad_ph else ""))
    strings = collect()
    missing = sorted(s for s in strings if not covered(s))
    check(not missing, f"koddagi {len(strings)} ta matn tarjima qilingan" + (f"\n    yo'q: {missing[:40]}" if missing else ""))

    print("Tarjima")
    check(tr("Boshqaruv", "ru") == "Управление" and tr("Boshqaruv", "en") == "Dashboard", "oddiy so'z")
    check(tr("Boshqaruv", "uz") == "Boshqaruv", "o'zbekcha o'zgarmaydi")
    check(tr("Navbatda: 3", "ru") == "В очереди: 3", "andoza bilan")
    check(tr("Oktabr 2026 uchun aktivatsiya kodi kiritilmagan", "en") == "No activation code entered for October 2026",
          "ichma-ich andoza (oy nomi ham o'girildi)")
    check(tr("Status: На складе", "en") == "Status: In stock", "CRM statusi inglizchaga")
    check(tr("421780.project — Izdeliya nomi xato: 'Pod TV' — faqat harf, raqam va _ bo'lishi mumkin (bo'sh joy, nuqta, tire mumkin emas)",
             "ru").startswith("421780.project — Неверное имя изделия: 'Pod TV'"), "fayl — tafsilot (tarixdagi yozuv)")
    check(tr("  ⬇ EXCITECH / 421242: 421242.project", "ru") == "  ⬇ EXCITECH / 421242: 421242.project", "bo'sh joylar saqlanadi")
    check(tr("EXCITECH: yuklandi 2, mavjud 14, fayl yo'q 1, o'tkazildi 33, xato 0 | x", "en").startswith("EXCITECH: downloaded 2"),
          "ish xulosasi")
    check(tr("Noma'lum matn", "ru") == "Noma'lum matn", "lug'atda yo'q matn o'zgarmaydi")
    check(tr("✅ Xush kelibsiz, Ali!", "ru") == "✅ Добро пожаловать, Ali!", "bot xabari")
    i18n.set_lang("en")
    check(i18n._("Sozlamalar") == "Settings", "global til: ingliz")
    i18n.set_lang("uz")
    print("TIL TESTLARI O'TDI")


if __name__ == "__main__":
    main()
