import { test } from "node:test";
import assert from "node:assert/strict";
import { archiveCheck } from "./archive.ts";

const base = { store: "Amazon S3", region: "ap-south-1", archived_at: "2026-12-19T18:00:00.000Z", lock_mode: "COMPLIANCE", retain_until: "2027-01-18T18:00:00.000Z" };

test("a matching locked copy passes and names the region and the lock date", () => {
  const c = archiveCheck({ ...base, status: "match" });
  assert.equal(c.state, "pass");
  assert.equal(c.label, "Matches the copy locked in Amazon S3");
  assert.match(c.detail, /Mumbai \(ap-south-1\)/);
  assert.match(c.detail, /until 18 Jan 2027/);
  assert.match(c.detail, /no one can change or delete it/);
});

test("a manifest that differs from the locked copy fails", () => {
  const c = archiveCheck({ ...base, status: "mismatch" });
  assert.equal(c.state, "fail");
  assert.equal(c.label, "Doesn't match the copy locked in Amazon S3");
  assert.match(c.detail, /19 Dec 2026/);
});

test("S3 out of reach is a warning, not a failure", () => {
  const c = archiveCheck({ ...base, status: "unreachable", lock_mode: null, retain_until: null });
  assert.equal(c.state, "warn");
  assert.match(c.label, /Couldn't reach Amazon S3/);
});

test("no locked copy means no row", () => {
  assert.equal(archiveCheck(null), null);
  assert.equal(archiveCheck(undefined), null);
});
