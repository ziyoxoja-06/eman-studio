"""Tarjima: o'zbek (asosiy), rus, ingliz.

Matnlar kodda o'zbekcha yoziladi va `_()` orqali o'tkaziladi. Bazada (tarix) ham o'zbekcha saqlanadi —
ko'rsatishda tanlangan tilga o'giriladi, shuning uchun til almashtirilsa eski yozuvlar ham yangi tilda ko'rinadi.

O'zgaruvchan qismli matnlar uchun lug'atda andoza bo'ladi: "Navbatda: {}" → "В очереди: {}".
`_(f"Navbatda: {n}")` tayyor matnni andozaga solishtirib tarjima qiladi. Tarjimada o'rin almashsa "{0}", "{1}" ishlatiladi.
"""
import re
import threading

LANGS = {"uz": "O'zbekcha", "ru": "Русский", "en": "English"}
_IDX = {"ru": 0, "en": 1}
_state = threading.local()
_global = {"lang": "uz"}
_patterns: list[tuple[re.Pattern, str]] | None = None


def _data() -> dict:
    from core.i18n_data import TRANSLATIONS
    return TRANSLATIONS


def set_lang(lang: str) -> None:
    _global["lang"] = lang if lang in LANGS else "uz"


def get_lang() -> str:
    return _global["lang"]


def _compiled() -> list[tuple[re.Pattern, str]]:
    global _patterns
    if _patterns is None:
        pats = []
        for key in _data():
            if "{}" in key:
                rx = "^" + re.escape(key).replace(r"\{\}", "(.*?)") + "$"
                pats.append((re.compile(rx, re.S), key))
        # uzunroq (aniqroq) andozalar birinchi
        pats.sort(key=lambda p: -len(p[1]))
        _patterns = pats
    return _patterns


def tr(text, lang: str | None = None) -> str:
    """Matnni tilga o'giradi. Lug'atda yo'q bo'lsa — o'zbekcha qoladi."""
    if not isinstance(text, str) or not text:
        return text
    lang = lang or get_lang()
    if lang == "uz" or lang not in _IDX:
        return text
    data = _data()
    hit = data.get(text)
    if hit:
        return hit[_IDX[lang]]
    if "\n" in text:
        return "\n".join(tr(line, lang) for line in text.split("\n"))
    core = text.strip()
    if core != text:   # boshi/oxiridagi bo'sh joylar saqlanadi
        if not core:
            return text
        lead = text[:len(text) - len(text.lstrip())]
        trail = text[len(text.rstrip()):]
        return lead + tr(core, lang) + trail
    for rx, key in _compiled():
        m = rx.match(text)
        if m:
            target = data[key][_IDX[lang]]
            groups = [tr(g, lang) for g in m.groups()]
            try:
                return target.format(*groups)
            except (IndexError, KeyError, ValueError):
                return text
    return text


def _(text) -> str:
    return tr(text)
