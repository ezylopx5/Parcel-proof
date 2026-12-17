"""In-app notifications (no email or SMS in this build): one row per recipient."""

from __future__ import annotations

import sqlite3

from parcelproof.core import db
from parcelproof.core.ids import new_ulid
from parcelproof.core.timeutil import now_iso


def notify(conn: sqlite3.Connection, user_id: str, kind: str, body: str, case_id: str | None = None,
           once: bool = False) -> bool:
    """Adds a notification. With once=True, skips it if the user already has one of this kind for the case."""
    if once and db.row(conn, "SELECT 1 FROM notifications WHERE user_id=? AND kind=? AND case_id IS ?",
                       (user_id, kind, case_id)):
        return False
    conn.execute(
        "INSERT INTO notifications (notification_id, user_id, case_id, kind, body, created_at) VALUES (?,?,?,?,?,?)",
        (new_ulid(), user_id, case_id, kind, body[:500], now_iso()),
    )
    return True


def notify_reviewers(conn: sqlite3.Connection, seller_id: str, kind: str, body: str, case_id: str | None = None) -> int:
    reviewers = db.rows(conn, "SELECT user_id FROM users WHERE role='reviewer' AND seller_id=?", (seller_id,))
    return sum(notify(conn, r["user_id"], kind, body, case_id, once=True) for r in reviewers)
