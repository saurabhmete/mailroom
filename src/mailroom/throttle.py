"""Brute-force protection for the login (docs/auth-design.md).

Two limits, both counted over a sliding window and stored in the database (so they survive restarts and work with
several workers):
  * per (address, username): `login_max_failures` wrong passwords lock that pair. A different address, or a different
    username from the same address, is unaffected, so a stranger typing your username cannot lock YOU out from
    your own address.
  * per address, across usernames: `login_max_failures_per_ip`, against someone trying one password on many accounts.

While locked, even the right password is refused WITHOUT being checked, so the lock cannot be used as a guessing oracle.
Blocked attempts are not counted again (an attacker cannot extend a lock by hammering it)."""
from datetime import datetime, timedelta

from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from mailroom.config import Settings
from mailroom.models import LoginFailure


def client_ip(request: Request, settings: Settings) -> str:
    """The address the limits are keyed on. X-Forwarded-For is client-controlled, so it is trusted only for the
    number of proxy hops the operator declares: with N hops, the entry N places from the RIGHT was added by our own
    outermost proxy and cannot be forged by the caller. Zero hops means the header is ignored completely."""
    hops = settings.trusted_proxy_hops
    forwarded = request.headers.get("x-forwarded-for", "")
    if hops > 0 and forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= hops:
            return parts[-hops][:64]
    return (request.client.host if request.client else "unknown")[:64]


def normalize_attempt(username: str) -> str:
    return username.strip().lower()[:64]


def _wait_seconds(times: list[datetime], limit: int, now: datetime, window: timedelta) -> int:
    """Seconds until fewer than `limit` of these failures are still inside the window (0 = not locked)."""
    times = sorted(times)
    if len(times) < limit:
        return 0
    deciding = times[len(times) - limit]          # once this one ages out, the count drops below the limit
    return max(1, int((deciding + window - now).total_seconds()) + 1)


def seconds_locked(session: Session, ip: str, username: str, now: datetime, settings: Settings) -> int:
    window = timedelta(minutes=settings.login_window_minutes)
    rows = session.execute(select(LoginFailure.ip, LoginFailure.username, LoginFailure.at)
                           .where(LoginFailure.ip == ip, LoginFailure.at > now - window)).all()
    same_pair = [r.at for r in rows if r.username == username]
    return max(_wait_seconds(same_pair, settings.login_max_failures, now, window),
               _wait_seconds([r.at for r in rows], settings.login_max_failures_per_ip, now, window))


def record_failure(session: Session, ip: str, username: str, now: datetime, settings: Settings) -> bool:
    """Count a wrong password. Returns True when this failure is the one that locks the pair (or the address).
    Blocked attempts are never recorded, so a count reaches a limit exactly once per window: equality means 'just now'."""
    session.add(LoginFailure(ip=ip, username=username, at=now))
    session.flush()
    session.execute(delete(LoginFailure).where(LoginFailure.at < now - timedelta(days=1)))     # housekeeping
    window = timedelta(minutes=settings.login_window_minutes)
    rows = session.execute(select(LoginFailure.username).where(LoginFailure.ip == ip, LoginFailure.at > now - window)).all()
    same_pair = sum(1 for r in rows if r.username == username)
    return same_pair == settings.login_max_failures or len(rows) == settings.login_max_failures_per_ip


def clear_failures(session: Session, ip: str, username: str) -> None:
    session.execute(delete(LoginFailure).where(LoginFailure.ip == ip, LoginFailure.username == username))
