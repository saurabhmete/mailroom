"""Cost records through the API: created on confirm, removed on reopen, summed for charts, private per user."""
import copy
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from mailroom.clock import get_today
from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.models import DocumentStatus
from mailroom.storage import Storage
from tests.helpers import as_user, get_or_make_user
from tests.test_costs import utility
from tests.test_pipeline import make_doc


def build(session, tmp_path, name):
    app = create_app()
    as_user(app, session, name)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path)
    app.dependency_overrides[get_today] = lambda: date(2025, 3, 20)
    return TestClient(app)


@pytest.fixture
def client(session, tmp_path):
    return build(session, tmp_path, "cora")


def utility_doc(session, tmp_path, owner="cora", **kw):
    d = make_doc(session, Storage(tmp_path), status=DocumentStatus.NEEDS_REVIEW, owner=get_or_make_user(session, owner))
    d.extraction = copy.deepcopy(utility(**kw).model_dump(mode="json"))
    d.doc_type = "utility_statement"
    session.commit()
    return d


def count_costs(session, doc):
    return session.scalar(text("select count(*) from cost_records where document_id = :i"), {"i": doc.id})


def test_confirm_creates_records_and_reopen_removes_them(client, session, tmp_path):
    d = utility_doc(session, tmp_path)
    assert count_costs(session, d) == 0
    r = client.post(f"/documents/{d.id}/confirm")
    assert r.status_code == 200 and r.json()["cost_notes"] == []
    assert count_costs(session, d) == 5
    assert client.post(f"/documents/{d.id}/reopen").status_code == 200
    assert count_costs(session, d) == 0


def test_confirming_again_after_a_correction_never_doubles_figures(client, session, tmp_path):
    d = utility_doc(session, tmp_path)
    client.post(f"/documents/{d.id}/confirm")
    client.post(f"/documents/{d.id}/reopen")
    fixed = copy.deepcopy(d.extraction)
    fixed["utility"]["total_costs_eur"]["value"] = 2000.0
    assert client.put(f"/documents/{d.id}/review", json=fixed).status_code == 200
    client.post(f"/documents/{d.id}/confirm")
    assert count_costs(session, d) == 5
    totals = [c for c in client.get("/costs", params={"category": "utility_total"}).json()["items"]]
    assert [c["amount"] for c in totals] == [2000.0]            # the corrected figure, from the reviewed data


def test_confirm_reports_what_it_left_out(client, session, tmp_path):
    d = utility_doc(session, tmp_path, direction=None)
    assert any("direction" in n for n in client.post(f"/documents/{d.id}/confirm").json()["cost_notes"])


def test_deleting_a_letter_deletes_its_costs(client, session, tmp_path):
    d = utility_doc(session, tmp_path)
    client.post(f"/documents/{d.id}/confirm")
    assert client.delete(f"/documents/{d.id}").status_code == 204
    assert session.scalar(text("select count(*) from cost_records")) == 0


def test_list_shows_sender_quote_and_filters(client, session, tmp_path):
    client.post(f"/documents/{utility_doc(session, tmp_path).id}/confirm")
    body = client.get("/costs").json()
    assert body["total"] == 5 and body["items"][0]["sender"] == "Sender GmbH"
    heating = client.get("/costs", params={"category": "heating"}).json()["items"]
    assert [(c["label"], c["amount"], c["currency"]) for c in heating] == [("Heizung (Verbrauch 9.870 kWh)", 812.4, "EUR")]
    assert client.get("/costs", params={"to": "2023-12-31"}).json()["total"] == 0
    assert client.get("/costs", params={"from": "2024-12-31"}).json()["total"] == 5


def test_summary_adds_up_per_year_and_category(client, session, tmp_path):
    for end in ("2023-12-31", "2024-12-31"):
        client.post(f"/documents/{utility_doc(session, tmp_path, end=end, start=end[:4] + '-01-01').id}/confirm")
        session.expire_all()
    s = client.get("/costs/summary", params={"category": "heating"}).json()
    assert s["series"] == [{"period": "2023", "category": "heating", "amount": 812.4, "records": 1},
                           {"period": "2024", "category": "heating", "amount": 812.4, "records": 1}]
    assert "water" in s["categories"] and "utility_total" in s["categories"]      # the picker is not narrowed by the filter
    both = client.get("/costs/summary", params={"group": "month"}).json()["series"]
    assert {p["period"] for p in both} == {"2023-12", "2024-12"}
    one_year = client.get("/costs/summary", params={"from": "2024-01-01"}).json()["series"]
    assert {p["period"] for p in one_year} == {"2024"}


