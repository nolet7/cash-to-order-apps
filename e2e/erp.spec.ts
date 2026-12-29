import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("ERP: a wrong password is refused on the login form", async ({ page }) => {
  await signIn(page, "sam.sales", "not-the-password");
  await expect(page.getByRole("alert")).toContainText("Invalid username or password");
});

test("ERP: a sales representative sees orders and opens one", async ({ page }) => {
  await signIn(page, "sam.sales");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Sales orders" }).click();
  const rows = page.locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  await rows.first().click();
  await expect(page).toHaveURL(/\/orders\/ORD-/);
});
