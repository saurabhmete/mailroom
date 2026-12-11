"""Settings: every tunable value comes from environment variables (prefix MAILROOM_), never from code.
Docker Compose, the Pi and the tests each just set different variables. Secrets (API keys) are NOT
stored here; they stay in files/env vars outside the repo (decision 004)."""
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MAILROOM_", env_file=".env", extra="ignore")

    environment: str = "dev"      # dev | test | prod
    log_level: str = "INFO"

    timezone: str = "Europe/Berlin"               # "today" and reminder times are in this zone (decision 011)
    # Reminders (decision 011). Days before the due date, per deadline kind; sent at `reminder_hour` local time.
    reminder_offsets_days: dict[str, list[int]] = {
        "objection": [14, 3], "cancellation": [14, 3], "payment_due": [7, 2],
        "response": [5, 1], "submit_document": [5, 1], "other": [5, 1],
    }
    reminder_hour: int = 9
    # Lost-job recovery: a letter unchanged this long in uploaded/processing is queued again; after `max_process_runs`
    # lost jobs it is marked failed instead of looping forever.
    stalled_after_minutes: int = 20
    max_process_runs: int = 3
    # Login sessions (docs/auth-design.md)
    session_days: int = 30                      # lifetime, renewed while the user keeps using the app
    cookie_name: str = "mailroom_session"
    cookie_secure: bool = False                 # set true when served over HTTPS (browsers then only send it over TLS)
    # Brute-force protection and browser safety (docs/auth-design.md, step 4)
    login_max_failures: int = 5                 # wrong passwords from one address for one username ...
    login_window_minutes: int = 15              # ... within this window lock that pair for the rest of the window
    login_max_failures_per_ip: int = 20         # across ALL usernames from one address (password spraying)
    trusted_proxy_hops: int = 0                 # reverse proxies in front of the API; 0 = ignore X-Forwarded-For entirely
    allowed_origins: list[str] = []             # extra browser origins allowed to call the API (e.g. a dev frontend)
    max_body_bytes: int = 1024 * 1024           # any request body except an upload (JSON is tiny); bigger gets 413
    docs_enabled: bool = True                   # /docs and /openapi.json; switch off for a public deployment with a frontend
    frontend_dir: Path | None = None            # built web app to serve under /app/ (the Docker image sets this)
    storage_root: Path = Path("data/storage")     # uploaded pages live here; Compose mounts a volume (MAILROOM_STORAGE_ROOT)
    storage_key: SecretStr = SecretStr("")        # base64 AES-256 key; empty = page files stay unencrypted (decision 020)
    max_upload_bytes: int = 15 * 1024 * 1024      # per file; a 12 MP phone photo is about 3-6 MB
    max_pages: int = 10                           # decision 005

    # LLM provider (decision 004). The key itself is NOT a setting: only the NAME of the env var that holds it.
    provider: str = "gemini"
    provider_model: str = "gemini-3.5-flash-lite"
    provider_api_key_env: str = "GEMINI_API_KEY"
    provider_allows_real_letters: bool = False    # True only for a key whose terms exclude training on your data
    provider_force_ipv4: bool = False

    db_host: str = "127.0.0.1"
    db_port: int = 5433           # host-side Compose port; inside Compose use MAILROOM_DB_HOST=db, MAILROOM_DB_PORT=5432
    db_name: str = "mailroom"
    db_user: str = "mailroom"
    db_password: SecretStr = SecretStr("")   # SecretStr: printing or logging the settings shows ********

    @field_validator("storage_key")
    @classmethod
    def _storage_key_is_valid(cls, v: SecretStr) -> SecretStr:
        from mailroom.storage import parse_key
        if v.get_secret_value():
            parse_key(v.get_secret_value())      # a malformed key stops the server at startup, not at the first upload
        return v

    @property
    def psycopg_dsn(self) -> str:
        """Plain libpq URL for Procrastinate's own psycopg connection pool (no SQLAlchemy driver suffix)."""
        return (f"postgresql://{self.db_user}:{self.db_password.get_secret_value()}"
                f"@{self.db_host}:{self.db_port}/{self.db_name}")

    @property
    def database_url(self) -> str:
        """SQLAlchemy URL using the psycopg 3 driver."""
        return (f"postgresql+psycopg://{self.db_user}:{self.db_password.get_secret_value()}"
                f"@{self.db_host}:{self.db_port}/{self.db_name}")


@lru_cache
def get_settings() -> Settings:
    """Built once per process. FastAPI routes receive it via Depends(get_settings), so tests can swap it."""
    return Settings()
