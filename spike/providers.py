"""SUPERSEDED by mailroom.extraction.gemini (bytes in, typed errors, no internal retry loop). Kept so the M0 batch scripts still run.
Provider layer (decision 004). The rest of the code only knows `Provider.extract`.
Vendor SDKs are imported inside adapters only."""
import io
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from PIL import Image
from prompt import SYSTEM_PROMPT, USER_PROMPT
from schema import Extraction

SYNTHETIC_DIR = Path(__file__).parent / "letters"
MAX_PAGES = 10   # decision 005: more pages than this is rejected (later: needs_review)
MAX_SIDE = 1600  # downscale phone photos before upload: fewer tokens, faster, smaller payload


@dataclass(frozen=True)
class ProviderConfig:
    provider: str                 # "gemini", later "anthropic", "openai", "ollama"
    model: str
    api_key_env: str              # NAME of the env var holding the key, never the key itself
    allows_real_letters: bool     # False for free tiers that may train on inputs
    base_url: str | None = None
    force_ipv4: bool = False      # workaround for hosts whose IPv6 route exists but doesn't work (this Pi's Wi-Fi)


@dataclass
class CallMeta:
    model: str
    latency_s: float
    input_tokens: int | None
    output_tokens: int | None
    attempts: int = 1


class Provider(Protocol):
    config: ProviderConfig
    def extract(self, image_paths: list[Path]) -> tuple[Extraction, CallMeta]: ...


def assert_allowed(config: ProviderConfig, image_paths: list[Path]) -> None:
    """Refuse to send anything outside spike/letters/ through a provider that isn't cleared for real letters."""
    if config.allows_real_letters:
        return
    for p in image_paths:
        if SYNTHETIC_DIR.resolve() not in Path(p).resolve().parents:
            raise PermissionError(f"{p} is not a synthetic letter; {config.provider} is configured as not cleared for real letters")


def prepare_image(path: Path) -> bytes:
    img = Image.open(path).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


class GeminiProvider:
    def __init__(self, config: ProviderConfig):
        from google import genai  # imported here so other adapters don't need the SDK
        self.config = config
        self._genai = genai
        from google.genai import types as _t
        # a hard timeout: without one, a stalled connection blocks forever and our retry loop never runs
        opts = dict(timeout=60_000)
        if config.force_ipv4:
            # The SDK bundles httpx as `httpx2`. Binding the local socket to 0.0.0.0 restricts it to IPv4,
            # so it skips the unreachable IPv6 addresses that DNS returns first.
            import httpx2
            opts["client_args"] = {"transport": httpx2.HTTPTransport(local_address="0.0.0.0")}
        self.client = genai.Client(api_key=os.environ[config.api_key_env],
                                   http_options=_t.HttpOptions(**opts))

    def extract(self, image_paths: list[Path]) -> tuple[Extraction, CallMeta]:
        assert_allowed(self.config, image_paths)
        from google.genai import errors, types
        if len(image_paths) > MAX_PAGES:
            raise ValueError(f"{len(image_paths)} pages exceeds MAX_PAGES={MAX_PAGES}")
        # Label every page so the model knows the order and can report page numbers back to us.
        parts = []
        for i, p in enumerate(image_paths, start=1):
            parts.append(types.Part.from_text(text=f"Page {i} of {len(image_paths)}:"))
            parts.append(types.Part.from_bytes(data=prepare_image(p), mime_type="image/jpeg"))
        cfg = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=Extraction,
            temperature=0,
        )
        attempts, delay = 0, 8.0
        while True:
            attempts += 1
            t0 = time.time()
            try:
                resp = self.client.models.generate_content(
                    model=self.config.model, contents=[*parts, USER_PROMPT], config=cfg)
                break
            except (errors.ServerError, errors.ClientError) as e:
                retryable = isinstance(e, errors.ServerError) or getattr(e, "code", None) == 429
                print(f"[gemini] attempt {attempts} failed: {type(e).__name__} {getattr(e, 'code', '')} retryable={retryable}", file=sys.stderr, flush=True)
                if not retryable or attempts >= 5:
                    raise
                time.sleep(delay)   # free tiers throttle per minute: back off and retry
                delay *= 2
        extraction = Extraction.model_validate_json(resp.text)   # our own check, never trust the provider
        u = resp.usage_metadata
        return extraction, CallMeta(self.config.model, time.time() - t0,
                                    getattr(u, "prompt_token_count", None),
                                    getattr(u, "candidates_token_count", None), attempts)


GEMINI_CHEAPEST = ProviderConfig(
    provider="gemini", model="gemini-3.5-flash-lite", api_key_env="GEMINI_API_KEY",
    allows_real_letters=False,  # free-tier key: may train on inputs
    force_ipv4=True)            # this Pi: IPv6 route is advertised but traffic never arrives
