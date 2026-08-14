import argparse

import uvicorn

from app.core.config import config
from app.core.logging import configure_logging
from app.main import app


def main() -> None:
    parser = argparse.ArgumentParser(description="基于FunASR的实时音频转录")
    parser.add_argument("--api-host", default="0.0.0.0", help="API bind address")
    parser.add_argument("--api-port", type=int, default=8000, help="API bind port")
    parser.add_argument("--asr-host", default="localhost", help="FunASR WebSocket host")
    parser.add_argument("--asr-port", type=int, default=10095, help="FunASR WebSocket port")
    parser.add_argument("--ssl", type=int, choices=[0, 1], default=0, help="Use SSL for the ASR connection")
    parser.add_argument("--log-level", default="info", help="Logging level")
    args = parser.parse_args()

    config.update(host=args.asr_host, port=args.asr_port, use_ssl=bool(args.ssl))
    configure_logging(args.log_level)
    print("Starting FunASR real-time audio transcription service")
    print(f"API: http://{args.api_host}:{args.api_port}")
    print(f"ASR: {'wss' if args.ssl else 'ws'}://{args.asr_host}:{args.asr_port}")
    print(f"Docs: http://{args.api_host}:{args.api_port}/docs")
    uvicorn.run(app, host=args.api_host, port=args.api_port, log_level=args.log_level)
