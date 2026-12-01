import { expect, test, type Page } from "@playwright/test";
import { cleanupLiveE2eData, configuredValue } from "./liveE2eUtils";

const ownerEmail = configuredValue("PLATFORM_OWNER_EMAIL");
const ownerPassword = configuredValue("PLATFORM_OWNER_PASSWORD");
const runHttpE2e = process.env.OPTIFREIGHT_RUN_HTTP_E2E === "1";

async function registerAccount(
  page: Page,
  options: {
    name: string;
    email: string;
    phone: string;
    password: string;
    companyName: string;
  },
) {
  await page.goto("/register");
  await page.getByLabel("Your name").fill(options.name);
  await page.getByLabel("Email").fill(options.email);
  await page.getByLabel("Phone number").fill(options.phone);
  await page.getByLabel("Password").fill(options.password);
  await page.getByLabel("Account type").selectOption("organization_owner");
  await page.getByLabel("Organization name").fill(options.companyName);
  await page.getByRole("button", { name: "Send verification code" }).click();
  await expect(page.getByLabel("6-digit OTP")).toBeVisible();
  const otp = await page.locator(".auth-card .banner--demo strong").textContent();
  expect(otp).toMatch(/^\d{6}$/);
  await page.getByLabel("6-digit OTP").fill(otp ?? "");
  await page.getByRole("button", { name: "Verify and create account" }).click();
}

test.describe("live PostgreSQL role portals", () => {
  test.skip(!runHttpE2e, "Set OPTIFREIGHT_RUN_HTTP_E2E=1 with the PostgreSQL-backed API running.");
  test.skip(!ownerEmail || !ownerPassword, "Configure the server-backed Owner email and password in .env.");

  test("Owner approves a company registration and the company profile remains gated without an active subscription", async ({ browser }) => {
    const stamp = Date.now().toString();
    const prefix = `live-role-e2e-${stamp}`;
    const companyName = `Live Role E2E ${stamp}`;
    const companyEmail = `${prefix}-company@example.com`;
    const accountPassword = "Live-role-e2e-test-password";
    const phones = [`+9198${stamp.slice(-8)}`];
    const cleanup = {
      kind: "roles" as const,
      prefix,
      companyName,
      companyEmail,
      emails: [companyEmail],
      phones,
    };
    const ownerPage = await browser.newPage();
    const companyPage = await browser.newPage();

    try {
      await ownerPage.goto("/login");
      const ownerIdentifier = ownerPage.getByLabel("Name, phone number or email");
      const ownerPasswordField = ownerPage.getByLabel("Password");
      await ownerIdentifier.fill(ownerEmail);
      await ownerPasswordField.fill(ownerPassword);
      const ownerLogin = ownerPage.waitForResponse((response) =>
        response.url().endsWith("/api/auth/login") && response.request().method() === "POST",
      );
      await ownerPage.getByRole("button", { name: "Sign in" }).click();
      await Promise.all([ownerIdentifier.fill(""), ownerPasswordField.fill("")]);
      expect((await ownerLogin).ok()).toBeTruthy();
      await expect(ownerPage.getByRole("heading", { name: "Platform Owner dashboard" })).toBeVisible();
      await ownerPage.goto("/owner/companies");

      await registerAccount(companyPage, {
        name: `E2E Company ${stamp}`,
        email: companyEmail,
        phone: phones[0],
        password: accountPassword,
        companyName,
      });
      await expect(companyPage.getByRole("heading", { name: "Company Portal" })).toBeVisible();

      await ownerPage.reload();
      const companyReview = ownerPage.locator(".owner-directory__card")
        .filter({ has: ownerPage.getByRole("heading", { name: companyName }) });
      await expect(companyReview).toBeVisible();
      await companyReview.getByRole("button", { name: "APPROVE" }).click();
      await expect(companyReview.getByText("pending profile review")).toBeVisible();

      await companyPage.goto("/organization");
      await expect(companyPage.getByLabel("Legal company name")).toBeVisible();
      await companyPage.getByLabel("Legal company name").fill(companyName);
      await companyPage.getByLabel("Registered address").fill("100 Example Road, Test City");
      await companyPage.getByLabel("Contact email").fill(companyEmail);
      await companyPage.getByLabel("Contact phone").fill(phones[0]);
      await companyPage.getByRole("button", { name: "Submit for approval" }).click();
      await expect(companyPage.getByRole("status")).toContainText("submitted for platform review");

      await ownerPage.reload();
      const approvedCompany = ownerPage.locator(".owner-directory__card")
        .filter({ has: ownerPage.getByRole("heading", { name: companyName }) });
      await expect(approvedCompany.getByRole("button", { name: "APPROVE" })).toHaveCount(0);
      await expect(approvedCompany.getByRole("button", { name: "DENY" })).toHaveCount(0);
      await expect(approvedCompany.getByText("pending profile review")).toBeVisible();
    } finally {
      await Promise.all([ownerPage.close(), companyPage.close()]);
      cleanupLiveE2eData(cleanup);
    }
  });
});
