# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for Concerto Standalone GUI Application."""

import os
import sys
from pathlib import Path

block_cipher = None

repo_root = Path(SPECPATH).resolve()

datas = [
    (str(repo_root / "configs"), "configs"),
]

binaries = []
if sys.platform == "win32":
    ffmpeg_root = repo_root / "third_party" / "ffmpeg" / "windows-x86_64"
    ffmpeg_bin = ffmpeg_root / "bin"
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        executable = ffmpeg_bin / name
        if not executable.is_file():
            raise SystemExit(f"FATAL: bundled FFmpeg executable not found: {executable}")
        binaries.append((str(executable), "ffmpeg"))
    for name in ("LICENSE", "README.txt", "NOTICE.txt", "SHA256SUMS.txt"):
        notice = ffmpeg_root / name
        if not notice.is_file():
            raise SystemExit(f"FATAL: bundled FFmpeg notice not found: {notice}")
        datas.append((str(notice), "licenses/ffmpeg"))

# MinGW emits libconcerto_core.dll; MSVC emits concerto_core.dll. Accept both
# and fail the build loudly instead of silently shipping the Python fallback.
native_bin = repo_root / "native" / "build" / "bin"
dll_names = ("libconcerto_core.dll", "concerto_core.dll",
             "libconcerto_core.so", "libconcerto_core.dylib")
dll_path = next((native_bin / n for n in dll_names if (native_bin / n).exists()), None)
if dll_path is None:
    raise SystemExit(
        f"FATAL: native DSP core not found in {native_bin} "
        f"(looked for {', '.join(dll_names)}).\n"
        "Build it first:\n"
        "  cmake -S native -B native/build -DCMAKE_BUILD_TYPE=Release\n"
        "  cmake --build native/build --config Release"
    )
binaries.append((str(dll_path), "."))
binaries.append((str(dll_path), "native/build/bin"))

hidden_imports = [
    "concerto",
    "concerto.cli",
    "concerto.native",
    "concerto.adaptive",
    "concerto.progress",
    "concerto.dsp.upmix",
    "concerto.dsp.correlation",
    "concerto.dsp.midside",
    "concerto.dsp.allpass",
    "concerto.dsp.rms",
    "concerto.audio.buffer",
    "concerto.audio.decode",
    "concerto.audio.encode",
    "concerto.audio.layouts",
    "concerto.audio.ffmpeg_io",
    "concerto.ai.separation",
    "concerto.ai.centre",
    "concerto.ai.harness",
    "concerto.validate.tests",
    "concerto.analysis.report",
    "concerto.gui",
    "concerto.gui.app",
    "concerto.gui.main_window",
    "concerto.gui.theme",
    "concerto.gui.workers",
    "concerto.gui.widgets",
    "concerto.gui.widgets.plots",
    "concerto.gui.widgets.speaker_layout",
    "concerto.gui.widgets.audio_player",
    "concerto.gui.widgets.log_viewer",
    "concerto.gui.tabs",
    "concerto.gui.tabs.render_tab",
    "concerto.gui.tabs.analysis_tab",
    "concerto.gui.tabs.validation_tab",
    "concerto.gui.tabs.benchmark_tab",
    "concerto.gui.tabs.ai_tab",
    "concerto.gui.tabs.routing_tab",
    "concerto.gui.tabs.config_tab",
    "concerto.gui.tabs.diagnostics_tab",
    "scipy",
    "scipy.signal",
    "scipy.special",
    "soundfile",
    "sounddevice",
    "pyqtgraph",
    "PySide6",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
]

a = Analysis(
    [str(repo_root / "run_gui.py")],
    pathex=[str(repo_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "IPython", "jupyter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

onefile_mode = os.environ.get("CONCERTO_ONEFILE", "1") == "1"

if onefile_mode:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.zipfiles,
        a.datas,
        [],
        name="concerto-gui",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,  # Windowed GUI application
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="concerto-gui",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="concerto-gui",
    )
