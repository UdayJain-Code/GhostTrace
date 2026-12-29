import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Cookie, Depends, Response

from . import config
from .db import Session, get_db
from .errors import AppError
from .models import User

COOKIE = "ghosttrace_session"


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


def start_session(response: Response, user: User) -> None:
    expires = datetime.now(timezone.utc) + timedelta(hours=config.SESSION_HOURS)
    token = jwt.encode({"sub": str(user.id), "exp": expires}, config.JWT_SECRET, algorithm="HS256")
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=config.ENVIRONMENT == "production",
                        max_age=config.SESSION_HOURS * 3600, path="/api")


def end_session(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/api")


def session_user(ghosttrace_session: str | None = Cookie(None), db: Session = Depends(get_db)) -> User | None:
    try:
        claims = jwt.decode(ghosttrace_session or "", config.JWT_SECRET, algorithms=["HS256"])
        return db.get(User, uuid.UUID(claims["sub"]))
    except (jwt.InvalidTokenError, KeyError, ValueError):
        return None


def current_user(user: User | None = Depends(session_user)) -> User:
    if user is None:
        raise AppError(401, "SIGNED_OUT", "Sign in to continue.")
    return user


def current_owner(user: User = Depends(current_user)) -> User:
    if user.role != "OWNER":
        raise AppError(403, "OWNER_ONLY", "Only a document owner can do this.")
    return user
