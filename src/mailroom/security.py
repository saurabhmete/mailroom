"""Passwords and tokens. Nothing here touches the database."""
import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# argon2id, 46 MiB, 2 passes: about 0.23 s per hash on the Raspberry Pi (measured). Slow on purpose: it makes every
# password guess expensive for an attacker who steals the database, and costs one person a quarter of a second at login.
_hasher = PasswordHasher(time_cost=2, memory_cost=47104, parallelism=1)
_DUMMY_HASH = _hasher.hash("a password nobody has")     # verified when a username does not exist (see auth_service)

MIN_LENGTH = 12
MAX_LENGTH = 128     # an upper bound so nobody can make the server hash a megabyte of text
_COMMON = {
    "password1234", "passwort1234", "123456789012", "1234567890123", "qwertyuiopas", "qwertzuiopue",
    "iloveyou1234", "administrator", "welcome12345", "letmein12345", "mailroom1234",
}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True when the stored hash was made with older/weaker parameters than the current ones."""
    return _hasher.check_needs_rehash(password_hash)


def burn_time(password: str) -> None:
    """Do the same work as a real check. Used for unknown usernames so the answer takes equally long and reveals
    nothing about which usernames exist."""
    verify_password(_DUMMY_HASH, password)


def password_problem(password: str, username: str = "") -> str | None:
    """Why this password is not acceptable, or None if it is fine. Length matters, composition rules do not."""
    if len(password) < MIN_LENGTH:
        return f"password must be at least {MIN_LENGTH} characters"
    if len(password) > MAX_LENGTH:
        return f"password must be at most {MAX_LENGTH} characters"
    if password.lower() in _COMMON or (username and password.lower() == username.lower()):
        return "password is too easy to guess"
    return None


def new_token() -> str:
    return secrets.token_urlsafe(32)          # 256 bits from the operating system's random source


def token_id(token: str) -> str:
    """What is stored in the database: a hash of the cookie value, so the table alone cannot be used to log in."""
    return hashlib.sha256(token.encode()).hexdigest()
