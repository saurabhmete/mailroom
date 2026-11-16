"""Run one synthetic letter through the Gemini provider and print the result.
Usage: set -a; . ~/.config/mailroom/env; set +a; python run_one.py L06_steuerbescheid_nachzahlung"""
import sys
from pathlib import Path

from letters_io import page_paths
from providers import GEMINI_CHEAPEST, GeminiProvider

letter = sys.argv[1]
pages = page_paths(letter)
extraction, meta = GeminiProvider(GEMINI_CHEAPEST).extract(pages)
print(f"sent {len(pages)} page(s)")
print(extraction.model_dump_json(indent=2, exclude_none=True))
print(f"\n{meta}")
