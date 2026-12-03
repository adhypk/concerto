#!/usr/bin/env python3
"""Build the onedir Python engine shipped inside Tauri distributions."""

from __future__ import annotations

import importlib
import json
from importlib.metadata import PackageNotFoundError, version
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIRED_MODULES = ("numpy", "scipy", "soundfile", "torch", "torchaudio", "demucs", "PyInstaller")
PINNED_VERSIONS = {
    "numpy": "2.5.4",
    "scipy": "1.18.1",
    "soundfile": "0.14.0",
    "torch": "2.15.0",
    "torchaudio": "2.11.1",
    "demucs": "4.1.0",
    "pyinstaller": "6.22.3",
}
REQUIRED_RUNTIME_FILES = (
    Path("_internal/torch/lib/torch_cpu.dll"),
    Path("_internal/torchaudio"),
    Path("_internal/demucs"),
    Path("_internal/ffmpeg/ffmpeg.exe"),
    Path("_internal/ffmpeg/ffprobe.exe"),
    Path("_internal/licenses/ffmpeg/LICENSE"),
    Path("_internal/native/build/bin/libconcerto_core.dll"),
)
EXCLUDED_PAYLOAD_PREFIXES = (
    "_internal/pyside6", "_internal/shiboken6", "_internal/pyqtgraph",
    "_internal/sounddevice", "_internal/onnxruntime", "_internal/onnx",
    "_internal/numba", "_internal/llvmlite", "_internal/llvmlite.libs",
    "_internal/pyarrow", "_internal/pyarrow.libs", "_internal/librosa",
)


def payload_report(engine_dir: Path) -> tuple[int, list[dict[str, int | str]]]:
    files = [path for path in engine_dir.rglob("*") if path.is_file()]
    total_bytes = sum(path.stat().st_size for path in files)
    largest = sorted(files, key=lambda path: path.stat().st_size, reverse=True)[:12]
    entries = [
        {
            "path": path.relative_to(engine_dir).as_posix(),
            "sizeBytes": path.stat().st_size,
        }
        for path in largest
    ]
    return total_bytes, entries


def validate_payload(engine_dir: Path) -> bool:
    missing = [path.as_posix() for path in REQUIRED_RUNTIME_FILES if not (engine_dir / path).exists()]
    if missing:
        print("Engine payload is missing required runtime files:")
        for path in missing:
            print(f"  - {path}")
        return False

    unexpected = sorted({
        path.relative_to(engine_dir).as_posix()
        for path in engine_dir.rglob("*")
        if any(
            path.relative_to(engine_dir).as_posix().lower() == prefix
            or path.relative_to(engine_dir).as_posix().lower().startswith(prefix + "/")
            for prefix in EXCLUDED_PAYLOAD_PREFIXES
        )
    })
    if unexpected:
        print("Engine payload contains modules excluded from the Tauri runtime: " + ", ".join(unexpected))
        return False
    return True


def format_mib(size_bytes: int) -> str:
    return f"{size_bytes / (1024 * 1024):.1f} MiB"


def check_prerequisites() -> bool:
    missing = []
    for module in REQUIRED_MODULES:
        try:
            importlib.import_module(module)
        except Exception as error:
            missing.append(f"{module} ({error})")
    if missing:
        print("Missing engine build dependencies:")
        for item in missing:
            print(f"  - {item}")
        print("Create the engine build environment from requirements-engine-build.txt.")
        return False

    version_errors = []
    for package, expected in PINNED_VERSIONS.items():
        try:
            actual = version(package).split("+", 1)[0]
        except PackageNotFoundError:
            version_errors.append(f"{package} is not installed")
            continue
        if actual != expected:
            version_errors.append(f"{package} {actual} found; build requires {expected}")
    if version_errors:
        print("Engine build environment does not match requirements-engine-build.txt:")
        for error in version_errors:
            print(f"  - {error}")
        return False

    try:
        import torch
        import torchaudio
        import demucs  # noqa: F401
        print(f"PyTorch {torch.__version__}; torchaudio {torchaudio.__version__}; HTDemucs package available.")
        if torch.version.cuda is not None:
            print("The baseline engine build uses CPU PyTorch. Use a separate GPU build environment for a GPU distribution.")
            return False
    except Exception as error:
        print(f"PyTorch/HTDemucs imports failed: {error}")
        return False

    if sys.platform == "win32":
        ffmpeg_dir = ROOT / "third_party" / "ffmpeg" / "windows-x86_64" / "bin"
        required = [ffmpeg_dir / "ffmpeg.exe", ffmpeg_dir / "ffprobe.exe"]
        missing_files = [path for path in required if not path.is_file()]
        if missing_files:
            print("Missing bundled FFmpeg files: " + ", ".join(str(path) for path in missing_files))
            return False
    return True


def build() -> bool:
    if sys.platform != "win32":
        print("The packaged Tauri engine currently targets Windows x64.")
        return False
    if not check_prerequisites():
        return False
    spec = ROOT / "concerto_engine.spec"
    result = subprocess.run(
        [sys.executable, "-m", "PyInstaller", str(spec), "--noconfirm", "--clean"],
        cwd=ROOT,
        check=False,
    )
    if result.returncode != 0:
        return False
    executable = ROOT / "dist" / "concerto-engine" / "concerto-engine.exe"
    if sys.platform == "win32" and not executable.is_file():
        print(f"Engine build did not produce {executable}")
        return False
    if executable.is_file():
        engine_dir = executable.parent
        if not validate_payload(engine_dir):
            return False
        import torch
        from importlib.metadata import version
        total_bytes, largest_files = payload_report(engine_dir)
        manifest = {
            "engine": "concerto-python-sidecar",
            "python": sys.version.split()[0],
            "packages": {name: version(name) for name in ("numpy", "scipy", "soundfile", "torch", "torchaudio", "demucs")},
            "ai": {"feature": "htdemucs", "runtime": "pytorch-cpu", "checkpoint": "download-on-first-use"},
            "codecs": {"ffmpeg_bundled": sys.platform == "win32"},
            "payload": {
                "fileCount": sum(1 for path in engine_dir.rglob("*") if path.is_file()),
                "installedBytes": total_bytes,
                "largestFiles": largest_files,
            },
        }
        (executable.parent / "engine-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"Engine folder: {engine_dir}")
        print(f"Installed engine payload: {format_mib(total_bytes)} across {manifest['payload']['fileCount']} files")
        print(f"Engine executable: {format_mib(executable.stat().st_size)}")
        print("Largest payload entries:")
        for entry in largest_files:
            print(f"  {format_mib(entry['sizeBytes']):>10}  {entry['path']}")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if build() else 1)
