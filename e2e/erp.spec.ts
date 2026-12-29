import { expect, test } from "@playwright/test";
import { expectSignedIn, signIn } from "./helpers";

test("ERP: a wrong password is refused on the login form", async ({ page }) => {
  await signIn(page, "sam.sales", "not-the-password");
  await expect(page.getByRole("alert")).toContainText("Invalid username or password");
});

test("ERP: a sales representative sees orders and opens one", async ({ page }) => {
  await signIn(page, "sam.sales");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Sales orders" }).click();
  const rows = page.locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  await rows.first().click();
  await expect(page).toHaveURL(/\/orders\/ORD-/);
});

test("ERP: a sales representative drafts a quotation from the browser", async ({ page }) => {
  await signIn(page, "sam.sales");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Quotes & fulfilment" }).click();
  await page.getByRole("button", { name: "Draft quotation" }).click();
  await expect(page.getByText(/Quotation QUO-\d+ drafted/)).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "QUO-" }).first()).toBeVisible();
});

test("ERP: a refund requested by one person is approved only by another, in separate sessions", async ({ browser }) => {
  const requester = await browser.newContext();
  const approver = await browser.newContext();
  try {
    const requesterPage = await requester.newPage();
    await signIn(requesterPage, "fran.finance");
    await expectSignedIn(requesterPage);
    await requesterPage.getByRole("link", { name: "Finance" }).click({ timeout: 10_000 });
    await requesterPage.getByLabel("Amount (USD)").fill("10.00");
    await requesterPage.getByRole("button", { name: "Record payment" }).click({ timeout: 10_000 });
    await expect(requesterPage.getByText("Payment recorded against the invoice.")).toBeVisible();
    await requesterPage.getByLabel("Amount", { exact: true }).fill("5.00");
    await requesterPage.getByLabel("Reason").fill("Browser test refund request");
    await requesterPage.getByRole("button", { name: "Request refund" }).click({ timeout: 10_000 });
    await expect(requesterPage.getByText("Refund requested. A different person must approve it.")).toBeVisible();

    const approverPage = await approver.newPage();
    await signIn(approverPage, "ava.approver");
    await expectSignedIn(approverPage);
    await approverPage.getByRole("link", { name: "Finance" }).click({ timeout: 10_000 });
    const row = approverPage.locator("tbody tr").filter({ hasText: "requested" }).first();
    await row.getByRole("button", { name: "Approve" }).click({ timeout: 10_000 });
    await expect(approverPage.getByText(/RFD-\d+ approved/)).toBeVisible();
  } finally {
    await requester.close();
    await approver.close();
  }
});

test("ERP: the administrator sees the audit trail and the credential panel", async ({ page }) => {
  await signIn(page, "ada.admin");
  await expectSignedIn(page);
  await page.getByRole("link", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "Machine access credentials" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Audit trail" })).toBeVisible();
});
