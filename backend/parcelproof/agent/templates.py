"""Deterministic text used when the model is unavailable or its output fails the guard. Built only from the
signed report, so it can never disagree with it."""

from __future__ import annotations

from typing import Any

STEP_NAMES = {"label": "label", "sealed": "sealed box", "open": "opening", "unpack": "unpacking",
              "flatlay": "flat-lay", "empty_box": "empty box"}


def _join(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def customer_summary(report: dict[str, Any]) -> str:
    items = report["items"]
    by = lambda s: [i["name"] for i in items if i["status"] == s]
    parts = [f"We checked your recording against the {len(items)} items in your order."]
    if by("observed"):
        parts.append(f"Seen: {_join(by('observed'))}.")
    if by("partial"):
        parts.append(f"Fewer than ordered: {_join(by('partial'))}.")
    if by("not_observed"):
        parts.append(f"Not seen: {_join(by('not_observed'))}.")
    if by("inconclusive"):
        parts.append(f"Can't tell from the recording: {_join(by('inconclusive'))}.")
    names = {i["item_id"]: i["name"] for i in items}
    agree = [names.get(o["item_id"], o["item_id"]) for o in report.get("claim_outcomes", []) if o["outcome"] == "supported"]
    shows = [names.get(o["item_id"], o["item_id"]) for o in report.get("claim_outcomes", []) if o["outcome"] == "contradicted"]
    if agree:
        parts.append(f"For your claim, the footage agrees about {_join(agree)}.")
    if shows:
        parts.append(f"The footage shows {_join(shows)} in the parcel; the seller's reviewer will look at those frames.")
    q = report["quality"]
    if q["level"] == "limited" and q.get("reasons"):
        parts.append(f"Evidence quality is limited: {q['reasons'][0][0].lower() + q['reasons'][0][1:]}")
    if q.get("tip"):
        parts.append(q["tip"])
    return " ".join(parts)


def reviewer_brief(report: dict[str, Any]) -> list[str]:
    names = {i["item_id"]: i for i in report["items"]}
    out = []
    for o in report.get("claim_outcomes", []):
        item = names.get(o["item_id"], {"name": o["item_id"], "evidence": []})
        if o["outcome"] == "contradicted":
            seen = [e for e in item.get("evidence", []) if e["verifier"] == "yes"]
            when = f" at {seen[0]['t']:.0f} s" if seen and seen[0].get("t") is not None else ""
            out.append(f"{item['name']} claimed {o['type']}: contradicted, confirmed in the {STEP_NAMES.get(seen[0]['step'], 'recording') if seen else 'recording'}{when}.")
        else:
            out.append(f"{item['name']} claimed {o['type']}: {o['outcome']}. {o['explanation']}")
    for i in report["items"]:
        if i["status"] == "inconclusive" and not any(o["item_id"] == i["item_id"] for o in report.get("claim_outcomes", [])):
            out.append(f"{i['name']}: inconclusive. {i['explanation']}")
    mp = report.get("main_product")
    if mp and mp["status"] != "inconclusive":
        out.append(f"Main product check: {mp['status']}. {mp['explanation']}")
    b = report["binding"]
    out.append(f"Parcel label: {b['status']} ({b['detail']}). Evidence {report['evidence_strength']}.")
    for r in report.get("risk_signals", [])[:2]:
        out.append(f"Integrity: {r['detail']}.")
    return out[:6]


def suggestions(report: dict[str, Any]) -> list[str]:
    out = []  # the quality tip is already in the summary
    for i in report["items"]:
        if i["status"] == "inconclusive" and i["reason"] in ("coverage_gap", "flatlay_unsure", "verifier_unsure"):
            out.append(f"If you have the {i['name']}, a short clip showing it clearly can help.")
    return out[:3]


def seller_notice(report: dict[str, Any], title: str, verify_url: str) -> str | None:
    lines = report["claim"].get("items") or []
    if report["claim"].get("all_good") or not lines:
        return None
    names = {i["item_id"]: i["name"] for i in report["items"]}
    outcomes = {o["item_id"]: o for o in report.get("claim_outcomes", [])}
    parts = []
    for line in lines:
        o = outcomes.get(line["item_id"])
        what = o["explanation"] if o else "The footage can't confirm this either way."
        parts.append(f"- {names.get(line['item_id'], line['item_id'])} ({line['type']}): {what}")
    return (f"Hello, I recorded the unboxing of order {report['order_id']} ({title}) with ParcelProof.\n"
            + "\n".join(parts)
            + f"\nPlease arrange a replacement or refund. The signed evidence report can be checked here: {verify_url}")


def explain(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "customer_summary": customer_summary(report),
        "reviewer_brief": reviewer_brief(report),
        "suggestions": suggestions(report),
        "cited_statuses": {i["item_id"]: i["status"] for i in report["items"]},
    }
