from typing import Optional

from pydantic import BaseModel, Field


class TranscriptionRequest(BaseModel):
    mode: str = "2pass"
    chunk_size: list[int] = Field(default_factory=lambda: [5, 10, 5])
    chunk_interval: int = 10
    encoder_chunk_look_back: int = 4
    decoder_chunk_look_back: int = 0
    use_itn: bool = True
    hotwords: str = ""


class FileTranscriptionRequest(TranscriptionRequest):
    audio_fs: int = 16000


class TranscriptionResponse(BaseModel):
    success: bool
    message: str
    text: Optional[str] = None
    timestamp: Optional[str] = None
    wav_name: Optional[str] = None
    mode: Optional[str] = None
    is_final: Optional[bool] = None
