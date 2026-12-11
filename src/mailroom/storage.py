"""File storage for uploaded pages. Files live on disk, the database only keeps relative paths (decision 009).
Paths are built from server-generated ids only. A client-supplied filename is never used, so it cannot
smuggle in '../' or overwrite anything."""
import base64
import binascii
import hashlib
import io
import os
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageOps, UnidentifiedImageError

THUMBNAIL_SIDES = {"s": 240, "m": 720}   # list rows, and a quick preview; the full image is a separate endpoint
MAX_PIXELS = 60_000_000   # reject decompression bombs: a tiny file that decodes to gigabytes of pixels

_SIGNATURES = [
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
]


class InvalidImage(ValueError):
    pass


# Encryption at rest (decision 020). An encrypted file is MAGIC + 12-byte random nonce + AES-256-GCM ciphertext (which
# ends in a 16-byte authentication tag). The file's own relative path is bound in as "associated data": moving an
# encrypted page onto another page's path makes decryption fail instead of silently showing the wrong letter.
# Files without the magic prefix are plain images from before encryption was switched on and are still readable.
MAGIC = b"MRENC1"
_PAGE_FILE = re.compile(r"^\d+\.(jpg|png)$")


class StorageLocked(Exception):
    """An encrypted file cannot be read: no key is configured, or it is the wrong key, or the file was altered."""


def parse_key(text: str) -> bytes:
    """The configured key is 32 random bytes, base64url-encoded (`python -m mailroom generate-storage-key`)."""
    try:
        key = base64.urlsafe_b64decode(text.strip().encode())
    except (binascii.Error, ValueError) as e:
        raise ValueError("MAILROOM_STORAGE_KEY is not valid base64") from e
    if len(key) != 32:
        raise ValueError("MAILROOM_STORAGE_KEY must decode to exactly 32 bytes")
    return key


def generate_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


@dataclass(frozen=True)
class StoredFile:
    relative_path: str
    content_type: str
    byte_size: int
    sha256: str


def sniff_image(data: bytes) -> tuple[str, str]:
    """Decide the type from the file's own bytes, not from the filename or the client's Content-Type header
    (both are just claims by the sender). Then make sure it really decodes as an image of sane size."""
    match = next(((ct, ext) for magic, ct, ext in _SIGNATURES if data.startswith(magic)), None)
    if match is None:
        raise InvalidImage("only JPEG and PNG images are supported")
    content_type, ext = match
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.width * img.height > MAX_PIXELS:
                raise InvalidImage("image dimensions are too large")
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as e:
        raise InvalidImage("file is not a readable image") from e
    return content_type, ext


class Storage:
    def __init__(self, root: Path, key: bytes | None = None):
        self.root = Path(root)
        self._key = key
        self._aead = AESGCM(key) if key else None

    @classmethod
    def from_settings(cls, settings) -> "Storage":
        secret = settings.storage_key.get_secret_value()
        return cls(settings.storage_root, parse_key(secret) if secret else None)

    @property
    def encrypting(self) -> bool:
        return self._aead is not None

    def _seal(self, relative_path: str, data: bytes) -> bytes:
        if self._aead is None:
            return data
        nonce = os.urandom(12)
        return MAGIC + nonce + self._aead.encrypt(nonce, data, relative_path.encode())

    def _unseal(self, relative_path: str, blob: bytes) -> bytes:
        if not blob.startswith(MAGIC):
            return blob                                   # a plain file from before encryption was switched on
        if self._aead is None:
            raise StorageLocked("this file is encrypted but no storage key is configured")
        try:
            return self._aead.decrypt(blob[len(MAGIC):len(MAGIC) + 12], blob[len(MAGIC) + 12:], relative_path.encode())
        except InvalidTag as e:
            raise StorageLocked("wrong storage key, or the file was altered") from e

    def _write(self, relative_path: str, data: bytes) -> None:
        target = self.root / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".part")
        tmp.write_bytes(self._seal(relative_path, data))
        os.replace(tmp, target)        # atomic rename: readers never see a half-written file

    def read_page(self, relative_path: str) -> bytes:
        """The page image as uploaded (decrypted if needed)."""
        return self._unseal(relative_path, self.open_path(relative_path).read_bytes())

    def _doc_dir(self, document_id: uuid.UUID) -> Path:
        return self.root / "documents" / str(document_id)

    def save_page(self, document_id: uuid.UUID, page_number: int, ext: str, content_type: str, data: bytes) -> StoredFile:
        rel = f"documents/{document_id}/{page_number}.{ext}"
        self._write(rel, data)
        return StoredFile(rel, content_type, len(data), hashlib.sha256(data).hexdigest())

    def open_path(self, relative_path: str) -> Path:
        p = (self.root / relative_path).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("path escapes the storage root")
        return p

    def thumbnail_bytes(self, relative_path: str, size: str) -> bytes:
        """A small JPEG of a stored page, made on first request and cached next to the original (so deleting the document's
        folder deletes the thumbnails too; the cache is encrypted like the page). Phone photos are rotated by an EXIF
        flag rather than in the pixels, so the flag is applied here; a resized copy would otherwise lose it."""
        source = self.open_path(relative_path)
        cache_rel = f"{relative_path.rsplit('.', 1)[0]}.{size}.jpg"
        cache = self.root / cache_rel
        if cache.exists() and cache.stat().st_mtime >= source.stat().st_mtime:
            try:
                return self._unseal(cache_rel, cache.read_bytes())
            except StorageLocked:
                pass                                     # unreadable cache: rebuild it below from the original
        side = THUMBNAIL_SIDES[size]
        with Image.open(io.BytesIO(self.read_page(relative_path))) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((side, side))
            out = io.BytesIO()
            img.save(out, "JPEG", quality=80)
        self._write(cache_rel, out.getvalue())
        return out.getvalue()

    def plaintext_pages(self) -> list[str]:
        """Relative paths of page files that are not encrypted (the work list for `encrypt-storage`)."""
        found = []
        for path in sorted((self.root / "documents").glob("*/*")) if (self.root / "documents").exists() else []:
            if _PAGE_FILE.match(path.name):
                with path.open("rb") as f:
                    if not f.read(len(MAGIC)) == MAGIC:
                        found.append(path.relative_to(self.root).as_posix())
        return found

    def encrypt_existing(self) -> int:
        """Encrypt every plain page file in place and drop the plain thumbnail caches (they are rebuilt, encrypted, on
        demand). Safe to run again: encrypted files are skipped. Needs a key."""
        if self._aead is None:
            raise StorageLocked("no storage key configured")
        done = 0
        for rel in self.plaintext_pages():
            self._write(rel, (self.root / rel).read_bytes())
            done += 1
        for thumb in (self.root / "documents").glob("*/*.[sm].jpg") if (self.root / "documents").exists() else []:
            with thumb.open("rb") as f:
                if f.read(len(MAGIC)) != MAGIC:
                    thumb.unlink()
        return done

    def remove_document(self, document_id: uuid.UUID) -> None:
        shutil.rmtree(self._doc_dir(document_id), ignore_errors=True)
