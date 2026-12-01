import { expect, test } from "@playwright/test";

// Runs against the explicitly selected demonstration API.
test("register, search, compare the checkbox, accept, and open the shipment", async ({ page }) => {
  const email = `owner${Date.now()}@example.com`;

  await page.goto("/register");
  await page.getByLabel("Your name").fill("Test Owner");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Phone number").fill("+919876543210");
  await page.getByLabel("Password").fill("long-enough-password");
  await page.getByRole("combobox", { name: "Account type" }).selectOption("organization_owner");
  await page.getByLabel("Organization name").fill("Demonstration Freight Company");
  await page.getByRole("button", { name: "Send verification code" }).click();
  await page.getByLabel("6-digit OTP").fill("123456");
  await page.getByRole("button", { name: "Verify and create account" }).click();

  await page.getByRole("link", { name: "Cargo matching" }).click();
  await expect(page.getByRole("heading", { name: "Find cargo for your onward trip" })).toBeVisible();

  // Off-route stops are off by default
  const toggle = page.getByRole("checkbox", { name: /off-route pickups and drops/i });
  await expect(toggle).not.toBeChecked();

  await page.getByRole("button", { name: "Find cargo" }).click();
  const eligibleTab = page.getByRole("tab", { name: /Eligible/ });
  await expect(eligibleTab).toBeVisible();
  const withoutOffRoute = await eligibleTab.textContent();

  await toggle.check();
  await page.getByRole("button", { name: "Search again" }).click();
  await expect(eligibleTab).not.toHaveText(withoutOffRoute ?? "");

  // Open the first eligible job and accept it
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
