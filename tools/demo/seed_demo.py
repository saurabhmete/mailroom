"""Fill a demo account with the invented letters from demo.py, through the app's own code paths (confirming a letter runs
the real deadline and cost engines), so screenshots show what the product really does. Run inside the api container:

    python tools/demo/make_letters.py          # on the host: draws tools/demo/out/*.jpg
    DEMO_PASSWORD=... docker compose run --rm -v "$PWD/tools/demo:/demo" api python /demo/seed_demo.py [username]

It refuses to run if the username already exists (use a throwaway name, delete it afterwards with the Admin screen)."""
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from demo import Letter, build  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from mailroom.auth_deps import active_user  # noqa: E402
from mailroom.auth_service import create_user  # noqa: E402
from mailroom.config import get_settings  # noqa: E402
from mailroom.db import get_engine  # noqa: E402
from mailroom.extraction.schema import Extraction  # noqa: E402
from mailroom.main import create_app  # noqa: E402
from mailroom.models import Document, DocumentStatus, Page, User  # noqa: E402
from mailroom.reminder_service import deliver_due_reminders  # noqa: E402
from mailroom.storage import Storage  # noqa: E402


def src(value, quote, page=1):
    return {"value": value, "quote": quote, "page": page}


def iso(d):
    return d.isoformat() if d else None


def extraction(l: Letter) -> dict:
    f = l.facts
    base = {"doc_type": l.doc_type, "doc_type_confidence": 0.97, "sender": src(l.sender, l.sender),
            "letter_date": src(iso(l.letter_date), "Musterstadt, " + l.letter_date.strftime("%d.%m.%Y")), "summary_en": l.summary,
            "deadlines": [{"kind": k, "date": iso(d), "description": desc, "quote": q, "page": 1} for k, d, desc, q in l.deadlines
                          if d >= date.today()]}
    if l.doc_type == "utility_statement":
        y = f["year"]
        base["utility"] = {
            "period_start": src(f"{y}-01-01", "01.01." + str(y)), "period_end": src(f"{y}-12-31", "31.12." + str(y)),
            "total_costs_eur": src(round(f["total"], 2), f"Gesamtkosten {y}"), "prepayments_eur": src(f["prepay"], "Ihre Abschläge"),
            "balance_eur": src(f["balance"], "Nachzahlung" if f["direction"] == "owed" else "Guthaben"), "balance_direction": f["direction"],
            "line_item_amounts": [c for _, c in f["costs"]], "line_items": [{"label": n, "amount_eur": c} for n, c in f["costs"]],
            "consumptions": [{"label": n, "quantity": q, "unit": u, "quote": f"{n}: {q} {u}", "page": 1} for n, q, u in f["usage"]]}
    elif l.doc_type == "health_insurance_premium_change":
        base["health"] = {"old_rate": src(f["old"], "Bisheriger Beitrag"), "new_rate": src(f["new"], "Neuer Beitrag"),
                          "effective_date": src(iso(f["effective"]), "Gültig ab")}
    elif l.doc_type == "tax_notice":
        base["tax"] = {"tax_year": f["year"], "outcome": f["outcome"], "amount_eur": src(f["amount"], "Erstattung")}
    return Extraction.model_validate(base).model_dump(mode="json")


def main(username: str, password: str) -> None:
    settings = get_settings()
    storage = Storage.from_settings(settings)
    images = Path(__file__).parent / "out"
    Session = sessionmaker(get_engine(), expire_on_commit=False)
    with Session() as session:
        if session.query(User).filter_by(username=username).first():
            sys.exit(f"user {username!r} already exists; pick another name")
        user = create_user(session, username, password, display_name="Mara Beispiel")
        session.commit()
        app = create_app()
        app.dependency_overrides[active_user] = lambda: user
        client = TestClient(app)
        for l in build(date.today()):
            doc = Document(status=DocumentStatus.UPLOADED, is_synthetic=True, user_id=user.id)
            session.add(doc)
            session.flush()
            stored = storage.save_page(doc.id, 1, "jpg", "image/jpeg", (images / f"{l.key}.jpg").read_bytes())
            doc.pages.append(Page(page_number=1, storage_path=stored.relative_path, content_type="image/jpeg",
                                  byte_size=stored.byte_size, sha256=stored.sha256))
            when = datetime.combine(l.letter_date, datetime.min.time(), UTC) + timedelta(hours=9)
            if l.status == "processing":
                doc.status = DocumentStatus.PROCESSING
            elif l.status == "failed":
                doc.status, doc.error = DocumentStatus.FAILED, l.error
            else:
                doc.extraction, doc.doc_type = extraction(l), l.doc_type
                doc.provider, doc.model, doc.prompt_version = "gemini", "gemini-3.5-flash-lite", "p5"
                doc.status = DocumentStatus.NEEDS_REVIEW
            doc.created_at = doc.updated_at = when
            session.commit()
            if l.status == "confirmed":
                r = client.post(f"/documents/{doc.id}/confirm")
                assert r.status_code == 200, r.text
                session.expire_all()
                doc = session.get(Document, doc.id)
                doc.created_at = doc.updated_at = when
                session.commit()
            print("seeded", l.key, l.status)
        n = deliver_due_reminders(session, datetime.now(UTC) + timedelta(days=17), settings)
        print(f"{n} reminder(s) delivered as notifications")
    print(f"demo account {username!r} is ready")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "demo", os.environ["DEMO_PASSWORD"])
