"""Run the pipeline for one case directly, without the job queue (golden runs, debugging).

python -m parcelproof.worker.run_local [CASE_ID] [--stub]
  CASE_ID  defaults to the newest case.   --stub  use the stub detector (no model host).
"""

from __future__ import annotations

import json
import sys

from parcelproof.core import db
from parcelproof.core.config import settings
from parcelproof.core.logs import setup_logging
from parcelproof.pipeline.run import run_case


def main(argv: list[str]) -> int:
    setup_logging("worker", settings().logs_dir)
    args = [a for a in argv if not a.startswith("--")]
    detector = None
    if "--stub" in argv:
        from parcelproof.providers.stub import StubDetector

        detector = StubDetector.from_env()
    with db.session_scope() as conn:
        case_id = args[0] if args else db.row(conn, "SELECT case_id FROM cases ORDER BY created_at DESC LIMIT 1")["case_id"]
        summary = run_case(conn, case_id, detector)
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
