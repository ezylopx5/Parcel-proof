"""The agent's output guard (AGENTS.md section 9): statuses must match, no blocked words, grounded bullets only."""

from parcelproof.agent import guard, templates

REPORT = {
    "order_id": "ORD-1",
    "items": [
        {"item_id": "remote", "name": "remote control", "status": "not_observed", "reason": "not_in_flatlay",
         "explanation": "Not seen in the flat-lay or the empty box.", "evidence": [], "expected_qty": 1, "qty_seen": 0},
        {"item_id": "heater", "name": "room heater", "status": "observed", "reason": "confirmed",
         "explanation": "Seen and confirmed.", "evidence": [], "expected_qty": 1, "qty_seen": 1},
    ],
    "claim": {"all_good": False, "items": [{"item_id": "remote", "type": "missing"}], "note": None},
    "claim_outcomes": [{"item_id": "remote", "type": "missing", "outcome": "supported", "reason": "not_seen",
                        "explanation": "The footage agrees: it was not seen."}],
    "quality": {"level": "good", "reasons": [], "tip": None},
    "binding": {"status": "bound", "method": "qr", "detail": "QR seal for ORD-1"},
    "evidence_strength": "strong",
    "risk_signals": [],
}


def _out(**kw):
    base = {"customer_summary": "The footage agrees: the remote control was not seen in the box.",
            "reviewer_brief": ["remote control claimed missing: not seen in the flat-lay or the empty box.",
                               "Parcel label bound by QR seal."],
            "suggestions": [], "cited_statuses": {"remote": "not_observed", "heater": "observed"}}
    base.update(kw)
    return guard.AgentOutput(**base)


def test_accepts_grounded_output():
    r = guard.check_explain(_out(), REPORT, "Hello, the remote control was not seen.")
    assert r.ok and r.output["reviewer_brief"][0].startswith("remote control")


def test_rejects_changed_status():
    r = guard.check_explain(_out(cited_statuses={"remote": "observed"}), REPORT, None)
    assert not r.ok and r.reason.startswith("status_mismatch")


def test_rejects_unknown_item():
    r = guard.check_explain(_out(cited_statuses={"charger": "observed"}), REPORT, None)
    assert not r.ok and "unknown item" in r.reason


def test_rejects_blocked_word_in_summary_and_notice():
    assert guard.check_explain(_out(customer_summary="This claim looks like fraud."), REPORT, None).reason == "blocked_word: fraud"
    assert guard.check_explain(_out(), REPORT, "The customer may be lying.").reason == "blocked_word: lying"


def test_blocked_words_are_whole_words():
    assert guard.blocked_word("The steel heater arrived") is None  # "steal" is not in "steel"
    assert guard.blocked_word("a scammer") is None and guard.blocked_word("a scam") == "scam"


def test_drops_ungrounded_bullets():
    r = guard.check_explain(_out(reviewer_brief=["The manual was damp because of rain.",
                                                 "remote control: not observed in the flat-lay."]), REPORT, None)
    assert r.ok and r.output["reviewer_brief"] == ["remote control: not observed in the flat-lay."]
    assert r.dropped_bullets == ["The manual was damp because of rain."]


def test_no_grounded_bullets_fails():
    r = guard.check_explain(_out(reviewer_brief=["Everything seems fine overall."]), REPORT, None)
    assert not r.ok and r.reason == "no_grounded_bullets"


def test_summary_trimmed_to_120_words():
    r = guard.check_explain(_out(customer_summary="word " * 200), REPORT, None)
    assert len(r.output["customer_summary"].split()) <= 120


def test_answer_guard():
    assert guard.check_answer(guard.AskOutput(answer="The remote was not seen.", cited_statuses={"remote": "not_observed"}),
                              REPORT).ok
    assert not guard.check_answer(guard.AskOutput(answer="ok", cited_statuses={"remote": "partial"}), REPORT).ok


def test_templates_follow_the_report():
    out = templates.explain(REPORT)
    assert out["cited_statuses"] == {"remote": "not_observed", "heater": "observed"}
    assert "Not seen: remote control." in out["customer_summary"]
    assert guard.check_explain(guard.AgentOutput(**out), REPORT, None).ok  # the templates always pass the guard
    notice = templates.seller_notice(REPORT, "Heater", "http://x/verify/1")
    assert "remote control (missing)" in notice and notice.endswith("http://x/verify/1")
    assert templates.seller_notice({**REPORT, "claim": {"all_good": True, "items": []}}, "Heater", "u") is None


def test_bullet_with_wrong_status_word_is_dropped():
    r = guard.check_explain(_out(reviewer_brief=["remote control: inconclusive due to poor light.",
                                                 "room heater: observed in the flat-lay."]), REPORT, None)
    assert r.ok and r.output["reviewer_brief"] == ["room heater: observed in the flat-lay."]
    assert guard.asserted_statuses("the remote was not seen") == {"not_observed"}  # "not seen" isn't also "seen"


def test_invented_times_are_removed_or_dropped():
    report = {**REPORT, "items": [dict(REPORT["items"][0]),
                                  dict(REPORT["items"][1], evidence=[{"t": 12.5, "verifier": "yes"}])]}
    r = guard.check_explain(_out(reviewer_brief=["remote control: not observed (0:00:00–0:00:15)",
                                                 "room heater seen at 12 s in the flat-lay.",
                                                 "room heater seen at 40 s in the unpack step."]), report, None)
    assert r.output["reviewer_brief"] == ["remote control: not observed", "room heater seen at 12 s in the flat-lay."]


def test_confirms_is_softened():
    r = guard.check_explain(_out(customer_summary="The footage confirms the remote control was not seen."), REPORT, None)
    assert r.output["customer_summary"] == "The footage shows the remote control was not seen."


def test_missing_as_fact_is_softened():
    r = guard.check_explain(_out(customer_summary="The footage shows the remote control is missing."), REPORT, None)
    assert r.output["customer_summary"] == "The footage shows the remote control was not seen."
