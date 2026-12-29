import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("Analytics: a finance analyst sees dashboard figures from stored data", async ({ page }) => {
  await signIn(page, "fran.finance");
  await expectSignedIn(page);
  await expect(page.getByText("Shipments in history")).toBeVisible();
  await expect(page.getByText("Model performance against baseline")).toBeVisible();
});

test("Analytics: the administrator sees the credential panel and the audit trail", async ({ page }) => {
  await signIn(page, "ada.admin");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "Machine access credentials" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Audit trail" })).toBeVisible();
});
