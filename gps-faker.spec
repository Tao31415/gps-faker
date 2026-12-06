# PyInstaller onefile build for gps-faker.
#
# The application only needs a handful of pymobiledevice3 submodules, so we use an
# explicit hiddenimports list instead of collect_all("pymobiledevice3") (which used to
# pull in the whole CLI toolkit: Pillow, pydantic, IPython, FastAPI, ...).
# Packages with native/data payloads are still collected, with platform-only files
# (wintun DLLs) removed from non-Windows builds.

import sys
from importlib.util import find_spec

from PyInstaller.utils.hooks import collect_all, copy_metadata


WINDOWS = sys.platform == "win32"

NATIVE_PACKAGES = (
    "cryptography",
    "qh3",
    "pytun_pmd3",
    "sslpsk_pmd3",
    "ipsw_parser",
    "pyimg4",
    "pmd_pytcp",
    "pmd_net_proto",
    "pmd_net_addr",
    "apple_compress",
)

HIDDEN_IMPORTS = [
    "packaging.version",
    "pymobiledevice3.usbmux",
    "pymobiledevice3.exceptions",
    "pymobiledevice3.lockdown",
    "pymobiledevice3.services.simulate_location",
    "pymobiledevice3.remote.userspace_tunnel",
    "pymobiledevice3.services.dvt.instruments.dvt_provider",
    "pymobiledevice3.services.dvt.instruments.location_simulation",
]

# pygments / questionary / rich are imported at module scope by pymobiledevice3's
# service_connection and utils, so they must stay. The rest are only used by the
# upstream CLI / web-protocol code paths that this application never touches.
EXCLUDES = [
    "PIL",
    "pydantic",
    "pydantic_core",
    "fastapi",
    "uvicorn",
    "IPython",
    "typer",
    "tkinter",
    "pydoc",
    "pydoc_data",
    "pytest",
]


def is_windows_only(entry):
    # collect_all returns (dest, src) for datas but (src, dest) for binaries,
    # so inspect both halves.
    return any("wintun" in str(part).replace("\\", "/").lower() for part in entry[:2])


datas = [("config/gps.json", ".")]
datas.extend(copy_metadata("gps-faker"))  # for importlib.metadata.version at runtime
binaries = []
hiddenimports = list(HIDDEN_IMPORTS)

for package in NATIVE_PACKAGES:
    if find_spec(package) is None:
        continue
    package_datas, package_binaries, package_hiddenimports = collect_all(package)
    if not WINDOWS:
        package_datas = [entry for entry in package_datas if not is_windows_only(entry)]
        package_binaries = [entry for entry in package_binaries if not is_windows_only(entry)]
    datas.extend(package_datas)
    datas.extend(copy_metadata(package))
    binaries.extend(package_binaries)
    hiddenimports.extend(package_hiddenimports)

a = Analysis(
    ["src/gps_faker/cli.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="gps",
    debug=False,
    bootloader_ignore_signals=False,
    # Stripping PE DLLs on Windows corrupts python312.dll (LoadLibrary fails).
    strip=not WINDOWS,
    upx=False,
    console=True,
)
