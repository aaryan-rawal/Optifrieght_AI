import { expect, test } from "@playwright/test";

test("demo signup requires SMS and an existing company owner reaches the dashboard", async ({ page }) => {
  const email = `owner${Date.now()}@example.com`;

  await page.goto("/register");
  await page.getByLabel("Your name").fill("Test Owner");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Phone number").fill("+919876543210");
  await page.getByLabel("Password").fill("long-enough-password");
  await page.getByRole("combobox", { name: "Account type" }).selectOption("organization_owner");
  await page.getByLabel("Organization name").fill("Demonstration Freight Company");
  await page.getByRole("button", { name: "Send verification code" }).click();
  await expect(page.getByRole("alert")).toContainText("Phone verification requires the server-backed SMS service.");
  await expect(page.getByLabel("6-digit OTP")).toHaveCount(0);
  await page.evaluate((email) => {
    const user = { id: "test-owner", name: "Test Owner", email, role: "organization_owner", tier: "basic", organization_id: "demo-company" };
    localStorage.setItem("of_users", JSON.stringify([{ ...user, password_hash: "test-only" }]));
    sessionStorage.setItem("of_session", JSON.stringify({ token: "demo-test-owner", user }));
  }, email);
  await page.goto("/");
  await expect(page).toHaveURL(/\/company\/owner\/dashboard$/);
});
test("legacy cargo owner searches, accepts a job and opens the shipment", async ({ page }) => {
  await page.goto("/landing");
  await page.evaluate(() => {
    const user = { id: "cargo-owner", name: "Demo Freight", email: "cargo@example.test", role: "cargo_owner", tier: "basic", organization_id: "demo-company" };
    localStorage.setItem("of_users", JSON.stringify([{ ...user, password_hash: "test-only" }]));
    sessionStorage.setItem("of_session", JSON.stringify({ token: "demo-cargo-owner", user }));
  });
  await page.goto("/");
  await page.locator('.portal-home__grid a[href="/workspace"]').click();
  await expect(page.getByRole("heading", { name: "Find cargo for your onward trip" })).toBeVisible();

  const toggle = page.getByRole("checkbox", { name: /off-route pickups and drops/i });
  await expect(toggle).not.toBeChecked();

  await page.getByRole("button", { name: "Find cargo" }).click();
  const eligibleTab = page.getByRole("tab", { name: /Eligible/ });
  await expect(eligibleTab).toBeVisible();
  const withoutOffRoute = await eligibleTab.textContent();

  await toggle.check();
  await page.getByRole("button", { name: "Search again" }).click();
  await expect(eligibleTab).not.toHaveText(withoutOffRoute ?? "");

  await page.getByRole("link", { name: "Details" }).first().click();
  await page.getByRole("button", { name: "Accept this job" }).click();
  await page.getByRole("button", { name: "Yes, accept" }).click();

  await expect(page.getByRole("link", { name: "Open in Google Maps" })).toHaveAttribute("href", /google\.com\/maps\/dir/);
  await page.getByRole("button", { name: /Move to:/ }).click();
  await expect(page.getByText("Heading to pickup").first()).toBeVisible();

  await page.getByRole("button", { name: /Sign out/ }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("public landing page links to auth and remains usable on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/landing");

  await expect(page.getByRole("heading", { name: /make the miles you already drive/i })).toBeVisible();
  await expect(page.getByRole("link", { name: "Get started" })).toHaveAttribute("href", "/register");
  await page.getByRole("button", { name: /change theme/i }).click();
  await expect(page.getByRole("button", { name: "Theme: light. Change theme" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
