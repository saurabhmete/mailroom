"""Encryption at rest for stored page files (decision 020)."""
import io
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr, ValidationError

from mailroom.config import Settings, get_settings
from mailroom.db import get_session
from mailroom.main import create_app
from mailroom.storage import MAGIC, Storage, StorageLocked, generate_key, parse_key
from tests.helpers import as_user
from tests.test_pipeline import make_doc
from tests.test_thumbnails import big_jpeg

KEY = parse_key(generate_key())
OTHER = parse_key(generate_key())
DOC = uuid.uuid4()


def test_encrypted_file_is_not_an_image_on_disk_but_reads_back_identically(tmp_path):
    st = Storage(tmp_path, KEY)
    data = big_jpeg()
    stored = st.save_page(DOC, 1, "jpg", "image/jpeg", data)
    raw = (tmp_path / stored.relative_path).read_bytes()
    assert raw.startswith(MAGIC) and data[:20] not in raw and b"\xff\xd8\xff" not in raw[:20]
    assert st.read_page(stored.relative_path) == data
    import hashlib
    assert stored.sha256 == hashlib.sha256(data).hexdigest()       # the recorded hash is of the plain image
    assert stored.byte_size == len(data)


def test_same_page_encrypted_twice_differs(tmp_path):
    st = Storage(tmp_path, KEY)
    a = st.save_page(uuid.uuid4(), 1, "jpg", "image/jpeg", b"\xff\xd8\xffsame")
    b = st.save_page(uuid.uuid4(), 1, "jpg", "image/jpeg", b"\xff\xd8\xffsame")
    assert (tmp_path / a.relative_path).read_bytes() != (tmp_path / b.relative_path).read_bytes()   # fresh nonce each time


def test_wrong_key_or_missing_key_cannot_read(tmp_path):
    rel = Storage(tmp_path, KEY).save_page(DOC, 1, "jpg", "image/jpeg", b"secret").relative_path
    with pytest.raises(StorageLocked):
        Storage(tmp_path, OTHER).read_page(rel)
    with pytest.raises(StorageLocked):
        Storage(tmp_path).read_page(rel)


def test_tampering_is_detected(tmp_path):
    st = Storage(tmp_path, KEY)
    rel = st.save_page(DOC, 1, "jpg", "image/jpeg", b"secret letter").relative_path
    f = tmp_path / rel
    raw = bytearray(f.read_bytes())
    raw[-1] ^= 1
    f.write_bytes(bytes(raw))
    with pytest.raises(StorageLocked):
        st.read_page(rel)


def test_a_page_moved_to_another_path_does_not_decrypt(tmp_path):
    st = Storage(tmp_path, KEY)
    a = st.save_page(DOC, 1, "jpg", "image/jpeg", b"letter one").relative_path
    b = st.save_page(DOC, 2, "jpg", "image/jpeg", b"letter two").relative_path
    (tmp_path / b).write_bytes((tmp_path / a).read_bytes())
    with pytest.raises(StorageLocked):
        st.read_page(b)


def test_plain_files_from_before_encryption_still_read(tmp_path):
    rel = Storage(tmp_path).save_page(DOC, 1, "jpg", "image/jpeg", b"old plain page").relative_path
    assert Storage(tmp_path, KEY).read_page(rel) == b"old plain page"


def test_thumbnails_are_encrypted_too(tmp_path):
    st = Storage(tmp_path, KEY)
    rel = st.save_page(DOC, 1, "jpg", "image/jpeg", big_jpeg()).relative_path
    thumb = st.thumbnail_bytes(rel, "s")
    assert Image.open(io.BytesIO(thumb)).size == (240, 180)
    cached = (tmp_path / rel.replace("1.jpg", "1.s.jpg")).read_bytes()
    assert cached.startswith(MAGIC)
    assert st.thumbnail_bytes(rel, "s") == thumb              # second call is served from the encrypted cache


def test_encrypt_existing_converts_plain_files_and_is_repeatable(tmp_path):
    plain = Storage(tmp_path)
    data = big_jpeg()
    rel = plain.save_page(DOC, 1, "jpg", "image/jpeg", data).relative_path
    plain.thumbnail_bytes(rel, "s")                           # a plain thumbnail cache exists too
    st = Storage(tmp_path, KEY)
    assert st.plaintext_pages() == [rel]
    assert st.encrypt_existing() == 1
    assert st.plaintext_pages() == []
    assert (tmp_path / rel).read_bytes().startswith(MAGIC)
    assert not (tmp_path / rel.replace("1.jpg", "1.s.jpg")).exists()      # plain thumbnail dropped
    assert st.read_page(rel) == data
    assert st.encrypt_existing() == 0


def test_encrypt_existing_without_a_key_refuses(tmp_path):
    with pytest.raises(StorageLocked):
        Storage(tmp_path).encrypt_existing()


def test_key_validation():
    for bad in ("not base64!!", generate_key()[:-8]):
        with pytest.raises(ValueError):
            parse_key(bad)
    with pytest.raises(ValidationError):
        Settings(storage_key=SecretStr("short"))
    assert Settings(storage_key=SecretStr(generate_key())).storage_key.get_secret_value()


@pytest.fixture
def api(session, tmp_path):
    def build(key):
        app = create_app()
        user = as_user(app, session, "viewer")
        app.dependency_overrides[get_session] = lambda: session
        app.dependency_overrides[get_settings] = lambda: Settings(storage_root=tmp_path, storage_key=SecretStr(key))
        return TestClient(app), user
    return build


def test_api_serves_decrypted_pages_and_thumbnails(api, session, tmp_path):
    key = generate_key()
    client, user = api(key)
    doc = make_doc(session, Storage(tmp_path, parse_key(key)), owner=user, pages=1)
    full = client.get(f"/documents/{doc.id}/pages/1")
    assert full.status_code == 200 and Image.open(io.BytesIO(full.content)).size == (20, 20)
    thumb = client.get(f"/documents/{doc.id}/pages/1/thumbnail")
    assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/jpeg"


def test_api_with_the_wrong_key_says_so_instead_of_pretending_the_page_is_missing(api, session, tmp_path):
    client, user = api(generate_key())
    doc = make_doc(session, Storage(tmp_path, KEY), owner=user, pages=1)      # encrypted with a different key
    assert client.get(f"/documents/{doc.id}/pages/1").status_code == 503
    assert client.get(f"/documents/{doc.id}/pages/1/thumbnail").status_code == 503


def test_upload_through_the_api_is_encrypted_on_disk(api, tmp_path):
    key = generate_key()
    client, _ = api(key)
    r = client.post("/documents", files=[("files", ("a.jpg", big_jpeg(), "image/jpeg"))], data={"synthetic": "true"})
    assert r.status_code == 201
    on_disk = [p for p in tmp_path.rglob("*.jpg")]
    assert on_disk and all(p.read_bytes().startswith(MAGIC) for p in on_disk)
    assert client.get(f"/documents/{r.json()['id']}/pages/1").content == big_jpeg()
