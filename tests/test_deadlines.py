"""Deadline engine tests: one per rule, plus a regression over every saved M0 model answer."""
import copy
import json
from datetime import date
from pathlib import Path

import pytest

from mailroom.deadlines import (
    ALREADY_PAST,
    IMPLAUSIBLE_DATE,
    LOOKS_LIKE_DIRECT_DEBIT,
    derive_deadlines,
)
from mailroom.extraction.schema import Extraction
from tests.test_pipeline import EXTRACTION

TODAY = date(2025, 3, 1)
ROOT = Path(__file__).resolve().parent.parent


def make(*deadlines, letter_date="2025-02-20") -> Extraction:
    e = copy.deepcopy(EXTRACTION)
    e["letter_date"] = {"value": letter_date, "quote": "x", "page": 1}
    e["deadlines"] = [
        {"kind": d.get("kind", "response"), "date": d["date"], "description": d.get("description", "Do it."),
         "quote": d.get("quote", f"bis zum {d['date']}"), "page": d.get("page", 1)}
        for d in deadlines
    ]
    return Extraction.model_validate(e)


def only(result):
    assert len(result.deadlines) == 1
    return result.deadlines[0]


def test_a_plain_future_deadline_arms_reminders():
    d = only(derive_deadlines(make({"date": "2025-04-15"}), TODAY))
    assert d.due_date == date(2025, 4, 15) and d.warnings == () and d.arm_reminders


def test_no_candidates_gives_nothing():          # e.g. L08, or "within one month" which the model must not turn into a date
    r = derive_deadlines(make(), TODAY)
    assert r.deadlines == [] and r.dropped == []


def test_impossible_calendar_date_is_dropped_and_reported():
    r = derive_deadlines(make({"date": "2025-02-30", "quote": "bis zum 30.02.2025"}), TODAY)
    assert r.deadlines == []
    assert r.dropped[0].date_text == "2025-02-30" and "calendar" in r.dropped[0].reason


def test_duplicates_collapse_and_the_first_quote_wins():
    r = derive_deadlines(make({"date": "2025-04-15", "quote": "first"}, {"date": "2025-04-15", "quote": "second"}), TODAY)
    assert only(r).quote == "first"


def test_same_date_with_a_different_kind_is_kept_twice():
    r = derive_deadlines(make({"date": "2025-04-15", "kind": "payment_due"}, {"date": "2025-04-15", "kind": "objection"}), TODAY)
    assert len(r.deadlines) == 2


def test_past_deadline_is_kept_but_not_armed():
    d = only(derive_deadlines(make({"date": "2025-02-25"}), TODAY))
    assert d.warnings == (ALREADY_PAST,) and not d.arm_reminders


def test_today_is_not_past():
    assert only(derive_deadlines(make({"date": "2025-03-01"}), TODAY)).arm_reminders


def test_far_future_date_is_flagged():
    d = only(derive_deadlines(make({"date": "2029-03-01"}), TODAY))
    assert IMPLAUSIBLE_DATE in d.warnings and not d.arm_reminders


def test_three_years_ahead_is_still_plausible():
    assert only(derive_deadlines(make({"date": "2028-02-29"}), TODAY)).arm_reminders


def test_date_clearly_before_the_letter_is_flagged():
    d = only(derive_deadlines(make({"date": "2025-01-10"}, letter_date="2025-02-20"), date(2025, 1, 1)))
    assert IMPLAUSIBLE_DATE in d.warnings


def test_unknown_letter_date_skips_the_before_letter_check():
    d = only(derive_deadlines(make({"date": "2025-01-10"}, letter_date=None), date(2025, 1, 1)))
    assert IMPLAUSIBLE_DATE not in d.warnings


@pytest.mark.parametrize("text", [
    "Der Betrag wird am 05.06.2025 von Ihrem Konto abgebucht",
    "Zahlung per SEPA-Lastschrift am 05.06.2025",
    "Wir ziehen den Betrag am 05.06.2025 ein, Einzug erfolgt automatisch",
])
def test_direct_debit_payment_is_flagged_not_armed(text):
    d = only(derive_deadlines(make({"date": "2025-06-05", "kind": "payment_due", "quote": text}), TODAY))
    assert d.warnings == (LOOKS_LIKE_DIRECT_DEBIT,) and not d.arm_reminders


def test_a_normal_payment_deadline_is_armed():
    d = only(derive_deadlines(make({"date": "2025-03-28", "kind": "payment_due", "quote": "Bitte überweisen Sie bis 28.03.2025"}), TODAY))
    assert d.arm_reminders


def test_direct_debit_wording_only_matters_for_payments():
    d = only(derive_deadlines(make({"date": "2026-02-18", "kind": "objection", "quote": "Widerspruch gegen die Lastschrift bis 18.02.2026"}), TODAY))
    assert d.warnings == ()


def test_several_warnings_accumulate():
    d = only(derive_deadlines(make({"date": "2025-01-05", "kind": "payment_due", "quote": "abgebucht am 05.01.2025"}), TODAY))
    assert set(d.warnings) == {ALREADY_PAST, IMPLAUSIBLE_DATE, LOOKS_LIKE_DIRECT_DEBIT}


def test_output_is_sorted_by_date():
    r = derive_deadlines(make({"date": "2025-06-01"}, {"date": "2025-04-01"}, {"date": "2025-05-01"}), TODAY)
    assert [d.due_date.month for d in r.deadlines] == [4, 5, 6]


# ---- regression over the real model answers saved during M0 (synthetic letters) ----
def saved_results():
    for folder in ("gemini-3.5-flash-lite__p3", "gemini-3.5-flash-lite__p3__holdout"):
        for f in sorted((ROOT / "spike" / "results" / folder).glob("*.json")):
            yield pytest.param(f, id=f"{folder.split('__', 1)[1]}/{f.stem}")


@pytest.mark.parametrize("path", list(saved_results()))
def test_engine_on_saved_model_answers(path):
    """Evaluated 'on the day the letter was written': the armed reminders must be exactly the expected deadlines, except
    that the one known model error (H02, a direct-debit date reported as a deadline) must come out switched off."""
    saved = json.loads(path.read_text(encoding="utf-8"))
    expected = json.loads((ROOT / "spike" / "letters" / f"{saved['letter_id']}.expected.json").read_text(encoding="utf-8"))
    extraction = Extraction.model_validate(saved["extraction"])
    letter_day = date.fromisoformat(expected["letter_date"])

    result = derive_deadlines(extraction, today=letter_day)

    armed = sorted(d.due_date.isoformat() for d in result.deadlines if d.arm_reminders)
    assert armed == sorted(expected["deadlines"]), f"{saved['letter_id']}: armed {armed}"
    assert result.dropped == []
    if saved["letter_id"].startswith("H02"):
        flagged = [d for d in result.deadlines if not d.arm_reminders]
        assert [d.due_date.isoformat() for d in flagged] == ["2025-06-05"]
        assert flagged[0].warnings == (LOOKS_LIKE_DIRECT_DEBIT,)
