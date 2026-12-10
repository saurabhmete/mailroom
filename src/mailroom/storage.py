"""File storage for uploaded pages. Files live on disk, the database only keeps relative paths (decision 009).
Paths are built from server-generated ids only. A client-supplied filename is never used, so it cannot
smuggle in '../' or overwrite anything."""
import hashlib
import io
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

THUMBNAIL_SIDES = {"s": 240, "m": 720}   # list rows, and a quick preview; the full image is a separate endpoint
MAX_PIXELS = 60_000_000   # reject decompression bombs: a tiny file that decodes to gigabytes of pixels

_SIGNATURES = [
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
]


class InvalidImage(ValueError):
    pass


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
    def __init__(self, root: Path):
        self.root = Path(root)

    def _doc_dir(self, document_id: uuid.UUID) -> Path:
        return self.root / "documents" / str(document_id)

    def save_page(self, document_id: uuid.UUID, page_number: int, ext: str, content_type: str, data: bytes) -> StoredFile:
        rel = f"documents/{document_id}/{page_number}.{ext}"
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, target)        # atomic rename: readers never see a half-written file
        return StoredFile(rel, content_type, len(data), hashlib.sha256(data).hexdigest())

    def open_path(self, relative_path: str) -> Path:
        p = (self.root / relative_path).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("path escapes the storage root")
        return p

    def thumbnail(self, relative_path: str, size: str) -> Path:
        """A small JPEG of a stored page, made on first request and kept next to the original (so deleting the document's
        folder deletes the thumbnails too). Phone photos are rotated by an EXIF flag rather than in the pixels, so the
        flag is applied here; browsers do that for the full image themselves, but a resized copy would lose the flag."""
        source = self.open_path(relative_path)
        target = source.with_name(f"{source.stem}.{size}.jpg")
        if target.exists() and target.stat().st_mtime >= source.stat().st_mtime:
            return target
        side = THUMBNAIL_SIDES[size]
        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((side, side))
            tmp = target.with_suffix(".part")
            img.save(tmp, "JPEG", quality=80)
        os.replace(tmp, target)
        return target

    def remove_document(self, document_id: uuid.UUID) -> None:
        shutil.rmtree(self._doc_dir(document_id), ignore_errors=True)
