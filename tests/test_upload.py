import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app


def image_bytes(fmt="JPEG", size=(64, 48), color=(200, 200, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


@pytest.fixture
def client(session, tmp_path):
    app = create_app()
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
