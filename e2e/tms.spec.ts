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
