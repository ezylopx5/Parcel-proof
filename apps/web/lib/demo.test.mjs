import { test } from "node:test";
import assert from "node:assert/strict";
import { DEMO_ACCOUNTS, demoLogins } from "./demo.ts";

test("on this machine every demo account uses the local demo password", () => {
  const logins = demoLogins(true, undefined);
  assert.equal(logins.length, DEMO_ACCOUNTS.length);
  for (const l of logins) assert.equal(l.password, "parcelproof-demo");
});

test("on the public link the passwords come from the build setting", () => {
  const map = JSON.stringify({ "asha@demo.parcelproof": "a-1", "meera@demo.parcelproof": "m-2" });
  const logins = demoLogins(false, map);
  assert.deepEqual(
    logins.map((l) => [l.email, l.password]),
    [["asha@demo.parcelproof", "a-1"], ["meera@demo.parcelproof", "m-2"]],
  );
});

test("on the public link with no setting, or a broken one, there are no demo buttons", () => {
  assert.deepEqual(demoLogins(false, undefined), []);
  assert.deepEqual(demoLogins(false, ""), []);
  assert.deepEqual(demoLogins(false, "{not json"), []);
  assert.deepEqual(demoLogins(false, JSON.stringify(["x"])), []);
});
