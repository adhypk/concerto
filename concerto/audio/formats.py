"""Shared list of audio formats accepted by Concerto input workflows."""

from __future__ import annotations

from pathlib import Path


SUPPORTED_AUDIO_EXTENSIONS = (
    ".flac",
    ".wav",
    ".aiff",
    ".aif",
    ".mp3",
    ".ogg",
    ".opus",
    ".m4a",
    ".m4b",
    ".mp4",
    ".aac",
)

AUDIO_FILE_FILTER = "Audio Files (" + " ".join(
    f"*{extension}" for extension in SUPPORTED_AUDIO_EXTENSIONS
) + ");;All Files (*.*)"


def is_supported_audio_file(path: str | Path) -> bool:
    """Return whether a path has an input extension Concerto exposes in its UI."""
    return Path(path).suffix.lower() in SUPPORTED_AUDIO_EXTENSIONS
