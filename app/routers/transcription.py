import asyncio
import json
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from app.core.config import TranscriptionConfig, get_settings, parse_chunk_size
from app.models.transcription import FileTranscriptionRequest, TranscriptionRequest, TranscriptionResponse
from app.services.asr_client import ASRClient
from app.services.audio import cleanup_temp_file, save_upload
from app.services.connections import manager
from app.services.transcription import cancel_tasks, stream_file_transcription, transcribe_file, validate_request

logger = logging.getLogger(__name__)
router = APIRouter(tags=["transcription"])


def file_request_from_query(
    mode: str,
    chunk_size: str,
    chunk_interval: int,
    encoder_chunk_look_back: int,
    decoder_chunk_look_back: int,
    use_itn: bool,
    hotwords: str,
    audio_fs: int,
) -> FileTranscriptionRequest:
    try:
        request = FileTranscriptionRequest(
            mode=mode,
            chunk_size=parse_chunk_size(chunk_size),
            chunk_interval=chunk_interval,
            encoder_chunk_look_back=encoder_chunk_look_back,
            decoder_chunk_look_back=decoder_chunk_look_back,
            use_itn=use_itn,
            hotwords=hotwords,
            audio_fs=audio_fs,
        )
        validate_request(request)
        return request
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.websocket("/ws/transcribe/{client_id}")
async def websocket_transcribe(
    websocket: WebSocket,
    client_id: str,
    settings: TranscriptionConfig = Depends(get_settings),
) -> None:
    await manager.connect(websocket, client_id)
    client = ASRClient(settings)
    receive_task: asyncio.Task[None] | None = None

    try:
        request = TranscriptionRequest(**await websocket.receive_json())
        validate_request(FileTranscriptionRequest(**request.dict(), audio_fs=settings.audio_fs))
        if not await client.connect():
            await manager.send_json(websocket, {"success": False, "message": "Failed to connect to ASR server"})
            return
        await client.send_config_message("realtime", request, settings.audio_fs)

        async def receive_asr_results() -> None:
            try:
                while True:
                    result = await client.receive_message()
                    if result is None:
                        continue
                    response = TranscriptionResponse(
                        success=True,
                        message="Transcription result",
                        text=result.get("text", ""),
                        timestamp=result.get("timestamp", ""),
                        wav_name=result.get("wav_name", "realtime"),
                        mode=result.get("mode", ""),
                        is_final=result.get("is_final", False),
                    )
                    await manager.send_json(websocket, response.dict())
                    if result.get("is_final", False):
                        return
            except Exception as error:
                logger.info("ASR receive task stopped for client %s: %s", client_id, error)

        receive_task = asyncio.create_task(receive_asr_results())
        while True:
            await client.send_audio_data(await websocket.receive_bytes())
    except WebSocketDisconnect:
        logger.info("Client %s closed the realtime session", client_id)
    except Exception as error:
        logger.exception("WebSocket transcription failed for client %s", client_id)
        try:
            await manager.send_json(websocket, {"success": False, "message": f"Error: {error}"})
        except Exception:
            pass
    finally:
        try:
            await client.send_end_message()
        except Exception:
            pass
        await cancel_tasks(receive_task)
        await client.disconnect()
        manager.disconnect(websocket, client_id)


@router.post("/api/transcribe/file/stream")
async def transcribe_file_stream(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    mode: str = "2pass",
    chunk_size: str = "5,10,5",
    chunk_interval: int = 10,
    encoder_chunk_look_back: int = 4,
    decoder_chunk_look_back: int = 0,
    use_itn: bool = True,
    hotwords: str = "",
    audio_fs: int = 16000,
    settings: TranscriptionConfig = Depends(get_settings),
) -> StreamingResponse:
    request = file_request_from_query(
        mode, chunk_size, chunk_interval, encoder_chunk_look_back, decoder_chunk_look_back, use_itn, hotwords, audio_fs
    )
    filename = file.filename or "audio"
    temporary_file = await save_upload(file)
    background_tasks.add_task(cleanup_temp_file, temporary_file)

    async def event_stream():
        async for event in stream_file_transcription(temporary_file, filename, request, settings):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.post("/api/transcribe/file", response_model=TranscriptionResponse)
async def transcribe_file_once(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    mode: str = "offline",
    chunk_size: str = "5,10,5",
    chunk_interval: int = 10,
    encoder_chunk_look_back: int = 4,
    decoder_chunk_look_back: int = 0,
    use_itn: bool = True,
    hotwords: str = "",
    audio_fs: int = 16000,
    settings: TranscriptionConfig = Depends(get_settings),
) -> TranscriptionResponse:
    request = file_request_from_query(
        mode, chunk_size, chunk_interval, encoder_chunk_look_back, decoder_chunk_look_back, use_itn, hotwords, audio_fs
    )
    filename = file.filename or "audio"
    temporary_file = await save_upload(file)
    background_tasks.add_task(cleanup_temp_file, temporary_file)
    return await transcribe_file(temporary_file, filename, request, settings)
