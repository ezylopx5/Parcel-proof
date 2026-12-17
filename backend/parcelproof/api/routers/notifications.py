"""In-app notifications: report ready, claim received, decision made."""

from __future__ import annotations

from fastapi import APIRouter

from parcelproof.api.deps import Conn, CurrentUser, require
from parcelproof.core import authz, db
from parcelproof.core.models import MarkReadRequest, NotificationList, NotificationOut
from parcelproof.core.timeutil import now_iso

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=NotificationList)
def list_notifications(conn: Conn, user: CurrentUser) -> NotificationList:
    require(conn, user, "ListNotifications", ("App", "parcelproof"), [authz.app_entity()])
    found = db.rows(conn, "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 30",
                    (user["user_id"],))
    unread = db.row(conn, "SELECT COUNT(*) AS n FROM notifications WHERE user_id=? AND read_at IS NULL",
                    (user["user_id"],))
    return NotificationList(unread=unread["n"] if unread else 0, items=[NotificationOut(**n) for n in found
                                                                        if n.pop("user_id", None) is not None])


@router.post("/read", response_model=NotificationList)
def mark_read(body: MarkReadRequest, conn: Conn, user: CurrentUser) -> NotificationList:
    require(conn, user, "ListNotifications", ("App", "parcelproof"), [authz.app_entity()])
    now = now_iso()
    with db.transaction(conn):
        if body.ids:
            marks = ",".join("?" * len(body.ids))
            conn.execute(f"UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL"
                         f" AND notification_id IN ({marks})", (now, user["user_id"], *body.ids))
        else:
            conn.execute("UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL", (now, user["user_id"]))
    return list_notifications(conn, user)
