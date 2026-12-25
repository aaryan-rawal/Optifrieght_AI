import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "../api/client";
import type {
  PlanCode,
  SubscriptionAccountType,
  SubscriptionPlanPrices,
  SubscriptionPriceChange,
} from "../api/types";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";
import { getPlan } from "../lib/subscriptions";

const ACCOUNT_TYPES: SubscriptionAccountType[] = ["company", "client"];
const PLAN_CODES: PlanCode[] = ["basic", "plus", "pro", "ultra"];
const key = (accountType: SubscriptionAccountType, plan: PlanCode) => `${accountType}:${plan}`;
const money = (amount: number | null) => amount === null
  ? "Not configured"
  : `INR ${amount.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

export function OwnerPlanPricesPage() {
  usePageTitle("Subscription prices");
  const { user, token } = useAuth();
  const [catalogs, setCatalogs] = useState<Record<SubscriptionAccountType, SubscriptionPlanPrices | null>>({
    company: null,
    client: null,
  });
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [history, setHistory] = useState<SubscriptionPriceChange[]>([]);
  const [loading, setLoading] = useState(true);
  const [savingKey, setSavingKey] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      const [company, client, changes] = await Promise.all([
        api.getPlanPrices(token, "company"),
        api.getPlanPrices(token, "client"),
        api.listPlanPriceChanges(token),
      ]);
      setCatalogs({ company, client });
      setHistory(changes);
      setInputs(Object.fromEntries(
        ACCOUNT_TYPES.flatMap((accountType) =>
          (accountType === "company" ? company : client).plans.map((item) => [
            key(accountType, item.plan),
            item.monthly_price_inr === null ? "" : String(item.monthly_price_inr),
          ])
        )
      ));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Subscription prices could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  async function savePrice(accountType: SubscriptionAccountType, plan: PlanCode) {
    if (!token) return;
    const raw = inputs[key(accountType, plan)]?.trim() ?? "";
    const amount = Number(raw);
    if (!raw || !Number.isFinite(amount) || amount < 0 || !/^\d+(\.\d{1,2})?$/.test(raw)) {
      setError("Enter a non-negative monthly INR price with at most two decimal places.");
      return;
    }
    setSavingKey(key(accountType, plan));
    setError("");
    setNotice("");
    try {
      const result = await api.updatePlanPrice(token, accountType, plan, amount);
      if (!result.changed) {
        setNotice("That is already the saved price; no duplicate price-change event or notification was created.");
      } else {
        setNotice(
          `${getPlan(plan).name} ${accountType} price saved. ${result.notified_recipients} affected subscribers were notified; existing subscriptions keep their current price until their next billing cycle.`,
        );
      }
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The monthly plan price could not be saved.");
    } finally {
      setSavingKey("");
    }
  }

  if (user?.role !== "platform_owner") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Subscription prices">
      <p className="banner banner--demo">Price management requires authenticated database records.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Platform Owner</span><h1>Subscription prices</h1>
          <p className="muted">Manage separate monthly INR prices for Company and Client subscriptions.</p></div>
        <Button onClick={() => void load()} disabled={loading || !!savingKey}>Refresh</Button>
      </header>
      <p className="banner banner--warn">
        Prices are persisted catalog values. This project has no payment processor; editing a price does not collect money or change a paid entitlement.
      </p>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {loading && <p className="empty" role="status">Loading saved prices…</p>}
      {!loading && ACCOUNT_TYPES.map((accountType) => {
        const catalog = catalogs[accountType];
        return <Card key={accountType} title={`${accountType === "company" ? "Company" : "Client"} monthly prices`}>
          {!catalog ? <p className="empty">Prices are unavailable.</p> : (
            <div className="table-scroll"><table className="table">
              <thead><tr><th>Plan</th><th>Saved price</th><th>Monthly INR</th><th>Action</th></tr></thead>
              <tbody>{PLAN_CODES.map((plan) => {
                const row = catalog.plans.find((item) => item.plan === plan);
                const inputKey = key(accountType, plan);
                return <tr key={plan}>
                  <th scope="row">{row?.name ?? getPlan(plan).name}</th>
                  <td>{money(row?.monthly_price_inr ?? null)}</td>
                  <td><label>
                    <span className="sr-only">{`${accountType} ${plan} monthly price in INR`}</span>
                    <input
                      className="field__control"
                      type="number"
                      min="0"
                      step="0.01"
                      value={inputs[inputKey] ?? ""}
                      onChange={(event) => setInputs((current) => ({ ...current, [inputKey]: event.target.value }))}
                    />
                  </label></td>
                  <td><Button
                    small
                    disabled={loading || !!savingKey}
                    onClick={() => void savePrice(accountType, plan)}
                  >{savingKey === inputKey ? "Saving…" : "Save price"}</Button></td>
                </tr>;
              })}</tbody>
            </table></div>
          )}
        </Card>;
      })}
      <Card title="Price-change history">
        {history.length === 0 ? <p className="empty">No persisted price changes.</p> : (
          <div className="table-scroll"><table className="table">
            <thead><tr><th>Changed</th><th>Account type</th><th>Plan</th><th>Previous monthly price</th><th>New monthly price</th></tr></thead>
            <tbody>{history.map((item) => <tr key={item.id}>
              <td>{new Date(item.changed_at).toLocaleString()}</td>
              <td>{item.account_type}</td>
              <td>{getPlan(item.plan).name}</td>
              <td>{money(item.previous_price_inr)}</td>
              <td>{money(item.new_price_inr)}</td>
            </tr>)}</tbody>
          </table></div>
        )}
      </Card>
    </main>
  );
}
