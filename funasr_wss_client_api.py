# -*- encoding: utf-8 -*-
import os
import time
import websockets
import ssl
import asyncio
import json
import traceback
from typing import Optional, List
from queue import Queue
import logging
from multiprocessing import Process
import tempfile
import wave

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
import uvicorn
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="语音转录服务", version="1.0.0")


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",  # 前端开发服务器
        "http://192.168.0.17:5173",  # 前端开发服务器（局域网）
        "https://192.168.0.17:5173",  # 前端 HTTPS（局域网）
        "http://192.168.0.17",  # 前端 HTTP（局域网）
        "https://192.168.0.17",  # 前端 HTTPS（局域网）
        "http://120.26.203.133",
        "https://120.26.203.133",
        "http://120.26.203.133:5173",
        "https://120.26.203.133:5173",
        "*"  # 允许所有来源（生产环境建议限制）
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 配置类
class TranscriptionConfig:
    def __init__(self):
        self.host = "localhost"  # ASR服务器地址
        self.port = 10095  # ASR服务器端口
        self.chunk_size = [5, 10, 5]
        self.encoder_chunk_look_back = 4
        self.decoder_chunk_look_back = 0
        self.chunk_interval = 10
        self.audio_fs = 16000
        self.ssl = 0  # 1 for ssl connect, 0 for no ssl
        self.use_itn = 1
        self.mode = "2pass"  # offline, online, 2pass
        self.words_max_print = 10000
        self.hotwords = ""


config = TranscriptionConfig()


# 请求模型
class TranscriptionRequest(BaseModel):
    mode: Optional[str] = "2pass"
    chunk_size: Optional[List[int]] = [5, 10, 5]
    chunk_interval: Optional[int] = 10
    encoder_chunk_look_back: Optional[int] = 4
    decoder_chunk_look_back: Optional[int] = 0
    use_itn: Optional[bool] = True
    hotwords: Optional[str] = ""


class FileTranscriptionRequest(TranscriptionRequest):
    audio_fs: Optional[int] = 16000


# 响应模型
class TranscriptionResponse(BaseModel):
    success: bool
    message: str
    text: Optional[str] = None
    timestamp: Optional[str] = None
    wav_name: Optional[str] = None


# ASR客户端类
class ASRClient:
    def __init__(self, config: TranscriptionConfig):
        self.config = config
        self.websocket = None
        self.ssl_context = None
        if config.ssl == 1:
            self.ssl_context = ssl.SSLContext()
            self.ssl_context.check_hostname = False
            self.ssl_context.verify_mode = ssl.CERT_NONE
            self.uri = f"wss://{config.host}:{config.port}"
        else:
            self.uri = f"ws://{config.host}:{config.port}"

    async def connect(self):
        """连接到ASR服务器"""
        try:
            self.websocket = await websockets.connect(
                self.uri,
                subprotocols=["binary"],
                ping_interval=None,
                ssl=self.ssl_context
            )
            logger.info(f"Connected to ASR server: {self.uri}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to ASR server: {e}")
            return False

    async def disconnect(self):
        """断开连接"""
        if self.websocket:
            await self.websocket.close()
            self.websocket = None

    async def send_config_message(self, wav_name: str, request: TranscriptionRequest,
                                  audio_fs: int = 16000, wav_format: str = "pcm"):
        """发送配置消息"""
        message = json.dumps({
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
        })
        await self.websocket.send(message)

    async def send_audio_data(self, audio_data: bytes):
        """发送音频数据"""
        await self.websocket.send(audio_data)

    async def send_end_message(self):
        """发送结束消息"""
        message = json.dumps({"is_speaking": False})
        await self.websocket.send(message)

    async def receive_message(self):
        """接收消息"""
        try:
            msg = await self.websocket.recv()
            return json.loads(msg)
        except Exception as e:
            logger.error(f"Error receiving message: {e}")
            return None


