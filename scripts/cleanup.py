"""Delete evidence past its retention: cases opened more than 30 days ago, and capture sessions that were
started but never finished more than a day ago (files and database rows; each deletion is audited).

python scripts/cleanup.py                 dry run: lists what would be deleted
python scripts/cleanup.py --apply         deletes it
python scripts/cleanup.py --days 7 --orphan-hours 2 [--apply]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from parcelproof.core import db, retention


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30, help="delete cases opened more than this many days ago")
    ap.add_argument("--orphan-hours", type=int, default=24, help="delete unfinished sessions older than this")
    ap.add_argument("--apply", action="store_true", help="really delete (default: dry run)")
    args = ap.parse_args(argv)
    if args.days < 1 or args.orphan_hours < 1:
        ap.error("--days and --orphan-hours must be at least 1")
    with db.session_scope() as conn:
        db.init_db(conn)
        p = retention.plan(conn, args.days, args.orphan_hours)
        print(f"cases older than {args.days} days: {len(p.cases)}")
        for cid in p.cases:
            print(f"  {cid}  sessions: {', '.join(p.case_sessions[cid]) or '-'}")
        print(f"unfinished sessions older than {args.orphan_hours} h: {len(p.orphan_sessions)}")
        for sid in p.orphan_sessions:
            print(f"  {sid}")
        if not args.apply:
            print("dry run: nothing deleted (add --apply)")
            return 0
        done = retention.apply(conn, p, args.days, args.orphan_hours)
    print(f"deleted {done['cases']} case(s), {done['orphan_sessions']} unfinished session(s), {done['folders']} folder(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
