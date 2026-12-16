"""Audio validation: format sniffing, size, duration, unreadable files, temp cleanup."""

from __future__ import annotations

import asyncio
import glob
import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from fastapi import UploadFile

from app.errors import AppError
from app.services import audio as audio_module
from app.services.audio import sniff_format, validate_audio

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)


def make_audio(tmp_path: Path, seconds: float, suffix: str, *extra: str) -> bytes:
    out = tmp_path / f"tone{suffix}"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:sample_rate=16000",
            "-t",
            str(seconds),
            *extra,
            str(out),
        ],
        check=True,
    )
    return out.read_bytes()


def upload(data: bytes, name: str = "x", content_type: str = "audio/webm") -> UploadFile:
    return UploadFile(io.BytesIO(data), filename=name, headers={"content-type": content_type})


def validate(data: bytes, max_bytes: int = 10_000_000, max_seconds: float = 30.0):  # type: ignore[no-untyped-def]
    return asyncio.run(validate_audio(upload(data), max_bytes=max_bytes, max_seconds=max_seconds))


def leftover_temp_files() -> list[str]:
    return glob.glob(os.path.join(tempfile.gettempdir(), "speakbloom-*"))


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        (b"\x1a\x45\xdf\xa3" + b"\0" * 12, "webm"),
        (b"OggS" + b"\0" * 12, "ogg"),
        (b"RIFF\0\0\0\0WAVEfmt ", "wav"),
        (b"fLaC" + b"\0" * 12, "flac"),
        (b"\0\0\0\x20ftypM4A " + b"\0" * 4, "mp4"),
        (b"ID3\x04" + b"\0" * 12, "mp3"),
        (b"\xff\xfb\x90\x00" + b"\0" * 12, "mp3"),
        (b"\xff\xf1\x50\x80" + b"\0" * 12, "aac"),
    ],
)
def test_sniffs_audio_containers_by_content(head: bytes, expected: str) -> None:
    detected = sniff_format(head)
    assert detected is not None and detected.name == expected


@pytest.mark.parametrize("head", [b"", b"hello world, not audio", b"\x89PNG\r\n\x1a\n" + b"\0" * 8])
def test_rejects_non_audio_content(head: bytes) -> None:
    assert sniff_format(head) is None


def test_empty_recording_is_rejected() -> None:
    with pytest.raises(AppError) as exc:
        validate(b"")
    assert exc.value.code == "audio_empty" and exc.value.status_code == 400


def test_non_audio_upload_is_rejected_even_if_labelled_audio() -> None:
    with pytest.raises(AppError) as exc:
        validate(b"<html>definitely not audio</html>")
    assert exc.value.code == "unsupported_media_type" and exc.value.status_code == 415


def test_oversized_upload_is_rejected_while_reading() -> None:
    with pytest.raises(AppError) as exc:
        validate(b"OggS" + b"\0" * 5000, max_bytes=1000)
    assert exc.value.code == "payload_too_large" and exc.value.status_code == 413


@needs_ffmpeg
def test_measures_duration_of_real_audio(tmp_path: Path) -> None:
    result = validate(make_audio(tmp_path, 2.0, ".webm", "-c:a", "libopus"))
    assert result.format.name == "webm"
    assert result.filename == "recording.webm"
    assert result.duration_seconds == pytest.approx(2.0, abs=0.1)
    assert not leftover_temp_files()


@needs_ffmpeg
def test_rejects_recordings_over_the_limit(tmp_path: Path) -> None:
    with pytest.raises(AppError) as exc:
        validate(make_audio(tmp_path, 31.0, ".wav"), max_seconds=30.0)
    assert exc.value.code == "audio_too_long"
    assert not leftover_temp_files()


@needs_ffmpeg
def test_rejects_recordings_too_short_to_contain_speech(tmp_path: Path) -> None:
    with pytest.raises(AppError) as exc:
        validate(make_audio(tmp_path, 0.2, ".wav"))
    assert exc.value.code == "audio_empty"


@needs_ffmpeg
def test_corrupt_file_with_valid_magic_bytes_is_unreadable() -> None:
    with pytest.raises(AppError) as exc:
        validate(b"\x1a\x45\xdf\xa3" + os.urandom(4000))
    assert exc.value.code == "audio_unreadable"
    assert not leftover_temp_files()


@needs_ffmpeg
def test_falls_back_to_packet_timestamps_when_header_has_no_duration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Browser MediaRecorder WebM files often omit the duration header."""
    real_run = audio_module._run_ffprobe

    async def no_format_duration(*args: str):  # type: ignore[no-untyped-def]
        info = await real_run(*args)
        if "format=duration:stream=codec_type" in args:
            info["format"] = {"duration": "N/A"}
        return info

    monkeypatch.setattr(audio_module, "_run_ffprobe", no_format_duration)
    result = validate(make_audio(tmp_path, 3.0, ".webm", "-c:a", "libopus"))
    assert result.duration_seconds == pytest.approx(3.0, abs=0.1)


def test_without_ffprobe_duration_is_unknown_not_invented(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audio_module.shutil, "which", lambda _: None)
    result = validate(b"OggS" + b"\0" * 100)
    assert result.duration_seconds is None
