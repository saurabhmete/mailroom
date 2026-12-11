"""Gemini adapter. Translates vendor errors into ProviderBusy (retry) / ProviderError (give up).
No retry loop here: the job queue owns retries and backoff (one place, visible in the jobs table)."""
import os
import time

from pydantic import ValidationError

from mailroom.extraction.prompt import SYSTEM_PROMPT, USER_PROMPT
from mailroom.extraction.provider import CallMeta, ProviderBusy, ProviderConfig, ProviderError, prepare_image
from mailroom.extraction.schema import Extraction

TIMEOUT_MS = 60_000


class GeminiProvider:
    def __init__(self, config: ProviderConfig):
        from google import genai  # imported here so other adapters (and the tests) don't need the SDK loaded
        from google.genai import types

        self.config = config
        # A hard timeout: without one a stalled connection blocks the worker forever.
        opts: dict = dict(timeout=TIMEOUT_MS)
        if config.force_ipv4:
            import httpx2  # the SDK bundles httpx under this name; binding 0.0.0.0 restricts it to IPv4
            opts["client_args"] = {"transport": httpx2.HTTPTransport(local_address="0.0.0.0")}
        key = os.environ.get(config.api_key_env)
        if not key:
            raise ProviderError(f"environment variable {config.api_key_env} is not set")
        self.client = genai.Client(api_key=key, http_options=types.HttpOptions(**opts))

    def extract(self, pages: list[bytes]) -> tuple[Extraction, CallMeta]:
        from google.genai import errors, types

        parts = []
        for i, data in enumerate(pages, start=1):      # label each page so the model can report page numbers
            parts.append(types.Part.from_text(text=f"Page {i} of {len(pages)}:"))
            parts.append(types.Part.from_bytes(data=prepare_image(data), mime_type="image/jpeg"))
        cfg = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT, response_mime_type="application/json",
            response_schema=Extraction, temperature=0)
        t0 = time.time()
        try:
            resp = self.client.models.generate_content(model=self.config.model, contents=[*parts, USER_PROMPT], config=cfg)
        except errors.ServerError as e:
            raise ProviderBusy(f"Gemini server error {e.code}") from e
        except errors.ClientError as e:
            if e.code == 429:
                raise ProviderBusy("Gemini rate limit (429)") from e
            raise ProviderError(f"Gemini rejected the request ({e.code})") from e
        except Exception as e:                       # timeouts and network errors surface as various SDK/httpx types
            raise ProviderBusy(f"network problem: {type(e).__name__}") from e
        try:
            extraction = Extraction.model_validate_json(resp.text)   # never trust the provider: validate ourselves
        except (ValidationError, ValueError, TypeError) as e:
            raise ProviderError("model answer did not match the schema") from e
        u = resp.usage_metadata
        return extraction, CallMeta(self.config.model, time.time() - t0,
                                    getattr(u, "prompt_token_count", None), getattr(u, "candidates_token_count", None))

    def translate(self, text: str, language: str) -> tuple[str, CallMeta]:
        from google.genai import errors, types

        cfg = types.GenerateContentConfig(
            system_instruction=("You translate short English summaries of German letters. Output only the translation, "
                                "in plain sentences, keeping amounts, dates, names and numbers exactly as written."),
            temperature=0)
        t0 = time.time()
        try:
            resp = self.client.models.generate_content(
                model=self.config.model, contents=f"Translate into {language}:\n\n{text}", config=cfg)
        except errors.ServerError as e:
            raise ProviderBusy(f"Gemini server error {e.code}") from e
        except errors.ClientError as e:
            if e.code == 429:
                raise ProviderBusy("Gemini rate limit (429)") from e
            raise ProviderError(f"Gemini rejected the request ({e.code})") from e
        except Exception as e:
            raise ProviderBusy(f"network problem: {type(e).__name__}") from e
        answer = (resp.text or "").strip()
        if not answer:
            raise ProviderError("the model returned an empty translation")
        u = resp.usage_metadata
        return answer, CallMeta(self.config.model, time.time() - t0,
                                getattr(u, "prompt_token_count", None), getattr(u, "candidates_token_count", None))
