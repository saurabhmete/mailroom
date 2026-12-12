"""The cost derivation (pure) and its use on confirm/reopen."""
from datetime import date
from decimal import Decimal

import pytest

from mailroom.costs import (
    BALANCE,
    HEALTH_PREMIUM,
    PREPAYMENTS,
    TAX_PAYMENT,
    TAX_REFUND,
    TOTAL,
    categorize,
    derive_consumption,
    derive_costs,
    normalize_unit,
    parse_eur,
)
from mailroom.extraction.schema import Extraction


def sourced(value, quote="q", page=1):
    return {"value": value, "quote": quote, "page": page}


def letter(doc_type="generic", **blocks):
    return Extraction.model_validate({
        "doc_type": doc_type, "doc_type_confidence": 0.9, "sender": sourced("Sender GmbH"),
        "letter_date": sourced("2025-03-15"), "summary_en": "x", "deadlines": [], **blocks})


def utility(direction="owed", balance=215.40, items=(("Heizung (Verbrauch 9.870 kWh)", 812.40), ("Wasser/Abwasser", 356.20)),
            start="2024-01-01", end="2024-12-31",
            consumptions=(("Heizung", 9870, "kWh"), ("Kaltwasser", 62.5, "m³"))):
    return letter("utility_statement", utility={
        "period_start": sourced(start), "period_end": sourced(end), "total_costs_eur": sourced(2184.60),
        "prepayments_eur": sourced(2400.0), "balance_eur": sourced(balance), "balance_direction": direction,
        "line_item_amounts": [a for _, a in items], "line_items": [{"label": l, "amount_eur": a} for l, a in items],
        "consumptions": [{"label": l, "quantity": q, "unit": u, "quote": f"{l} {q} {u}", "page": 1} for l, q, u in consumptions]})


def by_category(result):
    return {r.category: r for r in result.records}


def test_utility_statement_makes_totals_balance_and_one_record_per_line():
    out = derive_costs(utility(direction="credit"))
    cats = by_category(out)
    assert cats[TOTAL].amount == Decimal("2184.60") and cats[PREPAYMENTS].amount == Decimal("2400.00")
    assert cats[BALANCE].amount == Decimal("-215.40")          # a credit is money back: negative
    assert cats["heating"].amount == Decimal("812.40") and cats["water"].amount == Decimal("356.20")
    assert len(out.records) == 5 and out.notes == []
    assert all(r.effective_date == date(2024, 12, 31) and r.period_start == date(2024, 1, 1) for r in out.records)


def test_owed_balance_is_positive():
    assert by_category(derive_costs(utility(direction="owed")))[BALANCE].amount == Decimal("215.40")


def test_balance_without_direction_is_left_out_with_a_note():
    out = derive_costs(utility(direction=None))
    assert BALANCE not in by_category(out)
    assert any("direction" in n for n in out.notes)


def test_missing_period_falls_back_to_the_letter_date():
    out = derive_costs(utility(start=None, end=None))
    assert {r.effective_date for r in out.records} == {date(2025, 3, 15)}
    assert all(r.period_start is None for r in out.records)


def test_impossible_period_date_is_treated_as_missing():
    out = derive_costs(utility(start="2024-02-30", end="2024-12-31"))
    assert out.records[0].period_start is None and out.records[0].effective_date == date(2024, 12, 31)


def test_older_extractions_without_labels_still_load_and_say_so():
    data = utility().model_dump(mode="json")
    del data["utility"]["line_items"]
    out = derive_costs(Extraction.model_validate(data))
    assert {r.category for r in out.records} == {TOTAL, PREPAYMENTS, BALANCE}
    assert any("labels" in n for n in out.notes)


def test_tax_payment_is_positive_and_refund_negative():
    def tax(outcome):
        return letter("tax_notice", tax={"tax_year": 2023, "outcome": outcome, "amount_eur": sourced(1250.5)})
    pay, refund = derive_costs(tax("payment")), derive_costs(tax("refund"))
    assert pay.records[0].category == TAX_PAYMENT and pay.records[0].amount == Decimal("1250.50")
    assert refund.records[0].category == TAX_REFUND and refund.records[0].amount == Decimal("-1250.50")
    assert pay.records[0].period_start == date(2023, 1, 1) and pay.records[0].effective_date == date(2023, 12, 31)
    assert derive_costs(tax("zero")).records == []


