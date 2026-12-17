"""Request dependencies: DB connection, current user, and Cedar checks that write to the audit log."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header

from parcelproof.api.errors import ApiError, forbidden, not_found
from parcelproof.core import authz, db, keys
from parcelproof.core.crypto import read_token

# Actions that happen hundreds of times per session: denials are audited, allows are not.
_QUIET_ALLOWS = {"UploadChunk", "PostEvent", "ViewOrder", "ListOrders", "ViewCase", "ReviewQueue"}


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


Conn = Annotated[sqlite3.Connection, Depends(get_conn)]


def current_user(conn: Conn, authorization: Annotated[str | None, Header()] = None) -> dict:
    token = (authorization or "").removeprefix("Bearer ").strip()
    payload = read_token(keys.token_secret(), token, "auth") if token else None
    if not payload:
        raise ApiError(401, "unauthorized", "sign in first")
    user = db.row(conn, "SELECT * FROM users WHERE user_id=?", (payload.get("sub"),))
    if not user:
        raise ApiError(401, "unauthorized", "unknown user")
    user.pop("password_hash", None)
    return user


CurrentUser = Annotated[dict, Depends(current_user)]


def require(
    conn: sqlite3.Connection,
    user: dict,
    action: str,
    resource: tuple[str, str],
    entities: list[dict],
    context: dict | None = None,
    case_id: str | None = None,
) -> authz.Decision:
    """Asks Cedar; raises 403 on deny. Denials and state-changing allows go to the audit log."""
    decision = authz.authorize(
        ("User", user["user_id"]), action, resource, [authz.user_entity(user), *entities], context
    )
    if not decision.allowed or action not in _QUIET_ALLOWS:
        db.audit(conn, f"User::{user['user_id']}", "authz", decision.as_audit(), case_id=case_id)
    if not decision.allowed:
        raise forbidden(f"{action} is not allowed for this account")
    return decision


def load_order(conn: sqlite3.Connection, order_id: str) -> dict:
    order = db.row(conn, "SELECT * FROM orders WHERE order_id=?", (order_id,))
    if not order:
        raise not_found("order")
    return order


def load_session(conn: sqlite3.Connection, session_id: str) -> dict:
    sess = db.row(conn, "SELECT * FROM sessions WHERE session_id=?", (session_id,))
    if not sess:
        raise not_found("session")
    return sess


def load_case(conn: sqlite3.Connection, case_id: str) -> dict:
    case = db.row(conn, "SELECT * FROM cases WHERE case_id=?", (case_id,))
    if not case:
        raise not_found("case")
    return case


def load_product(conn: sqlite3.Connection, product_id: str) -> dict:
    p = db.row(conn, "SELECT * FROM products WHERE product_id=?", (product_id,))
    if not p:
        raise not_found("product")
    p["items"] = db.loads(p.pop("items_json"), [])
    return p
