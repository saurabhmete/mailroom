"""Turning a human-confirmed letter into normalized cost records (decision 021).

Pure functions, no database, no clock: `derive_costs(reviewed)` is tested directly, like the deadline engine.
Sign convention for every record: POSITIVE = money the reader pays, NEGATIVE = money the reader gets back.
The model reports unsigned amounts and a direction; code decides the sign (decision 006)."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from mailroom.extraction.schema import Extraction

# First match wins, so order matters ("Gebäudereinigung" is cleaning, "Gebäudeversicherung" insurance).
# Keywords are matched as lowercase substrings of the label as printed in the letter.
_CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("heating", ("heiz", "wärme", "waerme", "brennstoff", "fernwärme", "erdgas")),
    ("water", ("wasser", "abwasser")),
    ("waste", ("müll", "muell", "abfall")),
    ("insurance", ("versicherung",)),
    ("property_tax", ("grundsteuer",)),
    ("caretaker", ("hausmeister", "hauswart")),
    ("cleaning", ("reinigung",)),
    ("garden", ("garten", "grünanlage", "gruenanlage")),
    ("elevator", ("aufzug", "fahrstuhl")),
    ("common_electricity", ("allgemeinstrom", "treppenlicht", "beleuchtung", "hausstrom")),
    ("electricity", ("strom",)),     # after the common-area words above: "Allgemeinstrom" also contains "strom"
    ("chimney", ("schornstein",)),
    ("cable_tv", ("kabel", "antenne")),
]

# Categories that are not a cost line of a statement but a summary figure or another letter type.
TOTAL = "utility_total"
PREPAYMENTS = "utility_prepayments"
BALANCE = "utility_balance"
HEALTH_PREMIUM = "health_premium"
TAX_PAYMENT = "tax_payment"
TAX_REFUND = "tax_refund"


def categorize(label: str) -> str:
    low = label.lower()
    return next((cat for cat, words in _CATEGORY_KEYWORDS if any(w in low for w in words)), "other")


@dataclass(frozen=True)
class CostDraft:
    category: str
    label: str
    amount: Decimal                  # signed, 2 decimals
    effective_date: date             # the day the record is charted at (period end, else start, else letter date)
    period_start: date | None = None
    period_end: date | None = None
    quote: str | None = None
    page: int | None = None


@dataclass(frozen=True)
class CostResult:
    records: list[CostDraft]
    notes: list[str]                 # why something was NOT turned into a record (shown at review, not silently lost)


def _money(x: float) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None          # the schema only checks the shape; 2025-02-30 is not a date


_EUR_RATE = re.compile(r"^\s*(\d{1,3}(?:\.\d{3})*|\d+)(?:,(\d{1,2}))?\s*(?:€|eur|euro)\s*$", re.IGNORECASE)


def parse_eur(text: str | None) -> Decimal | None:
    """'412,80 €' -> 412.80, '1.234,50 EUR' -> 1234.50. A percentage ('1,70 %') or anything else -> None."""
    m = _EUR_RATE.match(text or "")
    if not m:
        return None
    return Decimal(f"{m.group(1).replace('.', '')}.{(m.group(2) or '0').ljust(2, '0')}")


def derive_costs(r: Extraction) -> CostResult:
    records: list[CostDraft] = []
    notes: list[str] = []
    letter_date = _date(r.letter_date.value)

    if r.doc_type == "utility_statement" and r.utility:
        u = r.utility
        start, end = _date(u.period_start.value), _date(u.period_end.value)
        effective = end or start or letter_date
        if effective is None:
            notes.append("utility statement has no billing period and no letter date: no cost records were made")
        else:
            def add(category: str, label: str, amount: Decimal, node=None) -> None:
                records.append(CostDraft(category, label, amount, effective, start, end,
                                         getattr(node, "quote", None), getattr(node, "page", None)))
            if u.total_costs_eur.value is not None:
                add(TOTAL, "Total costs", _money(u.total_costs_eur.value), u.total_costs_eur)
            if u.prepayments_eur.value is not None:
                add(PREPAYMENTS, "Prepayments", _money(u.prepayments_eur.value), u.prepayments_eur)
            signed = u.signed_balance()
            if signed is not None:
                add(BALANCE, "Balance (owed)" if signed >= 0 else "Balance (credit)", _money(signed), u.balance_eur)
            elif u.balance_eur.value is not None:
                notes.append("the balance has no direction (owed or credit): it was left out")
            for item in u.line_items:
                add(categorize(item.label), item.label, _money(item.amount_eur))
            if u.line_item_amounts and not u.line_items:
                notes.append("cost lines have no labels (read before labels existed): only the totals were recorded")

    elif r.doc_type == "tax_notice" and r.tax:
        t = r.tax
        if t.amount_eur.value is None or t.outcome in (None, "zero"):
            notes.append("tax notice without an amount or with a zero result: no cost record")
        else:
            year = t.tax_year
            start, end = (date(year, 1, 1), date(year, 12, 31)) if year and 1900 < year < 2200 else (None, None)
            effective = end or letter_date
            if effective is None:
                notes.append("tax notice has no tax year and no letter date: no cost record")
            else:
                paid = t.outcome == "payment"
                records.append(CostDraft(TAX_PAYMENT if paid else TAX_REFUND, "Income tax " + ("payment" if paid else "refund"),
                                         _money(t.amount_eur.value if paid else -t.amount_eur.value), effective, start, end,
                                         t.amount_eur.quote, t.amount_eur.page))

    elif r.doc_type == "health_insurance_premium_change" and r.health:
        h = r.health
        new_amount, when = parse_eur(h.new_rate.value), _date(h.effective_date.value)
        if new_amount is None:
            notes.append("the new rate is not a euro amount (for example a percentage): no cost record")
        elif when is None:
            notes.append("the premium change has no effective date: no cost record")
        else:
            records.append(CostDraft(HEALTH_PREMIUM, "Monthly premium from the change", new_amount, when, when, None,
                                     h.new_rate.quote, h.new_rate.page))
    return CostResult(records, notes)


# ---- consumption (decision 023): physical quantities, kept apart from money so they are never summed with it ----
_UNIT_NAMES = {"kwh": "kWh", "mwh": "MWh", "m3": "m³", "m³": "m³", "cbm": "m³", "l": "l", "liter": "l", "litre": "l"}


@dataclass(frozen=True)
class ConsumptionDraft:
    category: str
    label: str
    quantity: Decimal                # 3 decimals, in `unit`
    unit: str
    effective_date: date
    period_start: date | None = None
    period_end: date | None = None
    quote: str | None = None
    page: int | None = None


@dataclass(frozen=True)
class ConsumptionResult:
    records: list[ConsumptionDraft]
    notes: list[str]


def normalize_unit(unit: str, quantity: Decimal) -> tuple[str, Decimal]:
    """'m3' / 'cbm' -> m³, 'KWH' -> kWh. MWh is converted to kWh so one chart never mixes the two; any other unit is kept
    as printed (a chart groups by unit, so it can never add kWh to m³)."""
    cleaned = unit.strip()
    name = _UNIT_NAMES.get(cleaned.lower().replace(" ", ""), cleaned)
    if name == "MWh":
        return "kWh", quantity * 1000
    return name, quantity


def derive_consumption(r: Extraction) -> ConsumptionResult:
    """Consumption figures of a confirmed utility statement. Same dating rule as the costs: end of the billing period,
    else its start, else the letter date."""
    records: list[ConsumptionDraft] = []
    notes: list[str] = []
    if r.doc_type != "utility_statement" or not r.utility:
        return ConsumptionResult(records, notes)
    u = r.utility
    start, end = _date(u.period_start.value), _date(u.period_end.value)
    effective = end or start or _date(r.letter_date.value)
    if u.consumptions and effective is None:
        notes.append("utility statement has no billing period and no letter date: consumption was not recorded")
        return ConsumptionResult(records, notes)
    for c in u.consumptions:
        if not c.unit.strip() or c.quantity < 0:
            notes.append(f"consumption '{c.label}' has no unit or a negative amount: it was left out")
            continue
        qty = Decimal(str(c.quantity)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        unit, qty = normalize_unit(c.unit, qty)
        records.append(ConsumptionDraft(categorize(c.label), c.label, qty, unit, effective, start, end, c.quote, c.page))
    return ConsumptionResult(records, notes)
