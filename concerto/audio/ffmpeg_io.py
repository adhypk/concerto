"""FFmpeg fallback I/O for formats libsndfile cannot handle.

Opus, MP3, M4A/AAC, WavPack, ALAC etc. are decoded through the ffmpeg CLI
into float64 PCM. Metadata comes from ffprobe. On Windows, the packaged app
uses its bundled FFmpeg tools before searching PATH. The original is untouched.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

_WINDOWS_NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class FfmpegUnavailable(RuntimeError):
    pass


def _bundled_candidates(name: str):
    executable = f"{name}.exe" if os.name == "nt" else name

    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        root = Path(bundle_root)
        yield root / "ffmpeg" / executable
        yield root / executable

    if os.name == "nt":
        repo_root = Path(__file__).resolve().parents[2]
        yield repo_root / "third_party" / "ffmpeg" / "windows-x86_64" / "bin" / executable


def _bin(name: str) -> str:
    for candidate in _bundled_candidates(name):
        if candidate.is_file():
            return str(candidate)
    path = shutil.which(name)
    if path is None:
        raise FfmpegUnavailable(f"{name} not found in the FFmpeg bundle or on PATH")
    return path


def ffmpeg_available() -> bool:
    try:
        _bin("ffmpeg")
        _bin("ffprobe")
    except FfmpegUnavailable:
        return False
    return True


def probe(path: str) -> dict:
    """Return ffprobe stream metadata or raise a readable decoding error."""
    try:
        out = subprocess.run(
            [_bin("ffprobe"), "-v", "error", "-print_format", "json",
             "-show_streams", "-show_format", path],
            capture_output=True, text=True, check=True,
            creationflags=_WINDOWS_NO_CONSOLE,
        )
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip()
        raise RuntimeError(
            f"ffprobe failed (exit code {exc.returncode}) for {path}: "
            f"{detail or 'no diagnostic output'}"
        ) from exc
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ffprobe returned invalid metadata for {path}: {exc}") from exc


def ffmpeg_decode_stereo(path: str) -> tuple[np.ndarray, int, dict]:
    """Decode any ffmpeg-supported file to float64 stereo [frames x 2].

    Returns (data, sample_rate, metadata). Non-stereo sources are downmixed
    to stereo by ffmpeg's default pan (matching typical player behaviour);
    the source metadata records the original channel count.
    """
    info = probe(path)
    streams = [s for s in info.get("streams", [])
               if s.get("codec_type") == "audio"]
    if not streams:
        raise ValueError(f"no audio stream found: {path}")
    a = streams[0]
    src_sr = int(a["sample_rate"])
    src_channels = int(a["channels"])

    proc = subprocess.Popen(
        [_bin("ffmpeg"), "-v", "error", "-i", path,
         "-vn", "-ac", "2", "-ar", str(src_sr),
         "-f", "f64le", "-c:a", "pcm_f64le", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=_WINDOWS_NO_CONSOLE,
    )
    stdout_data, stderr_data = proc.communicate()
    if proc.returncode != 0:
        err_msg = stderr_data.decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"ffmpeg decode failed (exit code {proc.returncode}) for {path}: "
            f"{err_msg or 'no diagnostic output'}"
        )
    bytes_per_frame = 2 * np.dtype(np.float64).itemsize
    if len(stdout_data) % bytes_per_frame:
        raise RuntimeError(f"ffmpeg returned incomplete stereo PCM frames for {path}")
    data = np.frombuffer(stdout_data, dtype=np.float64).reshape(-1, 2)

    meta = {
        "format": a.get("codec_name", "unknown"),
        "subtype": f"{int(a.get('bits_per_raw_sample') or 0)}-bit"
        if a.get("bits_per_raw_sample") else a.get("profile", "lossy"),
        "sample_rate": src_sr,
        "channels": src_channels,
        "frame_count": int(a.get("duration_ts") or 0) or len(data),
        "duration_s": float(a.get("duration") or 0.0),
        "container": info.get("format", {}).get("format_name", "unknown"),
    }
    return data, src_sr, meta
