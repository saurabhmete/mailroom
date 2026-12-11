"""Summaries in the reader's language (decision 022).

The model reads the letter once and writes the English summary. A translation is a second, small, text-only call
that sees ONLY that summary (not the letter images). It runs in the worker (the only process holding the provider key),
and the result is cached on the document, keyed by a hash of the English text it came from, so an edited summary never
shows a stale translation."""
import hashlib
import uuid
from typing import Any

from sqlalchemy.orm import Session

from mailroom.extraction.provider import Provider, ProviderError
from mailroom.models import Document

LANGUAGES = {"en": "English", "de": "German", "hi": "Hindi", "mr": "Marathi"}


def source_summary(doc: Document) -> str | None:
    """The English summary a person approved if there is one, else what the model wrote."""
    for data in (doc.reviewed, doc.extraction):
        text = (data or {}).get("summary_en")
        if isinstance(text, str) and text.strip():
            return text.strip()
    return None


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def current_translations(doc: Document) -> dict[str, str]:
    """Cached translations that still match the current English summary."""
    source = source_summary(doc)
    if source is None:
        return {}
    wanted = _fingerprint(source)
    return {lang: entry["text"] for lang, entry in (doc.summaries or {}).items()
            if isinstance(entry, dict) and entry.get("for") == wanted and isinstance(entry.get("text"), str)}


def translate_summary(session: Session, provider: Provider, document_id: uuid.UUID, language: str) -> None:
    """Translate and store. Same safety rule as extraction: text derived from a real letter only goes to a provider
    cleared for real letters. Raises ProviderBusy for the queue to retry; ProviderError is permanent."""
    if language not in LANGUAGES or language == "en":
        raise ProviderError(f"unsupported target language {language!r}")
    doc = session.get(Document, document_id, with_for_update=True)
    if doc is None:
        return
    source = source_summary(doc)
    if source is None or language in current_translations(doc):
        return
    if not doc.is_synthetic and not provider.config.allows_real_letters:
        raise ProviderError("this letter is real and the configured provider is not cleared for real letters")
    text, _ = provider.translate(source, LANGUAGES[language])
    entries: dict[str, Any] = dict(doc.summaries or {})
    entries[language] = {"for": _fingerprint(source), "text": text.strip()}
    doc.summaries = entries
    session.commit()
