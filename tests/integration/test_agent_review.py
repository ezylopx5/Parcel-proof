"""M4: the evidence assistant (Cedar-checked tools, guard, template fallback, agent_runs and audit) and the
customer/reviewer API around it: views, signed media URLs, send notice, decision, notifications, trace, Q&A."""

import json

import pytest
from capture_factory import HAS_FFMPEG, seed
from fastapi.testclient import TestClient
from test_report import _signed_case

from parcelproof.agent import guard
from parcelproof.agent import run as agent_run
from parcelproof.agent.tools import Toolbox
from parcelproof.core import db

pytestmark = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")

PASSWORD = "parcelproof-demo"


@pytest.fixture(scope="module")
def signed(tmp_path_factory):
    seed()
    case_id, session_id, _ = _signed_case(tmp_path_factory.mktemp("m4"))
    return case_id, session_id


def _snap(case_id):
    with db.session_scope() as conn:
        return agent_run.load_snapshot(conn, case_id)


# ---------------------------------------------------------------- tools and Cedar


def test_tools_ask_cedar_and_never_decide(signed):
    case_id, _ = signed
    box = Toolbox(_snap(case_id), max_calls=3)
    box.permission_checks()
    denied = {t["action"]: t for t in box.trace if t["kind"] == "permission_check"}
    assert set(denied) == {"Decide", "SendNotice", "SetItemStatus"}
    assert all(t["decision"] == "deny" and "agent-never-decides" in t["policy_ids"] for t in denied.values())
    assert "statuses-come-from-code" in denied["SetItemStatus"]["policy_ids"]

    tools = {t.tool_name: t for t in box.tools()}
    case = json.loads(tools["get_case"](case_id=case_id))
    assert case["case_id"] == case_id and {i["item_id"] for i in case["items"]} >= {"charger", "cable"}
    assert json.loads(tools["get_case"](case_id="01AAAAAAAAAAAAAAAAAAAAAAAA"))["error"].startswith("This run can only")
    json.loads(tools["get_coverage"](case_id=case_id))
    assert "limit" in json.loads(tools["get_integrity"](case_id=case_id))["error"]  # 4th call > max_calls=3
    ok = [t for t in box.trace if t["kind"] == "tool" and t["outcome"] == "ok"]
    assert all(t["decision"] == "allow" and t["policy_ids"] == ["agent-read-and-draft"] for t in ok)
    assert [t["outcome"] for t in box.trace if t["kind"] == "tool"] == ["ok", "wrong_case", "ok", "limit_reached"]


def _fake_invoke(outputs):
    """Stands in for the Strands run: calls two tools like the model would, then returns the next output."""
    calls = iter(outputs)

    def invoke(box, task, schema, cfg, model=None):
        tools = {t.tool_name: t for t in box.tools()}
        tools["get_case"](case_id=box.snap.case_id)
        tools["draft_seller_notice"](case_id=box.snap.case_id, text="Hello, the USB-C cable and earphones were not seen.")
        out = next(calls)
        if isinstance(out, Exception):
            raise out
        return schema(**out)
    return invoke


def _good(snap, **kw):
    out = {"customer_summary": "The footage agrees: the USB-C cable and earphones were not seen in the box.",
           "reviewer_brief": ["USB-C cable claimed missing: not seen in the flat-lay or the empty box.",
                              "earphones claimed missing: not seen in the flat-lay.",
                              "Parcel label bound by the QR seal."],
           "suggestions": [], "cited_statuses": {i["item_id"]: i["status"] for i in snap.report["items"]}}
    out.update(kw)
    return out


def test_agent_output_accepted(signed, monkeypatch):
    snap = _snap(signed[0])
    monkeypatch.setattr(agent_run, "_invoke", _fake_invoke([_good(snap)]))
    out = agent_run.run_explain(snap, "strands")
    assert out.source == "agent" and out.fallback_reason is None
    assert out.notice.endswith(snap.verify_url)  # the verify link is always added to the agent's draft
    assert [t["tool"] for t in out.trace if t["kind"] == "tool"] == ["get_case", "draft_seller_notice"]


