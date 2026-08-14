import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from app.core.config import TranscriptionConfig
from app.models.transcription import FileTranscriptionRequest, TranscriptionResponse
from app.services.asr_client import ASRClient
from app.services.audio import read_audio_file

logger = logging.getLogger(__name__)


def validate_request(request: FileTranscriptionRequest) -> None:
    if request.mode not in {"online", "offline", "2pass"}:
        raise ValueError("mode must be online, offline, or 2pass")
    if len(request.chunk_size) != 3 or any(value <= 0 for value in request.chunk_size):
        raise ValueError("chunk_size must contain exactly three positive integers")
    if request.chunk_interval <= 0 or request.audio_fs <= 0:
        raise ValueError("chunk_interval and audio_fs must be positive")
    if request.encoder_chunk_look_back < 0 or request.decoder_chunk_look_back < 0:
        raise ValueError("chunk look-back values cannot be negative")


def chunk_stride(request: FileTranscriptionRequest, sample_rate: int) -> int:
    stride = int(60 * request.chunk_size[1] / request.chunk_interval / 1000 * sample_rate * 2)
    if stride <= 0:
        raise ValueError("The transcription configuration results in an invalid audio chunk size")
    return stride


@dataclass
class TranscriptAssembler:
    final_text: str = ""
    online_text: str = ""
    timestamps: list[str] = field(default_factory=list)

    def add(self, result: dict[str, Any]) -> str:
        text = result.get("text", "")
        result_mode = result.get("mode", "")
        if result_mode == "2pass-online":
            self.online_text += text
        elif result_mode == "online":
            self.final_text += text
        else:
            self.final_text += text
            self.online_text = ""

        timestamp = result.get("timestamp", "")
        if timestamp:
            self.timestamps.append(timestamp)
        return self.text

    @property
    def text(self) -> str:
        return self.final_text + self.online_text


async def cancel_tasks(*tasks: asyncio.Task[Any] | None) -> None:
    active_tasks = [task for task in tasks if task is not None and not task.done()]
    for task in active_tasks:
        task.cancel()
    if active_tasks:
        await asyncio.gather(*active_tasks, return_exceptions=True)


async def stream_file_transcription(
    file_path: str,
    filename: str,
    request: FileTranscriptionRequest,
    settings: TranscriptionConfig,
) -> AsyncIterator[dict[str, Any]]:
    """Yield browser-facing events while a file is transcribed by FunASR."""
    validate_request(request)
    client = ASRClient(settings)
    send_task: asyncio.Task[Any] | None = None
    receive_task: asyncio.Task[Any] | None = None

    try:
        if not await client.connect():
            yield {"success": False, "type": "error", "message": "Failed to connect to ASR server"}
            return

        audio_bytes, sample_rate, wav_format = read_audio_file(file_path, request.audio_fs)
        stride = chunk_stride(request, sample_rate)
        total_chunks = max(1, (len(audio_bytes) - 1) // stride + 1)
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

        await client.send_config_message(filename, request, sample_rate, wav_format)
        yield {
            "success": True,
            "type": "start",
            "message": "Processing started",
            "filename": filename,
            "total_chunks": total_chunks,
        }

        async def send_audio_chunks() -> None:
            try:
                for index in range(total_chunks):
                    start = index * stride
                    await client.send_audio_data(audio_bytes[start : start + stride])
                    await queue.put(
                        {
                            "success": True,
                            "type": "progress",
                            "current_chunk": index + 1,
                            "total_chunks": total_chunks,
                            "progress_percent": round((index + 1) / total_chunks * 100, 2),
                        }
                    )
                    if index == total_chunks - 1:
                        await client.send_end_message()
                    delay = 0.001 if request.mode == "offline" else 60 * request.chunk_size[1] / request.chunk_interval / 1000
                    await asyncio.sleep(delay)
            except Exception as error:
                logger.exception("Error sending audio chunks")
                await queue.put({"success": False, "type": "error", "message": f"Error sending audio: {error}"})

        async def receive_asr_results() -> None:
            try:
                while True:
                    result = await client.receive_message()
                    if result is None:
                        continue
                    await queue.put(
                        {
                            "success": True,
                            "type": "transcription",
                            "text": result.get("text", ""),
                            "timestamp": result.get("timestamp", ""),
                            "wav_name": result.get("wav_name", filename),
                            "mode": result.get("mode", ""),
                            "is_final": result.get("is_final", False),
                        }
                    )
                    if result.get("is_final", False):
                        return
            except Exception as error:
                logger.exception("Error receiving ASR result")
                await queue.put({"success": False, "type": "error", "message": f"ASR receive error: {error}"})

        send_task = asyncio.create_task(send_audio_chunks())
        receive_task = asyncio.create_task(receive_asr_results())
        transcript = TranscriptAssembler()

        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=30)
            except asyncio.TimeoutError:
                yield {"success": False, "type": "error", "message": "Transcription timeout"}
                return

            if event["type"] == "error":
                yield event
                return
            if event["type"] == "transcription":
                event["text"] = transcript.add(event)
                yield event
                if event.get("is_final") or request.mode == "offline":
                    yield {
                        "success": True,
                        "type": "complete",
                        "message": "Transcription completed",
                        "final_text": transcript.text,
                        "final_timestamp": "; ".join(transcript.timestamps) or None,
                        "wav_name": filename,
                    }
                    return
            else:
                yield event
    except Exception as error:
        logger.exception("Audio processing failed")
        yield {"success": False, "type": "error", "message": f"Processing error: {error}"}
    finally:
        await cancel_tasks(send_task, receive_task)
        await client.disconnect()


async def transcribe_file(
    file_path: str,
    filename: str,
    request: FileTranscriptionRequest,
    settings: TranscriptionConfig,
) -> TranscriptionResponse:
    last_text = ""
    last_timestamp: str | None = None
    async for event in stream_file_transcription(file_path, filename, request, settings):
        if event["type"] == "error":
            return TranscriptionResponse(success=False, message=event["message"])
        if event["type"] == "transcription":
            last_text = event.get("text", last_text)
            last_timestamp = event.get("timestamp", last_timestamp)
        if event["type"] == "complete":
            return TranscriptionResponse(
                success=True,
                message="File transcription completed",
                text=event.get("final_text", last_text),
                timestamp=event.get("final_timestamp", last_timestamp),
                wav_name=filename,
            )
    return TranscriptionResponse(success=False, message="The transcription finished without a result")
