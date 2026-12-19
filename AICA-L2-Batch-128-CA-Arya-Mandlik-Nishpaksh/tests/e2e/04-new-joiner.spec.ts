import { expect, test } from "@playwright/test";
import { personPage } from "./helpers";

const ISHA = "isha.bhide@sahyadri-e2e.onmicrosoft.com";

/**
 * Journey 4 (demo script step 3): a new person is added in Microsoft 365 (Entra ID); the Admin
 * presses "Sync from Microsoft 365 now"; Nishpaksh adds them as a new joiner with a declaration due
 * in 7 days (R28) and emails a welcome. Microsoft is replaced by tests/e2e/mock-graph.mjs.
 */
test("new Microsoft 365 user → sync → new joiner with welcome email", async ({ browser, request }) => {
  const neha = await personPage(browser, "Neha Joshi");

  // Emails go out from the firm's compliance mailbox (set once, in Settings → General).
  await neha.goto("/settings/general");
  await neha.getByLabel("Compliance mailbox").fill("independence@sahyadri-e2e.onmicrosoft.com");
  await neha.getByRole("button", { name: "Save changes" }).first().click();
  await expect(neha.getByRole("status").filter({ hasText: "Settings saved" })).toBeVisible();

  await neha.goto("/users");
  await neha.getByRole("button", { name: "Sync from Microsoft 365 now" }).click();
  await expect(neha.locator(".toast").filter({ hasText: /1 Microsoft 365 account checked/ })).toBeVisible();

  // The new joiner is listed, and their declaration is part of the campaign.
  await neha.goto("/users");
  await expect(neha.locator("main")).toContainText("Isha Bhide");
  await neha.goto("/compliance/annual-campaign");
  await expect(neha.locator("main")).toContainText("Isha Bhide");

  // The welcome email is in the Email Log and was handed to Microsoft Graph for Isha.
  await neha.goto("/settings/email-log");
  await expect(neha.locator("main")).toContainText(/Welcome to Sahyadri Ledger/);
  const welcomed = async () => {
    const sent = (await (await request.get("http://127.0.0.1:4010/__sent")).json()) as { subject: string; toRecipients: { emailAddress: { address: string } }[] }[];
    return sent.some((m) => /^Welcome/.test(m.subject) && m.toRecipients.some((r) => r.emailAddress.address === ISHA));
  };
  // The sync sends the first emails in the queue at once; the schedule sends the rest every
  // minute. Here the Admin presses "Run now" for email sending until the queue is empty.
  for (let i = 0; i < 4 && !(await welcomed()); i++) {
    await neha.goto("/settings/general");
    await neha.getByRole("row", { name: /Email sending/ }).getByRole("button", { name: "Run now" }).click();
    await expect(neha.locator(".toast")).toBeVisible();
  }
  expect(await welcomed()).toBe(true);
});
