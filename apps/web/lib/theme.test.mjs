import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { THEME_KEY, THEME_SCRIPT, applyTheme, currentTheme, parseTheme, toggled } from "./theme.ts";

const memoryStorage = () => {
  const data = {};
  return { data, setItem: (k, v) => { data[k] = String(v); }, getItem: (k) => data[k] ?? null };
};

test("winter is the default; only the stored word 'normal' turns it off", () => {
  assert.equal(parseTheme("normal"), "normal");
  for (const v of [null, undefined, "", "dark", "winter", "NORMAL"]) assert.equal(parseTheme(v), "winter");
});

test("toggled flips between the two looks", () => {
  assert.equal(toggled("normal"), "winter");
  assert.equal(toggled("winter"), "normal");
});

test("currentTheme reads the html data-theme attribute", () => {
  assert.equal(currentTheme({ dataset: { theme: "winter" } }), "winter");
  assert.equal(currentTheme({ dataset: {} }), "normal");
});

test("applyTheme winter marks the page and remembers it", () => {
  const root = { dataset: {} };
  const storage = memoryStorage();
  applyTheme("winter", root, storage);
  assert.equal(root.dataset.theme, "winter");
  assert.equal(storage.data[THEME_KEY], "winter");
});

test("applyTheme normal removes the mark and remembers it", () => {
  const root = { dataset: { theme: "winter" } };
  const storage = memoryStorage();
  applyTheme("normal", root, storage);
  assert.equal(root.dataset.theme, undefined);
  assert.equal(storage.data[THEME_KEY], "normal");
});

test("applyTheme still switches the look when storage is blocked", () => {
  const root = { dataset: {} };
  const blocked = { setItem: () => { throw new Error("SecurityError"); } };
  assert.doesNotThrow(() => applyTheme("winter", root, blocked));
  assert.equal(root.dataset.theme, "winter");
  assert.doesNotThrow(() => applyTheme("normal", root, null));
  assert.equal(root.dataset.theme, undefined);
});

function runScript(getItem) {
  const documentElement = { dataset: {} };
  vm.runInNewContext(THEME_SCRIPT, { localStorage: { getItem }, document: { documentElement } });
  return documentElement.dataset.theme;
}

test("the head script applies a saved winter choice before paint", () => {
  assert.equal(runScript((k) => (k === THEME_KEY ? "winter" : null)), "winter");
});

test("the head script shows winter on a first visit", () => {
  assert.equal(runScript(() => null), "winter");
});

test("the head script keeps a saved normal choice", () => {
  assert.equal(runScript(() => "normal"), undefined);
});

test("the head script shows winter when storage is blocked", () => {
  assert.equal(
    runScript(() => {
      throw new Error("SecurityError");
    }),
    "winter",
  );
});
