"""Server-side administration, run on the host that runs Mailroom (nothing here is reachable over HTTP):

    docker compose exec api python -m mailroom create-admin <username> [--temporary]
    docker compose exec api python -m mailroom reset-password <username>
    docker compose exec api python -m mailroom adopt-orphans <username>

Passwords are always prompted for, never taken as arguments (they would end up in shell history and process lists)."""
import argparse
import getpass
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from mailroom import security
from mailroom.auth_service import AccountError, audit, create_user, generate_temporary_password, revoke_sessions
from mailroom.db import get_engine
from mailroom.models import User, UserRole
from mailroom.ownership import adopt_orphans


def _ask_password() -> str:
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise AccountError("the two passwords differ")
    return first


def create_admin(username: str, temporary: bool = False) -> int:
    """With `temporary`, no password is typed: a random one is generated and printed ONCE, and the account must replace it
    at first login. Handy when the operator should choose their own password through the app, not on this terminal."""
    password = generate_temporary_password() if temporary else _ask_password()
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        user = create_user(session, username, password, UserRole.ADMIN, must_change_password=temporary)
        audit(session, "user_created", target=user.username, detail="role=admin via CLI")
        first_account = session.scalar(select(func.count()).select_from(User)) == 1
        adopted = adopt_orphans(session, user) if first_account else (0, 0)   # documents from before accounts existed
        session.commit()
    print(f"admin '{user.username}' created")
    if temporary:
        print(f"temporary password (shown only now, must be changed at first login): {password}")
    if first_account and any(adopted):
        print(f"adopted {adopted[0]} existing document(s) and {adopted[1]} notification(s) that had no owner")
    return 0


def adopt(username: str) -> int:
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        user = session.scalar(select(User).where(User.username == username.strip().lower()))
        if user is None:
            raise AccountError("no such user")
        docs, notes = adopt_orphans(session, user)
        audit(session, "orphans_adopted", target=user.username, detail=f"documents={docs} notifications={notes}")
        session.commit()
    print(f"gave {docs} document(s) and {notes} notification(s) without an owner to '{user.username}'")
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


def generate_storage_key() -> int:
    from mailroom.storage import generate_key
    print(generate_key())
    print("# put this in the server's environment as MAILROOM_STORAGE_KEY and KEEP A COPY somewhere else: "
          "without it the stored pages cannot be read.", file=sys.stderr)
    return 0


def encrypt_storage() -> int:
    from mailroom.config import get_settings
    from mailroom.storage import Storage, StorageLocked
    storage = Storage.from_settings(get_settings())
    try:
        done = storage.encrypt_existing()
    except StorageLocked:
        print("error: set MAILROOM_STORAGE_KEY first (python -m mailroom generate-storage-key)", file=sys.stderr)
        return 1
    print(f"encrypted {done} page file(s); {len(storage.plaintext_pages())} plain file(s) remain")
    return 0


def backfill_costs_command() -> int:
    from mailroom.cost_service import backfill_costs
    with sessionmaker(get_engine())() as session:
        letters, records = backfill_costs(session)
        session.commit()
    print(f"checked {letters} confirmed letter(s); {records} cost record(s) stored")
    return 0


def verify_storage(directory: str) -> int:
    """Check that every page the database lists exists under `directory`, decrypts, and matches its recorded SHA-256.
    Used by scripts/restore_test.sh on a restored copy, so a backup that cannot be read back is found early."""
    import hashlib
    from pathlib import Path

    from mailroom.config import get_settings
    from mailroom.models import Page
    from mailroom.storage import Storage, StorageLocked

    storage = Storage(Path(directory), Storage.from_settings(get_settings())._key)
    bad = checked = 0
    with sessionmaker(get_engine())() as session:
        for path, sha in session.execute(select(Page.storage_path, Page.sha256)):
            checked += 1
            try:
                ok = hashlib.sha256(storage.read_page(path)).hexdigest() == sha
            except (OSError, StorageLocked):
                ok = False
            if not ok:
                bad += 1
                print(f"missing, unreadable or altered: {path}", file=sys.stderr)
    print(f"{checked - bad} of {checked} page files verified")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m mailroom")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin", help="create an administrator account")
    create.add_argument("username")
    create.add_argument("--temporary", action="store_true", help="generate a one-time password instead of asking for one")
    sub.add_parser("reset-password", help="set a new password for an account").add_argument("username")
    sub.add_parser("adopt-orphans", help="give documents that have no owner to this user").add_argument("username")
    sub.add_parser("generate-storage-key", help="print a new random key for encrypting stored pages")
    sub.add_parser("encrypt-storage", help="encrypt page files that were stored before a key was configured")
    sub.add_parser("verify-storage", help="verify page files in a directory against the database").add_argument("directory")
    sub.add_parser("backfill-costs", help="create cost records for letters confirmed before cost history existed")
    args = parser.parse_args(argv)
    try:
        if args.command == "backfill-costs":
            return backfill_costs_command()
        if args.command == "verify-storage":
            return verify_storage(args.directory)
        if args.command == "generate-storage-key":
            return generate_storage_key()
        if args.command == "encrypt-storage":
            return encrypt_storage()
        if args.command == "create-admin":
            return create_admin(args.username, args.temporary)
        return {"reset-password": reset_password, "adopt-orphans": adopt}[args.command](args.username)
    except AccountError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