def test_costs_are_private_per_user(session, tmp_path):
    cora, dan = build(session, tmp_path, "cora"), build(session, tmp_path, "dan")
    cora.post(f"/documents/{utility_doc(session, tmp_path).id}/confirm")
    assert cora.get("/costs").json()["total"] == 5
    assert dan.get("/costs").json() == {"items": [], "total": 0}
    assert dan.get("/costs/summary").json() == {"categories": [], "series": []}


def test_cost_endpoints_require_a_login(session, tmp_path):
    anonymous = TestClient(create_app())
    assert anonymous.get("/costs").status_code == 401 and anonymous.get("/costs/summary").status_code == 401


def test_backfill_creates_records_for_letters_confirmed_before_costs_existed(client, session, tmp_path):
    from mailroom.cost_service import backfill_costs
    d = utility_doc(session, tmp_path)
    client.post(f"/documents/{d.id}/confirm")
    session.execute(text("delete from cost_records"))        # as if confirmed before the feature
    session.commit()
    assert backfill_costs(session) == (1, 5)
    assert backfill_costs(session) == (1, 5)                 # repeating never doubles anything
    assert count_costs(session, d) == 5


# ---- consumption (decision 023) ----
def count_usage(session, doc):
    return session.scalar(text("select count(*) from consumption_records where document_id = :i"), {"i": doc.id})


def test_confirm_creates_consumption_and_reopen_removes_it(client, session, tmp_path):
    d = utility_doc(session, tmp_path)
    assert client.post(f"/documents/{d.id}/confirm").status_code == 200
    assert count_usage(session, d) == 2
    body = client.get("/consumption").json()
    assert body["total"] == 2
    heating = next(i for i in body["items"] if i["category"] == "heating")
    assert (heating["quantity"], heating["unit"], heating["effective_date"]) == (9870.0, "kWh", "2024-12-31")
    assert heating["quote"] == "Heizung 9870 kWh" and heating["sender"] == "Sender GmbH"
    client.post(f"/documents/{d.id}/reopen")
    assert count_usage(session, d) == 0


def test_confirming_twice_never_doubles_consumption(client, session, tmp_path):
    d = utility_doc(session, tmp_path)
    client.post(f"/documents/{d.id}/confirm")
    client.post(f"/documents/{d.id}/reopen")
    client.post(f"/documents/{d.id}/confirm")
    assert count_usage(session, d) == 2


def test_consumption_summary_sums_per_unit_and_never_across_units(client, session, tmp_path):
    for end in ("2023-12-31", "2024-12-31"):
        client.post(f"/documents/{utility_doc(session, tmp_path, end=end, start=end[:4] + '-01-01', consumptions=(('Heizung', 1000, 'kWh'), ('Strom', 500, 'kWh'), ('Wasser', 40, 'm3'))).id}/confirm")
    s = client.get("/consumption/summary").json()
    assert s["units"] == ["kWh", "m³"]
    kwh = [p for p in s["series"] if p["unit"] == "kWh" and p["period"] == "2024"]
    assert {(p["category"], p["quantity"]) for p in kwh} == {("heating", 1000.0), ("electricity", 500.0)}
    assert [p["quantity"] for p in s["series"] if p["unit"] == "m³" and p["period"] == "2023"] == [40.0]
    only_water = client.get("/consumption/summary", params={"unit": "m³", "from": "2024-01-01"}).json()
    assert {p["period"] for p in only_water["series"]} == {"2024"} and only_water["units"] == ["kWh", "m³"]


def test_consumption_is_private_and_needs_a_login(session, tmp_path):
    cora, dan = build(session, tmp_path, "cora"), build(session, tmp_path, "dan")
    cora.post(f"/documents/{utility_doc(session, tmp_path).id}/confirm")
    assert cora.get("/consumption").json()["total"] == 2
    assert dan.get("/consumption").json() == {"items": [], "total": 0}
    assert dan.get("/consumption/summary").json() == {"units": [], "categories": [], "series": []}
    anonymous = TestClient(create_app())
    assert anonymous.get("/consumption").status_code == 401 and anonymous.get("/consumption/summary").status_code == 401


def test_backfill_also_creates_consumption(client, session, tmp_path):
    from mailroom.cost_service import backfill_costs
    d = utility_doc(session, tmp_path)
    client.post(f"/documents/{d.id}/confirm")
    session.execute(text("delete from consumption_records"))
    session.commit()
    backfill_costs(session)
    assert count_usage(session, d) == 2
