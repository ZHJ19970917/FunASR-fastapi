from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.config import SUPPORTED_AUDIO_SUFFIXES, SUPPORTED_MODES, TranscriptionConfig, get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "healthy", "service": "FunASR transcription service"}


@router.get("/api/config")
async def get_config(settings: TranscriptionConfig = Depends(get_settings)) -> dict:
    return {
        "asr_host": settings.host,
        "asr_port": settings.port,
        "use_ssl": settings.use_ssl,
        "supported_formats": sorted(item.lstrip(".") for item in SUPPORTED_AUDIO_SUFFIXES),
        "modes": SUPPORTED_MODES,
        "default_sample_rate": settings.audio_fs,
    }


@router.post("/api/config")
async def update_config(request: Request, settings: TranscriptionConfig = Depends(get_settings)) -> dict[str, str]:
    """Accept both query parameters and form-encoded settings for compatibility."""
    values = dict(request.query_params)
    if request.headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
        values.update(await request.form())

    raw_ssl = values.get("use_ssl")
    if raw_ssl is None:
        use_ssl = None
    elif str(raw_ssl).lower() in {"true", "1", "yes", "on"}:
        use_ssl = True
    elif str(raw_ssl).lower() in {"false", "0", "no", "off"}:
        use_ssl = False
    else:
        raise HTTPException(status_code=422, detail="use_ssl must be true or false")

    try:
        raw_port = values.get("port")
        settings.update(
            host=values.get("host"),
            port=int(raw_port) if raw_port is not None else None,
            chunk_size=values.get("chunk_size"),
            use_ssl=use_ssl,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"message": "Configuration updated successfully"}
