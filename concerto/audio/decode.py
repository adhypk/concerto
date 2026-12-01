"""Decode stereo FLAC/WAV via libsndfile (soundfile), with an FFmpeg
fallback for formats libsndfile cannot read (Opus, MP3, M4A/AAC, WavPack...).

The original file is never modified; only decoded float32 PCM leaves this
module, together with complete source metadata. FFmpeg handles formats such
as M4A/AAC/MP4 when libsndfile cannot read them.
"""

from __future__ import annotations

import numpy as np
import soundfile as sf

from .buffer import SourceMetadata, StereoBuffer, measure
from .ffmpeg_io import ffmpeg_available, ffmpeg_decode_stereo


def _meta_from_ffmpeg(path: str, data: np.ndarray, sr: int, meta: dict) -> SourceMetadata:
    peak, rms = measure(data)
    return SourceMetadata(
        path=str(path),
        format=str(meta.get("format", "unknown")),
        subtype=str(meta.get("subtype", "unknown")),
        sample_rate=int(sr),
        frame_count=int(data.shape[0]),
        channels=2,
        peak=peak,
        rms=rms,
    )


def decode_stereo(path: str) -> tuple[StereoBuffer, SourceMetadata]:
    """Decode a stereo audio file to float32 PCM.

    FLAC/WAV/AIFF and other libsndfile formats decode natively; everything
    else (Opus, MP3, M4A/AAC, ...) falls back to FFmpeg. Sample rate is
    preserved verbatim — no resampling happens anywhere in the pipeline.
    For lossy sources the decoded rate is the source's decoder rate (Opus is
    always 48 kHz), which is preserved like any other rate.
    """
    try:
        info = sf.info(path)
    except (RuntimeError, OSError):
        info = None

    if info is not None:
        if info.channels != 2:
            raise ValueError(
                f"expected stereo input, got {info.channels} channels: {path}")
        data, sr = sf.read(path, dtype="float64", always_2d=True)
        left = np.ascontiguousarray(data[:, 0], dtype=np.float32)
        right = np.ascontiguousarray(data[:, 1], dtype=np.float32)
        peak, rms = measure(data)
        meta = SourceMetadata(
            path=str(path),
            format=info.format,
            subtype=info.subtype,
            sample_rate=int(sr),
            frame_count=int(info.frames),
            channels=int(info.channels),
            peak=peak,
            rms=rms,
        )
        return StereoBuffer(left, right, int(sr), int(info.frames)), meta

    # FFmpeg fallback for formats soundfile cannot open.
    if not ffmpeg_available():
        raise ValueError(
            f"unsupported or unreadable audio file: {path} "
            f"(libsndfile failed and ffmpeg is not available)")
    data, sr, fmeta = ffmpeg_decode_stereo(path)
    meta = _meta_from_ffmpeg(path, data, sr, fmeta)
    left = np.ascontiguousarray(data[:, 0], dtype=np.float32)
    right = np.ascontiguousarray(data[:, 1], dtype=np.float32)
    return StereoBuffer(left, right, int(sr), data.shape[0]), meta


