// Browser-side checks for the Verify page. The signature is checked with WebCrypto against the public key
// committed in the repo (keys/signing-public.pem), not the key the server sends, so a server that re-signed
// with another key would fail here.
import type { VerifyResponse } from "./types";

export type CheckState = "pass" | "fail" | "warn";
export type Check = { id: string; label: string; state: CheckState; detail?: string };

export type Manifest = {
  case_id: string;
  order_id: string;
  created_at: string;
  claim_stated_at: string;
  pipeline_version: string;
  signing_key_fingerprint: string;
  report: { path: string; sha256_b64: string; size: number };
  sessions: {
    session_id: string;
    started_at: string;
    chain_head: string;
    chunks: { seq: number; kind: string; sha256_b64: string; received_at: string }[];
    originals: { segment: number; path: string; sha256_b64: string }[];
  }[];
};

export function b64ToBytes(b64: string): Uint8Array<ArrayBuffer> {
  const bin = atob(b64);
  const out = new Uint8Array(new ArrayBuffer(bin.length));
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function bytesToB64(bytes: ArrayBuffer): string {
  let bin = "";
  for (const b of new Uint8Array(bytes)) bin += String.fromCharCode(b);
  return btoa(bin);
}

export function pemBody(pem: string): string {
  return pem.replace(/-----(BEGIN|END) PUBLIC KEY-----/g, "").replace(/\s+/g, "");
}

export function canVerifyInBrowser(): boolean {
  return typeof crypto !== "undefined" && typeof crypto.subtle !== "undefined";
}

async function verifySignature(pem: string, message: Uint8Array<ArrayBuffer>, sigB64: string): Promise<boolean> {
  const key = await crypto.subtle.importKey(
    "spki",
    b64ToBytes(pemBody(pem)),
    { name: "ECDSA", namedCurve: "P-256" },
    false,
    ["verify"],
  );
  // The server stores the raw r||s form (64 bytes), which is exactly what WebCrypto expects for ECDSA.
  return crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key, b64ToBytes(sigB64), message);
}

async function sha256B64(bytes: Uint8Array<ArrayBuffer>): Promise<string> {
  return bytesToB64(await crypto.subtle.digest("SHA-256", bytes));
}

const PROBLEM: Record<string, string> = {
  hash_mismatch: "contents changed",
  size_changed: "size changed",
  missing: "file missing",
  signature_invalid: "signature doesn't match",
  differs_from_database: "differs from the recorded signature",
  unreadable: "unreadable",
};

export function problemText(code: string | null | undefined): string {
  return code ? (PROBLEM[code] ?? code) : "";
}

export async function runChecks(
  resp: VerifyResponse,
  repoPem: string | null,
): Promise<{ checks: Check[]; manifest: Manifest | null }> {
  const checks: Check[] = [];
  const manifestBytes = b64ToBytes(resp.manifest_b64);
  let manifest: Manifest | null = null;
  try {
    manifest = JSON.parse(new TextDecoder().decode(manifestBytes)) as Manifest;
  } catch {
    checks.push({ id: "manifest", label: "Evidence manifest", state: "fail", detail: "The manifest is unreadable." });
  }

  const keyMatches = repoPem !== null && pemBody(repoPem) === pemBody(resp.public_key_pem);
  checks.push(
    repoPem === null
      ? { id: "key", label: "Signing key", state: "warn", detail: "This app has no published key to compare with." }
      : keyMatches
        ? { id: "key", label: "Signing key matches the one published in the repo", state: "pass",
            detail: resp.fingerprint }
        : { id: "key", label: "Signing key matches the one published in the repo", state: "fail",
            detail: "The server signed with a different key." },
  );

  if (!canVerifyInBrowser()) {
    checks.push({ id: "signature", label: "Signature", state: "warn",
      detail: "This browser can't check signatures on this address. Open the page over HTTPS or on localhost." });
  } else {
    const pem = repoPem ?? resp.public_key_pem;
    let ok = false;
    try {
      ok = resp.signature_b64 !== "" && (await verifySignature(pem, manifestBytes, resp.signature_b64));
    } catch {
      ok = false;
    }
    checks.push({ id: "signature", label: "Signature on the evidence manifest", state: ok ? "pass" : "fail",
      detail: ok ? "Checked in this browser with WebCrypto (ECDSA P-256, SHA-256)." :
        "The manifest was changed after it was signed, or it was signed with another key." });

    if (manifest) {
      const reportOk = (await sha256B64(b64ToBytes(resp.report_b64))) === manifest.report.sha256_b64;
      checks.push({ id: "report", label: "Report matches the signed manifest", state: reportOk ? "pass" : "fail",
        detail: reportOk ? undefined : `${manifest.report.path}: contents changed` });
    }
  }

  const fileFailures = (resp.failures ?? []).filter((f) => !f.path.endsWith("manifest.json"));
  checks.push({
    id: "files",
    label: `Every evidence file re-hashed on the server (${resp.files_checked})`,
    state: fileFailures.length === 0 && resp.server_ok ? "pass" : fileFailures.length ? "fail" : "warn",
    detail: fileFailures.length
      ? fileFailures.map((f) => `${f.path}: ${problemText(f.problem)}`).join("\n")
      : resp.server_ok ? undefined : "The server reported a problem with the manifest itself.",
  });
  return { checks, manifest };
}
