// Verify page check: a signed case shows "Verified"; after one flipped byte it shows "Verification failed"
// and names the file; after restoring it shows "Verified" again. Needs the app running (make dev).
// node e2e/verify-page.mjs CASE_ID [--shots DIR]
import { execFileSync } from "node:child_process";
import path from "node:path";
import { chromium } from "playwright-core";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const BASE = process.env.BASE ?? "http://localhost:3000";
const caseId = process.argv[2];
const shots = process.argv.includes("--shots") ? process.argv[process.argv.indexOf("--shots") + 1] : null;
if (!caseId) throw new Error("usage: node e2e/verify-page.mjs CASE_ID [--shots DIR]");
const ROOT = path.resolve(import.meta.dirname, "..", "..", "..");
const tamper = (...args) =>
  execFileSync(path.join(ROOT, "backend/.venv/bin/python"), [path.join(ROOT, "scripts/tamper_test.py"), caseId, ...args],
    { encoding: "utf8" });

const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const page = await browser.newPage({ viewport: { width: 412, height: 915 }, deviceScaleFactor: 2 });
async function expectBanner(text, shot) {
  await page.goto(`${BASE}/verify/${caseId}`);
  const banner = page.getByRole("status");
  await banner.getByText(text, { exact: true }).waitFor({ timeout: 30000 });
  if (shots) await page.screenshot({ path: path.join(shots, shot), fullPage: true });
  return page.locator("main").innerText();
}

let failedText = "";
try {
  await expectBanner("Verified", "verify-ok.png");
  console.log("1. signed case: Verified");
  tamper();
  failedText = await expectBanner("Verification failed", "verify-tampered.png");
  if (!failedText.includes("original-0.mp4: contents changed")) throw new Error("the failing file isn't named");
  console.log("2. one flipped byte: Verification failed, names original-0.mp4");
} finally {
  if (failedText || process.exitCode) tamper("--restore");
}
await expectBanner("Verified", "verify-restored.png");
console.log("3. restored: Verified");
await browser.close();
