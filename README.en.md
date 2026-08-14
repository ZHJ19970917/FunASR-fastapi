# Real-Time Audio Transcription Based on FunASR

[简体中文](README.md)

This project is a FastAPI gateway and Vue transcription workbench for the official FunASR Runtime WebSocket service. The application does not run model inference itself: it forwards browser audio to a separately deployed FunASR Docker service.

## Architecture

```text
Browser -> Vue workbench -> FastAPI gateway -> FunASR Runtime WebSocket container
                                                 port 10095 in the container
```

The gateway defaults to `ws://localhost:10095`. The FunASR Runtime container downloads models from ModelScope when the server starts with ModelScope model IDs. Models are persisted through the mounted `/workspace/models` directory.

## Prerequisites

- Docker Engine or Docker Desktop for the FunASR Runtime service.
- Python `3.13.*` and [uv](https://docs.astral.sh/uv/) for this project.
- Node.js 20+ and npm for the Vue workbench build.
- Network access to the FunASR container registry and ModelScope for the initial image/model download.

## 1. Start FunASR Runtime

The commands below follow the official FunASR real-time CPU Runtime documentation, using image `funasr-runtime-sdk-online-cpu-0.1.13`. The host port is mapped to `10095` to match this gateway's default configuration.

```bash
docker pull registry.cn-hangzhou.aliyuncs.com/funasr_repo/funasr:funasr-runtime-sdk-online-cpu-0.1.13
mkdir -p funasr-runtime-resources/models
docker run -it --rm -p 10095:10095 --privileged=true \
  -v "$PWD/funasr-runtime-resources/models:/workspace/models" \
  registry.cn-hangzhou.aliyuncs.com/funasr_repo/funasr:funasr-runtime-sdk-online-cpu-0.1.13
```

In the container shell, start the two-pass WebSocket service. The first startup downloads the listed ModelScope models into the mounted directory. `--certfile 0` keeps the service on plain WebSocket, matching `--ssl 0` below.

```bash
cd /workspace/FunASR/runtime
nohup bash run_server_2pass.sh \
  --download-model-dir /workspace/models \
  --vad-dir damo/speech_fsmn_vad_zh-cn-16k-common-onnx \
  --model-dir damo/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-onnx \
  --online-model-dir damo/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-online-onnx \
  --punc-dir damo/punc_ct-transformer_zh-cn-common-vad_realtime-vocab272727-onnx \
  --lm-dir damo/speech_ngram_lm_zh-cn-ai-wesp-fst \
  --itn-dir thuduj12/fst_itn_zh \
  --hotword /workspace/models/hotwords.txt \
  --certfile 0 > log.txt 2>&1 &
```

The official documentation maps `10096:10095`. When that mapping is used, pass `--asr-port 10096` to this gateway instead of the default `10095`.

## 2. Install Gateway Dependencies

`uv` creates and maintains the project-local `.venv`.

```powershell
uv sync
```

## 3. Build the Workbench

```powershell
cd ui
npm.cmd install
npm.cmd run build
cd ..
```

## 4. Start the Application

```powershell
uv run python funasr_wss_client_api.py --api-host 0.0.0.0 --api-port 8000 --asr-host 127.0.0.1 --asr-port 10095 --ssl 0
```

Open `http://127.0.0.1:8000`. API documentation is available at `http://127.0.0.1:8000/docs`.

For frontend development, run `npm.cmd run dev` from `ui`. Configure a non-local API with `ui/.env.local` using `VITE_API_ORIGIN` and `VITE_WS_ORIGIN`.

## Endpoints

- `GET /health`
- `GET` and `POST /api/config`
- `POST /api/transcribe/file`
- `POST /api/transcribe/file/stream`
- `WS /ws/transcribe/{client_id}`

## Official Sources

- [FunASR Runtime quick start](https://github.com/modelscope/FunASR/blob/main/runtime/quick_start_zh.md)
- [FunASR real-time Runtime deployment guide](https://github.com/modelscope/FunASR/blob/main/runtime/docs/SDK_advanced_guide_online_zh.md)
