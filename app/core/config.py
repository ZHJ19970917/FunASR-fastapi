from dataclasses import dataclass, field


SUPPORTED_AUDIO_SUFFIXES = {".wav", ".pcm", ".mp3", ".flac", ".m4a"}
SUPPORTED_MODES = ("online", "offline", "2pass")


def parse_chunk_size(value: str) -> list[int]:
    try:
        chunks = [int(item.strip()) for item in value.split(",")]
    except ValueError as error:
        raise ValueError("chunk_size must contain comma-separated integers") from error

    if len(chunks) != 3 or any(item <= 0 for item in chunks):
        raise ValueError("chunk_size must contain exactly three positive integers")
    return chunks


@dataclass
class TranscriptionConfig:
    host: str = "localhost"
    port: int = 10095
    chunk_size: list[int] = field(default_factory=lambda: [5, 10, 5])
    encoder_chunk_look_back: int = 4
    decoder_chunk_look_back: int = 0
    chunk_interval: int = 10
    audio_fs: int = 16000
    ssl: int = 0
    use_itn: bool = True
    mode: str = "2pass"
    words_max_print: int = 10000
    hotwords: str = ""

    @property
    def use_ssl(self) -> bool:
        return bool(self.ssl)

    def update(
        self,
        host: str | None = None,
        port: int | None = None,
        chunk_size: str | None = None,
        use_ssl: bool | None = None,
    ) -> None:
        if host is not None and host.strip():
            self.host = host.strip()
        if port is not None:
            if not 1 <= port <= 65535:
                raise ValueError("port must be between 1 and 65535")
            self.port = port
        if chunk_size is not None:
            self.chunk_size = parse_chunk_size(chunk_size)
        if use_ssl is not None:
            self.ssl = int(use_ssl)


config = TranscriptionConfig()


def get_settings() -> TranscriptionConfig:
    return config
