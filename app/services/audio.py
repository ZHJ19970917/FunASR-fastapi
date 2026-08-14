import logging
import os
import tempfile
import wave
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import SUPPORTED_AUDIO_SUFFIXES

logger = logging.getLogger(__name__)


def validate_audio_filename(filename: str | None) -> str:
    if not filename:
        raise HTTPException(status_code=400, detail="An audio filename is required")
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_AUDIO_SUFFIXES:
        formats = ", ".join(sorted(item.lstrip(".") for item in SUPPORTED_AUDIO_SUFFIXES))
        raise HTTPException(status_code=400, detail=f"Unsupported audio format. Use: {formats}")
    return suffix


async def save_upload(upload: UploadFile) -> str:
    suffix = validate_audio_filename(upload.filename)
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temporary_file:
        while chunk := await upload.read(1024 * 1024):
            temporary_file.write(chunk)
        path = temporary_file.name
    await upload.close()
    return path


def read_audio_file(file_path: str, target_fs: int = 16000) -> tuple[bytes, int, str]:
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix == ".pcm":
        return path.read_bytes(), target_fs, "pcm"
    if suffix == ".wav":
        with wave.open(str(path), "rb") as wav_file:
            return wav_file.readframes(wav_file.getnframes()), wav_file.getframerate(), "pcm"
    return path.read_bytes(), target_fs, "others"


def cleanup_temp_file(file_path: str) -> None:
    try:
        os.unlink(file_path)
        logger.debug("Removed temporary upload: %s", file_path)
    except FileNotFoundError:
        return
    except OSError:
        logger.warning("Could not remove temporary upload: %s", file_path, exc_info=True)
