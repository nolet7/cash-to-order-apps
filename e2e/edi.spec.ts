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

test("EDI: the administrator sees the credential panel and the audit trail", async ({ page }) => {
  await signIn(page, "ada.admin");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "Machine access credentials" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Audit trail" })).toBeVisible();
});
