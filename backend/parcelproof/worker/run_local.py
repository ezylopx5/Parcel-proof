"""Run the pipeline for one case directly, without the job queue (golden runs, debugging).

python -m parcelproof.worker.run_local [CASE_ID] [--stub] [--sign]
  CASE_ID  defaults to the newest case.   --stub  stub detector and verifier (no model host).
  Without --sign it only analyses (nothing is signed or written to the DB); --sign runs it like the worker.
"""

from __future__ import annotations

import json
import sys

from parcelproof.core import db
from parcelproof.core.config import settings
from parcelproof.core.logs import setup_logging
from parcelproof.pipeline.run import analyse_case, run_case, summarize


def main(argv: list[str]) -> int:
    setup_logging("worker", settings().logs_dir)
    args = [a for a in argv if not a.startswith("--")]
    detector = verifier = None
    if "--stub" in argv:
        from parcelproof.providers.stub import StubDetector, StubVerifier

        detector, verifier = StubDetector.from_env(), StubVerifier.from_env()
    with db.session_scope() as conn:
        case_id = args[0] if args else db.row(conn, "SELECT case_id FROM cases ORDER BY created_at DESC LIMIT 1")["case_id"]
        if "--sign" in argv:
            summary = run_case(conn, case_id, detector, verifier)
        else:
            summary = summarize(analyse_case(conn, case_id, detector, verifier))
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