def test_health_premium_in_euro_becomes_a_record_and_a_percentage_does_not():
    def health(rate):
        return letter("health_insurance_premium_change", health={
            "old_rate": sourced("400,00 €"), "new_rate": sourced(rate), "effective_date": sourced("2025-04-01")})
    ok = derive_costs(health("412,80 €"))
    assert ok.records[0].category == HEALTH_PREMIUM and ok.records[0].amount == Decimal("412.80")
    assert ok.records[0].effective_date == date(2025, 4, 1)
    pct = derive_costs(health("1,70 %"))
    assert pct.records == [] and pct.notes


def test_generic_letters_make_no_cost_records():
    assert derive_costs(letter()).records == []


@pytest.mark.parametrize("label,category", [
    ("Heizung (Verbrauch 9.870 kWh)", "heating"), ("Wasser/Abwasser", "water"), ("Müllabfuhr", "waste"),
    ("Gebäudeversicherung", "insurance"), ("Grundsteuer", "property_tax"), ("Hausmeister", "caretaker"),
    ("Gebäudereinigung", "cleaning"), ("Allgemeinstrom", "common_electricity"), ("Strom (Arbeits- und Grundpreis)", "electricity"), ("Aufzug", "elevator"),
    ("Sonstiges", "other"), ("", "other")])
def test_labels_are_sorted_into_categories(label, category):
    assert categorize(label) == category


@pytest.mark.parametrize("text,value", [("412,80 €", "412.80"), ("1.234,5 EUR", "1234.50"), ("90 €", "90.00"),
                                        ("1,70 %", None), ("abc", None), (None, None)])
def test_parse_eur(text, value):
    assert parse_eur(text) == (Decimal(value) if value else None)


# ---- consumption (decision 023) ----
def test_consumption_records_carry_quantity_unit_and_period():
    out = derive_consumption(utility())
    assert out.notes == []
    heating, water = out.records
    assert (heating.category, heating.quantity, heating.unit) == ("heating", Decimal("9870.000"), "kWh")
    assert (water.category, water.quantity, water.unit) == ("water", Decimal("62.500"), "m³")
    assert heating.effective_date == date(2024, 12, 31) and heating.period_start == date(2024, 1, 1)
    assert heating.quote == "Heizung 9870 kWh" and heating.page == 1


@pytest.mark.parametrize("unit,qty,expected", [("KWH", "5", ("kWh", "5")), ("m3", "2", ("m³", "2")), ("cbm", "2", ("m³", "2")),
                                               ("MWh", "1.5", ("kWh", "1500.0")), (" Einheiten ", "7", ("Einheiten", "7"))])
def test_units_are_normalised_and_mwh_becomes_kwh(unit, qty, expected):
    assert normalize_unit(unit, Decimal(qty)) == (expected[0], Decimal(expected[1]))


def test_consumption_without_unit_or_negative_is_left_out_with_a_note():
    out = derive_consumption(utility(consumptions=(("Heizung", 100, " "), ("Wasser", -3, "m³"), ("Strom", 50, "kWh"))))
    assert [r.label for r in out.records] == ["Strom"]
    assert len(out.notes) == 2


def test_consumption_only_for_utility_statements_and_not_in_costs():
    assert derive_consumption(letter()).records == []
    assert all(r.category not in ("heating",) or r.amount != Decimal("9870") for r in derive_costs(utility()).records)


def test_older_extractions_without_consumptions_still_load():
    data = utility().model_dump(mode="json")
    del data["utility"]["consumptions"]
    assert derive_consumption(Extraction.model_validate(data)).records == []


def test_consumption_without_any_date_is_not_recorded():
    data = utility(start=None, end=None).model_dump(mode="json")
    data["letter_date"]["value"] = None
    out = derive_consumption(Extraction.model_validate(data))
    assert out.records == [] and out.notes


def test_erdgas_is_heating():
    assert categorize("Erdgas") == "heating"
