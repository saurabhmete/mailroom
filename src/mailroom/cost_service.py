"""Persisting derived cost records. Called inside the confirm/reopen transactions (the caller commits)."""
from sqlalchemy import delete

from mailroom.costs import derive_consumption, derive_costs
from mailroom.extraction.schema import Extraction
from mailroom.models import ConsumptionRecord, CostRecord, Document


def replace_costs(session, doc: Document) -> list[str]:
    """(Re)create the document's cost records from its reviewed data. Returns notes about what was left out.
    Delete-then-insert makes it idempotent: confirming twice never doubles a figure."""
    result = derive_costs(Extraction.model_validate(doc.reviewed))
    session.execute(delete(CostRecord).where(CostRecord.document_id == doc.id))
    for d in result.records:
        session.add(CostRecord(document_id=doc.id, category=d.category, label=d.label[:200], amount=d.amount,
                               period_start=d.period_start, period_end=d.period_end, effective_date=d.effective_date,
                               quote=d.quote, page=d.page))
    usage = derive_consumption(Extraction.model_validate(doc.reviewed))
    session.execute(delete(ConsumptionRecord).where(ConsumptionRecord.document_id == doc.id))
    for c in usage.records:
        session.add(ConsumptionRecord(document_id=doc.id, category=c.category, label=c.label[:200], quantity=c.quantity,
                                      unit=c.unit[:20], period_start=c.period_start, period_end=c.period_end,
                                      effective_date=c.effective_date, quote=c.quote, page=c.page))
    return result.notes + usage.notes


def remove_costs(session, doc: Document) -> None:
    """On reopen: the figures came from a review that is being changed; confirming again recreates them."""
    session.execute(delete(CostRecord).where(CostRecord.document_id == doc.id))
    session.execute(delete(ConsumptionRecord).where(ConsumptionRecord.document_id == doc.id))


def backfill_costs(session) -> tuple[int, int]:
    """Create cost records for letters confirmed before cost records existed. Safe to repeat (replace, not add).
    Returns (letters processed, records now stored). The caller commits."""
    from sqlalchemy import func, select

    from mailroom.models import DocumentStatus
    docs = session.scalars(select(Document).where(Document.status == DocumentStatus.CONFIRMED,
                                                  Document.reviewed.is_not(None))).all()
    for doc in docs:
        replace_costs(session, doc)
    session.flush()
    return len(docs), session.scalar(select(func.count()).select_from(CostRecord)) or 0
