"""The deadline engine (decision 011): turns the HUMAN-REVIEWED extraction into deadline candidates.

Pure functions: no database, no clock, no network. `today` is passed in, so every rule is testable with a fixed date.
Principle: the model only reports dates printed in the letter; this code decides what to do with them. It never
computes a date (a letter that says "within one month" yields nothing) and never invents one.

Failure direction matters: a wrong alarm is a nuisance, a missing reminder can cost money or legal rights. So a
candidate is never silently dropped when it merely looks odd: it is kept, carries a visible warning, and only its
reminders stay switched off. Only dates that cannot exist at all (e.g. 30 February) are dropped, and those are reported."""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from mailroom.extraction.schema import DeadlineKind, Extraction

FAR_FUTURE_DAYS = 3 * 365          # beyond this a date is probably a misread year
BEFORE_LETTER_SLACK = timedelta(days=1)

# Warning codes. Any of these switches reminders off; the human still sees the deadline and the reason.
ALREADY_PAST = "already_past"
IMPLAUSIBLE_DATE = "implausible_date"
LOOKS_LIKE_DIRECT_DEBIT = "looks_like_direct_debit"

_DIRECT_DEBIT = re.compile(r"lastschrift|abgebucht|abbuchen|abbuchung|eingezogen|einzug|sepa", re.IGNORECASE)


@dataclass(frozen=True)
class DeadlineDraft:
    kind: DeadlineKind
    due_date: date
    description: str
    quote: str
    page: int
    warnings: tuple[str, ...] = ()

    @property
    def arm_reminders(self) -> bool:
        return not self.warnings


@dataclass(frozen=True)
class DroppedDeadline:
    date_text: str
    reason: str
    quote: str


@dataclass
class DeriveResult:
    deadlines: list[DeadlineDraft] = field(default_factory=list)
    dropped: list[DroppedDeadline] = field(default_factory=list)


def _parse_date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def derive_deadlines(reviewed: Extraction, today: date) -> DeriveResult:
    result = DeriveResult()
    letter_date = _parse_date(reviewed.letter_date.value)
    seen: set[tuple[str, date]] = set()

    for cand in reviewed.deadlines:
        # Rule 1: the schema only checks the shape YYYY-MM-DD; 2025-02-30 passes it but is not a day.
        due = _parse_date(cand.date)
        if due is None:
            result.dropped.append(DroppedDeadline(cand.date, "not a valid calendar date", cand.quote))
            continue

        # Rule 2: the same (kind, date) twice is one deadline; the first quote wins.
        if (cand.kind, due) in seen:
            continue
        seen.add((cand.kind, due))

        warnings: list[str] = []
        # Rule 3: already over. Kept for the record, but nobody should be reminded of the past.
        if due < today:
            warnings.append(ALREADY_PAST)
        # Rule 4: implausible, probably a misread year: far ahead, or clearly before the letter itself was written.
        if due > today + timedelta(days=FAR_FUTURE_DAYS) or (letter_date and due < letter_date - BEFORE_LETTER_SLACK):
            warnings.append(IMPLAUSIBLE_DATE)
        # Rule 5: "wird am 05.06. abgebucht" is a payment date, not a to-do. Only for payments.
        if cand.kind == "payment_due" and _DIRECT_DEBIT.search(f"{cand.quote} {cand.description}"):
            warnings.append(LOOKS_LIKE_DIRECT_DEBIT)

        result.deadlines.append(DeadlineDraft(cand.kind, due, cand.description, cand.quote, cand.page, tuple(warnings)))

    result.deadlines.sort(key=lambda d: (d.due_date, d.kind))
    return result
