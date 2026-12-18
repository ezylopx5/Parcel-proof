"""Code-enforced guardrails on the agent's output (AGENTS.md section 9, rules 1-3 and 6).

1. Every status the agent cites must equal the signed report's status. One mismatch discards the output.
2. Customer-facing text (summary, suggestions, notice) must not contain blocked words; the caller
   regenerates once, then falls back to the template.
3. Every reviewer-brief bullet must name an item, a capture step or an integrity signal that appears in the
   tool results; any other bullet is dropped (the benchmark's 4B model invented "manual inconclusive due to
   poor lighting").
4. A bullet that puts a status word next to an item must use that item's real status (the 8B model wrote
   "SIM ejector tool: inconclusive" for a not-observed item while citing the right status), and a time in a
   bullet must match a frame the evidence lists (it invented "0:00:00-0:00:15"): wrong times are removed,
   wrong statuses drop the bullet.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from parcelproof.agent.prompts import BLOCKLIST

STEP_WORDS = ("label", "sealed", "seal", "open", "unpack", "flat-lay", "flatlay", "flat lay", "empty box", "empty-box")
INTEGRITY_WORDS = ("pace", "live speed", "interrupt", "gap", "chunk", "binding", "bound", "evidence strength",
                   "evidence is", "coverage", "signature", "label", "seal", "hash", "main product", "product check",
                   "model number")
MAX_SUMMARY_WORDS = 120

# Status phrases, most specific first: "not observed" must not also count as "observed".
STATUS_PHRASES = (
    ("not_observed", ("not observed", "not_observed", "not seen", "wasn't seen", "was not seen", "were not seen",
                      "absent")),
    ("inconclusive", ("inconclusive", "can't tell", "cannot tell", "unclear", "unverified")),
    ("partial", ("partial", "fewer than")),
    ("observed", ("observed", "seen", "confirmed", "present")),
)
_TIME = re.compile(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?\b|\b(\d{1,4}(?:\.\d)?)\s?(?:s|sec|seconds)\b")
_TIME_GROUP = re.compile(r"\s*\((?:[^()]*?(?:\d{1,2}:\d{2}|\d\s?s\b)[^()]*?)\)")


class AgentOutput(BaseModel):
    """What the agent must return (Strands structured output)."""

    customer_summary: str = Field(description="At most 120 words for the customer.")
    reviewer_brief: list[str] = Field(description="3 to 6 short bullets for the seller's reviewer.")
    suggestions: list[str] = Field(default_factory=list, description="Short next steps for the customer.")
    cited_statuses: dict[str, str] = Field(description="item_id -> the exact status get_case returned.")


class AskOutput(BaseModel):
    answer: str = Field(description="At most 80 words, from the evidence only.")
    cited_statuses: dict[str, str] = Field(default_factory=dict, description="item_id -> status, for items mentioned.")


@dataclass
class GuardResult:
    ok: bool
    reason: str | None = None
    output: dict[str, Any] | None = None
    dropped_bullets: list[str] = field(default_factory=list)


def blocked_word(text: str) -> str | None:
    low = f" {text.lower()} "
    for w in BLOCKLIST:
        if re.search(rf"\b{re.escape(w.strip())}\b", low):
            return w.strip()
    return None


def check_statuses(cited: dict[str, str], statuses: dict[str, str]) -> str | None:
    for item_id, status in cited.items():
        if item_id not in statuses:
            return f"cited an unknown item {item_id!r}"
        if status != statuses[item_id]:
            return f"cited {item_id}={status!r} but the report says {statuses[item_id]!r}"
    return None


def grounded(bullet: str, names: list[str]) -> bool:
    low = bullet.lower()
    return any(n.lower() in low for n in names) or any(w in low for w in STEP_WORDS + INTEGRITY_WORDS)


def _trim_words(text: str, limit: int) -> str:
    words = text.split()
    if len(words) <= limit:
        return text.strip()
    cut = " ".join(words[:limit])
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return (cut[: end + 1] if end > len(cut) // 2 else cut + "…").strip()


def asserted_statuses(text: str) -> set[str]:
    low = text.lower()
    found: set[str] = set()
    for status, phrases in STATUS_PHRASES:
        for ph in phrases:
            if re.search(rf"\b{re.escape(ph)}\b", low):
                found.add(status)
                low = re.sub(rf"\b{re.escape(ph)}\b", " ", low)  # so "not seen" isn't read again as "seen"
    return found


def status_consistent(bullet: str, items: list[dict[str, Any]]) -> bool:
    """False if the bullet names items and states a status none of them has."""
    low = bullet.lower()
    named = [i for i in items if i["name"].lower() in low or re.search(rf"\b{re.escape(i['item_id'])}\b", low)]
    if not named:
        return True
    return asserted_statuses(bullet) <= {i["status"] for i in named}


def _seconds(m: re.Match) -> float:
    if m.group(4) is not None:
        return float(m.group(4))
    h_or_m, m_or_s, s = int(m.group(1)), int(m.group(2)), m.group(3)
    return h_or_m * 3600 + m_or_s * 60 + int(s) if s is not None else h_or_m * 60 + m_or_s


def fix_times(bullet: str, known: list[float], tol: float = 2.0) -> str | None:
    """Keeps times that match a listed frame. Removes a bracketed group of unknown times; None if an unknown
    time is part of the sentence itself."""
    def ok(m: re.Match) -> bool:
        return any(abs(_seconds(m) - t) <= tol for t in known)

    def drop_group(g: re.Match) -> str:
        return "" if not all(ok(m) for m in _TIME.finditer(g.group(0))) else g.group(0)

    cleaned = _TIME_GROUP.sub(drop_group, bullet).strip()
    if any(not ok(m) for m in _TIME.finditer(cleaned)):
        return None
    return cleaned


def check_explain(out: AgentOutput, report: dict[str, Any], notice: str | None) -> GuardResult:
    statuses = {i["item_id"]: i["status"] for i in report["items"]}
    if (why := check_statuses(out.cited_statuses, statuses)) is not None:
        return GuardResult(False, f"status_mismatch: {why}")
    for text in [out.customer_summary, *out.suggestions, notice or ""]:
        if (w := blocked_word(text)) is not None:
            return GuardResult(False, f"blocked_word: {w}")
    names = [i["name"] for i in report["items"]] + list(statuses)
    known = [e["t"] for i in report["items"] for e in i.get("evidence", []) if e.get("t") is not None]
    kept, dropped = [], []
    for b in (b.strip() for b in out.reviewer_brief if b.strip()):
        fixed = fix_times(b, known)
        if fixed and grounded(fixed, names) and status_consistent(fixed, report["items"]):
            kept.append(fixed)
        else:
            dropped.append(b)
    if not kept:
        return GuardResult(False, "no_grounded_bullets", dropped_bullets=dropped)
    if not out.customer_summary.strip():
        return GuardResult(False, "empty_summary")
    summary = re.sub(r"\bfootage confirms\b", "footage shows", out.customer_summary)
    # "Missing" is the customer's claim; the footage can only show that something wasn't seen.
    summary = re.sub(r"\b(is|was) missing\b", "was not seen", summary)
    summary = re.sub(r"\b(are|were) missing\b", "were not seen", summary)
    return GuardResult(True, None, {
        "customer_summary": _trim_words(summary, MAX_SUMMARY_WORDS),
        "reviewer_brief": kept[:6],
        "suggestions": [s.strip() for s in out.suggestions if s.strip()][:3],
        "cited_statuses": out.cited_statuses,
    }, dropped)


def check_answer(out: AskOutput, report: dict[str, Any]) -> GuardResult:
    statuses = {i["item_id"]: i["status"] for i in report["items"]}
    if (why := check_statuses(out.cited_statuses, statuses)) is not None:
        return GuardResult(False, f"status_mismatch: {why}")
    if (w := blocked_word(out.answer)) is not None:
        return GuardResult(False, f"blocked_word: {w}")
    if not out.answer.strip():
        return GuardResult(False, "empty_answer")
    return GuardResult(True, None, {"answer": _trim_words(out.answer, 100), "cited_statuses": out.cited_statuses})
