from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.routers import system, transcription

PROJECT_ROOT = Path(__file__).resolve().parents[1]
UI_DIST = PROJECT_ROOT / "ui" / "dist"


def create_app() -> FastAPI:
    application = FastAPI(title="基于FunASR的实时音频转录", version="2.0.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(system.router)
    application.include_router(transcription.router)

    if UI_DIST.is_dir():
        assets = UI_DIST / "assets"
        if assets.is_dir():
            application.mount("/assets", StaticFiles(directory=assets), name="ui-assets")

        @application.get("/", include_in_schema=False)
        @application.get("/{path:path}", include_in_schema=False)
        async def serve_ui(path: str = ""):
            index = UI_DIST / "index.html"
            if index.is_file():
                return FileResponse(index)
            return JSONResponse(status_code=404, content={"detail": "UI build is not available"})

    return application


app = create_app()
