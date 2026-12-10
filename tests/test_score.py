"""Tests for the scorer. A scorer that silently passes wrong answers is worse than no scorer,
so every error type gets a test with a planted mistake."""
import copy

from score import (
    compare_deadlines,
    compare_field,
    deadline_page_errors,
    norm_rate,
    parse_de_number,
    quote_issues,
    quote_supports,
    score_letter,
    summarize,
)

# --- a correct extraction for letter L06 (tax, payment, one deadline) --------------------------------
L06_EXPECTED = {
    "doc_type": "tax_notice", "letter_date": "2024-08-13", "sender": "Finanzamt",
    "fields": {"tax.tax_year": 2022, "tax.outcome": "payment", "tax.amount_eur": 764.50},
    "deadlines": ["2024-09-16"],
}
L06_GOOD = {
    "doc_type": "tax_notice",
    "sender": {"value": "Finanzamt Hamburg-Nord", "quote": "Finanzamt Hamburg-Nord", "page": 1},
    "letter_date": {"value": "2024-08-13", "quote": "Hamburg, 13.08.2024", "page": 1},
    "deadlines": [{"kind": "payment_due", "date": "2024-09-16", "description": "Pay",
                   "quote": "Bitte zahlen Sie den Nachzahlungsbetrag bis zum 16.09.2024.", "page": 1}],
    "tax": {"tax_year": 2022, "outcome": "payment",
            "amount_eur": {"value": 764.5, "quote": "Nachzahlung 764,50 €", "page": 1}},
}


def good():
    return copy.deepcopy(L06_GOOD)


# --- deadlines: the rule from the design doc ---------------------------------------------------------
def test_deadlines_all_correct():
    r = compare_deadlines(["2025-01-31"], ["2025-01-31"])
    assert (r.correct, r.missed, r.severe) == (["2025-01-31"], [], [])


def test_missing_deadline_is_missed_not_severe():
    r = compare_deadlines(["2025-01-31"], [])
    assert r.missed == ["2025-01-31"] and r.severe == []


def test_wrong_date_is_severe_and_also_missed():
    r = compare_deadlines(["2025-01-31"], ["2025-01-13"])     # digits swapped
    assert r.severe == ["2025-01-13"] and r.missed == ["2025-01-31"] and r.correct == []


def test_invented_deadline_when_none_expected_is_severe():
    r = compare_deadlines([], ["2025-05-01"])
    assert r.severe == ["2025-05-01"]


def test_no_deadline_expected_and_none_given_is_clean():
    r = compare_deadlines([], [])
    assert (r.correct, r.missed, r.severe) == ([], [], [])


def test_duplicate_extracted_dates_do_not_double_count():
    r = compare_deadlines(["2025-01-31"], ["2025-01-31", "2025-01-31"])
    assert r.correct == ["2025-01-31"] and r.severe == []


def test_page_error_detected():
    errs = deadline_page_errors({"2025-05-15": 2}, [{"date": "2025-05-15", "page": 1}])
    assert errs and "page 1" in errs[0]
    assert deadline_page_errors({"2025-05-15": 2}, [{"date": "2025-05-15", "page": 2}]) == []


# --- field comparison -------------------------------------------------------------------------------
def test_amount_within_half_a_cent_ok_but_swapped_digits_fail():
    assert compare_field("utility.total_costs_eur", 2184.60, 2184.6)
    assert not compare_field("utility.total_costs_eur", 2184.60, 2148.60)
    assert not compare_field("utility.total_costs_eur", 2184.60, None)


def test_balance_direction_must_match():
    """A credit reported as 'owed' would arm a payment reminder for money you are owed."""
    assert compare_field("utility.balance_direction", "credit", "credit")
    assert not compare_field("utility.balance_direction", "credit", "owed")
    assert not compare_field("utility.balance_direction", "credit", None)


def test_signed_balance_is_derived_by_code_not_model():
    from schema import SourcedDate, SourcedNum, UtilityFacts
    def util(value, direction):
        return UtilityFacts(period_start=SourcedDate(), period_end=SourcedDate(), total_costs_eur=SourcedNum(),
                            prepayments_eur=SourcedNum(), balance_eur=SourcedNum(value=value),
                            balance_direction=direction, line_item_amounts=[])
    assert util(215.40, "credit").signed_balance() == -215.40
    assert util(250.10, "owed").signed_balance() == 250.10
    assert util(250.10, None).signed_balance() is None          # unknown direction: no guessing
    assert util(None, "owed").signed_balance() is None


