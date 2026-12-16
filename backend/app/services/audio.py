"""Audio upload validation: real format (by content), size and duration.

The browser-declared Content-Type is not trusted; formats are identified by
magic bytes. Duration is measured with ffprobe when it is installed. Browser
WebM files usually carry no duration header, so we fall back to the last
packet timestamp. Without ffprobe the duration check is skipped and the
provider's own 30 s limit (mapped to the same friendly error) is the backstop.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import shutil
import tempfile
from dataclasses import dataclass
from typing import Any

from fastapi import UploadFile

from app.errors import AppError

logger = logging.getLogger("speakbloom.audio")

MIN_AUDIO_SECONDS = 0.5
FFPROBE_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class AudioFormat:
    name: str
    mime_type: str
    extension: str


WEBM = AudioFormat("webm", "audio/webm", "webm")
OGG = AudioFormat("ogg", "audio/ogg", "ogg")
WAV = AudioFormat("wav", "audio/wav", "wav")
FLAC = AudioFormat("flac", "audio/flac", "flac")
MP3 = AudioFormat("mp3", "audio/mpeg", "mp3")
AAC = AudioFormat("aac", "audio/aac", "aac")
MP4 = AudioFormat("mp4", "audio/mp4", "m4a")


@dataclass(frozen=True)
class ValidatedAudio:
    data: bytes
    format: AudioFormat
    duration_seconds: float | None

    @property
    def filename(self) -> str:
        return f"recording.{self.format.extension}"


def sniff_format(head: bytes) -> AudioFormat | None:
    """Identify an audio container from its first bytes."""
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return WEBM  # EBML header: WebM/Matroska (Chrome, Firefox, Edge MediaRecorder)
    if head.startswith(b"OggS"):
        return OGG
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return WAV
    if head.startswith(b"fLaC"):
        return FLAC
    if head[4:8] == b"ftyp":
        return MP4  # ISO BMFF: M4A/MP4 (Safari MediaRecorder)
    if head.startswith(b"ID3"):
        return MP3
    if len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        layer = (head[1] >> 1) & 0b11
        return AAC if layer == 0 else MP3  # ADTS uses layer 0; MPEG audio uses 1-3
    return None


async def read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while chunk := await upload.read(64 * 1024):
        total += len(chunk)
        if total > max_bytes:
            raise AppError(
                "payload_too_large",
                "That recording is too large. Please keep it under 30 seconds.",
                status_code=413,
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def validate_audio(
    upload: UploadFile, *, max_bytes: int, max_seconds: float
) -> ValidatedAudio:
    data = await read_limited(upload, max_bytes)
    if not data:
        raise AppError(
            "audio_empty",
            "The recording was empty. Please try recording again.",
            status_code=400,
        )

    audio_format = sniff_format(data[:16])
    if audio_format is None:
        raise AppError(
            "unsupported_media_type",
            "That file doesn't look like an audio recording. Please upload WebM, Ogg, WAV, "
            "MP3, M4A, AAC or FLAC audio.",
            status_code=415,
        )

    duration = await probe_duration(data, audio_format)
    if duration is not None:
        if duration < MIN_AUDIO_SECONDS:
            raise AppError(
                "audio_empty",
                "That recording was too short to hear anything. Please try again.",
                status_code=400,
            )
        if duration > max_seconds:
            raise AppError(
                "audio_too_long",
                f"That recording is {duration:.0f} seconds. Please keep it to "
                f"{max_seconds:.0f} seconds or less.",
                status_code=400,
            )
    return ValidatedAudio(data=data, format=audio_format, duration_seconds=duration)


async def probe_duration(data: bytes, audio_format: AudioFormat) -> float | None:
    """Duration in seconds, or None if ffprobe isn't installed.

    Raises ``audio_unreadable`` when ffprobe can't find a decodable audio stream.
    """
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        return None

    fd, path = tempfile.mkstemp(suffix=f".{audio_format.extension}", prefix="speakbloom-")
    try:
        await asyncio.to_thread(_write_and_close, fd, data)
        info = await _run_ffprobe(
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type",
            "-of",
            "json",
            path,
        )
        streams = info.get("streams", [])
        if not any(stream.get("codec_type") == "audio" for stream in streams):
            raise _unreadable()
        duration = _as_float(info.get("format", {}).get("duration"))
        if duration is None:
            duration = await _duration_from_packets(ffprobe, path)
        return duration
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)


def _write_and_close(fd: int, data: bytes) -> None:
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


async def _duration_from_packets(ffprobe: str, path: str) -> float | None:
    info = await _run_ffprobe(
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "packet=pts_time,duration_time",
        "-of",
        "json",
        path,
    )
    end = 0.0
    for packet in info.get("packets", []):
        pts = _as_float(packet.get("pts_time"))
        if pts is not None:
            end = max(end, pts + (_as_float(packet.get("duration_time")) or 0.0))
    return end if end > 0 else None


async def _run_ffprobe(*args: str) -> dict[str, Any]:
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), FFPROBE_TIMEOUT_SECONDS)
    except TimeoutError:
        process.kill()
        await process.wait()
        logger.warning("ffprobe timed out")
        raise _unreadable() from None
    if process.returncode != 0:
        raise _unreadable()
    try:
        parsed = json.loads(stdout or b"{}")
    except json.JSONDecodeError:
        raise _unreadable() from None
    return parsed if isinstance(parsed, dict) else {}


def _as_float(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _unreadable() -> AppError:
    return AppError(
        "audio_unreadable",
        "We couldn't read that audio file. It may be damaged. Please record again or try "
        "a different file.",
        status_code=400,
    )
