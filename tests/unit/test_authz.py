"""One test per Cedar policy, plus default-deny cases."""

import pytest

from parcelproof.core import authz

ASHA = {"user_id": "U_ASHA", "role": "customer"}
RAVI = {"user_id": "U_RAVI", "role": "customer"}
MEERA = {"user_id": "U_MEERA", "role": "reviewer", "seller_id": "seller-warmhome"}
OTHER_REV = {"user_id": "U_OTHER", "role": "reviewer", "seller_id": "seller-other"}
ORDER = {"order_id": "ORD-1001", "customer_id": "U_ASHA", "seller_id": "seller-warmhome"}
CASE = {"case_id": "C1", "customer_id": "U_ASHA", "seller_id": "seller-warmhome"}
OPEN_SESSION = {"session_id": "S1", "owner_id": "U_ASHA", "order_id": "ORD-1001", "status": "open"}
DONE_SESSION = dict(OPEN_SESSION, session_id="S2", status="finalized")

ENTITIES = [
    authz.user_entity(u) for u in (ASHA, RAVI, MEERA, OTHER_REV)
] + [
    authz.agent_entity(), authz.app_entity(), authz.order_entity(ORDER), authz.case_entity(CASE),
    authz.session_entity(OPEN_SESSION), authz.session_entity(DONE_SESSION),
]


def ask(principal, action, resource, context=None):
    return authz.authorize(principal, action, resource, ENTITIES, context)


def user(u):
    return ("User", u["user_id"])


AGENT = ("Agent", authz.AGENT_ID)


def test_policies_validate_against_schema():
    assert authz.validate() == []


def test_every_policy_has_an_id():
    b = authz.bundle()
    assert len(b.ids) == b.text.count("permit (") + b.text.count("forbid (")


@pytest.mark.parametrize(
    "principal,action,resource,context,allowed,policy",
    [
        (user(ASHA), "ListOrders", ("App", "parcelproof"), None, True, "customer-list-orders"),
        (user(MEERA), "ListOrders", ("App", "parcelproof"), None, False, None),
        (user(ASHA), "ViewOrder", ("Order", "ORD-1001"), None, True, "customer-own-order"),
        (user(RAVI), "ViewOrder", ("Order", "ORD-1001"), None, False, None),
        (user(ASHA), "StartSession", ("Order", "ORD-1001"), {"mode": "unboxing"}, True, "customer-start-unboxing"),
        (user(ASHA), "StartSession", ("Order", "ORD-1001"), {"mode": "packing"}, False, None),
        (user(RAVI), "StartSession", ("Order", "ORD-1001"), {"mode": "unboxing"}, False, None),
        (user(ASHA), "UploadChunk", ("Session", "S1"), None, True, "session-owner-capture"),
        (user(ASHA), "UploadChunk", ("Session", "S2"), None, False, None),  # finalized
        (user(RAVI), "UploadChunk", ("Session", "S1"), None, False, None),
        (user(ASHA), "Finalize", ("Session", "S1"), None, True, "session-owner-capture"),
        (user(ASHA), "ViewCase", ("Case", "C1"), None, True, "customer-own-case"),
        (user(RAVI), "ViewCase", ("Case", "C1"), None, False, None),
        (user(ASHA), "Decide", ("Case", "C1"), None, False, None),
        (user(MEERA), "ReviewQueue", ("App", "parcelproof"), None, True, "reviewer-queue"),
        (user(ASHA), "ReviewQueue", ("App", "parcelproof"), None, False, None),
        (user(MEERA), "ViewOrder", ("Order", "ORD-1001"), None, True, "reviewer-seller-order"),
        (user(OTHER_REV), "ViewOrder", ("Order", "ORD-1001"), None, False, None),
        (user(MEERA), "StartSession", ("Order", "ORD-1001"), {"mode": "packing"}, True, "reviewer-start-packing"),
        (user(MEERA), "StartSession", ("Order", "ORD-1001"), {"mode": "unboxing"}, False, None),
        (user(MEERA), "Decide", ("Case", "C1"), None, True, "reviewer-seller-case"),
        (user(OTHER_REV), "Decide", ("Case", "C1"), None, False, None),
        (user(MEERA), "ViewRiskSignals", ("Case", "C1"), None, True, "reviewer-seller-case"),
        (user(ASHA), "ViewRiskSignals", ("Case", "C1"), None, False, None),
        (AGENT, "ReadCase", ("Case", "C1"), None, True, "agent-read-and-draft"),
        (AGENT, "DraftNotice", ("Case", "C1"), None, True, "agent-read-and-draft"),
        (AGENT, "Decide", ("Case", "C1"), None, False, "agent-never-decides"),
        (AGENT, "SendNotice", ("Case", "C1"), None, False, "agent-never-decides"),
        (user(MEERA), "SetItemStatus", ("Case", "C1"), None, False, "statuses-come-from-code"),
    ],
)
def test_policy_decisions(principal, action, resource, context, allowed, policy):
    d = ask(principal, action, resource, context)
    assert d.allowed is allowed, d
    assert d.errors == []
    if policy:
        assert policy in d.policy_ids
    else:
        assert d.policy_ids == []


def test_agent_set_status_is_denied_by_both_forbids():
    d = ask(AGENT, "SetItemStatus", ("Case", "C1"))
    assert not d.allowed
    assert set(d.policy_ids) == {"agent-never-decides", "statuses-come-from-code"}
