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
from typing import Literal, Optional

from pydantic import BaseModel, Field

DocType = Literal["utility_statement", "health_insurance_premium_change", "tax_notice", "generic"]
DeadlineKind = Literal["payment_due", "objection", "cancellation", "response", "submit_document", "other"]

ISO_DATE = r"^\d{4}-\d{2}-\d{2}$"


class SourcedStr(BaseModel):
    value: Optional[str] = Field(None, description="Exactly as printed. null if the letter does not say.")
    quote: Optional[str] = Field(None, description="Short verbatim snippet of the letter containing the value.")
    page: Optional[int] = Field(None, ge=1, description="1-based page number where the quote appears.")


class SourcedNum(BaseModel):
    value: Optional[float] = Field(None, description="Number only (EUR amounts as 1234.56, percentages as 2.29). null if not stated.")
    quote: Optional[str] = Field(None, description="Short verbatim snippet of the letter containing the value.")
    page: Optional[int] = Field(None, ge=1, description="1-based page number where the quote appears.")


class SourcedDate(BaseModel):
    value: Optional[str] = Field(None, pattern=ISO_DATE, description="ISO date YYYY-MM-DD. null if the letter gives no explicit date.")
    quote: Optional[str] = Field(None, description="Short verbatim snippet of the letter containing the date.")
    page: Optional[int] = Field(None, ge=1, description="1-based page number where the quote appears.")


class Deadline(BaseModel):
    kind: DeadlineKind
    date: str = Field(pattern=ISO_DATE, description=(
        "A date printed in the letter by which the reader must act. NOT effective dates, "
        "past dates or dates of other events. NEVER compute a date from a period like 'within one month'."))
    description: str = Field(description="What must be done by that date, in one short sentence.")
    quote: str = Field(description="Verbatim snippet of the letter that states this date.")
    page: int = Field(ge=1, description="1-based page number where the date appears.")


class UtilityFacts(BaseModel):
    period_start: SourcedDate
    period_end: SourcedDate
    total_costs_eur: SourcedNum
    prepayments_eur: SourcedNum
    balance_eur: SourcedNum = Field(description="The final balance amount exactly as printed, always positive (never a minus sign).")
    balance_direction: Optional[Literal["owed", "credit"]] = Field(None, description=(
        "'owed' if the tenant must pay this amount (Nachzahlung, Restbetrag zu Ihren Lasten); "
        "'credit' if the tenant gets money back (Guthaben, Erstattung zu Ihren Gunsten)."))

    def signed_balance(self) -> Optional[float]:
        """Code, not the model, decides the sign: positive = tenant owes, negative = credit."""
        if self.balance_eur.value is None or self.balance_direction is None:
            return None
        return self.balance_eur.value if self.balance_direction == "owed" else -self.balance_eur.value
    line_item_amounts: list[float] = Field(description="Amount of every individual cost line on ALL pages, excluding totals, prepayments and balance.")


class HealthFacts(BaseModel):
    old_rate: SourcedStr = Field(description="Previous rate as printed, e.g. '1,70 %' or '412,80 €'.")
    new_rate: SourcedStr = Field(description="New rate as printed.")
    effective_date: SourcedDate


class TaxFacts(BaseModel):
    tax_year: Optional[int] = None
    outcome: Optional[Literal["refund", "payment", "zero"]] = None
    amount_eur: SourcedNum = Field(description="Always positive; 'outcome' says whether it is a refund or a payment.")


class Extraction(BaseModel):
    doc_type: DocType = Field(description="Use 'generic' if the letter fits none of the specific types.")
    doc_type_confidence: float = Field(ge=0, le=1)
    sender: SourcedStr
    letter_date: SourcedDate
    summary_en: str = Field(description="2-3 sentence plain-English summary of what the letter says and asks.")
    deadlines: list[Deadline] = Field(description="Empty list if the letter states no deadline.")
    utility: Optional[UtilityFacts] = Field(None, description="Only for doc_type utility_statement.")
    health: Optional[HealthFacts] = Field(None, description="Only for doc_type health_insurance_premium_change.")
    tax: Optional[TaxFacts] = Field(None, description="Only for doc_type tax_notice.")