# WebSocket 连接管理器
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.client_configs = {}

    async def connect(self, websocket: WebSocket, client_id: str):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"Client {client_id} connected")

    def disconnect(self, websocket: WebSocket, client_id: str):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        if client_id in self.client_configs:
            del self.client_configs[client_id]
        logger.info(f"Client {client_id} disconnected")

    async def send_message(self, websocket: WebSocket, message: dict):
        await websocket.send_json(message)


manager = ConnectionManager()


# 实时语音转录 WebSocket 接口
@app.websocket("/ws/transcribe/{client_id}")
async def websocket_transcribe(websocket: WebSocket, client_id: str):
    await manager.connect(websocket, client_id)
    asr_client = ASRClient(config)

    try:
        # 等待客户端发送配置
        config_data = await websocket.receive_json()
        request = TranscriptionRequest(**config_data)

        # 连接到ASR服务器
        if not await asr_client.connect():
            await manager.send_message(websocket, {
                "success": False,
                "message": "Failed to connect to ASR server"
            })
            return

        # 发送初始配置
        await asr_client.send_config_message("realtime", request)

        # 启动接收任务
        async def receive_from_asr():
            try:
                while True:
                    result = await asr_client.receive_message()
                    if result:
                        response = TranscriptionResponse(
                            success=True,
                            message="Transcription result",
                            text=result.get("text", ""),
                            timestamp=result.get("timestamp", ""),
                            wav_name=result.get("wav_name", "")
                        )
                        await manager.send_message(websocket, response.dict())
            except Exception as e:
                logger.error(f"Error in ASR receive task: {e}")

        # 启动ASR接收任务
        receive_task = asyncio.create_task(receive_from_asr())

        try:
            while True:
                # 接收音频数据
                data = await websocket.receive_bytes()

                # 发送到ASR服务器
                await asr_client.send_audio_data(data)

        except WebSocketDisconnect:
            logger.info(f"Client {client_id} disconnected")
            receive_task.cancel()
            await asr_client.send_end_message()

    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await manager.send_message(websocket, {
            "success": False,
            "message": f"Error: {str(e)}"
        })
    finally:
        await asr_client.disconnect()
        manager.disconnect(websocket, client_id)


