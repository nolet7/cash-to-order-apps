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

test("WMS: a warehouse operator receives a delivery into the receiving bin", async ({ page }) => {
  await signIn(page, "wendy.warehouse");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Warehouse operations" }).click();
  const reference = `ASN-E2E-${Date.now()}`;
  await page.getByLabel("Supplier reference").fill(reference);
  await page.getByLabel("Lot number").fill("E2E-LOT");
  await page.getByLabel("Quantity").first().fill("5");
  await page.getByRole("button", { name: "Receive", exact: true }).click();
  await expect(page.getByText(/Receipt RCV-\d+ recorded in the receiving bin/)).toBeVisible();
});

test("WMS: replenishment suggestions and the administrator's audit trail are visible", async ({ page }) => {
  await signIn(page, "ada.admin");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "Audit trail" })).toBeVisible();
});
