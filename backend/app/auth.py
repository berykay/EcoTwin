"""Sign-in and roles (UR-CN-05; docs/contracts/dashboard-api.md, "Giriş ve roller").

The demo has fixed accounts, as the prototype did: the Operator, one Occupant
per Room (the username is the room id) and the Viewer, who needs no password.
Passwords are compared after the prototype's normalisation (case and spaces do
not matter) against PBKDF2 hashes; the plain passwords are not kept.

A session is a signed token (HMAC-SHA256) that carries the user, the role, the
room and the expiry, so the API needs no session table. Reading the floor stays
open (the Viewer role); every request that changes something needs a token with
the right role: 401 without a valid token, 403 with the wrong role.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cache

from fastapi import Header, HTTPException

ROLES = ("operator", "occupant", "viewer")
PBKDF2_ROUNDS = 120_000
SESSION_HOURS = max(1.0, float(os.getenv("SESSION_HOURS", "12")))
# Tokens are signed with this key; a random key means every backend restart signs out everyone.
_SECRET = (os.getenv("SESSION_SECRET") or "").encode() or secrets.token_bytes(32)

# The floor of URD 2.6.1: the head of department office, six Faculty Offices, two Classrooms.
OFFICES = 6
CLASSROOMS = 2


@dataclass(frozen=True)
class User:
    id: str
    role: str
    room_id: str | None


@dataclass(frozen=True)
class Account:
    user: User
    password_hash: str | None     # None: no password (the Viewer)


def normalise(password: str) -> str:
    """Prototype rule: Turkish lower case without spaces, so "Oda 1" and "oda1" are the same."""
    folded = password.replace("I", "ı").replace("İ", "i").lower()
    return re.sub(r"\s+", "", folded)


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", normalise(password).encode(), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt, digest = stored.split("$")
        candidate = hashlib.pbkdf2_hmac("sha256", normalise(password).encode(), bytes.fromhex(salt), int(rounds))
    except ValueError:
        return False
    return hmac.compare_digest(candidate.hex(), digest)


def demo_passwords() -> dict[str, tuple[str, str | None, str | None]]:
    """username -> (role, room_id, password) of the demo accounts (the prototype's passwords).

    DEMO_PASSWORDS='{"operator": "..."}' replaces any of them.
    """
    accounts: dict[str, tuple[str, str | None, str | None]] = {
        "operator": ("operator", None, "123"),
        "viewer": ("viewer", None, None),
        "head-office": ("occupant", "head-office", "başkan"),
    }
    for n in range(1, OFFICES + 1):
        accounts[f"office-{n}"] = ("occupant", f"office-{n}", f"oda {n}")
    for n in range(1, CLASSROOMS + 1):
        accounts[f"classroom-{n}"] = ("occupant", f"classroom-{n}", f"derslik {n}")
    try:
        replaced = json.loads(os.getenv("DEMO_PASSWORDS") or "{}")
    except ValueError:
        replaced = {}
    for username, password in replaced.items():
        if username in accounts and isinstance(password, str):
            role, room, _ = accounts[username]
            accounts[username] = (role, room, password)
    return accounts


@cache
def accounts() -> dict[str, Account]:
    """The demo accounts with hashed passwords (hashed once, on first use)."""
    return {username: Account(User(username, role, room), hash_password(password) if password is not None else None)
            for username, (role, room, password) in demo_passwords().items()}


def authenticate(username: str, password: str) -> User | None:
    account = accounts().get(username)
    if account is None:
        hash_password(password)       # same work as a known user, so the answer time tells nothing
        return None
    if account.password_hash is None:
        return account.user
    return account.user if check_password(password, account.password_hash) else None


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_token(user: User, now: float | None = None) -> tuple[str, datetime]:
    expires = (now if now is not None else time.time()) + SESSION_HOURS * 3600
    body = _b64(json.dumps({"sub": user.id, "role": user.role, "room": user.room_id, "exp": int(expires)},
                           separators=(",", ":")).encode())
    signature = _b64(hmac.new(_SECRET, body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}", datetime.fromtimestamp(int(expires), timezone.utc)


def read_token(token: str, now: float | None = None) -> User | None:
    try:
        body, signature = token.split(".")
        expected = _b64(hmac.new(_SECRET, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return None
        claims = json.loads(_unb64(body))
        if claims["exp"] < (now if now is not None else time.time()) or claims["role"] not in ROLES:
            return None
        return User(claims["sub"], claims["role"], claims.get("room"))
    except (ValueError, KeyError, TypeError):
        return None


def current_user(authorization: str | None = Header(default=None)) -> User | None:
    """FastAPI dependency: the signed-in user, or None without a token."""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Bearer token expected",
                            headers={"WWW-Authenticate": "Bearer"})
    user = read_token(token.strip())
    if user is None:
        raise HTTPException(status_code=401, detail="Session expired or invalid",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require(*roles: str):
    """FastAPI dependency factory: the user must be signed in with one of the roles."""
    def dependency(authorization: str | None = Header(default=None)) -> User:
        user = current_user(authorization)
        if user is None:
            raise HTTPException(status_code=401, detail="Sign in first", headers={"WWW-Authenticate": "Bearer"})
        if user.role not in roles:
            raise HTTPException(status_code=403, detail=f"Only {' or '.join(roles)} may do this")
        return user
    return dependency


def user_row(user: User) -> dict:
    """The users row of an account (written when the account first changes something, for the audit)."""
    account = accounts().get(user.id)
    return {"id": user.id, "role": user.role, "room_id": user.room_id,
            "password_hash": account.password_hash if account and account.password_hash else "-"}
