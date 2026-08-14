# 基于FunASR的实时音频转录

[English](README.en.md)

这是一个由 FastAPI 网关和 Vue 转录工作台组成的实时音频转录项目，对接官方 FunASR Runtime WebSocket 服务。项目本身不在 Python 进程中加载模型，而是将浏览器音频转发到独立部署的 FunASR Docker 服务。

## 架构

```text
浏览器 -> Vue 工作台 -> FastAPI 网关 -> FunASR Runtime WebSocket 容器
                                            容器内端口 10095
```

网关默认连接 `ws://localhost:10095`。FunASR Runtime 以 ModelScope 模型 ID 启动时，会自动下载模型到容器的 `/workspace/models`；该目录映射到宿主机后，后续启动会复用已下载的模型。

## 环境依赖

- FunASR 服务：Docker Engine 或 Docker Desktop。
- 本项目后端：Python `3.13.*` 和 [uv](https://docs.astral.sh/uv/)。
- 前端构建：Node.js 20+ 与 npm。
- 首次部署需要能够访问 FunASR 镜像仓库和 ModelScope，以下载镜像和模型。

## 1. 启动 FunASR 实时 Docker 服务

以下镜像、模型参数和容器内启动脚本均依据 FunASR 官方实时 CPU Runtime 文档核验。这里将宿主端口映射为 `10095`，以匹配本项目默认的 ASR 端口。

```bash
docker pull registry.cn-hangzhou.aliyuncs.com/funasr_repo/funasr:funasr-runtime-sdk-online-cpu-0.1.13
mkdir -p funasr-runtime-resources/models
docker run -it --rm -p 10095:10095 --privileged=true \
  -v "$PWD/funasr-runtime-resources/models:/workspace/models" \
  registry.cn-hangzhou.aliyuncs.com/funasr_repo/funasr:funasr-runtime-sdk-online-cpu-0.1.13
```

进入容器后，启动双阶段实时 WebSocket 服务。首次启动会把 VAD、在线/离线 ASR、标点、ITN 与语言模型下载到映射的模型目录。`--certfile 0` 关闭 TLS，对应下文网关的 `--ssl 0`。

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

官方示例使用 `-p 10096:10095`。如果保留该映射，请在启动本项目时使用 `--asr-port 10096`，而不是默认值 `10095`。

## 2. 安装后端环境

`uv` 会在项目根目录创建并维护 `.venv`，不会使用系统 Python 的 site-packages。

```powershell
uv sync
```

## 3. 构建前端工作台

```powershell
cd ui
npm.cmd install
npm.cmd run build
cd ..
```

## 4. 启动项目

```powershell
uv run python funasr_wss_client_api.py --api-host 0.0.0.0 --api-port 8000 --asr-host 127.0.0.1 --asr-port 10095 --ssl 0
```

浏览器打开 `http://127.0.0.1:8000`，接口文档位于 `http://127.0.0.1:8000/docs`。

开发前端时，可在 `ui` 目录运行 `npm.cmd run dev`。如需连接非本机网关，在 `ui/.env.local` 设置 `VITE_API_ORIGIN` 和 `VITE_WS_ORIGIN`，参考 `.env.example`。

## 接口

- `GET /health`
- `GET`、`POST /api/config`
- `POST /api/transcribe/file`
- `POST /api/transcribe/file/stream`
- `WS /ws/transcribe/{client_id}`

## 官方参考

- [FunASR Runtime 快速开始](https://github.com/modelscope/FunASR/blob/main/runtime/quick_start_zh.md)
- [FunASR 实时 Runtime 部署指南](https://github.com/modelscope/FunASR/blob/main/runtime/docs/SDK_advanced_guide_online_zh.md)
