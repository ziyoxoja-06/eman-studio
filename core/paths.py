"""Dastur papkalari va ma'lumotlari.

Eman Studio — muallif: ziyoxoja-06. Barcha huquqlar himoyalangan.
"""
import os
import sys

APP_NAME = "Eman Studio"
APP_VERSION = "1.0.0"
AUTHOR = "ziyoxoja-06"   # mualliflik belgisi shu yerdan olinadi (oyna, exe xossalari)
COPYRIGHT = f"© 2026 {AUTHOR}. Barcha huquqlar himoyalangan."
_APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
DATA_DIR = os.path.join(_APPDATA, "EmanStudio")
DB_PATH = os.path.join(DATA_DIR, "eman_studio.db")
LOG_PATH = os.path.join(DATA_DIR, "eman_studio.log")
# eski dasturlar ma'lumotlari (birinchi ishga tushishda ko'chiriladi)
OLD_AUTOSYNC_DIR = os.path.join(_APPDATA, "EmanAutoSync")

BASE_DIR = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