def test_line_items_order_independent_but_missing_item_fails():
    exp = [94.30, 148.90, 205.50]
    assert compare_field("utility.line_item_amounts", exp, [205.5, 94.3, 148.9])
    assert not compare_field("utility.line_item_amounts", exp, [205.5, 94.3])


def test_rates_normalised_but_units_not_confused():
    assert norm_rate("1,70 %") == norm_rate("1.70%")
    assert norm_rate("412,80 €") == norm_rate("412.80 EUR")
    assert not compare_field("health.new_rate", "2,29 %", "2,29 €")
    assert not compare_field("health.new_rate", "2,29 %", "2,92 %")


def test_sender_is_case_insensitive_substring():
    assert compare_field("sender", "Müller", "Hausverwaltung MÜLLER GmbH")
    assert not compare_field("sender", "Müller", "Hausverwaltung Meier GmbH")


def test_dates_exact():
    assert compare_field("letter_date", "2025-03-15", "2025-03-15")
    assert not compare_field("letter_date", "2025-03-15", "2025-03-16")


def test_parse_de_number():
    assert parse_de_number("5.021,75 €") == 5021.75
    assert parse_de_number("764,50") == 764.5
    assert parse_de_number("kein Betrag") is None


# --- quote check: catches well-formed but wrong values ----------------------------------------------
def test_quote_supports_amounts_in_german_notation():
    assert quote_supports(764.5, "Nachzahlung ... 764,50 €")
    assert quote_supports(5021.75, "Summe 5.021,75 €")
    assert not quote_supports(764.5, "Nachzahlung ... 764,05 €")       # misread digits
    assert not quote_supports(764.5, None)


def test_quote_supports_dates():
    assert quote_supports("2024-09-16", "bis zum 16.09.2024")
    assert not quote_supports("2024-09-16", "bis zum 19.09.2024")


def test_quote_issues_finds_bad_deadline_quote_and_bad_amount_quote():
    ex = good()
    assert quote_issues(ex) == []
    ex["deadlines"][0]["quote"] = "Bitte zahlen Sie bis zum 19.09.2024."
    ex["tax"]["amount_eur"]["quote"] = "Nachzahlung 764,05 €"
    assert len(quote_issues(ex)) == 2


# --- whole-letter scoring with planted mistakes ------------------------------------------------------
def test_perfect_extraction_scores_clean():
    s = score_letter("L06", good(), L06_EXPECTED)
    assert s.doc_type_ok and all(f.ok for f in s.fields)
    assert s.deadlines.severe == [] and s.deadlines.missed == [] and s.quote_issues == []


def test_wrong_doc_type_detected():
    ex = good(); ex["doc_type"] = "generic"
    assert not score_letter("L06", ex, L06_EXPECTED).doc_type_ok


def test_swapped_digits_in_amount_detected():
    ex = good(); ex["tax"]["amount_eur"]["value"] = 746.5
    s = score_letter("L06", ex, L06_EXPECTED)
    assert [f.name for f in s.fields if not f.ok] == ["tax.amount_eur"]


def test_missing_block_fails_fields_without_crashing():
    ex = good(); ex["tax"] = None
    s = score_letter("L06", ex, L06_EXPECTED)
    assert {f.name for f in s.fields if not f.ok} == {"tax.tax_year", "tax.outcome", "tax.amount_eur"}


def test_computed_einspruch_date_is_flagged_severe():
    """The L06 trap: the letter says 'one month', the model must not compute a date."""
    ex = good()
    ex["deadlines"].append({"kind": "objection", "date": "2024-09-13", "description": "Einspruch",
                            "quote": "innerhalb eines Monats nach Bekanntgabe", "page": 1})
    s = score_letter("L06", ex, L06_EXPECTED)
    assert s.deadlines.severe == ["2024-09-13"]
    assert s.quote_issues          # and the quote does not contain that date either


def test_summary_counts_precision_recall_and_severe():
    a = score_letter("A", good(), L06_EXPECTED)
    bad = good(); bad["deadlines"][0]["date"] = "2024-09-19"
    b = score_letter("B", bad, L06_EXPECTED)
    t = summarize([a, b])
    assert t["dl_correct"] == 1 and t["dl_missed"] == 1 and t["dl_severe"] == 1
    assert t["precision"] == (1, 2) and t["recall"] == (1, 2)
