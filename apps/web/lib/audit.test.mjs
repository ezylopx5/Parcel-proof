import { test } from "node:test";
import assert from "node:assert/strict";
import { groupRepeats } from "./audit.ts";

const view = (ts) => ({ ts, actor: "User::M", actor_label: "Meera", event: "authz", details: { action: "ViewRiskSignals", decision: "allow" } });

test("back-to-back identical entries collapse into one, keeping the newest time and a count", () => {
  const sent = { ts: "t0", actor: "User::A", actor_label: "Asha", event: "notice_sent", details: {} };
  const groups = groupRepeats([view("t3"), view("t2"), view("t1"), sent]);
  assert.deepEqual(groups.map((g) => [g.entry.ts, g.count, g.oldest]), [["t3", 3, "t1"], ["t0", 1, "t0"]]);
});

test("the same entry separated by another one is not merged", () => {
  const other = { ...view("t2"), details: { action: "AskAgent", decision: "allow" } };
  assert.deepEqual(groupRepeats([view("t3"), other, view("t1")]).map((g) => g.count), [1, 1, 1]);
});

test("details in a different key order still count as the same entry", () => {
  const a = view("t2");
  const b = { ...view("t1"), details: { decision: "allow", action: "ViewRiskSignals" } };
  assert.deepEqual(groupRepeats([a, b]).map((g) => g.count), [2]);
});

test("an empty log gives no groups", () => {
  assert.deepEqual(groupRepeats([]), []);
});
