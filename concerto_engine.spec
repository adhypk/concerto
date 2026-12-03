# PyInstaller onedir build for the Tauri hybrid engine.
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

repo_root = Path(SPECPATH).resolve()
datas = [(str(repo_root / "configs"), "configs")]
binaries = []
hidden_imports = [
    "numpy.core.multiarray",  # NumPy 2.x compat shim, needed by torch.load's unpickler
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
    "torch",
    "torchaudio",
    "demucs",
    "demucs.pretrained",
    "demucs.apply",
]

# PyInstaller's PyTorch/torchaudio hooks collect their native runtime libraries.
# Keep only Demucs package data; its imported code is discovered from separation.py.
datas += collect_data_files("demucs")

ffmpeg_root = repo_root / "third_party" / "ffmpeg" / "windows-x86_64"
if __import__("sys").platform == "win32":
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        executable = ffmpeg_root / "bin" / name
        if not executable.is_file():
            raise SystemExit(f"FATAL: bundled FFmpeg executable not found: {executable}")
        binaries.append((str(executable), "ffmpeg"))
    for name in ("LICENSE", "README.txt", "NOTICE.txt", "SHA256SUMS.txt"):
        notice = ffmpeg_root / name
        if not notice.is_file():
            raise SystemExit(f"FATAL: FFmpeg notice not found: {notice}")
        datas.append((str(notice), "licenses/ffmpeg"))

native_bin = repo_root / "native" / "build" / "bin"
native_names = ("libconcerto_core.dll", "concerto_core.dll", "libconcerto_core.so", "libconcerto_core.dylib")
native_path = next((native_bin / name for name in native_names if (native_bin / name).is_file()), None)
if native_path is None:
    raise SystemExit("FATAL: Build the native Concerto core before packaging the engine")
binaries.append((str(native_path), "native/build/bin"))

analysis = Analysis(
    [str(repo_root / "concerto_engine.py")],
    pathex=[str(repo_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6", "shiboken6", "pyqtgraph", "sounddevice", "onnxruntime",
        "onnx", "onnxscript", "pytest", "IPython", "jupyter", "notebook",
        "matplotlib", "tkinter", "librosa", "numba", "llvmlite", "pyarrow",
        "PIL", "torch.onnx",
        "torch._dynamo", "torch._inductor", "torch.utils.tensorboard",
    ],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="concerto-engine",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.zipfiles,
    analysis.datas,
    strip=False,
    upx=False,
    name="concerto-engine",
)
