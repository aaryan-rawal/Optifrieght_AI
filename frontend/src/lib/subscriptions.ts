import type { PlanCode, Subscription, User } from "../api/types";

type LegacyPlanCode = "professional" | "enterprise";

export interface ServicePlan {
  id: PlanCode;
  name: string;
  description: string;
  features: string[];
  limits: {
    monthlyJobs: number | null;
    drivers: number | null;
    staff: number | null;
    proofStorageGb: number | null;
  };
}

export const SERVICE_PLANS: ServicePlan[] = [
  {
    id: "basic",
    name: "Basic",
    description: "For independent clients and drivers.",
    features: ["Single account", "Standard matching", "Basic delivery proof", "Email support"],
    limits: { monthlyJobs: 20, drivers: 1, staff: 1, proofStorageGb: 5 },
  },
  {
    id: "plus",
    name: "Plus",
    description: "For companies managing regular operations.",
    features: ["Up to 10 users", "Organization dashboard", "Staff verification", "Medium customization", "Priority support"],
    limits: { monthlyJobs: 250, drivers: 25, staff: 10, proofStorageGb: 100 },
  },
  {
    id: "pro",
    name: "Pro",
    description: "For fleets and high-volume organizations.",
    features: ["Unlimited jobs", "Unlimited organization staff", "Advanced reporting", "Custom integrations", "Dedicated support"],
    limits: { monthlyJobs: -1, drivers: -1, staff: -1, proofStorageGb: 1000 },
  },
  {
    id: "ultra",
    name: "Ultra",
    description: "Plan details are configured by the Platform Owner.",
    features: [],
    limits: { monthlyJobs: null, drivers: null, staff: null, proofStorageGb: null },
  },
];

const LEGACY_PLAN_ALIASES: Record<LegacyPlanCode, PlanCode> = {
  professional: "plus",
  enterprise: "pro",
};

export function canonicalPlan(plan: string | null | undefined): PlanCode {
  if (plan === "professional" || plan === "enterprise") return LEGACY_PLAN_ALIASES[plan];
  return SERVICE_PLANS.find((item) => item.id === plan)?.id ?? "basic";
}

export function getSubscription(user: User | null, current: Subscription | null): Subscription {
  if (current) return { ...current, plan: canonicalPlan(current.plan), billing_cycle: "monthly" };
  const now = new Date();
  const end = new Date(now);
  end.setDate(end.getDate() + 14);
  return {
    id: `sub-${user?.id ?? "guest"}`,
    plan: canonicalPlan(user?.tier),
    status: "demo",
    billing_cycle: "monthly",
    current_period_start: now.toISOString(),
    current_period_end: end.toISOString(),
    cancel_at_period_end: false,
  };
}

export function getPlan(id: string | null | undefined): ServicePlan {
  const plan = canonicalPlan(id);
  return SERVICE_PLANS.find((item) => item.id === plan) ?? SERVICE_PLANS[0];
}
