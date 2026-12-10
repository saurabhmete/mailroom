"""Write the API's OpenAPI schema where the frontend's type generator reads it:

    python scripts/export_openapi.py && (cd frontend && npm run gen:api)

A test fails when frontend/openapi.json is out of date, so the typed client cannot drift from the real API."""
import json
from pathlib import Path

from mailroom.main import create_app

TARGET = Path(__file__).resolve().parent.parent / "frontend" / "openapi.json"

if __name__ == "__main__":
    TARGET.write_text(json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {TARGET}")
