import { expect, test } from "@playwright/test";
import { expectNoError, personPage } from "./helpers";

/**
 * Journey 1 (demo script steps 4–6): a staff member's holding in a listed audit client is
 * flagged, the Audit Workspace refuses entry, the Engagement Partner asks a question, the staff
 * member replies, the partner approves with safeguards and the workspace opens.
 * Story from the demo firm: Aditya Sathe holds Ather Energy shares; CA Anjali Gokhale leads ENG-0142.
 */
test("staff conflict → partner approval → workspace access", async ({ browser }) => {
  const aditya = await personPage(browser, "Aditya Sathe");
  const anjali = await personPage(browser, "CA Anjali Gokhale");

  // The holding is flagged against the audit client.
  await aditya.goto("/my/holdings");
  await expect(aditya.getByText("Matches audit client: Ather Energy Ltd")).toBeVisible();

  // Blocked from the workspace, with the reason.
  await aditya.goto("/audit-workspace/ENG-0142");
  await expect(aditya.getByText("You can't open ENG-0142 yet")).toBeVisible();
  await expect(aditya.getByText(/conflict under review/)).toBeVisible();

  // The Engagement Partner finds it in "Conflicts awaiting me" and asks a question.
  await anjali.goto("/conflicts/awaiting-me");
  await anjali.getByRole("link", { name: /Aditya Sathe/ }).first().click();
  await expect(anjali.getByRole("heading", { name: /Aditya Sathe · Ather Energy Ltd/ })).toBeVisible();
  const conflictUrl = anjali.url();
  await anjali.getByRole("button", { name: /Request clarification/ }).click();
  await anjali.getByPlaceholder(/What do you need Aditya to confirm/).fill("When did you buy the Ather shares, and do you plan to sell them?");
  await anjali.getByRole("button", { name: "Send question" }).click();
  await expect(anjali.getByRole("status").filter({ hasText: "Question sent to Aditya Sathe." })).toBeVisible();
  await expect(anjali.getByText("Clarification requested").first()).toBeVisible();

  // Aditya sees the question and replies.
  await aditya.goto(conflictUrl);
  await expectNoError(aditya);
  await aditya.getByPlaceholder("Answer the reviewer's question.").fill("Bought on 6 Dec through my demat account; I will sell them within 30 days.");
  await aditya.getByRole("button", { name: "Send reply" }).click();
  await expect(aditya.getByRole("status").filter({ hasText: "Reply sent." })).toBeVisible();

  // The partner approves with safeguards.
  await anjali.goto(conflictUrl);
  await expect(anjali.getByText(/Bought on 6 Dec/).first()).toBeVisible();
  await anjali.getByRole("button", { name: /Approve with safeguards\s*Allow work/ }).click();
  await anjali.getByLabel(/Recusal from specific audit area/).check();
  await anjali.getByLabel("Audit area for recusal").fill("Revenue and receivables");
  await anjali.getByPlaceholder(/Why do these safeguards reduce the threat/).fill("Small holding, recusal from revenue and divestment within 30 days remove the self-interest threat.");
  await anjali.getByRole("button", { name: "Approve with safeguards", exact: true }).click();
  await expect(anjali.getByRole("status").filter({ hasText: /Approved with 2 safeguards/ })).toBeVisible();

  // Buying the shares changed Aditya's holdings after he declared, so (R8) he re-confirms his
  // engagement declaration before the workspace opens.
  await aditya.goto("/audit-workspace/ENG-0142");
  await expect(aditya.getByText(/must be re-confirmed/)).toBeVisible();
  await aditya.getByRole("link", { name: "Re-confirm now" }).click();
  await expect(aditya.getByRole("heading", { name: /Engagement declaration/ }).first()).toBeVisible();
  await expect(aditya.getByText(/Holdings changed since you last declared/)).toBeVisible();
  await aditya.getByLabel(/I affirm that the answers/).check();
  await aditya.getByRole("button", { name: "Update & resubmit" }).click();
  await expect(aditya.getByRole("status").filter({ hasText: /Declaration submitted/ })).toBeVisible();

  // The workspace now opens.
  await aditya.goto("/audit-workspace/ENG-0142");
  await expectNoError(aditya);
  await expect(aditya.getByText("You can't open ENG-0142 yet")).toHaveCount(0);
  await expect(aditya.locator("main")).toContainText(/ENG-0142/);
});
