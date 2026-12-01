import { describe, expect, it } from "vitest";
import { canonicalPlan, getPlan, SERVICE_PLANS } from "../lib/subscriptions";
import { mockApi } from "../api/mock/mockApi";

describe("subscription plans", () => {
  it("uses the four canonical plan names and maps legacy names without losing their tier", () => {
    expect(SERVICE_PLANS.map((plan) => plan.id)).toEqual(["basic", "plus", "pro", "ultra"]);
    expect(canonicalPlan("professional")).toBe("plus");
    expect(canonicalPlan("enterprise")).toBe("pro");
    expect(getPlan("professional").name).toBe("Plus");
    expect(getPlan("enterprise").name).toBe("Pro");
  });

  it("retains unlimited limits for the migrated Pro plan", () => {
    expect(getPlan("pro").limits.monthlyJobs).toBe(-1);
    expect(getPlan("pro").limits.drivers).toBe(-1);
  });

  it("stores only monthly demo selections and never marks them paid", async () => {
    localStorage.clear();
    localStorage.setItem("of_users", JSON.stringify([{
      id: "billing-user",
      email: "billing@example.test",
      name: "Billing User",
      role: "client",
      tier: "basic",
      password_hash: "test",
    }]));

    const saved = await mockApi.saveDemoSubscription("demo-billing-user", {
      plan: "pro",
      billing_cycle: "monthly",
    });
    const loaded = await mockApi.getSubscription("demo-billing-user");

    expect(saved.status).toBe("demo");
    expect(loaded.plan).toBe("pro");
    expect(loaded.billing_cycle).toBe("monthly");
    expect(loaded.status).not.toBe("active");
  });
});
