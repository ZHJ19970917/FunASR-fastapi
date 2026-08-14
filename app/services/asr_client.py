import json
import logging
import ssl
from typing import Any

import websockets

from app.core.config import TranscriptionConfig
from app.models.transcription import TranscriptionRequest

logger = logging.getLogger(__name__)


class ASRClient:
    """Small adapter around the upstream FunASR WebSocket protocol."""

    def __init__(self, settings: TranscriptionConfig):
        self.settings = settings
        self.websocket: Any | None = None
        self.ssl_context: ssl.SSLContext | None = None
        if settings.use_ssl:
            self.ssl_context = ssl.SSLContext()
            self.ssl_context.check_hostname = False
            self.ssl_context.verify_mode = ssl.CERT_NONE
            self.uri = f"wss://{settings.host}:{settings.port}"
        else:
            self.uri = f"ws://{settings.host}:{settings.port}"

    async def connect(self) -> bool:
        try:
            self.websocket = await websockets.connect(
                self.uri,
                subprotocols=["binary"],
                ping_interval=None,
                ssl=self.ssl_context,
            )
            logger.info("Connected to ASR server: %s", self.uri)
            return True
        except Exception:
            logger.exception("Failed to connect to ASR server: %s", self.uri)
            return False

    async def disconnect(self) -> None:
        if self.websocket is not None:
            try:
                await self.websocket.close()
            except Exception:
                logger.debug("ASR socket close failed", exc_info=True)
            finally:
                self.websocket = None

    async def send_config_message(
        self,
        wav_name: str,
        request: TranscriptionRequest,
        audio_fs: int = 16000,
        wav_format: str = "pcm",
    ) -> None:
        self._require_connection()
        await self.websocket.send(
            json.dumps(
                {
                    "mode": request.mode,
                    "chunk_size": request.chunk_size,
                    "chunk_interval": request.chunk_interval,
                    "encoder_chunk_look_back": request.encoder_chunk_look_back,
                    "decoder_chunk_look_back": request.decoder_chunk_look_back,
                    "audio_fs": audio_fs,
                    "wav_name": wav_name,
                    "wav_format": wav_format,
                    "is_speaking": True,
                    "hotwords": request.hotwords,
                    "itn": request.use_itn,
                }
            )
        )

    async def send_audio_data(self, audio_data: bytes) -> None:
        self._require_connection()
        await self.websocket.send(audio_data)

    async def send_end_message(self) -> None:
        if self.websocket is not None:
            await self.websocket.send(json.dumps({"is_speaking": False}))

    async def receive_message(self) -> dict[str, Any] | None:
        self._require_connection()
        message = await self.websocket.recv()
        if isinstance(message, bytes):
            message = message.decode("utf-8")
        return json.loads(message)

    def _require_connection(self) -> None:
        if self.websocket is None:
            raise RuntimeError("ASR client is not connected")
