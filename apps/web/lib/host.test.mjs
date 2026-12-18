import { test } from "node:test";
import assert from "node:assert/strict";
import { isLocalHost } from "./host.ts";

test("this machine and home-network addresses are local", () => {
  for (const h of ["localhost", "127.0.0.1", "192.168.1.11", "192.168.175.249", "10.0.0.5", "172.16.0.1", "172.31.255.254", "[::1]", "::1"]) {
    assert.equal(isLocalHost(h), true, h);
  }
});

test("the public link and anything else are not local", () => {
  for (const h of ["abc-def.trycloudflare.com", "parcelproof.vercel.app", "8.8.8.8", "172.32.0.1", "172.15.0.1", "192.169.1.1", "11.0.0.1", "", "localhost.evil.com", "192.168.1.11.nip.io"]) {
    assert.equal(isLocalHost(h), false, h);
  }
});
