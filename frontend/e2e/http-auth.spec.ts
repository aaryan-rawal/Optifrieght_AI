import { createHmac } from "node:crypto";
import { expect, test } from "@playwright/test";
import { cleanupLiveE2eData } from "./liveE2eUtils";

const runHttpE2e = process.env.OPTIFREIGHT_RUN_HTTP_E2E === "1";
const BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

function decodeBase32(value: string): Buffer {
  let accumulator = 0;
  let bits = 0;
  const bytes: number[] = [];
  for (const character of value.toUpperCase().replace(/=+$/, "")) {
    accumulator = (accumulator << 5) | BASE32.indexOf(character);
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((accumulator >> bits) & 0xff);
    }
  }
  return Buffer.from(bytes);
}

function totp(secret: string, counter: number): string {
  const message = Buffer.alloc(8);
  message.writeBigUInt64BE(BigInt(counter));
  const digest = createHmac("sha1", decodeBase32(secret)).update(message).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  const value = digest.readUInt32BE(offset) & 0x7fffffff;
  return String(value % 1_000_000).padStart(6, "0");
}

test.describe("live HTTP authentication workflows", () => {
  test.skip(!runHttpE2e, "Set OPTIFREIGHT_RUN_HTTP_E2E=1 with the PostgreSQL-backed API running.");

  test("registration, client cargo, MFA enrollment, and MFA sign-in", async ({ page }) => {
    const stamp = Date.now();
    const email = `mfa-http-e2e-${stamp}@example.com`;
    const phone = `+9198${String(stamp).slice(-8)}`;
    const password = "Http-e2e-account-password";

    try {
      await page.goto("/register");
      await page.getByLabel("Your name").fill("HTTP E2E Client");
      await page.getByLabel("Email").fill(email);
      await page.getByLabel("Phone number").fill(phone);
      await page.getByLabel("Password").fill(password);
      await page.getByRole("button", { name: "Send verification code" }).click();
      await expect(page.getByLabel("6-digit OTP")).toBeVisible();
      const otp = await page.locator(".auth-card .banner--demo strong").textContent();
      expect(otp).toMatch(/^\d{6}$/);
      await page.getByLabel("6-digit OTP").fill(otp ?? "");
      await page.getByRole("button", { name: "Verify and create account" }).click();
      await expect(page.getByRole("heading", { name: "Client Portal" })).toBeVisible();

      await page.getByRole("link", { name: "Open", exact: true }).first().click();
      await page.getByLabel("Load description").fill("HTTP E2E client cargo");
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
      await expect(page.getByText("HTTP E2E client cargo")).toBeVisible();

      await page.getByRole("link", { name: "Settings" }).click();
      await page.getByRole("button", { name: "Set up authenticator" }).click();
      const secret = await page.locator(".mfa-enrollment__secret").textContent();
      expect(secret).toBeTruthy();
      const enrollmentCode = totp(secret ?? "", Math.floor(Date.now() / 30_000));
      await page.getByLabel("Authenticator code").fill(enrollmentCode);
      await page.getByRole("button", { name: "Verify and enable" }).click();
      await expect(page.getByText("Save these recovery codes now. They will not be shown again.")).toBeVisible();
      const recoveryCode = await page.locator(".mfa-recovery-codes li").first().textContent();
      expect(recoveryCode).toBeTruthy();

      await page.getByRole("button", { name: /Sign out/ }).click();
      await expect(page).toHaveURL(/\/login$/);
      await page.getByLabel("Name, phone number or email").fill(email);
      await page.getByLabel("Password").fill(password);
      await page.getByRole("button", { name: "Sign in" }).click();
      await expect(page.getByLabel("Authenticator or recovery code")).toBeVisible();
      const signInCode = totp(secret ?? "", Math.floor(Date.now() / 30_000) + 1);
      await page.getByLabel("Authenticator or recovery code").fill(signInCode);
      await page.getByRole("button", { name: "Verify and sign in" }).click();
      await expect(page.getByRole("button", { name: /Sign out/ })).toBeVisible();
      await page.goto("/");
      await expect(page.getByRole("heading", { name: "Client Portal" })).toBeVisible();
    } finally {
      cleanupLiveE2eData({
        kind: "client",
        prefix: `mfa-http-e2e-${stamp}`,
        emails: [email],
        phones: [phone],
      });
    }
  });
});
