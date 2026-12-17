from fastapi import APIRouter

from parcelproof.api.deps import Conn, CurrentUser
from parcelproof.api.errors import ApiError
from parcelproof.core import db, keys
from parcelproof.core.config import settings
from parcelproof.core.crypto import make_token, verify_password
from parcelproof.core.models import LoginRequest, LoginResponse, UserOut

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/login", response_model=LoginResponse)
def login(body: LoginRequest, conn: Conn) -> LoginResponse:
    user = db.row(conn, "SELECT * FROM users WHERE email=?", (body.email.lower(),))
    if not user or not verify_password(body.password, user["password_hash"]):
        raise ApiError(401, "bad_credentials", "email or password is wrong")
    token = make_token(keys.token_secret(), {"sub": user["user_id"]}, settings().auth_token_ttl_s, "auth")
    db.audit(conn, f"User::{user['user_id']}", "login", {"role": user["role"]})
    return LoginResponse(token=token, user=UserOut(**user))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut(**user)
