import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.storage import Storage
from tests.helpers import as_user
from tests.test_pipeline import make_doc


@pytest.fixture
def setup(session, tmp_path):
    app = create_app()
    user = as_user(app, session, "viewer")
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path, provider_allows_real_letters=True)
    return TestClient(app), user, Storage(tmp_path), tmp_path


def big_jpeg(size=(1600, 1200), orientation=None) -> bytes:
    img = Image.new("RGB", size, (30, 120, 90))
    buf = io.BytesIO()
    if orientation:
        exif = Image.Exif()
        exif[0x0112] = orientation
        img.save(buf, "JPEG", exif=exif)
    else:
        img.save(buf, "JPEG")
    return buf.getvalue()


def replace_page(session, storage, doc, data: bytes):
    page = doc.pages[0]
    (storage.root / page.storage_path).write_bytes(data)
    return page


def test_small_thumbnail_is_a_small_private_jpeg(setup, session):
    client, user, storage, _ = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    replace_page(session, storage, doc, big_jpeg())
    r = client.get(f"/documents/{doc.id}/pages/1/thumbnail")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "private, no-store"
    img = Image.open(io.BytesIO(r.content))
    assert max(img.size) == 240 and img.size == (240, 180)            # keeps the aspect ratio
    assert len(r.content) < 20_000


def test_medium_size(setup, session):
    client, user, storage, _ = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    replace_page(session, storage, doc, big_jpeg())
    img = Image.open(io.BytesIO(client.get(f"/documents/{doc.id}/pages/1/thumbnail", params={"size": "m"}).content))
    assert max(img.size) == 720


def test_unknown_size_is_rejected(setup, session):
    client, user, storage, _ = setup
    doc = make_doc(session, storage, owner=user)
    assert client.get(f"/documents/{doc.id}/pages/1/thumbnail", params={"size": "xl"}).status_code == 422


def test_phone_photos_rotated_by_exif_come_out_upright(setup, session):
    """A landscape file flagged 'rotate 90 degrees' is a portrait letter; the thumbnail must be portrait too."""
    client, user, storage, _ = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    replace_page(session, storage, doc, big_jpeg(size=(1600, 1000), orientation=6))
    img = Image.open(io.BytesIO(client.get(f"/documents/{doc.id}/pages/1/thumbnail").content))
    assert img.height > img.width


def test_png_pages_get_jpeg_thumbnails(setup, session):
    client, user, storage, _ = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    buf = io.BytesIO()
    Image.new("RGBA", (900, 900), (255, 0, 0, 128)).save(buf, "PNG")
    replace_page(session, storage, doc, buf.getvalue())
    r = client.get(f"/documents/{doc.id}/pages/1/thumbnail")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).format == "JPEG"


def test_the_thumbnail_is_cached_next_to_the_original_and_reused(setup, session):
    client, user, storage, tmp = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    replace_page(session, storage, doc, big_jpeg())
    client.get(f"/documents/{doc.id}/pages/1/thumbnail")
    cached = tmp / "documents" / str(doc.id) / "1.s.jpg"
    assert cached.exists()
    stamp = cached.stat().st_mtime_ns
    client.get(f"/documents/{doc.id}/pages/1/thumbnail")
    assert cached.stat().st_mtime_ns == stamp                              # not regenerated


def test_a_replaced_original_invalidates_the_cached_thumbnail(setup, session):
    client, user, storage, _ = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    page = replace_page(session, storage, doc, big_jpeg(size=(1600, 1200)))
    first = Image.open(io.BytesIO(client.get(f"/documents/{doc.id}/pages/1/thumbnail").content)).size
    import os
    import time
    time.sleep(0.01)
    path = storage.root / page.storage_path
    path.write_bytes(big_jpeg(size=(1000, 1600)))
    os.utime(path, None)                                                   # now newer than the cached thumbnail
    second = Image.open(io.BytesIO(client.get(f"/documents/{doc.id}/pages/1/thumbnail").content)).size
    assert first != second and second[1] > second[0]


def test_deleting_the_document_removes_its_thumbnails(setup, session):
    client, user, storage, tmp = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    replace_page(session, storage, doc, big_jpeg())
    client.get(f"/documents/{doc.id}/pages/1/thumbnail")
    doc_dir = tmp / "documents" / str(doc.id)
    assert client.delete(f"/documents/{doc.id}").status_code == 204
    assert not doc_dir.exists()


def test_missing_page_missing_file_and_unreadable_file(setup, session):
    client, user, storage, tmp = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    assert client.get(f"/documents/{doc.id}/pages/9/thumbnail").status_code == 404
    replace_page(session, storage, doc, b"this is not an image")
    assert client.get(f"/documents/{doc.id}/pages/1/thumbnail").status_code == 404   # cannot be decoded
    (tmp / doc.pages[0].storage_path).unlink()
    assert client.get(f"/documents/{doc.id}/pages/1/thumbnail").status_code == 404


def test_a_corrupted_path_cannot_escape_the_storage_root(setup, session):
    client, user, storage, tmp = setup
    doc = make_doc(session, storage, owner=user, pages=1)
    (tmp.parent / "outside.jpg").write_bytes(big_jpeg())
    doc.pages[0].storage_path = "../outside.jpg"
    session.commit()
    assert client.get(f"/documents/{doc.id}/pages/1/thumbnail").status_code == 404


def test_meta_reports_the_limits_and_the_provider_policy(setup):
    client, *_ = setup
    assert client.get("/meta").json() == {"max_pages": 10, "max_upload_bytes": 15 * 1024 * 1024, "provider_allows_real_letters": True}
