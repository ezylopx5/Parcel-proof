"""Cedar authorization. Every route and every agent tool call goes through `authorize`."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import cedarpy

from parcelproof.core.config import settings

AGENT_ID = "evidence-assistant"
_ID_RE = re.compile(r'@id\("([^"]+)"\)')
_POS_RE = re.compile(r"^policy(\d+)$")


@dataclass(frozen=True)
class Decision:
    allowed: bool
    action: str
    principal: str
    resource: str
    policy_ids: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def as_audit(self) -> dict[str, Any]:
        return {
            "decision": "allow" if self.allowed else "deny",
            "action": self.action,
            "principal": self.principal,
            "resource": self.resource,
            "policies": self.policy_ids,
        }


@dataclass(frozen=True)
class PolicyBundle:
    text: str
    ids: list[str]
    schema: dict | None


@lru_cache(maxsize=4)
def _load(path: str) -> PolicyBundle:
    text = Path(path).read_text()
    ids = _ID_RE.findall(text)
    schema_path = Path(path).with_name("schema.json")
    schema = json.loads(schema_path.read_text()) if schema_path.exists() else None
    return PolicyBundle(text=text, ids=ids, schema=schema)


def bundle(path: Path | None = None) -> PolicyBundle:
    return _load(str(path or settings().policies_path))


def uid(entity_type: str, entity_id: str) -> dict[str, str]:
    return {"type": entity_type, "id": entity_id}


def ref(entity_type: str, entity_id: str) -> dict[str, dict[str, str]]:
    return {"__entity": uid(entity_type, entity_id)}


def euid(entity_type: str, entity_id: str) -> str:
    return f"{entity_type}::{json.dumps(entity_id)}"


# ---------------------------------------------------------------- entity builders


def user_entity(user: dict) -> dict:
    return {
        "uid": uid("User", user["user_id"]),
        "attrs": {"role": user["role"], "seller_id": user.get("seller_id") or "none"},
        "parents": [],
    }


def agent_entity() -> dict:
    return {"uid": uid("Agent", AGENT_ID), "attrs": {}, "parents": []}


def app_entity() -> dict:
    return {"uid": uid("App", "parcelproof"), "attrs": {}, "parents": []}


def order_entity(order: dict) -> dict:
    return {
        "uid": uid("Order", order["order_id"]),
        "attrs": {"customer": ref("User", order["customer_id"]), "seller_id": order["seller_id"]},
        "parents": [],
    }


def session_entity(sess: dict) -> dict:
    return {
        "uid": uid("Session", sess["session_id"]),
        "attrs": {
            "owner": ref("User", sess["owner_id"]),
            "order": ref("Order", sess["order_id"]),
            "status": sess["status"],
        },
        "parents": [],
    }


def case_entity(case: dict) -> dict:
    return {
        "uid": uid("Case", case["case_id"]),
        "attrs": {"customer": ref("User", case["customer_id"]), "seller_id": case["seller_id"]},
        "parents": [],
    }


# ---------------------------------------------------------------- decision


def authorize(
    principal: tuple[str, str],
    action: str,
    resource: tuple[str, str],
    entities: list[dict],
    context: dict | None = None,
    policies: PolicyBundle | None = None,
) -> Decision:
    pol = policies or bundle()
    request = {
        "principal": euid(*principal),
        "action": euid("Action", action),
        "resource": euid(*resource),
        "context": context or {},
    }
    result = cedarpy.is_authorized(request, pol.text, entities, schema=pol.schema)
    policy_ids = []
    for reason in result.diagnostics.reasons:
        m = _POS_RE.match(reason)
        policy_ids.append(pol.ids[int(m.group(1))] if m and int(m.group(1)) < len(pol.ids) else reason)
    return Decision(
        allowed=bool(result.allowed),
        action=action,
        principal=request["principal"],
        resource=request["resource"],
        policy_ids=policy_ids,
        errors=[str(e) for e in result.diagnostics.errors],
    )


def validate(policies: PolicyBundle | None = None) -> list[str]:
    """Validates the policies against the schema. Returns a list of error strings (empty when valid)."""
    pol = policies or bundle()
    if pol.schema is None:
        return ["no schema.json next to the policies"]
    result = cedarpy.validate_policies(pol.text, pol.schema)
    return [str(e) for e in getattr(result, "errors", [])] if not result.validation_passed else []
