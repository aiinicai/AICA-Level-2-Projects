import { expect, test } from "@playwright/test";
import { personPage } from "./helpers";

/**
 * Runs first, while the demo firm is as seeded (Aditya's Ather conflict is still open).
 * Demo script step 7: engagement controls in the "Create engagement" wizard. Section 144 blocks a
 * prohibited service for an audit client (R21); a person with an open conflict on the client is
 * greyed out in the team picker (R17); a PIE engagement needs an EQCR (R18, R19).
 */
test("Section 144 block, conflicted member greyed out, EQCR required", async ({ browser }) => {
  const anjali = await personPage(browser, "CA Anjali Gokhale");
  await anjali.goto("/engagements/new");
  await anjali.getByLabel(/^Client/).selectOption({ label: "Ather Energy Ltd · PIE" });
  await anjali.getByRole("button", { name: "Next" }).click();
  await anjali.getByLabel(/^Engagement type/).selectOption({ label: "Accounting Outsourcing" });
  await expect(anjali.locator("main")).toContainText(/Section 144/);
  await expect(anjali.getByRole("button", { name: "Next" })).toBeDisabled();
  await anjali.getByLabel(/^Engagement type/).selectOption({ label: "Limited Review" });
  await anjali.getByRole("button", { name: "Next" }).click();
  await anjali.getByLabel(/^Engagement Partner/).selectOption({ label: "CA Anjali Gokhale" });
  await anjali.getByRole("button", { name: "Next" }).click();

  // Team: Aditya Sathe has an open conflict on Ather Energy, so he cannot be picked.
  const aditya = anjali.locator("li, label, tr, .person, div").filter({ hasText: /^AS\s*Aditya Sathe/ }).last();
  await expect(anjali.locator("main")).toContainText("Open conflict on Ather Energy Ltd");
  await expect(aditya).toContainText("Blocked");
  await expect(aditya.getByRole("checkbox")).toBeDisabled();
  await anjali.locator("main").filter({ hasText: "Sameer Patwardhan" }).getByRole("checkbox").first().check();
  await anjali.getByRole("button", { name: "Next" }).click();

  // EQCR: mandatory for a PIE; Next stays off until one is chosen.
  await expect(anjali.locator("main")).toContainText("Mandatory: this client is a public interest entity");
  await expect(anjali.getByRole("button", { name: "Next" })).toBeDisabled();
  await anjali.getByText("CA Rohit Bapat").click();
  await expect(anjali.getByRole("button", { name: "Next" })).toBeEnabled();
});
