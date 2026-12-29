import { expect, type Page } from "@playwright/test";

export const PASSWORD = "dev-only-password";

/** Signs in through the application's own login form. Each application is a separate origin. */
export async function signIn(page: Page, username: string, password = PASSWORD) {
  await page.goto("/");
  await page.locator("label", { hasText: "Username" }).locator("input").fill(username);
  await page.locator("label", { hasText: "Password" }).locator("input").fill(password);
  const submit = page.getByRole("button", { name: "Sign in" });
  await expect(submit).toBeEnabled();
  await submit.click();
}

/** The sign-in form is gone once the session exists; a failed sign-in keeps it on screen. */
export async function expectSignedIn(page: Page) {
  await expect(page.getByRole("button", { name: "Sign in" })).toHaveCount(0, { timeout: 15_000 });
}
