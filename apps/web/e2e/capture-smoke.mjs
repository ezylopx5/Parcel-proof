// Capture smoke test: drives the installed Chrome with a fake camera through login → order → six
// guided steps (with one interruption and one skip) → claim → case page.
//
// Needs the API on :8000 and the web app on :3000 (make api, make web).
// Usage: node e2e/capture-smoke.mjs [--video path/to/camera.y4m] [--headed]
//   CHROME_PATH overrides the Chrome binary; BASE_URL overrides http://127.0.0.1:3000.

import { chromium } from "playwright-core";

const args = process.argv.slice(2);
const videoArg = args.includes("--video") ? args[args.indexOf("--video") + 1] : null;
const headed = args.includes("--headed");
const BASE = process.env.BASE_URL ?? "http://127.0.0.1:3000";
const CHROME = process.env.CHROME_PATH ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const ORDER = process.env.ORDER_ID ?? "ORD-1005";

const browser = await chromium.launch({
  executablePath: CHROME,
  headless: !headed,
  args: [
    "--use-fake-ui-for-media-stream",
    "--use-fake-device-for-media-stream",
    ...(videoArg ? [`--use-file-for-fake-video-capture=${videoArg}`] : []),
  ],
});
const context = await browser.newContext({ viewport: { width: 412, height: 915 }, isMobile: true, hasTouch: true });
await context.grantPermissions(["camera"], { origin: BASE });
const page = await context.newPage();
const log = (...m) => console.log(`[${new Date().toISOString().slice(11, 19)}]`, ...m);
page.on("pageerror", (e) => log("PAGE ERROR", e.message));
page.on("console", (m) => m.type() === "error" && log("console.error", m.text()));

const setVisibility = (state) =>
  page.evaluate((s) => {
    Object.defineProperty(document, "visibilityState", { value: s, configurable: true });
    document.dispatchEvent(new Event("visibilitychange"));
  }, state);

try {
  await page.goto(`${BASE}/login`);
  await page.getByRole("button", { name: "Ravi · customer" }).click();
  await page.waitForURL("**/orders");
  log("signed in");

  await page.goto(`${BASE}/orders/${ORDER}`);
  await page.getByRole("link", { name: "Start verified unboxing" }).click();
  await page.getByRole("button", { name: "Start recording" }).click();
  await page.getByText("Step 1 of 6").waitFor({ timeout: 20000 });
  log("recording; mime =", await page.evaluate(() => {
    const c = ["video/mp4;codecs=avc1.42E01E", "video/mp4;codecs=avc1", "video/mp4", "video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"];
    return c.find((t) => MediaRecorder.isTypeSupported(t));
  }));

  const next = page.getByRole("button", { name: /Next step|Finish recording/ });
  async function nextStep(label) {
    await next.waitFor();
    await page.waitForFunction(() => {
      const b = [...document.querySelectorAll("button")].find((x) => /Next step|Finish recording/.test(x.textContent ?? ""));
      return b && !b.disabled;
    }, null, { timeout: 30000 });
    await next.click();
    log("done:", label);
  }

  await nextStep("label");
  // Interrupt during the sealed-box step: the tab goes to the background and comes back.
  await page.waitForTimeout(2500);
  await setVisibility("hidden");
  await page.getByText("Recording was interrupted").waitFor();
  await setVisibility("visible");
  await page.getByRole("button", { name: "Continue recording" }).click();
  await page.getByText("Step 2 of 6").waitFor();
  log("resumed after interruption");
  await nextStep("sealed");
  await page.getByRole("button", { name: /Skip/ }).click();
  log("skipped: open");
  await nextStep("unpack");
  await page.waitForTimeout(4500); // give the steady-picture stills time to fire
  await nextStep("flatlay");
  await nextStep("empty_box");

  await page.getByText("What did you find?").waitFor({ timeout: 20000 });
  await page.getByRole("button", { name: "Something's wrong" }).click();
  const firstItem = page.getByRole("radiogroup").first();
  log("claiming missing:", await firstItem.getAttribute("aria-label"));
  await firstItem.getByRole("radio", { name: "Missing" }).click();
  await page.getByRole("button", { name: "Lock my answer and analyse" }).click();
  await page.waitForURL("**/cases/**", { timeout: 60000 });
  await page.getByText("What you told us").waitFor();
  const caseId = page.url().split("/cases/")[1];
  log("case created:", caseId);
  console.log(JSON.stringify({ ok: true, caseId }));
} catch (e) {
  await page.screenshot({ path: "e2e-failure.png", fullPage: true }).catch(() => undefined);
  log("FAILED:", e.message, "(screenshot: e2e-failure.png)");
  process.exitCode = 1;
} finally {
  await browser.close();
}
