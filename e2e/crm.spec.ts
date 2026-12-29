import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("CRM: a customer service representative opens the golden case", async ({ page }) => {
  await signIn(page, "chris.service");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Cases" }).click();
  await page.getByText("CASE-7001").first().click();
  await expect(page.getByRole("heading", { name: /Case CASE-7001/ })).toBeVisible();
});

test("CRM: a commercial manager opens an opportunity and moves it to won", async ({ page }) => {
  await signIn(page, "mia.manager");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Pipeline and accounts" }).click();
  const name = `E2E deal ${Date.now()}`;
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Amount").fill("1500.00");
  await page.getByRole("button", { name: "Open opportunity" }).click();
  await expect(page.getByText(/Opportunity OPP-[0-9A-F]+ opened/)).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: name });
  await row.getByRole("combobox").selectOption("won");
  await expect(page.getByText(/is now won/)).toBeVisible();
});

test("CRM: the administrator sees the credential panel and the audit trail", async ({ page }) => {
  await signIn(page, "ada.admin");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "Machine access credentials" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Audit trail" })).toBeVisible();
});
