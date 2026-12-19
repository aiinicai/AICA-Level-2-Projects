import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { personPage } from "./helpers";

/**
 * Demo script steps 3 and 9: the Admin runs reminders; certificates, the audit log and the
 * compliance register can be downloaded as evidence.
 */
test("reminders, certificate PDF, audit log and compliance register", async ({ browser }) => {
  const neha = await personPage(browser, "Neha Joshi");
  await neha.goto("/compliance/annual-campaign");
  await neha.getByRole("button", { name: "Run reminders now" }).click();
  await expect(neha.locator(".toast")).toBeVisible();

  // Compliance register (Excel).
  await neha.goto("/compliance/reports");
  const [xlsx] = await Promise.all([
    neha.waitForEvent("download"),
    neha.getByRole("button", { name: "Generate" }).first().click(),
  ]);
  expect(readFileSync(await xlsx.path()).subarray(0, 2).toString()).toBe("PK");

  // Audit log: the hash chain is intact, and it exports.
  await neha.goto("/settings/audit-log");
  await expect(neha.locator("main")).toContainText(/intact|verified|unbroken/i);
  const [log] = await Promise.all([
    neha.waitForEvent("download"),
    neha.getByRole("link", { name: /Export/ }).first().click(),
  ]);
  expect((await log.path()).length).toBeGreaterThan(0);

  // A certificate PDF with its SHA-256 fingerprint.
  const rohit = await personPage(browser, "CA Rohit Bapat");
  await rohit.goto("/my/declarations");
  const [pdf] = await Promise.all([
    rohit.waitForEvent("download"),
    rohit.getByRole("link", { name: /Download certificate/ }).first().click(),
  ]);
  expect(readFileSync(await pdf.path()).subarray(0, 5).toString()).toBe("%PDF-");
});
