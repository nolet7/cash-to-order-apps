import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("Knowledge: a search returns a cited published policy", async ({ page }) => {
  await signIn(page, "chris.service");
  await expectSignedIn(page);
  await page.getByLabel("Search terms").fill("delivery compensation approval");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByText("POL-DELIVERY-003@3.0")).toBeVisible();
});
