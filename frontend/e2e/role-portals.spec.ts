import { expect, test, type Page } from "@playwright/test";
import type { User, UserRole } from "../src/api/types";

async function openAsDemoRole(page: Page, role: UserRole, id: string, approval?: User["approval_status"]) {
  const user: User = {
    id,
    email: `${id}@example.com`,
    name: `E2E ${id}`,
    role,
    tier: "basic",
    approval_status: approval,
    organization_id: "e2e-company",
    organization_name: "E2E Freight Company",
  };

  await page.goto("/landing");
  await page.evaluate((sessionUser) => {
    window.localStorage.setItem("of_users", JSON.stringify([{ ...sessionUser, password_hash: "test-only" }]));
    window.sessionStorage.setItem("of_session", JSON.stringify({
      token: `demo-${sessionUser.id}`,
      user: sessionUser,
    }));
  }, user);
  await page.goto("/");
}

test.describe("role portal browser workflows in demonstration mode", () => {
  test("signup offers four roles and registers a Company Admin with a simulated SMS challenge", async ({ page }) => {
    await page.goto("/register");
    const accountType = page.getByLabel("Account type");
    await expect(accountType.locator("option")).toHaveText(["Client", "Company", "Company Admin", "Driver"]);
    await accountType.selectOption("organization_admin");
    await page.getByLabel("Your name").fill("E2E Signup Admin");
    await page.getByLabel("Email").fill(`e2e-signup-admin-${Date.now()}@example.com`);
    await page.getByLabel("Phone number").fill(`+9198${String(Date.now()).slice(-8)}`);
    await page.getByLabel("Password").fill("role-registration-test-password");
    await page.getByLabel("Approved company").selectOption("demo-company");
    await page.getByLabel("Aadhaar").fill("000000000000");
    await page.getByLabel("PAN", { exact: true }).fill("ABCDE1234F");
    await page.getByRole("checkbox", { name: /I understand/ }).check();
    await page.getByRole("button", { name: "Send verification code" }).click();
    await expect(page.getByRole("alert")).toContainText("Phone verification requires the server-backed SMS service.");
    await page.evaluate(async () => {
      const modulePath = "/src/api/client.ts";
      const { api } = await import(modulePath);
      if (api.mode !== "mock") throw new Error("Expected demo mode");
      let account: { id: string; name: string; email: string; role: string; organization_id: string } | undefined;
      api.registerStart = async (input: Record<string, string>) => {
        if (input.account_type !== "organization_admin" || input.organization_id !== "demo-company" || !input.identity_use_confirmed) throw new Error("Invalid admin request");
        account = { id: "signup-admin", name: input.name, email: input.email, role: input.account_type, organization_id: input.organization_id };
        return { challenge_id: "test-admin", expires_in_seconds: 300, resend_after_seconds: 60, delivery_status: "pending" };
      };
      api.verifyRegistration = async (input: { challenge_id: string; otp: string }) => {
        if (!account || input.challenge_id !== "test-admin" || input.otp !== "123456") throw new Error("Invalid test challenge");
        return { token: "demo-signup-admin", user: { ...account, tier: "basic" } };
      };
    });
    await page.getByRole("button", { name: "Send verification code" }).click();
    await page.getByLabel("6-digit OTP").fill("123456");
    await page.getByRole("button", { name: "Verify and create account" }).click();
    await expect(page.getByRole("heading", { name: "Company Admin Portal" })).toBeVisible();
  });

  test("platform owner sees only owner navigation and the server-mode boundary", async ({ page }) => {
    await openAsDemoRole(page, "platform_owner", "e2e-platform-owner");
    await expect(page.getByRole("heading", { name: "Platform Owner dashboard" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Dashboard" })).toHaveAttribute("href", "/owner/dashboard");
    await expect(page.getByRole("link", { name: "Companies" })).toHaveAttribute("href", "/owner/companies");
    await expect(page.getByRole("link", { name: "Clients" })).toHaveAttribute("href", "/owner/clients");
    await expect(page.getByRole("link", { name: "Subscriptions" })).toHaveAttribute("href", "/owner/subscriptions");
    await expect(page.getByText(/Platform Owner dashboards require the authenticated server API/)).toBeVisible();
    await expect(page.getByRole("link", { name: "Driver Portal" })).toHaveCount(0);
  });

  test("legacy cargo owner adds a driver to its fleet roster", async ({ page }) => {
    await openAsDemoRole(page, "cargo_owner", "e2e-company-owner");
    await expect(page.getByRole("heading", { name: "Company Portal" })).toBeVisible();
    await page.locator('.portal-home__grid a[href="/fleet"]').click();
    await expect(page.getByRole("heading", { name: "E2E Freight Company" })).toBeVisible();
    await page.getByLabel("Driver name").fill("E2E Fleet Driver");
    await page.getByLabel("Driver email").fill("fleet-driver@example.com");
    await page.getByLabel("Driving licence number").fill("TEST-DL-001");
    await page.getByRole("button", { name: "Add driver" }).click();
    await expect(page.locator("strong", { hasText: "E2E Fleet Driver" })).toBeVisible();
  });

  for (const status of ["pending", "denied"] as const) {
    test(`a ${status} client cannot enter the portal or create cargo`, async ({ page }) => {
      await openAsDemoRole(page, "client", "restricted-client", status);
      const heading = status === "pending" ? "Registration awaiting approval" : "Registration denied";
      await expect(page.getByRole("heading", { name: heading })).toBeVisible();
      await page.goto("/client/jobs");
      await expect(page.getByRole("heading", { name: heading })).toBeVisible();
      await expect(page.getByLabel("Load description")).toHaveCount(0);
    });
  }
  test("client creates a cargo listing", async ({ page }) => {
    await openAsDemoRole(page, "client", "e2e-client", "approved");
    await expect(page.getByRole("heading", { name: "Client Portal" })).toBeVisible();
    await page.locator('.portal-home__grid a[href="/client/jobs"]').click();
    await expect(page.getByRole("heading", { name: "Client Cargo Portal" })).toBeVisible();

    await page.getByLabel("Load description").fill("E2E client cargo");
    await page.getByLabel("Cargo category").selectOption({ index: 1 });
    await page.getByLabel("Weight (kg)").fill("100");
    await page.getByLabel("Pickup", { exact: true }).selectOption("custom");
    await page.getByLabel("Drop", { exact: true }).selectOption("custom");
    await page.getByLabel("Complete pickup address").fill("12 Example Road, Connaught Place, New Delhi, Delhi 110001");
    await page.getByLabel("Complete delivery address").fill("25 Sample Street, Fort, Mumbai, Maharashtra 400001");
    await page.getByRole("button", { name: "Add listing" }).click();
    await expect(page.getByRole("status")).toContainText("Listing saved");
    await expect(page.getByText("E2E client cargo")).toBeVisible();
  });

  test("company administrator verifies a delivery-proof record", async ({ page }) => {
    await openAsDemoRole(page, "organization_admin", "e2e-company-admin");
    await page.evaluate(() => {
      window.localStorage.setItem("of_delivery_proofs", JSON.stringify([{
        id: "e2e-proof",
        shipment_id: "e2e-shipment",
        note: "Delivered",
        file_name: "proof.png",
        submitted_by: "E2E Driver",
        submitted_at: new Date().toISOString(),
        status: "pending",
        review_note: null,
        reviewed_at: null,
      }]));
    });
    await expect(page.getByRole("heading", { name: "Company Admin Portal" })).toBeVisible();
    await page.getByRole("link", { name: "Delivery proof review", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Delivery verification" })).toBeVisible();
    await page.getByRole("button", { name: "Verify" }).click();
    await expect(page.getByText("verified", { exact: true })).toBeVisible();
  });

  test("driver submits delivery-proof metadata for review", async ({ page }) => {
    await openAsDemoRole(page, "driver", "e2e-driver");
    await expect(page.getByRole("heading", { name: "Driver Portal" })).toBeVisible();
    await page.getByRole("link", { name: "Delivery proof", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Delivery proof" })).toBeVisible();
    await page.getByLabel("Assigned shipment ID").fill("e2e-shipment");
    await page.getByLabel("Delivery note").fill("Delivered in good condition");
    await page.getByLabel("Proof image or PDF").setInputFiles({
      name: "delivery-proof.png",
      mimeType: "image/png",
      buffer: Buffer.from("demo proof metadata"),
    });
    await page.getByRole("button", { name: "Submit for verification" }).click();
    await expect(page.getByText("delivery-proof.png")).toBeVisible();
    await expect(page.getByText("e2e-shipment")).toBeVisible();
  });
});
