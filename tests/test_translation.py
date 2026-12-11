"""Summaries in other languages: stored per letter, keyed by the English text, translated by the worker."""
import copy
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom.clock import get_today
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.extraction.provider import CallMeta, ProviderBusy, ProviderConfig, ProviderError
from mailroom.main import create_app
from mailroom.models import DocumentStatus
from mailroom.storage import Storage
from mailroom.translation import current_translations, source_summary, translate_summary
from tests.helpers import as_user, get_or_make_user
from tests.test_pipeline import EXTRACTION, make_doc


class Translator:
    def __init__(self, allows_real=False, raises=None):
        self.config = ProviderConfig("fake", "m", "K", allows_real_letters=allows_real)
        self.calls, self.raises = [], raises

    def translate(self, text, language):
        self.calls.append((text, language))
        if self.raises:
            raise self.raises
        return f"[{language}] {text}", CallMeta("m", 0.1, 1, 1)


def make(session, tmp_path, synthetic=True, status=DocumentStatus.NEEDS_REVIEW, owner="tess"):
    d = make_doc(session, Storage(tmp_path), status=status, synthetic=synthetic, owner=get_or_make_user(session, owner))
    d.extraction = copy.deepcopy(EXTRACTION)
    session.commit()
    return d


def test_the_approved_summary_wins_over_the_models(session, tmp_path):
    d = make(session, tmp_path)
    assert source_summary(d) == "A test letter."
    d.reviewed = {**EXTRACTION, "summary_en": "Corrected summary."}
    assert source_summary(d) == "Corrected summary."
    d.reviewed, d.extraction = None, None
    assert source_summary(d) is None


def test_translation_is_stored_and_not_repeated(session, tmp_path):
    d, p = make(session, tmp_path), Translator()
    translate_summary(session, p, d.id, "hi")
    assert current_translations(d) == {"hi": "[Hindi] A test letter."}
    translate_summary(session, p, d.id, "hi")
    assert len(p.calls) == 1


def test_an_edited_summary_makes_the_stored_translation_stale(session, tmp_path):
    d, p = make(session, tmp_path), Translator()
    translate_summary(session, p, d.id, "de")
    d.reviewed = {**EXTRACTION, "summary_en": "Different now."}
    session.commit()
    assert current_translations(d) == {}
    translate_summary(session, p, d.id, "de")
    assert current_translations(d) == {"de": "[German] Different now."}


def test_a_real_letter_is_not_sent_to_an_uncleared_provider(session, tmp_path):
    d = make(session, tmp_path, synthetic=False)
    with pytest.raises(ProviderError):
        translate_summary(session, Translator(allows_real=False), d.id, "hi")
    translate_summary(session, Translator(allows_real=True), d.id, "hi")
    assert "hi" in current_translations(d)


def test_unsupported_language_and_temporary_errors(session, tmp_path):
    d = make(session, tmp_path)
    for bad in ("en", "fr"):
        with pytest.raises(ProviderError):
            translate_summary(session, Translator(), d.id, bad)
    with pytest.raises(ProviderBusy):
        translate_summary(session, Translator(raises=ProviderBusy("busy")), d.id, "mr")
    assert current_translations(d) == {}


# ---- the API ----
def build(session, tmp_path, name="tess", real_ok=False):
    app = create_app()
    as_user(app, session, name)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path, provider_allows_real_letters=real_ok)
    app.dependency_overrides[get_today] = lambda: date(2025, 3, 1)
    return TestClient(app)


def jobs(session):
    return session.scalar(text("select count(*) from procrastinate_jobs where task_name = 'translate_summary'"))


def test_requesting_a_translation_queues_one_job_and_returns_the_letter(session, tmp_path):
    client, d = build(session, tmp_path), make(session, tmp_path)
    before = jobs(session)
    r = client.post(f"/documents/{d.id}/summary-translation", json={"language": "hi"})
    assert r.status_code == 202 and r.json()["summary_translations"] == {}
    assert jobs(session) == before + 1


def test_a_stored_translation_is_returned_and_nothing_is_queued(session, tmp_path):
    client, d = build(session, tmp_path), make(session, tmp_path)
    translate_summary(session, Translator(), d.id, "hi")
    before = jobs(session)
    r = client.post(f"/documents/{d.id}/summary-translation", json={"language": "hi"})
    assert r.json()["summary_translations"] == {"hi": "[Hindi] A test letter."} and jobs(session) == before
    assert client.get(f"/documents/{d.id}").json()["summary_translations"] == {"hi": "[Hindi] A test letter."}


def test_real_letters_are_refused_when_the_server_is_not_cleared(session, tmp_path):
    d = make(session, tmp_path, synthetic=False)
    assert build(session, tmp_path).post(f"/documents/{d.id}/summary-translation", json={"language": "de"}).status_code == 409
    assert build(session, tmp_path, real_ok=True).post(f"/documents/{d.id}/summary-translation", json={"language": "de"}).status_code == 202


def test_only_supported_languages_are_accepted(session, tmp_path):
    client, d = build(session, tmp_path), make(session, tmp_path)
    for bad in ("en", "fr", ""):
        assert client.post(f"/documents/{d.id}/summary-translation", json={"language": bad}).status_code == 422


def test_translations_are_private_to_the_owner(session, tmp_path):
    d = make(session, tmp_path, owner="tess")
    other = build(session, tmp_path, name="uma")
    assert other.post(f"/documents/{d.id}/summary-translation", json={"language": "hi"}).status_code == 404


def test_a_user_can_choose_a_summary_language(session, tmp_path):
    client = build(session, tmp_path)
    assert client.patch("/auth/me", json={"display_name": "Tess"}).json()["language"] == "en"      # the default
    assert client.patch("/auth/me", json={"language": "mr"}).json()["language"] == "mr"
    assert client.patch("/auth/me", json={"display_name": "Tess T."}).json()["language"] == "mr"     # name change keeps it
    assert client.patch("/auth/me", json={"language": "fr"}).status_code == 422
