import { useEffect, useState } from "react";
import { Navigate, Link } from "react-router-dom";
import type { OwnerDashboard, OwnerNotificationCategory } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

const CATEGORY_LABELS: Record<OwnerNotificationCategory, string> = {
  company_registration: "Company registrations awaiting approval",
  client_registration: "Client registrations awaiting approval",
  company_branding: "Company branding requests",
  company_detail_change: "Company detail-change requests",
};

const PLAN_LABELS: Record<string, string> = {
  basic: "Basic",
  plus: "Plus",
  pro: "Pro",
  ultra: "Ultra",
};

export function OwnerDashboardPage() {
  usePageTitle("Platform Owner dashboard");
  const { user, token } = useAuth();
  const [dashboard, setDashboard] = useState<OwnerDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    if (!token || user?.role !== "platform_owner") {
      setLoading(false);
      return () => { active = false; };
    }
    void api.getOwnerDashboard(token)
      .then((result) => {
        if (active) {
          setDashboard(result);
          setError("");
        }
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "The dashboard could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [token, user?.role]);

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;

  return (
    <div className="page stack-lg owner-dashboard">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform administration</span>
          <h1>Platform Owner dashboard</h1>
          <p className="muted">Registration queues and live subscription overview.</p>
        </div>
        <div className="portal-home__account">
          <span className="small muted">Signed in as</span>
          <strong>{user.name}</strong>
        </div>
      </header>

      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && <p className="empty" role="status">Loading dashboard data…</p>}
      {!loading && !error && dashboard && (
        <>
          <section className="owner-dashboard__stats" aria-label="Platform statistics">
            <Card title="Companies">
              <p className="owner-dashboard__number">{dashboard.counts.companies}</p>
              <ButtonLink to="/owner/companies" variant="ink">Open companies</ButtonLink>
            </Card>
            <Card title="Clients">
              <p className="owner-dashboard__number">{dashboard.counts.clients}</p>
              <ButtonLink to="/owner/clients" variant="ink">Open clients</ButtonLink>
            </Card>
            <Card title="Total Subscriptions">
              <p className="owner-dashboard__number">{dashboard.counts.active_subscriptions}</p>
              <div className="table-scroll">
                <table className="table" aria-label="Active subscription comparison">
                  <thead>
                    <tr><th>Plan</th><th>Company</th><th>Client</th></tr>
                  </thead>
                  <tbody>
                    {dashboard.subscriptions.plans.map((plan) => (
                      <tr key={plan}>
                        <th scope="row">{PLAN_LABELS[plan] ?? plan}</th>
                        <td>{dashboard.subscriptions.matrix[plan].company}</td>
                        <td>{dashboard.subscriptions.matrix[plan].client}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ButtonLink to="/owner/subscriptions" variant="ink">Subscription overview</ButtonLink>
            </Card>
          </section>

          <section className="stack" aria-label="Actionable notifications">
            <h2>Actionable notifications</h2>
            <div className="owner-dashboard__notifications">
              {(Object.keys(CATEGORY_LABELS) as OwnerNotificationCategory[]).map((category) => {
                const group = dashboard.notifications[category];
                return (
                  <Card key={category} title={CATEGORY_LABELS[category]}>
                    <p className="owner-dashboard__notice-count">{group.count}</p>
                    {group.items.length === 0 ? (
                      <p className="muted small">No requests in this category.</p>
                    ) : (
                      <ul className="owner-dashboard__notice-list">
                        {group.items.map((item) => (
                          <li key={item.id}>
                            <Link to={item.href}>{item.title}</Link>
                            <p>{item.message}</p>
                            <span className="small muted">{new Date(item.created_at).toLocaleString()}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </Card>
                );
              })}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
