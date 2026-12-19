import { expect, test } from "@playwright/test";
import { personPage } from "./helpers";

/** The top-bar search finds what each person may see and opens it (added in Phase 6). */
test("global search opens clients, engagements and people", async ({ browser }) => {
  const neha = await personPage(browser, "Neha Joshi");
  const box = neha.getByRole("combobox", { name: "Global search" });
  await box.fill("ather");
  const list = neha.getByRole("listbox", { name: "Search results" });
  await expect(list).toContainText("Ather Energy Ltd");
  await expect(list).toContainText("ENG-0142");
  await list.getByRole("option", { name: /^Ather Energy Ltd/ }).first().click();
  await expect(neha).toHaveURL(/\/clients\//);

  await box.fill("kavya");
  await expect(list.getByRole("option", { name: /Kavya Iyer/ })).toBeVisible();
  await box.press("Enter");
  await expect(neha).toHaveURL(/\/users\?q=Kavya/);
  await expect(neha.locator("main")).toContainText("kavya.iyer@sahyadriledger.example");

  // Staff see only their own engagements, which open in the Audit Workspace.
  const aditya = await personPage(browser, "Aditya Sathe");
  const sbox = aditya.getByRole("combobox", { name: "Global search" });
  await sbox.fill("ENG-01");
  const slist = aditya.getByRole("listbox", { name: "Search results" });
  await expect(slist).toContainText("ENG-0142");
  await expect(slist).not.toContainText("ENG-0161");
  await expect(slist).not.toContainText("Kavya");
  await slist.getByRole("option", { name: /ENG-0142/ }).click();
  await expect(aditya).toHaveURL(/\/audit-workspace\/ENG-0142/);
});