# 文件上传转录 API（流式输出）
@app.post("/api/transcribe/file/stream")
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
        audio_fs: int = 16000
):
    """文件上传流式转录接口"""
    from fastapi.responses import StreamingResponse

    try:
        # 验证文件类型
        if not file.filename.lower().endswith(('.wav', '.pcm', '.mp3', '.flac', '.m4a')):
            raise HTTPException(status_code=400, detail="Unsupported audio format")

        # 保存上传的文件到临时目录
        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
            content = await file.read()
            temp_file.write(content)
            temp_file_path = temp_file.name

        # 构建请求参数
        chunk_size_list = [int(x.strip()) for x in chunk_size.split(",")]
        request = FileTranscriptionRequest(
            mode=mode,
            chunk_size=chunk_size_list,
            chunk_interval=chunk_interval,
            encoder_chunk_look_back=encoder_chunk_look_back,
            decoder_chunk_look_back=decoder_chunk_look_back,
            use_itn=use_itn,
            hotwords=hotwords,
            audio_fs=audio_fs
        )

        # 清理临时文件
        background_tasks.add_task(cleanup_temp_file, temp_file_path)

        # 返回流式响应
        return StreamingResponse(
            process_audio_file_stream(temp_file_path, file.filename, request),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Content-Type": "text/event-stream"
            }
        )

    except Exception as e:
        logger.error(f"File transcription error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# 文件上传转录 API
@app.post("/api/transcribe/file")
async def transcribe_file(
        background_tasks: BackgroundTasks,
        file: UploadFile = File(...),
        mode: str = "offline",
        chunk_size: str = "5,10,5",
        chunk_interval: int = 10,
        encoder_chunk_look_back: int = 4,
        decoder_chunk_look_back: int = 0,
        use_itn: bool = True,
        hotwords: str = "",
        audio_fs: int = 16000
):
    """文件上传转录接口"""
    try:
        # 验证文件类型
        if not file.filename.lower().endswith(('.wav', '.pcm', '.mp3', '.flac', '.m4a')):
            raise HTTPException(status_code=400, detail="Unsupported audio format")

        # 保存上传的文件到临时目录
        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
            content = await file.read()
            temp_file.write(content)
            temp_file_path = temp_file.name

        # 构建请求参数
        chunk_size_list = [int(x.strip()) for x in chunk_size.split(",")]
        request = FileTranscriptionRequest(
            mode=mode,
            chunk_size=chunk_size_list,
            chunk_interval=chunk_interval,
            encoder_chunk_look_back=encoder_chunk_look_back,
            decoder_chunk_look_back=decoder_chunk_look_back,
            use_itn=use_itn,
            hotwords=hotwords,
            audio_fs=audio_fs
        )

        # 处理音频文件
        result = await process_audio_file(temp_file_path, file.filename, request)

        # 清理临时文件
        background_tasks.add_task(cleanup_temp_file, temp_file_path)

        return result

    except Exception as e:
        logger.error(f"File transcription error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def process_audio_file_stream(file_path: str, filename: str, request: FileTranscriptionRequest):
    """处理音频文件转录（流式输出）"""
    asr_client = ASRClient(config)

    try:
        # 连接到ASR服务器
        if not await asr_client.connect():
            yield f'data: {json.dumps({"success": False, "message": "Failed to connect to ASR server", "type": "error"})}\n\n'
            return

        # 发送开始事件
        yield f'data: {json.dumps({"success": True, "message": "Processing started", "type": "start", "filename": filename})}\n\n'

        # 读取音频文件
        try:
            audio_bytes, sample_rate, wav_format = read_audio_file(file_path, request.audio_fs)
        except Exception as e:
            yield f'data: {json.dumps({"success": False, "message": f"Failed to read audio file: {str(e)}", "type": "error"})}\n\n'
            return

        # 发送配置消息
        await asr_client.send_config_message(
            filename, request, sample_rate, wav_format
        )

        # 计算分块参数
        stride = int(60 * request.chunk_size[1] / request.chunk_interval / 1000 * sample_rate * 2)
        chunk_num = (len(audio_bytes) - 1) // stride + 1

        # 发送进度事件
        yield f'data: {json.dumps({"success": True, "message": f"Audio file loaded, {chunk_num} chunks to process", "type": "progress", "total_chunks": chunk_num, "current_chunk": 0})}\n\n'

        # 启动接收任务
        async def receive_from_asr():
            try:
                while True:
                    result = await asr_client.receive_message()
                    if result:
                        # 实时输出转录结果
                        response_data = {
                            "success": True,
                            "type": "transcription",
                            "text": result.get("text", ""),
                            "timestamp": result.get("timestamp", ""),
                            "wav_name": result.get("wav_name", ""),
                            "mode": result.get("mode", ""),
                            "is_final": result.get("is_final", False)
                        }

                        # 通过队列发送结果
                        await result_queue.put(response_data)

                        if result.get("is_final", False):
                            break
            except Exception as e:
                logger.error(f"Error in ASR receive task: {e}")
                await result_queue.put({
                    "success": False,
                    "message": f"ASR receive error: {str(e)}",
                    "type": "error"
                })

        # 创建结果队列
        result_queue = asyncio.Queue()

        # 启动ASR接收任务
        receive_task = asyncio.create_task(receive_from_asr())

        # 创建发送任务
        async def send_audio_chunks():
            try:
                for i in range(chunk_num):
                    beg = i * stride
                    data = audio_bytes[beg:beg + stride]
                    await asr_client.send_audio_data(data)

                    # 发送进度更新
                    progress_data = {
                        "success": True,
                        "type": "progress",
                        "message": f"Processing chunk {i + 1}/{chunk_num}",
                        "current_chunk": i + 1,
                        "total_chunks": chunk_num,
                        "progress_percent": round((i + 1) / chunk_num * 100, 2)
                    }
                    await result_queue.put(progress_data)

                    if i == chunk_num - 1:
                        await asr_client.send_end_message()

                    # 控制发送速度
                    sleep_duration = (
                        0.001 if request.mode == "offline"
                        else 60 * request.chunk_size[1] / request.chunk_interval / 1000
                    )
                    await asyncio.sleep(sleep_duration)
            except Exception as e:
                logger.error(f"Error sending audio chunks: {e}")
                await result_queue.put({
                    "success": False,
                    "message": f"Error sending audio: {str(e)}",
                    "type": "error"
                })

        # 启动发送任务
        send_task = asyncio.create_task(send_audio_chunks())

        # 流式输出结果
        full_text = ""
        text_print = ""
        text_print_2pass_online = ""
        text_print_2pass_offline = ""
        timestamps = []
        processing_complete = False

        while not processing_complete:
            try:
                # 等待结果或超时
                result_data = await asyncio.wait_for(result_queue.get(), timeout=30.0)

                # 处理转录结果
                if result_data.get("type") == "transcription":
                    meg = result_data
                    text = meg.get("text", "")
                    if meg.get("mode") == "online":
                        text_print += text
                    elif meg.get("mode") == "2pass-online":
                        text_print_2pass_online += text
                        text_print = text_print_2pass_offline + text_print_2pass_online
                    else:  # offline 或 2pass-offline
                        text_print_2pass_offline += text
                        text_print_2pass_online = ""
                        text_print = text_print_2pass_offline

                    result_data["text"] = text_print

                    timestamp = result_data.get("timestamp", "")
                    if timestamp:
                        timestamps.append(timestamp)

                    # 检查是否完成
                    if result_data.get("is_final", False) or request.mode == "offline":
                        processing_complete = True

                elif result_data.get("type") == "error":
                    processing_complete = True

                yield f'data: {json.dumps(result_data)}\n\n'

            except asyncio.TimeoutError:
                logger.warning("Timeout waiting for transcription result")
                yield f'data: {json.dumps({"success": False, "message": "Transcription timeout", "type": "error"})}\n\n'
                processing_complete = True
            except Exception as e:
                logger.error(f"Error processing result: {e}")
                yield f'data: {json.dumps({"success": False, "message": f"Processing error: {str(e)}", "type": "error"})}\n\n'
                processing_complete = True

        # 等待任务完成
        try:
            await asyncio.wait_for(asyncio.gather(send_task, receive_task, return_exceptions=True), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning("Tasks did not complete in time, cancelling...")
            send_task.cancel()
            receive_task.cancel()

        # 发送完成事件
        final_result = {
            "success": True,
            "type": "complete",
            "message": "Transcription completed",
            "final_text": text_print,
            "final_timestamp": "; ".join(timestamps) if timestamps else None,
            "wav_name": filename
        }
        yield f'data: {json.dumps(final_result)}\n\n'

    except Exception as e:
        logger.error(f"Audio processing error: {e}")
        yield f'data: {json.dumps({"success": False, "message": f"Processing error: {str(e)}", "type": "error"})}\n\n'
    finally:
        await asr_client.disconnect()


async def process_audio_file(file_path: str, filename: str, request: FileTranscriptionRequest):
    """处理音频文件转录"""
    asr_client = ASRClient(config)

    try:
        # 连接到ASR服务器
        if not await asr_client.connect():
            return TranscriptionResponse(
                success=False,
                message="Failed to connect to ASR server"
            )

        # 读取音频文件
        audio_bytes, sample_rate, wav_format = read_audio_file(file_path, request.audio_fs)

        # 发送配置消息
        await asr_client.send_config_message(
            filename, request, sample_rate, wav_format
        )

        # 计算分块参数
        stride = int(60 * request.chunk_size[1] / request.chunk_interval / 1000 * sample_rate * 2)
        chunk_num = (len(audio_bytes) - 1) // stride + 1

        # 发送音频数据
        for i in range(chunk_num):
            beg = i * stride
            data = audio_bytes[beg:beg + stride]
            await asr_client.send_audio_data(data)

            if i == chunk_num - 1:
                await asr_client.send_end_message()

            # 控制发送速度
            sleep_duration = (
                0.001 if request.mode == "offline"
                else 60 * request.chunk_size[1] / request.chunk_interval / 1000
            )
            await asyncio.sleep(sleep_duration)

        # 收集结果
        full_text = ""
        timestamps = []
        offline_msg_done = False

        while not offline_msg_done:
            result = await asr_client.receive_message()
            if result:
                text = result.get("text", "")
                timestamp = result.get("timestamp", "")
                offline_msg_done = result.get("is_final", False)

                if text:
                    full_text += text
                if timestamp:
                    timestamps.append(timestamp)

                if request.mode == "offline" and offline_msg_done:
                    break
            await asyncio.sleep(0.1)

        return TranscriptionResponse(
            success=True,
            message="File transcription completed",
            text=full_text,
            timestamp="; ".join(timestamps) if timestamps else None,
            wav_name=filename
        )

    except Exception as e:
        logger.error(f"Audio processing error: {e}")
        return TranscriptionResponse(
            success=False,
            message=f"Processing error: {str(e)}"
        )
    finally:
        await asr_client.disconnect()


def read_audio_file(file_path: str, target_fs: int = 16000):
    """读取音频文件"""
    wav_format = "pcm"

    if file_path.endswith(".pcm"):
        with open(file_path, "rb") as f:
            audio_bytes = f.read()
        sample_rate = target_fs
    elif file_path.endswith(".wav"):
        with wave.open(file_path, "rb") as wav_file:
            params = wav_file.getparams()
            sample_rate = wav_file.getframerate()
            frames = wav_file.readframes(wav_file.getnframes())
            audio_bytes = bytes(frames)
    else:
        wav_format = "others"
        with open(file_path, "rb") as f:
            audio_bytes = f.read()
        sample_rate = target_fs

    return audio_bytes, sample_rate, wav_format


def cleanup_temp_file(file_path: str):
    """清理临时文件"""
    try:
        os.unlink(file_path)
        logger.info(f"Cleaned up temp file: {file_path}")
    except Exception as e:
        logger.error(f"Failed to cleanup temp file {file_path}: {e}")


# 健康检查接口
@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "语音转录服务"}


# 获取服务配置
@app.get("/api/config")
async def get_config():
    return {
        "asr_host": config.host,
        "asr_port": config.port,
        "supported_formats": ["wav", "pcm", "mp3", "flac", "m4a"],
        "modes": ["online", "offline", "2pass"],
        "default_sample_rate": config.audio_fs
    }


# 更新服务配置
@app.post("/api/config")
async def update_config(
        host: Optional[str] = None,
        port: Optional[int] = None,
        chunk_size: Optional[str] = None,
        use_ssl: Optional[bool] = None
):
    """更新ASR服务器配置"""
    global config

    if host:
        config.host = host
    if port:
        config.port = port
    if chunk_size:
        config.chunk_size = [int(x.strip()) for x in chunk_size.split(",")]
    if use_ssl is not None:
        config.ssl = 1 if use_ssl else 0

    return {"message": "Configuration updated successfully"}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="FastAPI 语音转录服务")
    parser.add_argument("--api-host", default="0.0.0.0", help="API服务器地址")
    parser.add_argument("--api-port", type=int, default=8000, help="API服务器端口")
    parser.add_argument("--asr-host", default="localhost", help="ASR服务器地址")
    parser.add_argument("--asr-port", type=int, default=10095, help="ASR服务器端口")
    parser.add_argument("--ssl", type=int, default=0, help="ASR连接是否使用SSL")
    parser.add_argument("--log-level", default="info", help="日志级别")

    args = parser.parse_args()

    # 更新配置
    config.host = args.asr_host
    config.port = args.asr_port
    config.ssl = args.ssl

    # 配置日志级别
    log_level = getattr(logging, args.log_level.upper())
    logging.getLogger().setLevel(log_level)

    print(f"启动语音转录服务...")
    print(f"API服务器: http://{args.api_host}:{args.api_port}")
    print(f"ASR服务器: {'wss' if args.ssl else 'ws'}://{args.asr_host}:{args.asr_port}")
    print(f"文档地址: http://{args.api_host}:{args.api_port}/docs")

    uvicorn.run(
        app,
        host=args.api_host,
        port=args.api_port,
        log_level=args.log_level
    )