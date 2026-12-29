import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("Analytics: a finance analyst sees dashboard figures from stored data", async ({ page }) => {
  await signIn(page, "fran.finance");
  await expectSignedIn(page);
  await expect(page.getByText("Shipments in history")).toBeVisible();
  await expect(page.getByText("Model performance against baseline")).toBeVisible();
});
