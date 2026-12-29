import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("TMS: a planner opens a delayed shipment and sees its timeline", async ({ page }) => {
  await signIn(page, "taylor.planner");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Shipments" }).click();
  await page.getByText("SHP-45001").first().click();
  await expect(page.getByRole("heading", { name: "Shipment SHP-45001" })).toBeVisible();
  await expect(page.getByText("Carrier mechanical issue").first()).toBeVisible();
});

test("TMS: the shipment workbench shows tracking history labelled as synthetic", async ({ page }) => {
  await signIn(page, "taylor.planner");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Shipments" }).click();
  const shipmentId = (await page.locator("td", { hasText: /^SHP-/ }).first().textContent())?.trim() ?? "";
  expect(shipmentId).not.toBe("");
  await page.getByRole("link", { name: "Transport operations" }).click();
  await page.getByLabel("Shipment ID").fill(shipmentId);
  await page.getByRole("button", { name: "Open shipment" }).click();
  await expect(page.getByText(/Synthetic tracking data for demonstration/)).toBeVisible();
  await expect(page.getByText("Exception history").first()).toBeVisible();
});

test("TMS: freight cost by carrier is shown for the planner", async ({ page }) => {
  await signIn(page, "taylor.planner");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Transport operations" }).click();
  await expect(page.getByText("Freight cost by carrier")).toBeVisible();
});
