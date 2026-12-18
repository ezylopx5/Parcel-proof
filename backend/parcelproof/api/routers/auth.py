import threading
import time

from fastapi import APIRouter, Request

from parcelproof.api.deps import Conn, CurrentUser
from parcelproof.api.errors import ApiError
from parcelproof.api.public_link import own_password_hash, via_public_link
from parcelproof.core import db, keys
from parcelproof.core.config import settings
from parcelproof.core.crypto import hash_password, make_token, verify_password
from parcelproof.core.models import LoginRequest, LoginResponse, UserOut

router = APIRouter(prefix="/api", tags=["auth"])

# Login throttle per email (every request reaches FastAPI from the Next.js proxy on 127.0.0.1, so per-IP
# limits would lock everyone out together). In memory: enough for one machine on a LAN.
MAX_FAILURES = 5
WINDOW_S = 300
_failures: dict[str, list[float]] = {}
_lock = threading.Lock()
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def _recent(email: str, now: float) -> list[float]:
    times = [t for t in _failures.get(email, []) if now - t < WINDOW_S]
    _failures[email] = times
    return times


@router.post("/auth/login", response_model=LoginResponse)
def login(body: LoginRequest, conn: Conn, request: Request) -> LoginResponse:
    email = body.email.lower()
    now = time.monotonic()
    with _lock:
        if len(_recent(email, now)) >= MAX_FAILURES:
            raise ApiError(429, "too_many_attempts", "too many wrong passwords; wait 5 minutes and try again")
    user = db.row(conn, "SELECT * FROM users WHERE email=?", (email,))
    # On the public link only the account's own password counts, never the shared demo one (public_link.py).
    stored = (own_password_hash(email) if via_public_link(request.headers) else user["password_hash"]) if user else None
    # Check a password even for unknown emails, so the response time doesn't reveal which accounts exist.
    ok = verify_password(body.password, stored or _DUMMY_HASH) and stored is not None
    if not ok:
        with _lock:
            _recent(email, now).append(now)
        raise ApiError(401, "bad_credentials", "email or password is wrong")
    with _lock:
        _failures.pop(email, None)
    token = make_token(keys.token_secret(), {"sub": user["user_id"]}, settings().auth_token_ttl_s, "auth")
    db.audit(conn, f"User::{user['user_id']}", "login", {"role": user["role"]})
    return LoginResponse(token=token, user=UserOut(**user))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut(**user)
