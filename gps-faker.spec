from PyInstaller.utils.hooks import collect_all, copy_metadata


datas = []
binaries = []
hiddenimports = []

for package in (
    "pymobiledevice3",
    "ipsw_parser",
    "pyimg4",
    "apple_compress",
    "pmd_pytcp",
    "pmd_net_proto",
    "pmd_net_addr",
    "pytun_pmd3",
    "sslpsk_pmd3",
    "qh3",
    "cryptography",
):
    package_datas, package_binaries, package_hiddenimports = collect_all(package)
    datas.extend(package_datas)
    datas.extend(copy_metadata(package))
    binaries.extend(package_binaries)
    hiddenimports.extend(package_hiddenimports)

a = Analysis(
    ["python/cli.py"],
    pathex=["python"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    strip=False,
    upx=False,
    console=True,
)
