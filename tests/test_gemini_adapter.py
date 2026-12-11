"""Gemini adapter: vendor errors are translated into 'retry' or 'give up'. The network call is stubbed."""
import io
import json
from types import SimpleNamespace

import pytest
from google.genai import errors
from PIL import Image

from mailroom.extraction.gemini import GeminiProvider
from mailroom.extraction.provider import ProviderBusy, ProviderConfig, ProviderError
from tests.test_pipeline import EXTRACTION


def jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (40, 40)).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("TEST_KEY_VAR", "not-a-real-key")
    return GeminiProvider(ProviderConfig("gemini", "m", "TEST_KEY_VAR", allows_real_letters=False))


def stub(provider, monkeypatch, result=None, raises=None):
    seen = {}

    def fake(model, contents, config):
        seen["contents"] = contents
        if raises:
            raise raises
        return result
    monkeypatch.setattr(provider.client.models, "generate_content", fake)
    return seen


def test_missing_key_is_a_permanent_error(monkeypatch):
    monkeypatch.delenv("NOPE_KEY", raising=False)
    with pytest.raises(ProviderError):
        GeminiProvider(ProviderConfig("gemini", "m", "NOPE_KEY", allows_real_letters=False))


def test_success_labels_pages_and_reads_usage(provider, monkeypatch):
    resp = SimpleNamespace(text=json.dumps(EXTRACTION), usage_metadata=SimpleNamespace(prompt_token_count=7, candidates_token_count=3))
    seen = stub(provider, monkeypatch, result=resp)
    extraction, meta = provider.extract([jpeg(), jpeg()])
    assert extraction.sender.value == "Test GmbH"
    assert (meta.input_tokens, meta.output_tokens) == (7, 3)
    labels = [getattr(c, "text", None) for c in seen["contents"] if getattr(c, "text", None)]
    assert labels[:2] == ["Page 1 of 2:", "Page 2 of 2:"]


@pytest.mark.parametrize("exc", [
    errors.ServerError(503, {"error": {"message": "overloaded"}}),
    errors.ClientError(429, {"error": {"message": "quota"}}),
    TimeoutError("slow"),
])
def test_temporary_problems_become_provider_busy(provider, monkeypatch, exc):
    stub(provider, monkeypatch, raises=exc)
    with pytest.raises(ProviderBusy):
        provider.extract([jpeg()])


def test_bad_request_is_permanent(provider, monkeypatch):
    stub(provider, monkeypatch, raises=errors.ClientError(400, {"error": {"message": "bad"}}))
    with pytest.raises(ProviderError):
        provider.extract([jpeg()])


def test_answer_not_matching_schema_is_permanent(provider, monkeypatch):
    stub(provider, monkeypatch, result=SimpleNamespace(text='{"doc_type": "banana"}', usage_metadata=None))
    with pytest.raises(ProviderError):
        provider.extract([jpeg()])


def test_phone_photos_with_an_exif_rotation_are_sent_upright():
    """A landscape file flagged 'rotate 90 degrees' is a portrait letter: the model must be shown it that way."""
    from mailroom.extraction.provider import prepare_image
    img = Image.new("RGB", (1600, 1000), (200, 200, 200))
    exif = Image.Exif()
    exif[0x0112] = 6
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    out = Image.open(io.BytesIO(prepare_image(buf.getvalue())))
    assert out.height > out.width
    assert prepare_image(jpeg()) and Image.open(io.BytesIO(prepare_image(jpeg()))).size == (40, 40)     # plain images unchanged


def test_translate_sends_only_the_text_and_returns_the_answer(provider, monkeypatch):
    resp = SimpleNamespace(text="  Ein Brief.  ", usage_metadata=SimpleNamespace(prompt_token_count=5, candidates_token_count=2))
    seen = stub(provider, monkeypatch, result=resp)
    text, meta = provider.translate("A letter.", "German")
    assert text == "Ein Brief." and (meta.input_tokens, meta.output_tokens) == (5, 2)
    assert isinstance(seen["contents"], str) and "German" in seen["contents"] and "A letter." in seen["contents"]   # no images


def test_translate_errors_follow_the_same_rules(provider, monkeypatch):
    stub(provider, monkeypatch, raises=errors.ServerError(503, {"error": {"message": "x"}}))
    with pytest.raises(ProviderBusy):
        provider.translate("A letter.", "Hindi")
    stub(provider, monkeypatch, result=SimpleNamespace(text="  ", usage_metadata=None))
    with pytest.raises(ProviderError):
        provider.translate("A letter.", "Hindi")
