"""Server-side administration, run on the host that runs Mailroom (nothing here is reachable over HTTP):

    docker compose exec api python -m mailroom create-admin <username>
    docker compose exec api python -m mailroom reset-password <username>

Passwords are always prompted for, never taken as arguments (they would end up in shell history and process lists)."""
import argparse
import getpass
import sys

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from mailroom import security
from mailroom.auth_service import AccountError, audit, create_user, revoke_sessions
from mailroom.db import get_engine
from mailroom.models import User, UserRole


def _ask_password() -> str:
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise AccountError("the two passwords differ")
    return first


def create_admin(username: str) -> int:
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        user = create_user(session, username, _ask_password(), UserRole.ADMIN)
        audit(session, "user_created", target=user.username, detail="role=admin via CLI")
        session.commit()
    print(f"admin '{user.username}' created")
    return 0


def reset_password(username: str) -> int:
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        user = session.scalar(select(User).where(User.username == username.strip().lower()))
        if user is None:
            raise AccountError("no such user")
        password = _ask_password()
        problem = security.password_problem(password, user.username)
        if problem:
            raise AccountError(problem)
        user.password_hash = security.hash_password(password)
        user.must_change_password = False
        revoke_sessions(session, user.id)
        audit(session, "password_reset", target=user.username, detail="via CLI")
        session.commit()
    print(f"password for '{username}' changed; all their logins were ended")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m mailroom")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create-admin", help="create an administrator account").add_argument("username")
    sub.add_parser("reset-password", help="set a new password for an account").add_argument("username")
    args = parser.parse_args(argv)
    try:
        return create_admin(args.username) if args.command == "create-admin" else reset_password(args.username)
    except AccountError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
