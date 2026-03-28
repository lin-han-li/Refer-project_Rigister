# -*- mode: python ; coding: utf-8 -*-

import json
from pathlib import Path

from PyInstaller.utils.hooks import collect_all


project_dir = Path(globals().get("SPECPATH", ".")).resolve()
package_json_path = project_dir / "package.json"
package_json = {}
if package_json_path.exists():
    package_json = json.loads(package_json_path.read_text(encoding="utf-8"))

desktop_release = package_json.get("desktopRelease", {})
executable_name = desktop_release.get("executableName", "NCS_Register")

datas, binaries, hiddenimports = collect_all("curl_cffi")

for filename in ("config.json", "zhuce5_cfmail_accounts.json"):
    filepath = project_dir / filename
    if filepath.exists():
        datas.append((str(filepath), "."))


a = Analysis(
    [str(project_dir / "ncs_register.py")],
    pathex=[str(project_dir)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=executable_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
