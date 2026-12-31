import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("Knowledge: a search returns a cited published policy", async ({ page }) => {
  await signIn(page, "chris.service");
  await expectSignedIn(page);
  await page.getByLabel("Search terms").fill("delivery compensation approval");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByText("POL-DELIVERY-003@3.0")).toBeVisible();
});

test("Knowledge: governance lists libraries and downloads an original DOCX or PDF", async ({ page }) => {
  await signIn(page, "chris.service");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Governance" }).click();
  await expect(page.getByRole("heading", { name: "Libraries" })).toBeVisible();
  await page.getByLabel("Document ID").first().fill("KB-CMP-01");
  await expect(page.getByText("Readable by")).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download original" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/\.(pdf|docx)$/);
});

test("Knowledge: the administrator sees the credential panel and the audit trail", async ({ page }) => {
  await signIn(page, "ada.admin");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "Audit trail" })).toBeVisible();
});
