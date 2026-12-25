import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { getCompanyOwnerDashboard, notificationRoute, type CompanyDashboard } from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

export function CompanyOwnerDashboardPage() {
  usePageTitle("Company dashboard");
  const { user, token } = useAuth();
  const [dashboard, setDashboard] = useState<CompanyDashboard | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      setDashboard(await getCompanyOwnerDashboard(token));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Company dashboard could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  if (user?.role !== "organization_owner") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Company Owner portal">
      <p className="banner banner--demo">This dashboard requires authenticated backend records.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Company Owner portal</span><h1>{user.organization_name || "Company dashboard"}</h1>
          <p className="muted">Company operations, Driver safety, and delivery activity.</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
      </header>
      {error && <Card title="Operational access">
        <p className="banner banner--warn" role="alert">{error}</p>
        <p className="muted">Company operations stay locked until approval, profile completion, and an active subscription are confirmed.</p>
        <div className="row">
          <ButtonLink to="/company/owner/profile">Complete company profile</ButtonLink>
          <ButtonLink to="/subscription">View subscription</ButtonLink>
        </div>
      </Card>}
      {loading && !dashboard && <p className="empty" role="status">Loading company dashboard…</p>}
      {dashboard && <>
        <section className="portal-home__grid" aria-label="Company statistics">
          {[
            ["Live deliveries", dashboard.counts.live_deliveries, "/company/owner/deliveries/live"],
            ["Completed deliveries", dashboard.counts.completed_deliveries, "/company/owner/deliveries/completed"],
            ["Pending / cancelled deliveries", dashboard.counts.pending_cancelled_deliveries, "/company/owner/deliveries/pending_cancelled"],
            ["Drivers", dashboard.counts.drivers, "/company/owner/team/drivers"],
            ["Company Admins", dashboard.counts.admins, "/company/owner/team/admins"],
          ].map(([label, count, destination]) => <Card title={String(label)} key={String(label)}>
            <p className="owner-stat">{Number(count ?? 0).toLocaleString()}</p>
            <ButtonLink to={String(destination)}>Open list</ButtonLink>
          </Card>)}
        </section>
        <section className="detail-grid">
          <Card title="Delivery activity">
            <p className="muted">Inspect company deliveries without changing Driver progress or approving individual cargo.</p>
            <div className="row">
              <ButtonLink to="/company/owner/deliveries/live">Live</ButtonLink>
              <ButtonLink to="/company/owner/deliveries/completed">Completed</ButtonLink>
              <ButtonLink to="/company/owner/deliveries/pending_cancelled">Pending / cancelled</ButtonLink>
            </div>
          </Card>
          <Card title="Driver reports">
            <div className="portal-operations__list">
              <p>Awaiting review: <strong>{dashboard.reports?.live ?? 0}</strong></p>
              <p>Resolved by Company Admin: <strong>{dashboard.reports?.resolved_by_admin ?? 0}</strong></p>
              <p>Resolved by Owner: <strong>{dashboard.reports?.resolved_by_owner ?? 0}</strong></p>
            </div>
            <ButtonLink to="/company/owner/reports">Review reports and challenges</ButtonLink>
          </Card>
          <Card title="Company setup">
            <p className="muted">Maintain company profile, branding requests, subscription, and account settings.</p>
            <div className="row">
              <ButtonLink to="/company/owner/profile">Company profile</ButtonLink>
              <ButtonLink to="/settings/customization-request">Branding request</ButtonLink>
              <ButtonLink to="/subscription">Subscription</ButtonLink>
            </div>
          </Card>
        </section>
        <Card title="Recent notifications">
          {dashboard.notifications.length === 0 ? <p className="empty">No company notifications.</p> : (
            <div className="portal-operations__list">{dashboard.notifications.map((item) => {
              const destination = notificationRoute(item, "owner");
              return <article className="portal-operations__item" key={item.id}>
                <div className="portal-operations__item-head"><strong>{item.title}</strong>
                  <span className="badge">{item.read_at ? "Read" : "Unread"}</span></div>
                <p>{item.message}</p>
                <p className="small muted">{new Date(item.created_at).toLocaleString()}</p>
                {destination && <ButtonLink to={destination}>Open notification</ButtonLink>}
              </article>;
            })}</div>
          )}
        </Card>
      </>}
    </main>
  );
}
