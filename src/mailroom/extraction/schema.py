"""What the LLM must return for one letter. DRAFT: author to review and edit.

Design choices (see docs/decisions.md when settled):
  1. One model with optional per-type blocks (utility / health / tax), not a union.
     Simple, and every provider's structured-output mode handles it.
  2. Important values are "sourced": value + verbatim quote from the letter.
     The quote lets code check the value really appears in the letter, and lets the UI show it.
  3. Unknown = null. The model must never guess or compute.
  4. No signed numbers: the model reports an unsigned amount plus a direction enum; code derives the sign
     (decision 006). Dates are ISO strings (YYYY-MM-DD), amounts are plain EUR floats. Only features every
     provider supports (no unions of types, no $ref tricks beyond simple nested models).
The field descriptions are sent to the model as part of the schema, so they act as prompt text.
"""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

DocType = Literal["utility_statement", "health_insurance_premium_change", "tax_notice", "generic"]
DeadlineKind = Literal["payment_due", "objection", "cancellation", "response", "submit_document", "other"]

ISO_DATE = r"^\d{4}-\d{2}-\d{2}$"


class SourcedStr(BaseModel):
    value: str | None = Field(None, description="Exactly as printed. null if the letter does not say.")
    quote: str | None = Field(None, description="Short verbatim snippet of the letter containing the value.")
    page: int | None = Field(None, ge=1, description="1-based page number where the quote appears.")


class SourcedNum(BaseModel):
    value: float | None = Field(None, description="Number only (EUR amounts as 1234.56, percentages as 2.29). null if not stated.")
    quote: str | None = Field(None, description="Short verbatim snippet of the letter containing the value.")
    page: int | None = Field(None, ge=1, description="1-based page number where the quote appears.")


class SourcedDate(BaseModel):
    value: str | None = Field(None, pattern=ISO_DATE, description="ISO date YYYY-MM-DD. null if the letter gives no explicit date.")
    quote: str | None = Field(None, description="Short verbatim snippet of the letter containing the date.")
    page: int | None = Field(None, ge=1, description="1-based page number where the quote appears.")


class Deadline(BaseModel):
    kind: DeadlineKind
    date: str = Field(pattern=ISO_DATE, description=(
        "A date printed in the letter by which the reader must act. NOT effective dates, "
        "past dates or dates of other events. NEVER compute a date from a period like 'within one month'."))
    description: str = Field(description="What must be done by that date, in one short sentence.")
    quote: str = Field(description="Verbatim snippet of the letter that states this date.")
    page: int = Field(ge=1, description="1-based page number where the date appears.")


class LineItem(BaseModel):
    label: str = Field(description="The cost line's name exactly as printed, e.g. 'Heizung (Verbrauch 9.870 kWh)'. Copy it, do not translate or shorten it.")
    amount_eur: float = Field(description="This line's amount as printed, a plain positive number.")


class Consumption(BaseModel):
    label: str = Field(description="What was used, exactly as printed, e.g. 'Heizung', 'Erdgas', 'Kaltwasser', 'Strom'.")
    quantity: float = Field(description="The consumed amount exactly as printed, a plain number (9870 for '9.870 kWh'). Never compute or convert it.")
    unit: str = Field(description="The unit exactly as printed, e.g. 'kWh', 'm³', 'MWh', 'Einheiten'.")
    quote: str = Field(description="Verbatim snippet of the letter that states this consumption.")
    page: int = Field(ge=1, description="1-based page number where it appears.")


class UtilityFacts(BaseModel):
    period_start: SourcedDate
    period_end: SourcedDate
    total_costs_eur: SourcedNum
    prepayments_eur: SourcedNum
    balance_eur: SourcedNum = Field(description="The final balance amount exactly as printed, always positive (never a minus sign).")
    balance_direction: Literal["owed", "credit"] | None = Field(None, description=(
        "'owed' if the tenant must pay this amount (Nachzahlung, Restbetrag zu Ihren Lasten); "
        "'credit' if the tenant gets money back (Guthaben, Erstattung zu Ihren Gunsten)."))

    def signed_balance(self) -> float | None:
        """Code, not the model, decides the sign: positive = tenant owes, negative = credit."""
        if self.balance_eur.value is None or self.balance_direction is None:
            return None
        return self.balance_eur.value if self.balance_direction == "owed" else -self.balance_eur.value
    line_item_amounts: list[float] = Field(description="Amount of every individual cost line on ALL pages, excluding totals, prepayments and balance.")
    line_items: list[LineItem] = Field(description=(
        "The same cost lines as line_item_amounts, each with its printed label, in the order of the letter, on ALL pages. "
        "Excluding totals, prepayments and balance."))

    consumptions: list[Consumption] = Field(description=(
        "Every consumption (Verbrauch) figure the statement prints, e.g. kWh of heating or m³ of water, on ALL pages. "
        "Only figures that are printed; empty list if the statement prints none. Do not add up or convert anything."))

    @model_validator(mode="before")
    @classmethod
    def _older_data_lacks_newer_fields(cls, data):
        """Letters read before line items / consumptions existed have none stored; they must still load (required for
        the model, so it always answers them, but optional for old stored data)."""
        if isinstance(data, dict):
            return {"line_items": [], "consumptions": [], **data}
        return data


class HealthFacts(BaseModel):
    old_rate: SourcedStr = Field(description="Previous rate as printed, e.g. '1,70 %' or '412,80 €'.")
    new_rate: SourcedStr = Field(description="New rate as printed.")
    effective_date: SourcedDate


class TaxFacts(BaseModel):
    tax_year: int | None = None
    outcome: Literal["refund", "payment", "zero"] | None = None
    amount_eur: SourcedNum = Field(description="Always positive; 'outcome' says whether it is a refund or a payment.")


class Extraction(BaseModel):
    doc_type: DocType = Field(description="Use 'generic' if the letter fits none of the specific types.")
    doc_type_confidence: float = Field(ge=0, le=1)
    sender: SourcedStr
    letter_date: SourcedDate
    summary_en: str = Field(description="2-3 sentence plain-English summary of what the letter says and asks.")
    deadlines: list[Deadline] = Field(description="Empty list if the letter states no deadline.")
    utility: UtilityFacts | None = Field(None, description="Only for doc_type utility_statement.")
    health: HealthFacts | None = Field(None, description="Only for doc_type health_insurance_premium_change.")
    tax: TaxFacts | None = Field(None, description="Only for doc_type tax_notice.")
