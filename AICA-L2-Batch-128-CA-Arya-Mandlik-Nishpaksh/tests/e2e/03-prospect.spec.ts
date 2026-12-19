import { expect, test, type Page } from "@playwright/test";
import { personPage } from "./helpers";

/**
 * Journey 3 (demo script step 8): a partner adds a prospect, every partner declares independence
 * (R24), the prospect is cleared, the partner who brought it converts it to a client (R26) and the
 * whole firm is emailed.
 */
const PROSPECT = "Purandar Cold Chain Ltd";
const PARTNERS = ["CA Anjali Gokhale", "CA Vikram Deshpande", "CA Meera Kulkarni", "CA Rohit Bapat"];

async function declareNoInterest(page: Page) {
  // Each partner is emailed, and their dashboard asks them to declare.
  await page.goto("/dashboard");
  await expect(page.getByText(/Your independence declaration is needed/)).toContainText(/a prospect/);
  await page.getByRole("link", { name: "Declare now" }).click();
  await expect(page.getByRole("heading", { name: new RegExp(PROSPECT) }).first()).toBeVisible();
  const form = page.locator("form").filter({ has: page.getByRole("button", { name: "Submit declaration" }) });
  for (const no of await form.getByRole("button", { name: "No", exact: true }).all()) await no.click();
  for (const box of await form.getByRole("checkbox").all()) await box.check();
  await form.getByRole("button", { name: "Submit declaration" }).click();
  await expect(page.getByRole("status")).toBeVisible();
  await page.goto("/dashboard");
  await expect(page.getByText(/Your independence declaration is needed/)).toHaveCount(0);
}

test("prospect → every partner declares → convert to client", async ({ browser }) => {
  const anjali = await personPage(browser, "CA Anjali Gokhale");
  await anjali.goto("/prospects");
  await anjali.getByRole("link", { name: "New prospect" }).click();
  await anjali.getByLabel(/^Name/).fill(PROSPECT);
  await anjali.getByLabel(/^CIN/).fill("U63030MH2019PLC123456");
  await anjali.getByLabel(/^PAN/).fill("AAKCP4321M");
  await anjali.getByRole("checkbox", { name: "Statutory Audit" }).check();
  await anjali.getByRole("button", { name: "Save prospect and ask partners" }).click();
  await expect(anjali.getByRole("heading", { name: new RegExp(PROSPECT) }).first()).toBeVisible();

  for (const name of PARTNERS) {
    const p = name === "CA Anjali Gokhale" ? anjali : await personPage(browser, name);
    await declareNoInterest(p);
  }

  await anjali.goto("/prospects");
  await anjali.goto((await anjali.getByRole("link", { name: PROSPECT }).first().getAttribute("href"))!);
  await expect(anjali.locator("main")).toContainText(/Cleared/);
  await anjali.getByRole("button", { name: "Convert to client" }).click();
  await anjali.getByRole("dialog").getByRole("button", { name: /Convert and email/ }).click();
  await expect(anjali.getByRole("status")).toBeVisible();

  // The firm-wide email is in the Email Log.
  const neha = await personPage(browser, "Neha Joshi");
  await neha.goto("/settings/email-log");
  await expect(neha.locator("main")).toContainText(PROSPECT);
});
