"""M0 compatibility shim: the prompt now lives in the package (single source of truth)."""
from mailroom.extraction.prompt import PROMPT_VERSION, SYSTEM_PROMPT, USER_PROMPT  # noqa: F401
