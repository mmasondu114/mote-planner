# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for standalone MotePlanner.exe (Pure PySide6, Zero WebView)."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules, copy_metadata

expr_datas = []
_expr_root = Path("assets/avatars/expressions")
if _expr_root.is_dir():
    for _p in sorted(_expr_root.rglob("*")):
        if _p.is_file():
            _rel_dir = str(_p.parent).replace("\\", "/")
            expr_datas.append((str(_p).replace("\\", "/"), _rel_dir))

hidden_imports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.http.httptools_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "anyio._backends._asyncio",
    "multipart",
    "python_multipart",
] + collect_submodules("backend") + collect_submodules("desktop") + collect_submodules("sherpa_onnx")

excluded_modules = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DAnimation",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuick3D",
    "PySide6.QtQml",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtGraphs",
    "PySide6.QtSql",
    "PySide6.QtDesigner",
    "PySide6.QtUiTools",
    "PySide6.QtTest",
    "PySide6.QtBluetooth",
    "PySide6.QtLocation",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtVirtualKeyboard",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtDataVisualization",
    "PySide6.QtNetworkAuth",
    "PySide6.QtNfc",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtSpatialAudio",
    "PySide6.QtStateMachine",
    "PySide6.QtTextToSpeech",
    "PySide6.QtWebSockets",
    "PySide6.QtXml",
    "pytest",
    "tkinter",
]

a = Analysis(
    ["run_mote.py"],
    pathex=["."],
    binaries=collect_dynamic_libs("sherpa_onnx"),
    datas=[
        ("assets/mote-paper.ico", "assets"),
        ("assets/mote-paper.svg", "assets"),
        ("assets/mote.png", "assets"),
        ("assets/avatars/ai_deepseek.png", "assets/avatars"),
        ("assets/avatars/ai_claude.png", "assets/avatars"),
        ("assets/avatars/ai_chatgpt.png", "assets/avatars"),
        ("assets/avatars/ai_gemini.png", "assets/avatars"),
        ("assets/avatars/ai_grok.png", "assets/avatars"),
        ("assets/avatars/ai_kimi.png", "assets/avatars"),
        ("assets/avatars/ai_glm.png", "assets/avatars"),
        ("assets/avatars/ai_qwen.png", "assets/avatars"),
        ("assets/avatars/ai_doubao.png", "assets/avatars"),
        ("assets/avatars/ai_minimax.png", "assets/avatars"),
        ("assets/avatars/chibi/ai_deepseek.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_claude.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_chatgpt.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_gemini.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_grok.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_kimi.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_glm.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_qwen.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_doubao.png", "assets/avatars/chibi"),
        ("assets/avatars/chibi/ai_minimax.png", "assets/avatars/chibi"),
    ] + expr_datas + copy_metadata("webrtcvad-wheels"),
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excluded_modules,
    noarchive=False,
)

# Trim any residual Qt plugins/DLLs we don't use (e.g., WebEngine, Quick, Qml, Pdf)
blocked_prefixes = (
    "qt6webengine",
    "qt6quick",
    "qt6qml",
    "qt63d",
    "qt6multimedia",
    "qt6pdf",
    "qt6charts",
    "qt6graphs",
    "qt6designer",
    "qt6sql",
    "opengl32sw",
    "d3dcompiler",
)
a.binaries = [
    b for b in a.binaries
    if not any(b[0].replace("\\", "/").lower().split("/")[-1].startswith(p) for p in blocked_prefixes)
]
a.datas = [
    d for d in a.datas
    if not any(seg in d[0].replace("\\", "/").lower() for seg in ("qml", "qtwebengine", "translations"))
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MotePlanner",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/mote-paper.ico",
)
