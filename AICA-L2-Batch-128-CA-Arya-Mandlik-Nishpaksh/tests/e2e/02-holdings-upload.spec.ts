import { expect, test } from "@playwright/test";
import ExcelJS from "exceljs";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { personPage } from "./helpers";

/**
 * Demo script step 4: a staff member fills in the Excel template and uploads it; a holding in a
 * listed audit client is flagged straight away and reaches the Engagement Partner.
 * Kavya Iyer works on ENG-0151 (Indrayani Components, a subsidiary of Indrayani Motors), so a
 * holding in Indrayani Motors affects her whole client group (R6).
 */
test("Excel template upload → holding flagged → partner sees the conflict", async ({ browser }) => {
  const kavya = await personPage(browser, "Kavya Iyer");

  // Download the template the app offers, as a user would.
  await kavya.goto("/my/holdings");
  const [download] = await Promise.all([
    kavya.waitForEvent("download"),
    kavya.getByRole("link", { name: "Download Excel template" }).click(),
  ]);
  const wb = new ExcelJS.Workbook();
  await wb.xlsx.readFile(await download.path());
  const ws = wb.getWorksheet("Holdings")!;
  expect(ws.getRow(1).getCell(2).value).toBe("Company");

  // Fill one row: in Excel the ISIN column fills itself from the company; here we type it.
  ws.getCell("A2").value = "Spouse";
  ws.getCell("B2").value = "Indrayani Motors Limited";
  ws.getCell("C2").value = "INE0IM101013";
  ws.getCell("D2").value = 25;
  ws.getCell("E2").value = new Date();
  const dir = mkdtempSync(join(tmpdir(), "nishpaksh-e2e-"));
  const file = join(dir, "holdings.xlsx");
  writeFileSync(file, Buffer.from(await wb.xlsx.writeBuffer()));

  await kavya.getByLabel("Upload Excel").setInputFiles(file);
  await expect(kavya.getByRole("dialog", { name: "Upload result" })).toContainText("1 accepted row");
  await kavya.getByRole("button", { name: /Import 1 holding/ }).click();
  await expect(kavya.getByText("Matches audit client: Indrayani Motors Ltd")).toBeVisible();

  // CA Vikram Deshpande leads the Indrayani engagements and finds the new conflict waiting.
  const vikram = await personPage(browser, "CA Vikram Deshpande");
  await vikram.goto("/conflicts/awaiting-me");
  await expect(vikram.locator("main")).toContainText("Kavya Iyer");
  await expect(vikram.locator("main")).toContainText("Indrayani Motors Ltd");
});
