import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("WMS: an operator sees inventory and fulfilment orders", async ({ page }) => {
  await signIn(page, "wendy.warehouse");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Inventory" }).click();
  await expect(page.locator("tbody tr").first()).toBeVisible();
  await page.getByRole("link", { name: "Fulfilment orders" }).click();
  await expect(page.locator("tbody tr").first()).toBeVisible();
});
