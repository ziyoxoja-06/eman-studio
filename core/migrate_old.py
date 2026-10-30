"""Eski Eman AutoSync sozlamalarini birinchi ishga tushishda Eman Studio'ga ko'chirish."""
import base64
import json
import os

from core.paths import OLD_AUTOSYNC_DIR
from core.settings import Settings
from core.stanoks import Stanok, StanokRepo


def import_autosync(settings: Settings, repo: StanokRepo) -> str | None:
    """Bir marta ishlaydi. Ko'chirilgan stanok nomini qaytaradi (yoki None)."""
    if settings.get("migrated_autosync"):
        return None
    settings.set("migrated_autosync", True)
    try:
        with open(os.path.join(OLD_AUTOSYNC_DIR, "config.json"), encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        return None

    if old.get("username") and not settings.get("crm_username"):
        settings.set("crm_username", old["username"])
        if old.get("password"):
            try:
                settings.set("crm_password", base64.b64decode(old["password"]).decode())
            except ValueError:
                pass
    if old.get("max_pages"):
        settings.set("crm_max_pages", int(old["max_pages"]))
    if old.get("interval_min"):
        settings.set("auto_interval_min", int(old["interval_min"]))

    if repo.list() or not (old.get("compare_dir") or old.get("target_dir")):
        return None
    st = Stanok(
        name="Asosiy",
        crm_compare_dir=old.get("compare_dir", ""),
        crm_target_dir=old.get("target_dir", ""),
        crm_name_mode=old.get("name_mode", "prefix"),
        crm_id_subfolder=bool(old.get("id_subfolder", False)),
        crm_only_services=list(old.get("only_services", [])),
    )
    if "skip_statuses" in old:
        st.crm_skip_statuses = list(old["skip_statuses"])
    repo.save(st)
    return st.name
