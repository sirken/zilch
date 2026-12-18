# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Zilch — wxPython build (onedir, used for the AppImage)."""

a = Analysis(
    ["launcher_wx.py"],
    pathex=["src"],
    datas=[("src/zilch/resources", "zilch/resources")],
    hiddenimports=["wx"],
    excludes=["PySide6", "shiboken6", "tkinter", "zilch.main", "wx.html2", "wx.media", "wx.stc", "wx.xrc"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="zilch-wx",
    console=False,
    strip=True,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=True, upx=False, name="zilch-wx")
