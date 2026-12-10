"""Sign-in: password hashes, signed tokens and the signed-in actor.

* Passwords are stored only as bcrypt hashes.
* A token is a JWT signed with AUTH_SECRET. It holds only the account id and an expiry;
  the role is read from the database on every request, so a removed or changed account
  loses access at once.
* DEMO_AUTH=1 brings back the demo role switcher (X-Demo-User header) for local demos,
  screenshots and tests. It is off unless set.

Create an account:  python -m greencarbon.auth add farmer-1 --role farmer
"""

import argparse
import getpass
import logging
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from . import store as s

ROLES = ("aggregator", "farmer")
TOKEN_HOURS = 8
MAX_FAILURES, LOCK_SECONDS = 5, 15 * 60
MIN_PASSWORD = 10

# Checked when an account does not exist, so a wrong name takes as long as a wrong password.
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode()
_failures: dict[str, list[float]] = {}
_generated_secret = secrets.token_hex(32)


class Actor(str):
    """The signed-in account id (used in audit rows and ownership checks), with its role."""

    def __new__(cls, ident: str, role: str):
        actor = super().__new__(cls, ident)
        actor.role = role
        return actor


def is_aggregator(actor) -> bool:
    """Plain strings are internal callers (scheduler, tests): only "aggregator" counts."""
    return getattr(actor, "role", actor) == "aggregator"


def demo_enabled() -> bool:
    return os.getenv("DEMO_AUTH") == "1"


def secret() -> str:
    value = os.getenv("AUTH_SECRET", "")
    if not value:
        # Safe, but every restart signs everyone out. Set AUTH_SECRET in .env.
        return _generated_secret
    if len(value) < 32:
        raise RuntimeError("AUTH_SECRET must be at least 32 characters.")
    return value


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Passwords need at least {MIN_PASSWORD} characters.")
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def issue_token(ident: str) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)
    return jwt.encode({"sub": ident, "exp": expires}, secret(), algorithm="HS256")


def account_from_token(token: str) -> str | None:
    """The account id in a valid, unexpired token, else None."""
    try:
        return jwt.decode(token, secret(), algorithms=["HS256"])["sub"]
    except (jwt.InvalidTokenError, KeyError):
        return None


def load_actor(ident: str) -> Actor | None:
    with s.reader() as conn:
        user = s.find(conn, s.users, ident)
    return Actor(user["id"], user["role"]) if user else None


def locked(ident: str) -> bool:
    now = time.monotonic()
    recent = [t for t in _failures.get(ident, []) if now - t < LOCK_SECONDS]
    _failures[ident] = recent
    return len(recent) >= MAX_FAILURES


def authenticate(ident: str, password: str) -> Actor | None:
    """The account for a correct password, else None. Five failures lock it for 15 minutes."""
    if locked(ident):
        return None
    with s.reader() as conn:
        user = s.find(conn, s.users, ident)
    stored = user["password_hash"] if user else _DUMMY_HASH
    if user and bcrypt.checkpw(password.encode(), stored.encode()):
        _failures.pop(ident, None)
        return Actor(user["id"], user["role"])
    if not user:
        bcrypt.checkpw(password.encode(), stored.encode())
    _failures.setdefault(ident, []).append(time.monotonic())
    return None


def add_user(conn, ident: str, role: str, password: str) -> None:
    """Create or reset an account. A farmer account must match an existing farmer id."""
    if role not in ROLES:
        raise ValueError(f"Role must be one of {ROLES}.")
    if role == "farmer" and not s.find(conn, s.farmers, ident):
        raise ValueError(f"No farmer with id {ident!r}.")
    values = dict(role=role, password_hash=hash_password(password))
    conn.execute(
        s.insert_for(conn, s.users)
        .values(id=ident, **values)
        .on_conflict_do_update(index_elements=["id"], set_=values)
    )
    s.log(conn, "admin", "users", ident, None, None, {"role": role})


def main():
    parser = argparse.ArgumentParser(description="Manage sign-in accounts.")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="create an account or reset its password")
    add.add_argument("ident")
    add.add_argument("--role", choices=ROLES, required=True)
    args = parser.parse_args()
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    with s.transaction() as conn:
        add_user(conn, args.ident, args.role, password)
    logging.warning("Account %s (%s) saved.", args.ident, args.role)


if __name__ == "__main__":
    main()
