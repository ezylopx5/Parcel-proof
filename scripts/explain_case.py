"""Run the evidence assistant on a signed case and save its explanation (the worker does this for new cases).

python scripts/explain_case.py CASE_ID [--template]      one case
python scripts/explain_case.py --missing [--template]    every signed case that has no explanation yet

Uses the Strands agent on the model host unless --template (or AGENT=template). Prints the tool trace.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from parcelproof.agent.run import explain_case
from parcelproof.core import db


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("case_id", nargs="?")
    ap.add_argument("--missing", action="store_true", help="every signed case without an explanation")
    ap.add_argument("--template", action="store_true", help="use the deterministic templates, not the agent")
    args = ap.parse_args()
    if not args.case_id and not args.missing:
        ap.error("give a CASE_ID or --missing")
    mode = "template" if args.template else None
    with db.session_scope() as conn:
        if args.missing:
            ids = [r["case_id"] for r in db.rows(
                conn, "SELECT case_id FROM cases WHERE report_path IS NOT NULL AND agent_output_json IS NULL")]
        else:
            ids = [args.case_id]
        for case_id in ids:
            out = explain_case(conn, case_id, mode=mode)
            if out is None:
                print(f"{case_id}: no signed report")
                continue
            print(f"{case_id}: {out.source} in {out.duration_ms / 1000:.1f} s"
                  + (f" (fallback: {out.fallback_reason})" if out.fallback_reason else ""))
            for t in out.trace:
                print(f"  {t['kind']:<16} {t['tool']:<26} {t['action']:<16} {t['decision']:<5} {t['outcome']:<10}"
                      f" {','.join(t['policy_ids'])}")
            print(json.dumps(out.output, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