class StereoStreamReader:
    """Chunked streaming decoder with O(chunk_size) memory footprint.

    Streams stereo float32 PCM block-by-block without loading the entire
    recording into RAM.
    """

    def __init__(self, path: str, chunk_size: int = 16384) -> None:
        self.path = str(path)
        self.chunk_size = int(chunk_size)
        self._sf: sf.SoundFile | None = None
        self._ffmpeg_proc = None
        self._ffmpeg_stderr = None
        self._is_ffmpeg = False

        try:
            info = sf.info(self.path)
        except (RuntimeError, OSError):
            info = None

        if info is not None:
            if info.channels != 2:
                raise ValueError(
                    f"expected stereo input, got {info.channels} channels: {self.path}")
            self.format = str(info.format)
            self.subtype = str(info.subtype)
            self.sample_rate = int(info.samplerate)
            self.frame_count = int(info.frames)
            self.channels = 2
            self._sf = sf.SoundFile(self.path, mode="r")
        else:
            if not ffmpeg_available():
                raise ValueError(
                    f"unsupported or unreadable audio file: {self.path} "
                    f"(libsndfile failed and ffmpeg is not available)")
            from .ffmpeg_io import probe
            meta = probe(self.path)
            streams = [s for s in meta.get("streams", []) if s.get("codec_type") == "audio"]
            if not streams:
                raise ValueError(f"no audio stream found: {self.path}")
            s = streams[0]
            self.sample_rate = int(s.get("sample_rate", 44100))
            dur = float(s.get("duration", 0.0)) or float(meta.get("format", {}).get("duration", 0.0))
            self.frame_count = int(dur * self.sample_rate)
            self.format = str(meta.get("format", {}).get("format_name", "ffmpeg"))
            self.subtype = str(s.get("codec_name", "unknown"))
            self.channels = 2
            self._is_ffmpeg = True
            self._start_ffmpeg()

    def _start_ffmpeg(self, start_frame: int = 0) -> None:
        import subprocess
        import tempfile
        from .ffmpeg_io import _bin

        self._stop_ffmpeg()
        cmd = [_bin("ffmpeg"), "-v", "error", "-i", self.path]
        if start_frame:
            # Output-side accurate seeking decodes and discards the pre-roll.
            cmd.extend(["-ss", f"{start_frame / self.sample_rate:.12f}"])
        cmd.extend([
            "-vn", "-ac", "2", "-ar", str(self.sample_rate),
            "-f", "f32le", "-c:a", "pcm_f32le", "-",
        ])
        stderr_file = tempfile.TemporaryFile()
        try:
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=stderr_file
            )
        except OSError as exc:
            stderr_file.close()
            raise RuntimeError(f"Could not start FFmpeg for {self.path}: {exc}") from exc
        self._ffmpeg_proc = proc
        self._ffmpeg_stderr = stderr_file

    def _finish_ffmpeg(self) -> tuple[int, str]:
        proc = self._ffmpeg_proc
        if proc is None:
            return 0, ""

        returncode = proc.wait()
        if proc.stdout is not None:
            proc.stdout.close()
        stderr_file = self._ffmpeg_stderr
        stderr_text = ""
        if stderr_file is not None:
            stderr_file.seek(0)
            stderr_text = stderr_file.read().decode("utf-8", errors="replace").strip()
            stderr_file.close()
        self._ffmpeg_proc = None
        self._ffmpeg_stderr = None
        return returncode, stderr_text

    def _stop_ffmpeg(self) -> None:
        proc = self._ffmpeg_proc
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
            finally:
                if proc.stdout is not None:
                    proc.stdout.close()
                self._ffmpeg_proc = None
        if self._ffmpeg_stderr is not None:
            self._ffmpeg_stderr.close()
            self._ffmpeg_stderr = None

    def blocks(self):
        """Yield (left_chunk, right_chunk) arrays of float32."""
        if self._sf is not None:
            for block in self._sf.blocks(blocksize=self.chunk_size, dtype="float32", always_2d=True):
                yield np.ascontiguousarray(block[:, 0]), np.ascontiguousarray(block[:, 1])
        else:
            proc = self._ffmpeg_proc
            if proc is None or proc.stdout is None:
                return
            bytes_per_frame = 2 * np.dtype(np.float32).itemsize
            pending = b""
            while True:
                buf = proc.stdout.read(self.chunk_size * bytes_per_frame)
                if not buf:
                    break
                buf = pending + buf
                complete_bytes = len(buf) - (len(buf) % bytes_per_frame)
                pending = buf[complete_bytes:]
                if complete_bytes:
                    arr = np.frombuffer(buf[:complete_bytes], dtype=np.float32).reshape(-1, 2)
                    yield np.ascontiguousarray(arr[:, 0]), np.ascontiguousarray(arr[:, 1])

            returncode, stderr = self._finish_ffmpeg()
            if pending:
                detail = f": {stderr}" if stderr else ""
                raise RuntimeError(
                    f"FFmpeg returned an incomplete stereo PCM frame for {self.path}{detail}"
                )
            if returncode != 0:
                detail = stderr or "no diagnostic output"
                raise RuntimeError(
                    f"FFmpeg stream decode failed (exit code {returncode}) "
                    f"for {self.path}: {detail}"
                )

    def seek(self, frame: int = 0) -> None:
        """Seek to the requested sample frame (default 0)."""
        frame = int(frame)
        if frame < 0:
            raise ValueError("frame must be non-negative")
        if self._sf is not None:
            self._sf.seek(frame)
        else:
            self._start_ffmpeg(start_frame=frame)

    def close(self) -> None:
        if self._sf is not None:
            self._sf.close()
            self._sf = None
        self._stop_ffmpeg()

    def __enter__(self) -> "StereoStreamReader":
        return self

    def __exit__(self, *args) -> None:
        self.close()


def open_stereo_stream(path: str, chunk_size: int = 16384) -> StereoStreamReader:
    """Open a streaming stereo reader for path."""
    return StereoStreamReader(path, chunk_size=chunk_size)


def read_stereo_preview(
    path: str, duration_s: float = 10.0
) -> tuple[np.ndarray, SourceMetadata]:
    """Read a short stereo preview without decoding the complete source.

    The streaming path also supports compressed formats handled by FFmpeg, so
    GUI metadata and waveform previews work for M4A/AAC as well as FLAC/WAV.
    Peak and RMS in the returned metadata describe the preview segment.
    """
    if duration_s <= 0:
        raise ValueError("preview duration must be positive")

    blocks: list[np.ndarray] = []
    with open_stereo_stream(path) as reader:
        sample_rate = reader.sample_rate
        frame_count = reader.frame_count
        source_format = reader.format
        source_subtype = reader.subtype
        max_frames = max(1, int(round(sample_rate * duration_s)))
        if frame_count > 0:
            max_frames = min(max_frames, frame_count)

        frames_read = 0
        for left, right in reader.blocks():
            take = min(len(left), max_frames - frames_read)
            if take > 0:
                blocks.append(np.column_stack((left[:take], right[:take])))
                frames_read += take
            if frames_read >= max_frames:
                break

    data = (
        np.concatenate(blocks, axis=0)
        if blocks
        else np.empty((0, 2), dtype=np.float32)
    )
    peak, rms = measure(data)
    metadata = SourceMetadata(
        path=str(path),
        format=source_format,
        subtype=source_subtype,
        sample_rate=int(sample_rate),
        frame_count=int(frame_count),
        channels=2,
        peak=peak,
        rms=rms,
    )
    return data, metadata
