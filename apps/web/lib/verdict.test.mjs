// node --test lib/   (Node strips the types from verdict.ts; no test framework needed)
import assert from "node:assert/strict";
import { test } from "node:test";
import { claimVerdict } from "./verdict.ts";

const item = (item_id, name, status) => ({ item_id, name, status });
const outcome = (item_id, type, o) => ({ item_id, type, outcome: o, explanation: "", reason: "" });

function report({ allGood = false, claimItems = [], outcomes = [], items = [] } = {}) {
  return {
    claim: { all_good: allGood, items: claimItems, note: null },
    claim_outcomes: outcomes,
    items,
  };
}

const charger = item("charger", "wall charger", "observed");
const earphones = item("earphones", "earphones", "not_observed");
const simtool = item("simtool", "SIM ejector tool", "not_observed");

test("every claimed item backed by the footage", () => {
  const r = report({
    claimItems: [{ item_id: "earphones", type: "missing" }, { item_id: "simtool", type: "missing" }],
    outcomes: [outcome("earphones", "missing", "supported"), outcome("simtool", "missing", "supported")],
    items: [charger, earphones, simtool],
  });
  const v = claimVerdict(r, "customer");
  assert.equal(v.headline, "The footage backs your claim");
  assert.equal(v.tone, "good");
  assert.deepEqual(v.lines, [
    { name: "earphones (missing)", text: "the footage agrees", tone: "good" },
    { name: "SIM ejector tool (missing)", text: "the footage agrees", tone: "good" },
  ]);
  assert.equal(claimVerdict(r, "reviewer").headline, "The footage backs the claim");
});

test("some claimed items backed, others not confirmed", () => {
  const r = report({
    claimItems: [{ item_id: "earphones", type: "missing" }, { item_id: "simtool", type: "missing" }],
    outcomes: [outcome("earphones", "missing", "supported"), outcome("simtool", "missing", "unverified")],
    items: [earphones, simtool],
  });
  const v = claimVerdict(r, "customer");
  assert.equal(v.headline, "The footage backs part of your claim");
  assert.equal(v.tone, "info");
});

test("the footage shows the claimed items", () => {
  const r = report({
    claimItems: [{ item_id: "charger", type: "missing" }],
    outcomes: [outcome("charger", "missing", "contradicted")],
    items: [charger],
  });
  const v = claimVerdict(r, "customer");
  assert.equal(v.headline, "The footage shows something different from your claim");
  assert.equal(v.tone, "warn");
  assert.equal(v.lines[0].text, "the footage shows the item");
});

test("nothing can be confirmed either way", () => {
  const r = report({
    claimItems: [{ item_id: "simtool", type: "missing" }],
    outcomes: [outcome("simtool", "missing", "unverified")],
    items: [simtool],
  });
  const v = claimVerdict(r, "customer");
  assert.equal(v.headline, "The footage can't confirm your claim either way");
  assert.equal(v.tone, "neutral");
});

test("all good and every item seen", () => {
  const v = claimVerdict(report({ allGood: true, items: [charger] }), "customer");
  assert.equal(v.headline, "Everything you expected was seen");
  assert.equal(v.tone, "good");
  assert.deepEqual(v.lines, []);
});

test("all good but one item couldn't be confirmed", () => {
  const cable = item("cable", "USB-C cable", "inconclusive");
  const v = claimVerdict(report({ allGood: true, items: [charger, cable] }), "customer");
  assert.equal(v.headline, "Your parcel looks complete, but 1 item couldn't be confirmed");
  assert.equal(v.tone, "neutral");
  assert.deepEqual(v.lines, [{ name: "USB-C cable", text: "Can't tell", tone: "neutral" }]);
});

test("a claim with only a note", () => {
  const v = claimVerdict(report({ items: [charger] }), "customer");
  assert.equal(v.headline, "Your note is saved with the report");
  assert.equal(v.tone, "neutral");
  assert.deepEqual(v.lines, []);
});

test("an outcome for an item no longer in the report keeps its id", () => {
  const r = report({
    claimItems: [{ item_id: "remote", type: "missing" }],
    outcomes: [outcome("remote", "missing", "supported")],
    items: [charger],
  });
  assert.equal(claimVerdict(r, "customer").lines[0].name, "remote (missing)");
});

test("the reviewer's wording never says 'you'", () => {
  const cable = item("cable", "USB-C cable", "inconclusive");
  assert.equal(claimVerdict(report({ allGood: true, items: [charger] }), "reviewer").headline,
    "Everything on the order was seen");
  assert.equal(claimVerdict(report({ allGood: true, items: [charger, cable] }), "reviewer").headline,
    "The parcel looks complete, but 1 item couldn't be confirmed");
  assert.equal(claimVerdict(report({ items: [charger] }), "reviewer").headline,
    "The customer's note is saved with the report");
});
