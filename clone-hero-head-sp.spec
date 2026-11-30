# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec — modo onedir (recomendado para MediaPipe).
# Uso: pyinstaller clone-hero-head-sp.spec --noconfirm --clean
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "config" / "defaults.json"), "config"),
    (str(ROOT / "models"), "models"),
    (str(ROOT / "assets"), "assets"),
]
datas += collect_data_files("mediapipe")
binaries = collect_dynamic_libs("mediapipe")

icon_file = ROOT / "assets" / "icons" / "app.ico"

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        "pystray._win32",
        "pynput.keyboard._win32",
        "pynput.mouse._win32",
        "PIL._tkinter_finder",
    ],
    excludes=["pytest", "matplotlib", "scipy", "pandas", "torch", "tensorflow"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CloneHeroHeadStarPower",
    console=False,
    icon=str(icon_file) if icon_file.is_file() else None,
    disable_windowed_traceback=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="CloneHeroHeadStarPower")
