"""Seed the demo catalog, users and orders. Safe to run again: existing rows are left alone,
catalog products are refreshed.

Usage: backend/.venv/bin/python scripts/seed.py
"""

import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from parcelproof.core import db
from parcelproof.core.crypto import hash_password
from parcelproof.core.ids import new_ulid
from parcelproof.core.timeutil import now_iso

SELLER = "seller-warmhome"
DEMO_PASSWORD = "parcelproof-demo"  # local demo accounts only; documented in the README

USERS = [
    ("asha@demo.parcelproof", "Asha Verma", "customer", None),
    ("ravi@demo.parcelproof", "Ravi Nair", "customer", None),
    ("meera@demo.parcelproof", "Meera Shah (WarmHome reviewer)", "reviewer", SELLER),
]

PRODUCTS = [
    {
        "product_id": "heater-dh2000",
        "title": "Room Heater DH-2000 with Remote",
        "model_number": "DH-2000",
        "items": [
            {"item_id": "heater", "name": "room heater", "phrases": ["room heater", "space heater"],
             "quantity": 1, "size_class": "large", "critical": True,
             "description": "an electric room heater with a grille"},
            {"item_id": "remote", "name": "remote control", "phrases": ["remote control"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a small handheld remote with buttons"},
            {"item_id": "cord", "name": "power cord", "phrases": ["power cord", "power cable"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a coiled electrical cable with a plug"},
            {"item_id": "manual", "name": "instruction manual", "phrases": ["instruction manual", "booklet"],
             "quantity": 1, "size_class": "medium", "critical": False,
             "description": "a printed paper booklet"},
        ],
    },
    {
        "product_id": "hamper-winter",
        "title": "Winter Gift Hamper (6 pieces)",
        "model_number": "WGH-6",
        "items": [
            {"item_id": "flask", "name": "thermos flask", "phrases": ["thermos flask", "vacuum flask", "bottle"],
             "quantity": 1, "size_class": "medium", "critical": True,
             "description": "an insulated metal drinks flask"},
            {"item_id": "gloves", "name": "woollen gloves", "phrases": ["gloves", "woollen gloves"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a pair of knitted gloves"},
            {"item_id": "beanie", "name": "beanie", "phrases": ["beanie", "knitted hat", "wool cap"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a knitted winter hat"},
            {"item_id": "scarf", "name": "scarf", "phrases": ["scarf", "woollen scarf"],
             "quantity": 1, "size_class": "medium", "critical": False,
             "description": "a long knitted scarf"},
            {"item_id": "mug", "name": "mug", "phrases": ["mug", "coffee mug", "cup"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a ceramic mug with a handle"},
            {"item_id": "card", "name": "greeting card", "phrases": ["greeting card", "card"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a folded paper greeting card"},
        ],
    },
    {
        "product_id": "phonebox-c20",
        "title": "Phone Accessory Box C20",
        "model_number": "C20",
        "items": [
            {"item_id": "charger", "name": "wall charger", "phrases": ["charger", "wall charger", "power adapter"],
             "quantity": 1, "size_class": "small", "critical": True,
             "description": "a small white wall plug adapter"},
            {"item_id": "cable", "name": "USB-C cable", "phrases": ["usb cable", "charging cable"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a thin charging cable with USB plugs"},
            {"item_id": "earphones", "name": "earphones", "phrases": ["earphones", "earbuds", "headphones"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "wired earphones with two earbuds"},
            {"item_id": "simtool", "name": "SIM ejector tool", "phrases": ["sim ejector tool", "metal pin"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a tiny metal pin for the SIM tray"},
        ],
    },
]

ORDERS = [  # (order_id, customer email, product_id)
    ("ORD-1001", "asha@demo.parcelproof", "heater-dh2000"),
    ("ORD-1002", "asha@demo.parcelproof", "hamper-winter"),
    ("ORD-1003", "asha@demo.parcelproof", "phonebox-c20"),
    ("ORD-1004", "ravi@demo.parcelproof", "heater-dh2000"),
    ("ORD-1005", "ravi@demo.parcelproof", "hamper-winter"),
    ("ORD-1006", "ravi@demo.parcelproof", "phonebox-c20"),
]


def main() -> int:
    with db.session_scope() as conn:
        db.init_db(conn)
        with db.transaction(conn):
            ids = {}
            for email, name, role, seller in USERS:
                existing = db.row(conn, "SELECT user_id FROM users WHERE email=?", (email,))
                if existing:
                    ids[email] = existing["user_id"]
                    continue
                uid = new_ulid()
                ids[email] = uid
                conn.execute(
                    "INSERT INTO users VALUES (?,?,?,?,?,?,?)",
                    (uid, email, name, role, seller, hash_password(DEMO_PASSWORD), now_iso()),
                )
            for p in PRODUCTS:
                conn.execute(
                    "INSERT INTO products VALUES (?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET "
                    "title=excluded.title, model_number=excluded.model_number, items_json=excluded.items_json",
                    (p["product_id"], SELLER, p["title"], p["model_number"], None, db.dumps(p["items"])),
                )
            for order_id, email, product_id in ORDERS:
                conn.execute(
                    "INSERT OR IGNORE INTO orders VALUES (?,?,?,?,?,?,?)",
                    (order_id, ids[email], SELLER, product_id, secrets.token_hex(8), "delivered", now_iso()),
                )
        n_users = db.row(conn, "SELECT COUNT(*) AS n FROM users")["n"]
        n_orders = db.row(conn, "SELECT COUNT(*) AS n FROM orders")["n"]
    print(f"seeded: {n_users} users, {len(PRODUCTS)} products, {n_orders} orders")
    print(f"demo logins (password '{DEMO_PASSWORD}'): " + ", ".join(u[0] for u in USERS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
