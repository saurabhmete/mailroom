import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from tests.helpers import as_user


def image_bytes(fmt="JPEG", size=(64, 48), color=(200, 200, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


@pytest.fixture
def client(session, tmp_path):
    app = create_app()
    as_user(app, session)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path, max_upload_bytes=50_000, max_pages=3)
    return TestClient(app)


def files(*blobs, name="scan.jpg", ctype="image/jpeg"):
    return [("files", (name, b, ctype)) for b in blobs]


def count(session, table):
    return session.scalar(text(f"select count(*) from {table}"))


def test_upload_two_pages_stores_files_and_rows(client, session, tmp_path):
    r = client.post("/documents", files=files(image_bytes(), image_bytes("PNG"), name="x.bin"))
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "uploaded"
    assert [p["page_number"] for p in body["pages"]] == [1, 2]
    assert [p["content_type"] for p in body["pages"]] == ["image/jpeg", "image/png"]
    doc_dir = tmp_path / "documents" / body["id"]
    assert sorted(f.name for f in doc_dir.iterdir()) == ["1.jpg", "2.png"]   # server-chosen names, never the client's "x.bin"
    assert count(session, "documents") == 1 and count(session, "pages") == 2


def test_page_order_follows_upload_order(client):
    a, b = image_bytes(color=(10, 10, 10)), image_bytes(color=(250, 250, 250))
    body = client.post("/documents", files=files(a, b)).json()
    import hashlib
    assert [p["sha256"] for p in body["pages"]] == [hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest()]


def test_no_files_is_rejected(client):
    assert client.post("/documents").status_code == 422


def test_too_many_pages(client, session):
    r = client.post("/documents", files=files(*[image_bytes()] * 4))
    assert r.status_code == 422
    assert count(session, "documents") == 0


def test_not_an_image_is_rejected_whatever_the_filename_says(client, session, tmp_path):
    r = client.post("/documents", files=files(b"%PDF-1.4 definitely not a jpeg", name="letter.jpg"))
    assert r.status_code == 415
    assert count(session, "documents") == 0


def test_corrupt_image_with_valid_header_is_rejected(client):
    r = client.post("/documents", files=files(b"\xff\xd8\xff" + b"garbage" * 20))
    assert r.status_code == 415


def test_too_large_file(client):
    big = image_bytes(size=(600, 600), color=(1, 2, 3))
    big = big + b"\0" * 60_000          # padded beyond the 50 kB test limit
    assert client.post("/documents", files=files(big)).status_code == 413


def test_bad_second_page_leaves_no_files_or_rows(client, session, tmp_path):
    r = client.post("/documents", files=files(image_bytes(), b"not an image"))
    assert r.status_code == 415
    assert count(session, "documents") == 0
    leftovers = list(Path(tmp_path).rglob("*.jpg"))
    assert leftovers == []             # page 1 was written, then cleaned up when page 2 failed


def jobs(session, task="process_document"):
    return session.execute(
        text("select status, args from procrastinate_jobs where task_name = :t"), {"t": task}).all()


def test_upload_enqueues_exactly_one_job_for_the_document(client, session):
    doc_id = client.post("/documents", files=files(image_bytes(), image_bytes())).json()["id"]
    rows = jobs(session)
    assert len(rows) == 1
    assert rows[0].status == "todo"
    assert rows[0].args == {"document_id": doc_id}


def test_no_job_when_validation_fails(client, session):
    client.post("/documents", files=files(b"not an image"))
    assert jobs(session) == []


def test_commit_failure_leaves_neither_document_nor_job(client, session, monkeypatch, tmp_path):
    """The reason for choosing Procrastinate (decision 008): if the transaction does not commit, the job vanishes too.
    A queue on a separate connection (Redis, or a second DB connection) would already hold the job here."""
    def boom():
        raise RuntimeError("commit failed")
    monkeypatch.setattr(session, "commit", boom)
    with pytest.raises(RuntimeError):
        client.post("/documents", files=files(image_bytes()))
    assert count(session, "documents") == 0
    assert jobs(session) == []
    assert list(tmp_path.rglob("*.jpg")) == []      # files cleaned up as well


def test_enqueue_failure_leaves_no_document(client, session, monkeypatch):
    import mailroom.api.documents as api

    def boom(*a, **k):
        raise RuntimeError("queue down")
    monkeypatch.setattr(api, "enqueue_process_document", boom)
    with pytest.raises(RuntimeError):
        client.post("/documents", files=files(image_bytes()))
    assert count(session, "documents") == 0


def test_synthetic_flag_defaults_to_false_and_can_be_set(client):
    assert client.post("/documents", files=files(image_bytes())).json()["is_synthetic"] is False
    other = image_bytes(color=(10, 20, 30))      # different bytes: identical pages would be refused as a duplicate
    assert client.post("/documents", files=files(other), data={"synthetic": "true"}).json()["is_synthetic"] is True


def test_same_pages_twice_are_refused_with_the_existing_letter(client, session):
    first = client.post("/documents", files=files(image_bytes(), image_bytes("PNG"))).json()["id"]
    r = client.post("/documents", files=files(image_bytes(), image_bytes("PNG")))
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "duplicate"
    assert r.json()["detail"]["document_id"] == first
    assert count(session, "documents") == 1


def test_duplicate_leaves_no_files_and_no_job(client, session, tmp_path):
    client.post("/documents", files=files(image_bytes()))
    before = sorted(p.name for p in tmp_path.rglob("*") if p.is_file())
    jobs_before = count(session, "procrastinate_jobs")      # other tests may have left finished jobs behind
    client.post("/documents", files=files(image_bytes()))
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == before
    assert count(session, "procrastinate_jobs") == jobs_before


def test_duplicate_can_be_uploaded_on_purpose(client, session):
    client.post("/documents", files=files(image_bytes()))
    r = client.post("/documents", files=files(image_bytes()), data={"allow_duplicate": "true"})
    assert r.status_code == 201
    assert count(session, "documents") == 2


def test_different_page_order_is_not_a_duplicate(client):
    a, b = image_bytes(color=(1, 1, 1)), image_bytes(color=(250, 250, 250))
    assert client.post("/documents", files=files(a, b)).status_code == 201
    assert client.post("/documents", files=files(b, a)).status_code == 201
    assert client.post("/documents", files=files(a)).status_code == 201     # a prefix is not the same letter either
