import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("EDI: a sales representative opens the golden purchase order's raw X12", async ({ page }) => {
  await signIn(page, "sam.sales");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Transactions" }).click();
  await page.getByText("EDI-850-1001").first().click();
  await expect(page.getByText("Raw X12")).toBeVisible();
  await expect(page.getByText(/^ISA\*/).first()).toBeVisible();
});
