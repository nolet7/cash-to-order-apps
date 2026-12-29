import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("CRM: a customer service representative opens the golden case", async ({ page }) => {
  await signIn(page, "chris.service");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Cases" }).click();
  await page.getByText("CASE-7001").first().click();
  await expect(page.getByRole("heading", { name: /Case CASE-7001/ })).toBeVisible();
});
