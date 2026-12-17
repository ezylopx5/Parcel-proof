"""The signed evidence manifest and its checks.

manifest.json lists every chunk (hash, size, arrival time), every original, the chain head, the claim's hash
and report.json's hash. It is canonical JSON (sorted keys, no spaces, UTF-8); the worker signs those exact
bytes with ECDSA P-256 / SHA-256 and stores the raw r||s signature, base64, in manifest.sig: the format
WebCrypto verifies directly.

The three files are written into a temporary folder and renamed into evidence/cases/{case_id}/ in one step,
so a crash never leaves half a signed set. Once there, they are read-only and the DB trigger locks the paths
and signature. verify_stored() re-hashes every listed file; it backs GET /api/verify and the scripts.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric import ec

from parcelproof.core import storage
from parcelproof.core.crypto import (
    canonical_json,
    sha256_b64,
    sha256_file_b64,
    sha256_hex,
    sign_raw,
    verify_raw,
)

REPORT, MANIFEST, SIGNATURE = "report.json", "manifest.json", "manifest.sig"


class SignedSetError(Exception):
    """evidence/cases/{case_id}/ exists but isn't a valid signed set: needs a person to look."""


def build_manifest(
    *, case: dict[str, Any], sessions: list[dict[str, Any]], report_bytes: bytes, report_rel: str,
    created_at: str, pipeline_version: str, config_sha256: str, models: dict[str, str], fingerprint: str,
) -> dict[str, Any]:
    """`sessions`: [{row, chunks (ledger rows), originals [{segment, path, sha256_b64}], chain_head}]."""
    out_sessions = []
    for s in sessions:
        row = s["row"]
        out_sessions.append({
            "session_id": row["session_id"], "mode": row["mode"], "nonce": row["nonce"],
            "started_at": row["started_at"], "finalized_at": row["finalized_at"], "chain_head": s["chain_head"],
            "chunks": [{k: c[k] for k in ("seq", "segment", "kind", "step", "path", "sha256_b64", "size", "received_at")}
                       for c in s["chunks"]],
            "originals": [{"segment": o["segment"], "path": o["path"], "sha256_b64": o["sha256_b64"],
                           "size": storage.from_data(o["path"]).stat().st_size} for o in s["originals"]],
        })
    return {
        "manifest_version": 1,
        "case_id": case["case_id"],
        "order_id": case["order_id"],
        "created_at": created_at,
        "claim_sha256": sha256_hex(case["claim_json"].encode()),
        "claim_stated_at": case["claim_stated_at"],
        "pipeline_version": pipeline_version,
        "config_sha256": config_sha256,
        "models": models,
        "signing_key_fingerprint": fingerprint,
        "sessions": out_sessions,
        "report": {"path": report_rel, "sha256_b64": sha256_b64(report_bytes), "size": len(report_bytes)},
    }


def write_signed_set(case_id: str, report_bytes: bytes, manifest: dict[str, Any], key: ec.EllipticCurvePrivateKey,
                     ) -> tuple[bytes, str]:
    """Writes report.json, manifest.json and manifest.sig; returns (manifest bytes, signature).
    Raises FileExistsError if the case folder already exists (see adopt_signed_set)."""
    final = storage.case_dir(case_id)
    if final.exists():
        raise FileExistsError(final)
    manifest_bytes = canonical_json(manifest)
    signature = sign_raw(key, manifest_bytes)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.parent / f".tmp-{case_id}-{secrets.token_hex(4)}"
    tmp.mkdir()
    try:
        storage.write_once(tmp / REPORT, report_bytes)
        storage.write_once(tmp / MANIFEST, manifest_bytes)
        storage.write_once(tmp / SIGNATURE, signature.encode())
        os.rename(tmp, final)  # atomic; fails if `final` appeared meanwhile
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return manifest_bytes, signature


def adopt_signed_set(case_id: str, pub: ec.EllipticCurvePublicKey) -> tuple[bytes, str, bytes]:
    """A signed set written before a crash, but not yet recorded in the DB: use it if it checks out."""
    folder = storage.case_dir(case_id)
    try:
        manifest_bytes = (folder / MANIFEST).read_bytes()
        signature = (folder / SIGNATURE).read_text().strip()
        report_bytes = (folder / REPORT).read_bytes()
    except FileNotFoundError as exc:
        raise SignedSetError(f"{folder} is incomplete: {exc.filename}") from exc
    if not verify_raw(pub, manifest_bytes, signature):
        raise SignedSetError(f"{folder}: signature doesn't verify")
    if json.loads(manifest_bytes)["report"]["sha256_b64"] != sha256_b64(report_bytes):
        raise SignedSetError(f"{folder}: report.json doesn't match the manifest")
    return manifest_bytes, signature, report_bytes


def _check_file(rel: str, want_sha: str, want_size: int | None) -> dict[str, Any]:
    path = storage.from_data(rel)
    if not path.is_file():
        return {"path": rel, "ok": False, "problem": "missing"}
    if want_size is not None and path.stat().st_size != want_size:
        return {"path": rel, "ok": False, "problem": "size_changed"}
    if sha256_file_b64(path) != want_sha:
        return {"path": rel, "ok": False, "problem": "hash_mismatch"}
    return {"path": rel, "ok": True, "problem": None}


def verify_stored(case_id: str, pub: ec.EllipticCurvePublicKey, db_signature: str | None = None) -> dict[str, Any]:
    """Signature over manifest.json, then every file it lists. A one-byte change anywhere shows up here."""
    folder = storage.case_dir(case_id)
    failures: list[dict[str, Any]] = []
    try:
        manifest_bytes = (folder / MANIFEST).read_bytes()
        signature = (folder / SIGNATURE).read_text().strip()
    except FileNotFoundError as exc:
        rel = storage.relative_to_data(Path(exc.filename))
        return {"signature_ok": False, "files_checked": 0, "failures": [{"path": rel, "ok": False, "problem": "missing"}],
                "ok": False, "manifest_bytes": b"", "signature": ""}
    signature_ok = verify_raw(pub, manifest_bytes, signature)
    if not signature_ok:
        failures.append({"path": storage.relative_to_data(folder / MANIFEST), "ok": False, "problem": "signature_invalid"})
    if db_signature is not None and db_signature != signature:
        failures.append({"path": storage.relative_to_data(folder / SIGNATURE), "ok": False, "problem": "differs_from_database"})
    try:
        manifest = json.loads(manifest_bytes)
    except ValueError:
        failures.append({"path": storage.relative_to_data(folder / MANIFEST), "ok": False, "problem": "unreadable"})
        return {"signature_ok": False, "files_checked": 0, "failures": failures, "ok": False,
                "manifest_bytes": manifest_bytes, "signature": signature}
    checked = 0
    targets: list[tuple[str, str, int | None]] = [(manifest["report"]["path"], manifest["report"]["sha256_b64"],
                                                   manifest["report"]["size"])]
    for s in manifest["sessions"]:
        targets += [(c["path"], c["sha256_b64"], c["size"]) for c in s["chunks"]]
        targets += [(o["path"], o["sha256_b64"], o["size"]) for o in s["originals"]]
    for rel, sha, size in targets:
        checked += 1
        r = _check_file(rel, sha, size)
        if not r["ok"]:
            failures.append(r)
    return {"signature_ok": signature_ok, "files_checked": checked, "failures": failures,
            "ok": signature_ok and not failures, "manifest_bytes": manifest_bytes, "signature": signature}
