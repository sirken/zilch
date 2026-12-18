# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Zilch — Qt6 (PySide6) build (onedir, used for the AppImage)."""

a = Analysis(
    ["launcher.py"],
    pathex=["src"],
    datas=[("src/zilch/resources", "zilch/resources")],
    hiddenimports=["PySide6.QtSvg"],
    excludes=["wx", "tkinter", "zilch.wx_main"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="zilch",
    console=False,
    strip=True,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=True, upx=False, name="zilch-qt")
