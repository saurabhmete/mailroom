"""Provider interface (decision 004). The pipeline only knows `Provider.extract`; vendor SDKs live in adapters."""
import io
from dataclasses import dataclass
from typing import Protocol

from PIL import Image, ImageOps

from mailroom.extraction.schema import Extraction

MAX_SIDE = 1600   # downscale phone photos before upload: fewer tokens, faster, smaller payload


class ProviderBusy(Exception):
    """Temporary: rate limit or overload (HTTP 429/5xx, timeouts). The job should be retried later."""


class ProviderError(Exception):
    """Permanent: bad request, bad key, unusable answer. Retrying the same call will not help."""


@dataclass(frozen=True)
class ProviderConfig:
    provider: str                 # "gemini", later "anthropic", "openai", "ollama"
    model: str
    api_key_env: str              # NAME of the env var holding the key, never the key itself
    allows_real_letters: bool     # False for free tiers that may train on inputs
    force_ipv4: bool = False      # for hosts whose IPv6 route is advertised but broken (this Pi's Wi-Fi)


@dataclass
class CallMeta:
    model: str
    latency_s: float
    input_tokens: int | None
    output_tokens: int | None


class Provider(Protocol):
    config: ProviderConfig

    def extract(self, pages: list[bytes]) -> tuple[Extraction, CallMeta]:
        """pages: raw image bytes in reading order."""
        ...

    def translate(self, text: str, language: str) -> tuple[str, CallMeta]:
        """Translate a short English text (a letter summary) into `language` (an English name such as 'Hindi')."""
        ...


def prepare_image(data: bytes) -> bytes:
    # Phone cameras often store a sideways picture plus an EXIF "rotate me" flag. Browsers honour the flag; this
    # re-encode drops it, so apply it first or the model would be shown a sideways letter.
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()
