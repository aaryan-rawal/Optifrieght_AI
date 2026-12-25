import { expect, test, type Page } from "@playwright/test";
import type { User, UserRole } from "../src/api/types";

async function openAsDemoRole(page: Page, role: UserRole, id: string) {
  const user: User = {
    id,
    email: `${id}@example.com`,
    name: `E2E ${id}`,
    role,
    tier: "basic",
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
  test("public signup offers the four requested roles and registers Company Admin to an approved company", async ({ page }) => {
    await page.goto("/register");
    const accountType = page.getByLabel("Account type");
    await expect(accountType.locator("option")).toHaveText(["Client", "Company", "Company Admin", "Driver"]);
    await accountType.selectOption("organization_admin");
    await page.getByLabel("Your name").fill("E2E Signup Admin");
    await page.getByLabel("Email").fill(`e2e-signup-admin-${Date.now()}@example.com`);
    await page.getByLabel("Phone number").fill(`+9198${String(Date.now()).slice(-8)}`);
    await page.getByLabel("Password").fill("role-registration-test-password");
    await page.getByLabel("Approved company").selectOption("demo-company");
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

  test("company owner adds a driver to its fleet roster", async ({ page }) => {
    await openAsDemoRole(page, "organization_owner", "e2e-company-owner");
    await expect(page.getByRole("heading", { name: "Company Portal" })).toBeVisible();
    await page.locator('.portal-home__grid a[href="/fleet"]').click();
    await expect(page.getByRole("heading", { name: "E2E Freight Company" })).toBeVisible();
    await page.getByLabel("Driver name").fill("E2E Fleet Driver");
    await page.getByLabel("Driver email").fill("fleet-driver@example.com");
    await page.getByRole("button", { name: "Add driver" }).click();
    await expect(page.locator("strong", { hasText: "E2E Fleet Driver" })).toBeVisible();
  });

  test("client creates a cargo listing", async ({ page }) => {
    await openAsDemoRole(page, "client", "e2e-client");
    await expect(page.getByRole("heading", { name: "Client Portal" })).toBeVisible();
    await page.locator('.portal-home__grid a[href="/client/jobs"]').click();
    await expect(page.getByRole("heading", { name: "Client Cargo Portal" })).toBeVisible();

    await page.getByLabel("Load description").fill("E2E client cargo");
    await page.getByLabel("Cargo category").selectOption({ index: 1 });
    await page.getByLabel("Weight (kg)").fill("100");
    await page.getByLabel("Pickup", { exact: true }).selectOption("custom");
    await page.getByLabel("Drop", { exact: true }).selectOption("custom");
    await page.getByLabel("Name", { exact: true }).nth(0).fill("Pickup Test");
    await page.getByLabel("Latitude", { exact: true }).nth(0).fill("28.6139");
    await page.getByLabel("Longitude", { exact: true }).nth(0).fill("77.2090");
    await page.getByLabel("Name", { exact: true }).nth(1).fill("Drop Test");
    await page.getByLabel("Latitude", { exact: true }).nth(1).fill("19.0760");
    await page.getByLabel("Longitude", { exact: true }).nth(1).fill("72.8777");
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
    await page.locator('.portal-home__grid a[href="/staff/verify"]').click();
    await expect(page.getByRole("heading", { name: "Delivery verification" })).toBeVisible();
    await page.getByRole("button", { name: "Verify" }).click();
    await expect(page.getByText("verified", { exact: true })).toBeVisible();
  });

  test("driver submits delivery-proof metadata for review", async ({ page }) => {
    await openAsDemoRole(page, "driver", "e2e-driver");
    await expect(page.getByRole("heading", { name: "Driver Portal" })).toBeVisible();
    await page.locator('.portal-home__grid a[href="/deliveries"]').click();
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
