"""Eman Studio — CRM'dan fayl yuklash va stanokka fayl jo'natish (bitta dastur).

Muallif: ziyoxoja-06. Barcha huquqlar himoyalangan.
"""
import socket
import sys
from tkinter import messagebox

from core.db import Database
from core.history import Audit
from core.migrate_old import import_autosync
from core.paths import APP_NAME
from core.settings import Settings
from core.stanoks import StanokRepo

SINGLE_INSTANCE_PORT = 47652   # bir vaqtda faqat bitta nusxa (navbat va bot ikkilanmasin)


def acquire_single_instance() -> socket.socket | None:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
        s.listen(1)
        return s
    except OSError:
        s.close()
        return None


def main() -> int:
    lock = acquire_single_instance()
    if lock is None:
        messagebox.showinfo(APP_NAME, f"{APP_NAME} allaqachon ochiq.")
        return 0
    db = Database()
    imported = import_autosync(Settings(db), StanokRepo(db))
    note = f"Eski Eman AutoSync sozlamalari ko'chirildi → \"{imported}\" stanogi" if imported else None
    if imported:
        Audit(db).log("Eski sozlamalar ko'chirildi", f"Eman AutoSync → \"{imported}\" stanogi", source="system")

    from ui.app import App  # tkinter oynasi bazadan keyin yuklanadi
    App(db, startup_note=note).mainloop()
    db.close()
    lock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
