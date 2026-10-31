"""GibLab .project faylidagi izdeliya (mahsulot) nomlarini tekshirish.

Stanok dasturlari izdeliya nomidagi bo'sh joy, nuqta, tire va boshqa belgilarda xato beradi,
shuning uchun nomda faqat harf, raqam va pastki chiziq (_) bo'lishi shart.
"""
import re
import xml.etree.ElementTree as ET

VALID_NAME = re.compile(r"^\w+$")   # \w — harf (lotin/kirill), raqam va _


class IzdeliyaError(Exception):
    pass


def product_names(path: str) -> list[str]:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as e:
        raise IzdeliyaError(f"Loyiha faylini o'qib bo'lmadi: {e}")
    return [g.get("name", "") for g in root.iter("good") if g.get("typeId") == "product"]


def invalid_names(path: str) -> list[str]:
    """Qoida buzilgan izdeliya nomlari (bo'sh ro'yxat — hammasi to'g'ri)."""
    return [n for n in product_names(path) if not VALID_NAME.match(n)]


def describe(bad: list[str]) -> str:
    shown = ", ".join(f"'{n}'" for n in bad[:5]) + (" …" if len(bad) > 5 else "")
    return f"Izdeliya nomi xato: {shown} — faqat harf, raqam va _ bo'lishi mumkin (bo'sh joy, nuqta, tire mumkin emas)"
