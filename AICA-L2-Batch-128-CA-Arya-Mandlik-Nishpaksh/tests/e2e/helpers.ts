import { expect, type Browser, type Page } from "@playwright/test";

/** Signs in with the "Sign in as" button on the sign-in screen (demo accounts only). */
export async function signInAs(page: Page, name: string) {
  await page.goto("/login");
  await page.getByRole("button", { name: `Sign in as ${name}`, exact: true }).click();
  await page.waitForURL((u) => !u.pathname.startsWith("/login"));
}

/** A fresh browser context signed in as one person, so several people can act in one test. */
export async function personPage(browser: Browser, name: string): Promise<Page> {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await signInAs(page, name);
  return page;
}

/** The page shows no error screen. */
export async function expectNoError(page: Page) {
  await expect(page.locator("body")).not.toContainText(/Application error|Internal Server Error|could not be found/i);
}