def test_blocked_word_regenerates_once_then_template(signed, monkeypatch):
    snap = _snap(signed[0])
    bad = _good(snap, customer_summary="This might be a scam.")
    monkeypatch.setattr(agent_run, "_invoke", _fake_invoke([bad, bad]))
    out = agent_run.run_explain(snap, "strands")
    assert out.source == "template" and out.fallback_reason == "guard: blocked_word: scam"
    monkeypatch.setattr(agent_run, "_invoke", _fake_invoke([bad, _good(snap)]))
    assert agent_run.run_explain(snap, "strands").source == "agent"


def test_wrong_status_and_errors_fall_back(signed, monkeypatch):
    snap = _snap(signed[0])
    wrong = _good(snap, cited_statuses={"cable": "observed"})
    monkeypatch.setattr(agent_run, "_invoke", _fake_invoke([wrong]))
    out = agent_run.run_explain(snap, "strands")
    assert out.source == "template" and out.fallback_reason.startswith("guard: status_mismatch")
    monkeypatch.setattr(agent_run, "_invoke", _fake_invoke([TimeoutError("agent run timed out")]))
    out = agent_run.run_explain(snap, "strands")
    assert out.source == "template" and "TimeoutError" in out.fallback_reason
    assert out.output["cited_statuses"] == {i["item_id"]: i["status"] for i in snap.report["items"]}


def test_explain_case_stores_run_and_audit(signed, monkeypatch):
    case_id, _ = signed
    snap = _snap(case_id)
    monkeypatch.setattr(agent_run, "_invoke", _fake_invoke([_good(snap)]))
    with db.session_scope() as conn:
        out = agent_run.explain_case(conn, case_id, mode="strands")
        case = db.row(conn, "SELECT agent_output_json, notice_draft FROM cases WHERE case_id=?", (case_id,))
        run = db.row(conn, "SELECT * FROM agent_runs WHERE run_id=?", (out.run_id,))
        events = [a["event"] for a in db.rows(conn, "SELECT event FROM audit WHERE case_id=?", (case_id,))]
        assert db.verify_audit_chain(conn)[0]
    stored = json.loads(case["agent_output_json"])
    assert stored["source"] == "agent" and stored["run_id"] == out.run_id
    assert case["notice_draft"].startswith("Hello") and run["accepted"] == 1 and run["prompt_sha256"]
    assert events.count("agent_authz") >= 3 and "agent_explain" in events


def test_guard_models_match_prompt_fields():
    assert set(guard.AgentOutput.model_fields) == {"customer_summary", "reviewer_brief", "suggestions", "cited_statuses"}


# ---------------------------------------------------------------- API


@pytest.fixture(scope="module")
def api(signed):
    from parcelproof.api.main import create_app

    case_id, _ = signed
    with db.session_scope() as conn:  # the worker's state after M4: explained, ready, customer notified
        agent_run.explain_case(conn, case_id, mode="template")
        conn.execute("UPDATE cases SET status='ready' WHERE case_id=?", (case_id,))
    with TestClient(create_app(), base_url="http://127.0.0.1:8000") as c:
        heads = {}
        for who in ("asha", "ravi", "meera"):
            r = c.post("/api/auth/login", json={"email": f"{who}@demo.parcelproof", "password": PASSWORD})
            heads[who] = {"Authorization": f"Bearer {r.json()['token']}"}
        yield c, heads, case_id


def test_customer_and_reviewer_views(api):
    c, h, case_id = api
    mine = c.get(f"/api/cases/{case_id}", headers=h["asha"]).json()
    assert mine["viewer_role"] == "customer" and mine["claims_30d"] is None and mine["step_marks"] == []
    assert set(mine["agent_output"]) <= {"customer_summary", "suggestions", "followups", "source"}
    assert mine["report"]["risk_signals"] == [] and mine["notice_draft"]
    rev = c.get(f"/api/cases/{case_id}", headers=h["meera"]).json()
    assert rev["viewer_role"] == "reviewer" and rev["claims_30d"] >= 1
    assert rev["agent_output"]["reviewer_brief"] and rev["step_marks"][0]["step"] == "label"
    assert c.get(f"/api/cases/{case_id}", headers=h["ravi"]).status_code == 403


