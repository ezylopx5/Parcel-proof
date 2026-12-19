"""Lock a copy of every signed manifest in Amazon S3 that isn't there yet, then check each copy.

python scripts/archive_reports.py

Needs PP_S3_BUCKET (and usually PP_AWS_PROFILE) in .env; see docs/development.md. Use PP_DATA_DIR=data/imports
for the imported-video cases. The worker archives new cases by itself; this catches up older ones.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from parcelproof.core import cloud_archive, db, storage


def main() -> int:
    s = cloud_archive.archive_settings()
    if s is None:
        print("PP_S3_BUCKET is not set: nothing to do. See docs/development.md, 'A locked copy in Amazon S3'.")
        return 2
    client = cloud_archive.client_for(s)
    with db.session_scope() as conn:
        db.init_db(conn)  # adds the cloud_archive table to databases made before it existed
        results = cloud_archive.archive_pending(conn, client, s, actor="Script::archive")
        failed = 0
        for case_id, status in results:
            line = f"{case_id}  {status}"
            if status.startswith("failed"):
                failed += 1
            else:
                manifest = (storage.case_dir(case_id) / cloud_archive.MANIFEST).read_bytes()
                check = cloud_archive.check_case(conn, case_id, client, manifest)
                if check:
                    line += f"  ·  S3 copy: {check.status}, {check.lock_mode} lock until {check.retain_until}"
            print(line)
    print(f"{len(results)} signed cases, {failed} failed. Bucket region: {s.region}.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
