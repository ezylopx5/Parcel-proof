// M4 flow in Chrome: the customer sees the summary and (with --send) sends the notice; the reviewer finds the
// case in the queue, sees the agent trace with Cedar's denials and (with --decide) decides; the customer then
// sees the decision. Sending and deciding can't be undone, so they only happen when asked.
// node e2e/review-flow.mjs CASE_ID [--customer asha|ravi] [--send] [--decide] [--shots DIR]
import path from "node:path";
import { chromium } from "playwright-core";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const BASE = process.env.BASE ?? "http://localhost:3000";
const args = process.argv.slice(2);
const caseId = args[0];
const opt = (name) => (args.includes(name) ? args[args.indexOf(name) + 1] : null);
const customer = opt("--customer") ?? "asha";
const shots = opt("--shots");
if (!caseId) throw new Error("usage: node e2e/review-flow.mjs CASE_ID [--customer NAME] [--send] [--decide] [--shots DIR]");

const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const shot = async (page, name) => shots && page.screenshot({ path: path.join(shots, name), fullPage: true });

async function signIn(who, viewport) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/login`);
  await page.getByRole("button", { name: new RegExp(`^${who}`, "i") }).click();
  await page.waitForURL(/\/(orders|review)$/, { timeout: 20000 });
  return page;
}

// 1. Customer
const phone = { width: 412, height: 915 };
const cust = await signIn(customer, phone);
await cust.goto(`${BASE}/cases/${caseId}`);
await cust.getByText("Summary", { exact: true }).waitFor({ timeout: 20000 });
const custText = await cust.locator("body").innerText();
if (custText.includes("Reviewer-only signals")) throw new Error("customer sees reviewer-only signals");
console.log("1. customer: report, summary and", custText.includes("Message to the seller") ? "notice draft" : "no draft");
await shot(cust, "customer-report.png");
if (args.includes("--send") && (await cust.getByRole("button", { name: "Send to seller" }).count())) {
  await cust.getByRole("button", { name: "Send to seller" }).click();
  await cust.getByText("Message sent to the seller").waitFor({ timeout: 15000 });
  console.log("   sent the notice to the seller");
}

// 2. Reviewer
const rev = await signIn("meera", { width: 1366, height: 900 });
await rev.locator(`a[href="/review/cases/${caseId}"]`).waitFor({ timeout: 20000 }); // the case is in the queue
await rev.goto(`${BASE}/review/cases/${caseId}`);
await rev.getByText("Access and agent trace").waitFor({ timeout: 20000 });
await rev.getByText("agent-never-decides").first().waitFor({ timeout: 20000 });
const revText = await rev.locator("body").innerText();
for (const must of ["Assistant's brief", "Integrity", "Items", "Strands agent runs", "Audit log"]) {
  if (!revText.includes(must)) throw new Error(`reviewer page is missing "${must}"`);
}
console.log("2. reviewer: brief, items, integrity, trace with agent-never-decides denials");
await shot(rev, "reviewer-case.png");
if (args.includes("--decide") && (await rev.getByText("Your decision").count())) {
  await rev.getByRole("radio", { name: "Replacement approved" }).click();
  await rev.getByLabel(/Reason/).fill("The footage agrees the item was not in the parcel.");
  await rev.getByRole("button", { name: "Save decision" }).click();
  await rev.getByText(/· locked$/).waitFor({ timeout: 15000 });
  console.log("   decided: replacement");
  await cust.goto(`${BASE}/cases/${caseId}`);
  await cust.getByText("The seller's decision").waitFor({ timeout: 20000 });
  console.log("3. customer sees the decision");
  await shot(cust, "customer-decision.png");
}
await browser.close();
