"""Seed the demo catalog, users and orders. Safe to run again: existing rows are left alone,
catalog products are refreshed.

Usage: backend/.venv/bin/python scripts/seed.py [--imports]

--imports also adds the real products from the team's own test unboxings, with orders for a separate test
customer, for videos brought in with scripts/import_video.py. Use it on a separate data folder
(PP_DATA_DIR=data/imports) so the demo accounts stay as they are.
"""

import argparse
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

# Real products from the team's own test unboxings (seed.py --imports, see scripts/import_video.py).
TEST_USER = ("tester@demo.parcelproof", "Test imports", "customer", None)
TEST_PRODUCTS = [
    {
        "product_id": "oneplus-nordce2lite",
        "title": "OnePlus Nord CE 2 Lite 5G (Blue Tide, 6 GB/128 GB)",
        "model_number": "CPH2381",
        "items": [
            {"item_id": "phone", "name": "smartphone", "phrases": ["smartphone", "mobile phone"],
             "quantity": 1, "size_class": "medium", "critical": True,
             "description": "a smartphone with a large touchscreen"},
            {"item_id": "adapter", "name": "power adapter", "phrases": ["power adapter", "wall charger", "charger"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a white wall charger plug"},
            {"item_id": "cable", "name": "USB-C cable", "phrases": ["usb cable", "charging cable"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a white charging cable"},
            {"item_id": "simtool", "name": "SIM ejector tool", "phrases": ["sim ejector tool", "metal pin"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a tiny metal pin for the SIM tray"},
        ],
    },
    {
        "product_id": "bosch-gsb450",
        "title": "Bosch Professional GSB 450 Impact Drill, 450 W",
        "model_number": "GSB 450",
        "items": [
            {"item_id": "drill", "name": "impact drill", "phrases": ["power drill", "electric drill"],
             "quantity": 1, "size_class": "large", "critical": True,
             "description": "a blue corded electric drill with a chuck"},
            {"item_id": "chuckkey", "name": "chuck key", "phrases": ["chuck key", "small black key"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a small key for tightening the drill chuck"},
            {"item_id": "manual", "name": "instruction manual", "phrases": ["instruction manual", "booklet", "leaflet"],
             "quantity": 1, "size_class": "medium", "critical": False,
             "description": "printed paper instructions and warranty card"},
        ],
    },
    {
        "product_id": "blackhead-remover",
        "title": "Multi-functional Blackhead Remover with 6 Suction Heads",
        "model_number": None,
        "items": [
            {"item_id": "device", "name": "blackhead remover", "phrases": ["blackhead remover", "handheld device"],
             "quantity": 1, "size_class": "medium", "critical": True,
             "description": "a white handheld suction device with a display and red buttons"},
            {"item_id": "heads", "name": "suction heads", "phrases": ["suction heads", "plastic tips"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a set of clear plastic suction tips in a tray"},
            {"item_id": "cable", "name": "USB charging cable", "phrases": ["usb cable", "charging cable"],
             "quantity": 1, "size_class": "small", "critical": False,
             "description": "a short USB charging cable"},
        ],
    },
    {
        "product_id": "women-trousers",
        "title": "Women's Trousers (1 pair)",
        "model_number": None,
        "items": [
            {"item_id": "trousers", "name": "women's trousers", "phrases": ["trousers", "pants"],
             "quantity": 1, "size_class": "medium", "critical": True,
             "description": "a pair of women's trousers"},
        ],
    },
    # Public YouTube unboxings, imported for the demo with credit to their channels (not our own recordings).
    {
        "product_id": "usha-quartz-2rod",
        "title": "Usha 2 Rod Quartz Room Heater, 800 W",
        "model_number": None,
        "items": [
            {"item_id": "heater", "name": "quartz room heater", "phrases": ["room heater", "electric heater"],
             "quantity": 1, "size_class": "large", "critical": True,
             "description": "a white two-rod quartz room heater with a metal grille and a blue control panel"},
            {"item_id": "manual", "name": "instruction manual", "phrases": ["instruction manual", "booklet"],
             "quantity": 1, "size_class": "medium", "critical": False,
             "description": "a small printed instruction booklet"},
        ],
    },
    {
        "product_id": "mill-instant-2000",
        "title": "Mill Instant LED Portable Heater, 2000 W",
        "model_number": None,
        "items": [
            {"item_id": "heater", "name": "panel heater", "phrases": ["panel heater", "electric heater"],
             "quantity": 1, "size_class": "large", "critical": True,
             "description": "a flat white rectangular convection panel heater"},
            {"item_id": "legs", "name": "heater stand", "phrases": ["metal stand", "metal legs"],
             "quantity": 1, "size_class": "medium", "critical": False,
             "description": "a curved silver aluminium stand that the heater sits on"},
            {"item_id": "manual", "name": "instruction manual", "phrases": ["instruction manual", "leaflet"],
             "quantity": 1, "size_class": "medium", "critical": False,
             "description": "a printed leaflet with instructions"},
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
TEST_ORDERS = [
    ("ORD-1007", "tester@demo.parcelproof", "oneplus-nordce2lite"),
    ("ORD-1008", "tester@demo.parcelproof", "bosch-gsb450"),
    ("ORD-1009", "tester@demo.parcelproof", "blackhead-remover"),
    ("ORD-1010", "tester@demo.parcelproof", "women-trousers"),
    ("ORD-1011", "tester@demo.parcelproof", "usha-quartz-2rod"),
    ("ORD-1012", "tester@demo.parcelproof", "mill-instant-2000"),
    # A live guided capture for the demo video, recorded by a demo customer on the real phone box.
    ("ORD-1013", "asha@demo.parcelproof", "oneplus-nordce2lite"),
]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Seed the demo catalog, users and orders.")
    ap.add_argument("--imports", action="store_true", help="also add the real test products and their orders")
    imports = ap.parse_args(argv).imports
    users = USERS + ([TEST_USER] if imports else [])
    products = PRODUCTS + (TEST_PRODUCTS if imports else [])
    orders = ORDERS + (TEST_ORDERS if imports else [])
    with db.session_scope() as conn:
        db.init_db(conn)
        with db.transaction(conn):
            ids = {}
            for email, name, role, seller in users:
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
            for p in products:
                conn.execute(
                    "INSERT INTO products VALUES (?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET "
                    "title=excluded.title, model_number=excluded.model_number, items_json=excluded.items_json",
                    (p["product_id"], SELLER, p["title"], p["model_number"], None, db.dumps(p["items"])),
                )
            for order_id, email, product_id in orders:
                conn.execute(
                    "INSERT OR IGNORE INTO orders VALUES (?,?,?,?,?,?,?)",
                    (order_id, ids[email], SELLER, product_id, secrets.token_hex(8), "delivered", now_iso()),
                )
        n_users = db.row(conn, "SELECT COUNT(*) AS n FROM users")["n"]
        n_orders = db.row(conn, "SELECT COUNT(*) AS n FROM orders")["n"]
    print(f"seeded: {n_users} users, {len(products)} products, {n_orders} orders")
    print(f"demo logins (password '{DEMO_PASSWORD}'): " + ", ".join(u[0] for u in users))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
