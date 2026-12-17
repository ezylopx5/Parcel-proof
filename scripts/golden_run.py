"""Golden-set runner: replays every labelled case through the pipeline (no signing) and prints how the
statuses compare with the truth.

python scripts/golden_run.py [--box-threshold 0.25,0.30,0.35,0.40] [--labels tests/golden/labels.csv] [--stub]

labels.csv: case_id,item_id,present (1/0),quantity,scenario,light (good/poor). Outputs go to
data/derived/golden/{threshold}/{case_id}/, never over a signed case's files. Detector and verifier answers
are cached, so a sweep only calls the model host for frames and crops it hasn't seen.

Pass (AGENTS.md section 13): no present item marked not_observed, no absent item marked observed or partial,
and at most 20% inconclusive among items in good-light recordings.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from parcelproof.core import db
from parcelproof.core.config import PipelineConfig, load_pipeline_config, settings
from parcelproof.core.logs import setup_logging
from parcelproof.pipeline.run import analyse_case

STATUSES = ("observed", "partial", "inconclusive", "not_observed")


def with_threshold(cfg: PipelineConfig, t: float) -> PipelineConfig:
    raw = {**cfg.raw, "detector": {**cfg.raw["detector"], "box_threshold": t}}
    return dataclasses.replace(cfg, raw=raw, sha256=f"{cfg.sha256}|box_threshold={t}")


def load_labels(path: Path) -> dict[str, list[dict]]:
    by_case: dict[str, list[dict]] = defaultdict(list)
    with path.open() as f:
        for row in csv.DictReader(f):
            if row["case_id"].strip() and not row["case_id"].startswith("#"):
                by_case[row["case_id"].strip()].append(row)
    return by_case


def run(thresholds: list[float], labels: dict[str, list[dict]], stub: bool) -> int:
    detector = verifier = None
    if stub:
        from parcelproof.providers.stub import StubDetector, StubVerifier

        detector, verifier = StubDetector.from_env(), StubVerifier.from_env()
    base = load_pipeline_config()
    all_pass = True
    for t in thresholds:
        cfg = with_threshold(base, t)
        table = {"present": Counter(), "absent": Counter()}
        wrong: list[str] = []
        good_light = Counter()
        with db.session_scope() as conn:
            for case_id, rows in labels.items():
                out = settings().derived_dir / "golden" / f"bt{t:.2f}" / case_id
                a = analyse_case(conn, case_id, detector, verifier, cfg, out_dir=out)
                for row in rows:
                    d = a.decisions.get(row["item_id"])
                    if d is None:
                        print(f"  ! {case_id}: no item {row['item_id']} on this order", file=sys.stderr)
                        continue
                    present = row["present"].strip() == "1"
                    table["present" if present else "absent"][d.status] += 1
                    if row.get("light", "good").strip() != "poor":
                        good_light[d.status] += 1
                    if (present and d.status == "not_observed") or (not present and d.status in ("observed", "partial")):
                        wrong.append(f"{case_id} {row['item_id']}: truth {'present' if present else 'absent'}, got {d.status}"
                                     f" ({d.reason})")
        n_good = sum(good_light.values())
        inconclusive_rate = good_light["inconclusive"] / n_good if n_good else 0.0
        ok = not wrong and inconclusive_rate <= 0.20
        all_pass &= ok
        print(f"\n=== box_threshold {t:.2f}: {'PASS' if ok else 'FAIL'}")
        print(f"{'truth':10}" + "".join(f"{s:>14}" for s in STATUSES))
        for truth in ("present", "absent"):
            print(f"{truth:10}" + "".join(f"{table[truth][s]:>14}" for s in STATUSES))
        print(f"inconclusive in good light: {inconclusive_rate:.0%} of {n_good} items (limit 20%)")
        for w in wrong:
            print(f"  WRONG  {w}")
    return 0 if all_pass else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--box-threshold", default=None, help="comma-separated, default: the value in pipeline.yaml")
    ap.add_argument("--labels", default=str(ROOT / "tests" / "golden" / "labels.csv"))
    ap.add_argument("--stub", action="store_true", help="stub detector and verifier (no model host)")
    args = ap.parse_args()
    setup_logging("golden", settings().logs_dir)
    labels = load_labels(Path(args.labels))
    if not labels:
        print(f"No labelled cases in {args.labels} yet. Add rows: case_id,item_id,present,quantity,scenario,light")
        return 1
    default = float(load_pipeline_config().section("detector").get("box_threshold", 0.3))
    thresholds = [float(x) for x in args.box_threshold.split(",")] if args.box_threshold else [default]
    return run(thresholds, labels, args.stub)


if __name__ == "__main__":
    raise SystemExit(main())
