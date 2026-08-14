"""Backward-compatible launcher for the FunASR transcription service."""

from app.cli import main
from app.main import app

__all__ = ["app"]


if __name__ == "__main__":
    main()