def test_media_urls(api):
    c, h, case_id = api
    media = c.get(f"/api/cases/{case_id}", headers=h["asha"]).json()["media"]
    assert "playback" in media and any(k.startswith("frame:") for k in media)
    video = c.get(media["playback"], headers={"Range": "bytes=0-99"})
    assert video.status_code == 206 and video.headers["content-type"] == "video/mp4" and len(video.content) == 100
    frame = next(v for k, v in media.items() if k.startswith("frame:"))
    assert c.get(frame).headers["content-type"] == "image/jpeg"
    assert c.get(frame[:-3] + "AAA").status_code == 403  # a changed token is refused


def test_send_notice_decide_and_notifications(api):
    c, h, case_id = api
    assert c.post(f"/api/cases/{case_id}/send", json={}, headers=h["meera"]).status_code == 403  # customers send
    r = c.post(f"/api/cases/{case_id}/send", json={}, headers=h["asha"])
    assert r.status_code == 200, r.text
    assert c.post(f"/api/cases/{case_id}/send", json={}, headers=h["asha"]).status_code == 409

    bell = c.get("/api/notifications", headers=h["meera"]).json()
    assert bell["unread"] >= 1 and bell["items"][0]["kind"] == "claim_received"
    queue = c.get("/api/review/cases", headers=h["meera"]).json()
    assert queue[0]["case_id"] == case_id and queue[0]["notice_sent_at"]
    assert c.get("/api/review/cases", headers=h["asha"]).status_code == 403

    body = {"action": "replace", "reason": "Footage agrees the cable and earphones were not packed."}
    assert c.post(f"/api/cases/{case_id}/decision", json=body, headers=h["asha"]).status_code == 403
    assert c.post(f"/api/cases/{case_id}/decision", json={"action": "replace", "reason": ""},
                  headers=h["meera"]).status_code == 422  # a reason is required
    r = c.post(f"/api/cases/{case_id}/decision", json=body, headers=h["meera"])
    assert r.status_code == 200 and r.json()["action"] == "replace"
    assert c.post(f"/api/cases/{case_id}/decision", json=body, headers=h["meera"]).status_code == 409
    with db.session_scope() as conn, pytest.raises(Exception, match="decision is locked"):
        conn.execute("UPDATE cases SET decision_json='{}' WHERE case_id=?", (case_id,))

    mine = c.get("/api/notifications", headers=h["asha"]).json()
    assert [n["kind"] for n in mine["items"]][:1] == ["decision"]
    after = c.post("/api/notifications/read", json={"ids": []}, headers=h["asha"]).json()
    assert after["unread"] == 0


def test_trace_and_ask(api):
    c, h, case_id = api
    assert c.get(f"/api/cases/{case_id}/trace", headers=h["asha"]).status_code == 403
    t = c.get(f"/api/cases/{case_id}/trace", headers=h["meera"]).json()
    assert t["audit_chain_ok"] and t["case_chain_ok"] and t["off_chain"] == 0 and t["agent_runs"]
    labels = {a["actor_label"] for a in t["audit"] if a["actor"].startswith("User::")}
    assert "Meera Shah (WarmHome reviewer)" in labels  # people by name, not by ID
    assert all(a["actor_label"] is None for a in t["audit"] if not a["actor"].startswith("User::"))
    assert any(a["event"] == "agent_authz" and a["details"]["action"] == "Decide" and a["details"]["decision"] == "deny"
               for a in t["audit"])
    assert c.post(f"/api/cases/{case_id}/ask", json={"question": "Was the cable seen?"}, headers=h["asha"]).status_code == 403
    a = c.post(f"/api/cases/{case_id}/ask", json={"question": "Was the cable seen?"}, headers=h["meera"]).json()
    assert a["source"] == "template" and a["answer"]  # AGENT=template in tests
