# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

root = Path(SPECPATH).parent
a = Analysis(
    [str(root / "csu_auto_connect" / "main.py")],
    pathex=[str(root)],
    binaries=[], datas=[], hiddenimports=[], hookspath=[], hooksconfig={},
    runtime_hooks=[], excludes=[], noarchive=False,
)
# Qt 6.12 uses the Windows ICU API (unversioned exports). PyInstaller may
# resolve icuuc.dll from Git/Conda on PATH instead; those DLLs export versioned
# names and cause "DLL load failed while importing QtCore". Let Windows load
# its own system ICU DLL, as it does when running the source application.
a.binaries = [item for item in a.binaries if Path(item[0]).name.lower() != "icuuc.dll"]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name="csu_auto_connect",
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="csu_auto_connect")
