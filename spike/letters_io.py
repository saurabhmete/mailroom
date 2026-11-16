"""Find the page images of a synthetic letter.
Single page: letters/<id>.jpg   Multi-page: letters/<id>_p1.jpg, <id>_p2.jpg, ... (ordered by page number)"""
import re
from pathlib import Path

LETTERS_DIR = Path(__file__).parent / "letters"


def page_paths(letter_id: str) -> list[Path]:
    single = LETTERS_DIR / f"{letter_id}.jpg"
    if single.exists():
        return [single]
    pages = sorted(LETTERS_DIR.glob(f"{letter_id}_p*.jpg"), key=lambda p: int(re.search(r"_p(\d+)\.jpg$", p.name).group(1)))
    if not pages:
        raise FileNotFoundError(f"no images for {letter_id}")
    return pages
