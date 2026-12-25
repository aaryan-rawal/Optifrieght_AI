import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { hasPermission } from "../auth/permissions";
import { api } from "../api/client";
import type { PlanCode, Subscription, SubscriptionAccountType, SubscriptionPlanPrices } from "../api/types";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";
import { canonicalPlan, getPlan, SERVICE_PLANS } from "../lib/subscriptions";

const money = (amount: number): string =>
  `INR ${amount.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

const limit = (value: number | null): string =>
  value === null ? "Not configured" : value === -1 ? "Unlimited" : value.toLocaleString();

export function SubscriptionPage() {
  usePageTitle("Subscription");
  const { user, token } = useAuth();
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [prices, setPrices] = useState<SubscriptionPlanPrices | null>(null);
  const [selected, setSelected] = useState<PlanCode>(canonicalPlan(user?.tier));
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const currentPlan = getPlan(subscription?.plan ?? selected);
  const isPlatformOwner = user?.role === "platform_owner";
  const accountType: SubscriptionAccountType = user?.organization_id ? "company" : "client";
  const canManage = !isPlatformOwner && (
    hasPermission(user, "organization:billing") || !!user && ["client", "cargo_owner", "driver"].includes(user.role)
  );
  const priceByPlan = useMemo(
    () => new Map(prices?.plans.map((item) => [item.plan, item.monthly_price_inr]) ?? []),
    [prices],
  );
  const selectedPrice = priceByPlan.get(selected) ?? null;

  useEffect(() => {
    let active = true;
    if (!token || isPlatformOwner) {
      setLoading(false);
      return () => { active = false; };
    }
    if (api.mode !== "http") {
      setError("Subscription prices require authenticated database records.");
      setLoading(false);
      return () => { active = false; };
    }
    setLoading(true);
    setError("");
    void Promise.all([api.getSubscription(token), api.getPlanPrices(token, accountType)])
      .then(([current, catalog]) => {
        if (!active) return;
        setSubscription(current);
        setPrices(catalog);
        setSelected(current.plan);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "Could not load subscription settings.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [accountType, isPlatformOwner, token]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!canManage || !token || selectedPrice === null) return;
    setSaving(true);
    setError("");
    setSaved(false);
    try {
      const next = await api.saveDemoSubscription(token, { plan: selected, billing_cycle: "monthly" });
      setSubscription(next);
      setSaved(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save demo plan selection.");
    } finally {
      setSaving(false);
    }
  };

  const cancel = async () => {
    if (!canManage || !token || !subscription) return;
    setSaving(true);
    setError("");
    setSaved(false);
    try {
      setSubscription(await api.cancelDemoSubscription(token));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not update demo plan selection.");
    } finally {
      setSaving(false);
    }
  };

  if (isPlatformOwner) return <Navigate to="/owner/subscriptions" replace />;

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div><span className="eyebrow">Billing · Demo</span><h1>Subscription plans</h1></div>
      </div>
      <p className="banner banner--warn">
        College-project demo only. Plan selection does not activate a paid subscription, collect payment details, or process a transaction.
      </p>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      <Card title="Current demo selection">
        {loading ? <p className="muted" role="status">Loading server-backed plan selection…</p> : (
          <dl className="kv">
            <dt>Plan</dt><dd>{currentPlan.name}</dd>
            <dt>Status</dt><dd><span className={`badge ${subscription?.status === "active" ? "badge--info" : "badge--demo"}`}>
              {subscription?.status === "demo" || !subscription ? "Demo only" : subscription.status.replace(/_/g, " ")}
            </span></dd>
            <dt>Billing cycle</dt><dd>Monthly</dd>
            <dt>Demo window ends</dt><dd>{subscription ? new Date(subscription.current_period_end).toLocaleDateString() : "Not saved"}</dd>
            {subscription?.current_price_inr != null && <><dt>Current monthly price</dt><dd>{money(subscription.current_price_inr)}</dd></>}
            {subscription?.pending_price_inr != null && subscription.pending_price_effective_at && <>
              <dt>Scheduled monthly price</dt><dd>{money(subscription.pending_price_inr)}</dd>
              <dt>Effective from</dt><dd>{new Date(subscription.pending_price_effective_at).toLocaleDateString()} (next billing cycle)</dd>
            </>}
            {subscription?.cancel_at_period_end && <><dt>Selection</dt><dd>Marked to end</dd></>}
          </dl>
        )}
      </Card>
      {canManage && (
        <form className="stack-lg" onSubmit={(event) => void save(event)}>
          <Card title="Monthly plans">
            <p className="muted">Prices are specific to your {accountType} account and are loaded from the platform’s saved price catalog.</p>
          </Card>
          <div className="detail-grid">
            {SERVICE_PLANS.map((plan) => {
              const monthlyPrice = priceByPlan.get(plan.id) ?? null;
              return <Card key={plan.id} title={`${plan.name} · ${monthlyPrice === null ? "Price not configured" : `${money(monthlyPrice)}/month`}`}>
                <div className="stack">
                  <p className="muted">{plan.description}</p>
                  {plan.features.length > 0
                    ? <ul>{plan.features.map((feature) => <li key={feature}>{feature}</li>)}</ul>
                    : <p className="small muted">Plan features and limits have not been configured.</p>}
                  <dl className="kv">
                    <dt>Monthly jobs</dt><dd>{limit(plan.limits.monthlyJobs)}</dd>
                    <dt>Drivers</dt><dd>{limit(plan.limits.drivers)}</dd>
                    <dt>Staff seats</dt><dd>{limit(plan.limits.staff)}</dd>
                  </dl>
                  <Button
                    type="button"
                    variant={selected === plan.id ? "primary" : "ink"}
                    disabled={monthlyPrice === null}
                    onClick={() => { setSelected(plan.id); setSaved(false); }}
                  >
                    {monthlyPrice === null ? "Price not configured" : selected === plan.id ? "Selected" : "Choose demo plan"}
                  </Button>
                </div>
              </Card>;
            })}
          </div>
          {saved && <p className="banner banner--info" role="status">Demo plan selection saved. No payment was collected and no paid entitlement was activated.</p>}
          <div className="row">
            <Button type="submit" variant="ink" disabled={loading || saving || selectedPrice === null}>
              {saving ? "Saving…" : "Save monthly demo selection"}
            </Button>
            {subscription?.status === "demo" && !subscription.cancel_at_period_end && <Button type="button" variant="danger" disabled={saving} onClick={cancel}>End demo selection</Button>}
          </div>
        </form>
      )}
    </div>
  );
}
