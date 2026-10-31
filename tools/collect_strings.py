"""Tarjima qilinishi kerak bo'lgan matnlarni koddan yig'adi (lug'atni to'ldirish va test uchun).

Yig'iladi:
  * `_("...")`, `_(f"...")`, `tr("...", ...)` dagi matnlar (f-string → andoza: {ifoda} → {});
  * botdagi `send(...)` / `show_menu(...)` ga beriladigan matnlar (send o'zi tarjima qiladi);
  * dvigatel va yadro xabarlari: natija tafsilotlari, jurnal, xato matnlari, amallar nomlari.
Ishga tushirish:  python tools/collect_strings.py  → ro'yxat chiqadi
"""
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_FILES = ["ui", "bot"]
CORE_FILES = ["core/jobs.py", "core/licensing.py", "core/auth.py", "core/stanoks.py", "core/history.py",
              "core/scheduler.py", "core/migrate_old.py", "core/paths.py",
              "modules/crm_yuklash/engine.py", "modules/crm_yuklash/crm.py",
              "modules/stanok_jonatish/engine.py", "modules/stanok_jonatish/izdeliya.py", "modules/stanok_jonatish/cdp.py",
              "ui/theme.py"]
# yadroda tarjima qilinadigan chaqiriqlar (birinchi matnli argumentlar)
CORE_CALLS = {"OrderResult", "PpResult", "LicenseStatus", "log", "AuthError", "ValueError", "RuntimeError",
              "PermissionError", "CrmError", "CdpError", "IzdeliyaError", "TelegramError", "notifier", "_emit"}
LETTER = re.compile(r"[A-Za-zА-Яа-яЎўҚқҒғҲҳ]")
SKIP = re.compile(r"^(#[0-9A-Fa-f]{3,8}|[a-z_]+|[A-Z_]+|https?://.*|.*\.(py|json|db|exe|bin|lic|project|csv|ico)|"
                  r"Segoe UI.*|Consolas|SELECT .*|INSERT .*|UPDATE .*|DELETE .*|CREATE .*|ALTER .*|%.*|\W*)$", re.S)


def template(node) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                out.append(str(v.value))
            else:
                out.append("{}")
        return "".join(out)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):   # "a" + "b" (yoki "\n" bilan)
        a, b = template(node.left), template(node.right)
        if a is not None and b is not None:
            return a + b
    return None


def wanted(s: str) -> bool:
    s = s.strip()
    return bool(s) and bool(LETTER.search(s)) and not SKIP.match(s) and len(s) > 1


def split_lines(s: str):
    for part in s.split("\n"):
        part = part.strip()
        if wanted(part):
            yield part


def collect() -> set[str]:
    found: set[str] = set()
    files = []
    for d in UI_FILES:
        for cur, _d, names in os.walk(os.path.join(ROOT, d)):
            files += [os.path.join(cur, n) for n in names if n.endswith(".py")]
    for rel in CORE_FILES:
        files.append(os.path.join(ROOT, rel))
    for path in sorted(set(files)):
        tree = ast.parse(open(path, encoding="utf-8").read())
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        is_bot = rel.startswith("bot/")
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func.id if isinstance(node.func, ast.Name) else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
            args = list(node.args) + [k.value for k in node.keywords if k.arg in ("text", "detail", "message", "title")]
            if fn in ("_", "tr"):
                args = node.args[:1]
            elif is_bot and fn in ("send", "show_menu", "log"):
                args = node.args[1:2] + [k.value for k in node.keywords if k.arg in ("text",)] if fn != "log" else node.args[:1]
            elif rel in CORE_FILES and fn in CORE_CALLS:
                pass
            elif fn == "log" and rel in CORE_FILES:
                pass
            else:
                continue
            for a in args:
                t = template(a)
                if t is None and isinstance(a, ast.IfExp):
                    for branch in (a.body, a.orelse):
                        tb = template(branch)
                        if tb:
                            found.update(split_lines(tb))
                    continue
                if t:
                    found.update(split_lines(t))
        # modul darajasidagi ro'yxat/lug'atlar: PAGES, STATUS_LABELS, KIND_TITLES, ROLES, NAME_MODES, BTN_* ...
        for node in tree.body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                names = [t.id for t in (node.targets if isinstance(node, ast.Assign) else [node.target]) if isinstance(t, ast.Name)]
                if any(n.isupper() or n in ("PAGES", "TABS") for n in names) and node.value is not None:
                    for sub in ast.walk(node.value):
                        if isinstance(sub, ast.Dict):
                            for v in sub.values:   # faqat qiymatlar (kalitlar — ichki kodlar)
                                t = template(v)
                                if t and " " in t.strip() or (t and t[:1].isupper() and wanted(t)):
                                    found.update(split_lines(t))
                        elif isinstance(sub, (ast.Tuple, ast.List)) and not any(isinstance(e, ast.Dict) for e in sub.elts):
                            for e in sub.elts:
                                t = template(e)
                                if t and (" " in t.strip() or t[:1].isupper()) and wanted(t):
                                    found.update(split_lines(t))
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for s in sorted(collect()):
        print(repr(s))
