# -*- mode: python ; coding: utf-8 -*-
# Build: build_exe.bat  (or: py -m PyInstaller --noconfirm --clean Perfora.spec)
import importlib.util
import os
import re
from PyInstaller.utils.hooks import collect_all

ONEFILE = os.environ.get("PERFORA_ONEFILE") == "1"
VERSION = re.search(r'VERSION = "([^"]+)"', open("perfora/__init__.py", encoding="utf-8").read())[1]

datas = [("perfora/assets", "perfora/assets")]
binaries = []
hiddenimports = ["perfora.engines.rezka_season", "perfora.engines.search", "perfora.engines.sniff", "perfora.engines.foldericon", "perfora.engines.covers", "perfora.engines.browser", "perfora.engines.tidy", "perfora.engines.players", "perfora.engines.player", "requests"]

for package in ("playwright", "HdRezkaApi", "imageio_ffmpeg", "bs4", "yt_dlp"):
    if importlib.util.find_spec(package) is None:
        print(f"[Perfora] package {package} is not installed - skipped")
        continue
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden
hiddenimports += ["playwright.__main__", "yt_dlp.__main__"]

qt_excludes = ["PySide6." + name for name in (
    "QtWebEngineCore", "QtWebEngineWidgets", "QtWebEngineQuick", "QtWebChannel", "QtQml", "QtQuick",
    "QtQuick3D", "QtQuickWidgets", "Qt3DCore", "Qt3DRender", "Qt3DExtras", "QtCharts", "QtDataVisualization",
    "QtGraphs", "QtMultimedia", "QtMultimediaWidgets", "QtPdf", "QtPdfWidgets", "QtBluetooth", "QtPositioning",
    "QtLocation", "QtSensors", "QtSerialPort", "QtSql", "QtTest", "QtDesigner", "QtHelp", "QtOpenGL",
    "QtOpenGLWidgets", "QtSvgWidgets", "QtTextToSpeech", "QtRemoteObjects", "QtScxml", "QtNfc", "QtSpatialAudio")]

a = Analysis(
    ["Perfora.pyw"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "customtkinter", "matplotlib", "numpy", "pandas", "PyQt5", "PyQt6", "IPython"] + qt_excludes,
    noarchive=False,
)
# Trim Qt parts the app never uses (software OpenGL, QML/Quick, PDF, translations, extra plugins).
DROP = ("opengl32sw", "qt6quick", "qt6qml", "qt6pdf", "qt6virtualkeyboard", "qt6webengine", "qt6designer",
        "qt6charts", "qt63d", "qt6multimedia", "qt6shadertools", "qt6opengl", "qt6labs", "d3dcompiler",
        "/translations/", "\\translations\\", "/qml/", "\\qml\\", "qtvirtualkeyboard", "imageformats/qpdf",
        "imageformats\\qpdf", "platforms/qminimal", "platforms\\qminimal", "platforms/qoffscreen",
        "platforms\\qoffscreen", "platforms/qdirect2d", "platforms\\qdirect2d")


def keep(entry):
    name = (entry[0] + "|" + str(entry[1])).lower()
    return not any(part in name for part in DROP)


a.binaries = [entry for entry in a.binaries if keep(entry)]
a.datas = [entry for entry in a.datas if keep(entry)]

pyz = PYZ(a.pure)

# Default: a folder build (dist/Perfora-<version>-win64) for the installer. It starts in about a second,
# because nothing has to be unpacked; download workers start just as fast.
# PERFORA_ONEFILE=1 (build_exe.bat onefile): one portable exe that unpacks itself on every start.
if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="Perfora",
              icon="perfora/assets/perfora.ico", console=False, upx=False, version="version_info.txt",
              runtime_tmpdir=None)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Perfora",
              icon="perfora/assets/perfora.ico", console=False, upx=False, version="version_info.txt")
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=f"Perfora-{VERSION}-win64")
