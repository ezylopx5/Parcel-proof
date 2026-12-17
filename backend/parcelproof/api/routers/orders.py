from fastapi import APIRouter
from fastapi.responses import Response

from parcelproof.api.deps import Conn, CurrentUser, load_order, load_product, require
from parcelproof.core import authz, db
from parcelproof.core.labels import label_png
from parcelproof.core.models import CatalogItem, OrderDetail, OrderSummary, SellerOrder

router = APIRouter(prefix="/api", tags=["orders"])

_ORDER_SQL = """
SELECT o.*, p.title, p.model_number,
       (SELECT c.case_id FROM cases c WHERE c.order_id = o.order_id ORDER BY c.created_at DESC LIMIT 1) AS case_id,
       (SELECT c.status FROM cases c WHERE c.order_id = o.order_id ORDER BY c.created_at DESC LIMIT 1) AS case_status
FROM orders o JOIN products p ON p.product_id = o.product_id
"""


@router.get("/orders", response_model=list[OrderSummary])
def list_orders(conn: Conn, user: CurrentUser) -> list[OrderSummary]:
    require(conn, user, "ListOrders", ("App", "parcelproof"), [authz.app_entity()])
    found = db.rows(conn, _ORDER_SQL + " WHERE o.customer_id = ? ORDER BY o.order_id", (user["user_id"],))
    return [OrderSummary(**o) for o in found]


@router.get("/orders/{order_id}", response_model=OrderDetail)
def get_order(order_id: str, conn: Conn, user: CurrentUser) -> OrderDetail:
    order = load_order(conn, order_id)
    require(conn, user, "ViewOrder", ("Order", order_id), [authz.order_entity(order)])
    full = db.row(conn, _ORDER_SQL + " WHERE o.order_id = ?", (order_id,))
    product = load_product(conn, order["product_id"])
    return OrderDetail(**full, items=[CatalogItem(**i) for i in product["items"]])


@router.get("/review/orders", response_model=list[SellerOrder])
def seller_orders(conn: Conn, user: CurrentUser) -> list[SellerOrder]:
    """The reviewer's seller's orders, for printing seals before packing."""
    require(conn, user, "ReviewQueue", ("App", "parcelproof"), [authz.app_entity()])
    found = db.rows(
        conn,
        "SELECT x.*, u.display_name AS customer_name FROM (" + _ORDER_SQL + " WHERE o.seller_id = ?) x"
        " JOIN users u ON u.user_id = x.customer_id ORDER BY x.order_id",
        (user.get("seller_id") or "",),
    )
    return [SellerOrder(**o) for o in found]


@router.get("/orders/{order_id}/seal", responses={200: {"content": {"image/png": {}}}}, response_class=Response)
def print_seal(order_id: str, conn: Conn, user: CurrentUser) -> Response:
    """A printable label with the order ID and the signed QR seal (P1). Seller reviewers only (Cedar PrintSeal)."""
    order = load_order(conn, order_id)
    require(conn, user, "PrintSeal", ("Order", order_id), [authz.order_entity(order)])
    row = db.row(conn, "SELECT o.order_id, o.seal_nonce, u.display_name, p.title FROM orders o"
                       " JOIN users u ON u.user_id=o.customer_id JOIN products p ON p.product_id=o.product_id"
                       " WHERE o.order_id=?", (order_id,))
    return Response(label_png(row), media_type="image/png",
                    headers={"Cache-Control": "no-store", "Content-Disposition": f'inline; filename="{order_id}-label.png"'})
