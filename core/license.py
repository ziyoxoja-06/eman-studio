"""Eman Studio litsenziyasi: Eman Kalit oylik kodlari, eski dasturlar bilan umumiy aktivatsiya."""
import os

from core.licensing import LicenseManager, LicenseStatus
from core.paths import DATA_DIR

try:
    from license_hashes import HASHES  # Eman Kalit yozib beradi
except ImportError:
    HASHES = []
try:
    from license_hashes import VERSION as HASHES_VERSION
except ImportError:
    HASHES_VERSION = ""

_APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
SHARED = (os.path.join(_APPDATA, "EmanAutoSync", "activation.json"),
          os.path.join(_APPDATA, "GibLabPP", "activation.json"))

_manager: LicenseManager | None = None


def manager() -> LicenseManager:
    global _manager
    if _manager is None:
        _manager = LicenseManager(DATA_DIR, HASHES, version=HASHES_VERSION, shared_paths=SHARED)
    return _manager


def status() -> LicenseStatus:
    return manager().status()
