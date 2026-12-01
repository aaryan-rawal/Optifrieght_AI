import { useEffect, useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import {
  getCompanyAdminDashboard,
  getCompanyAdminProfile,
  notificationRoute,
  saveCompanyAdminProfile,
  type CompanyAdminProfile,
  type CompanyDashboard,
} from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { PhoneVerificationPanel } from "../components/PhoneVerificationPanel";
import { usePageTitle } from "../hooks/usePageTitle";

export function CompanyAdminDashboardPage() {
  usePageTitle("Company Admin dashboard");
  const { user, token, updateUser } = useAuth();
  const [profile, setProfile] = useState<CompanyAdminProfile | null>(null);
  const [dashboard, setDashboard] = useState<CompanyDashboard | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [currentAddress, setCurrentAddress] = useState("");
  const [permanentAddress, setPermanentAddress] = useState("");
  const [permanentSame, setPermanentSame] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      const current = await getCompanyAdminProfile(token);
      setProfile(current);
      setName(current.name);
      setEmail(current.email);
      setCurrentAddress(current.current_address || "");
      setPermanentAddress(current.permanent_address || "");
      setPermanentSame(current.permanent_same_as_current);
      if (current.profile_complete) setDashboard(await getCompanyAdminDashboard(token));
      else setDashboard(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Company Admin information could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const updated = await saveCompanyAdminProfile(token, {
        name: name.trim(),
        email: email.trim(),
        current_address: currentAddress.trim(),
        permanent_address: permanentSame ? null : permanentAddress.trim(),
        permanent_same_as_current: permanentSame,
      });
      setProfile(updated);
      setNotice("Profile saved.");
      if (updated.profile_complete) setDashboard(await getCompanyAdminDashboard(token));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Company Admin profile could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  if (user?.role !== "organization_admin") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Company Admin portal">
      <p className="banner banner--demo">This dashboard requires authenticated backend records.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Company Admin portal</span><h1>{user.organization_name || "Operations dashboard"}</h1>
          <p className="muted">Manage only the Drivers assigned to your Admin team.</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {loading && !profile && <p className="empty" role="status">Loading Company Admin profile…</p>}
      {profile && (
        <Card title={profile.profile_complete ? "Your profile" : "Complete your Admin profile"}>
          <p className="muted">Maintain your contact and address details. Company operations remain locked until required fields are complete.</p>
          <form className="stack" onSubmit={(event) => void saveProfile(event)}>
            <TextField label="Name" value={name} onChange={(event) => setName(event.target.value)} required minLength={2} />
            <TextField label="Email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
            <TextField label="Current address" value={currentAddress} onChange={(event) => setCurrentAddress(event.target.value)} required minLength={5} />
            <label className="row">
              <input type="checkbox" checked={permanentSame} onChange={(event) => setPermanentSame(event.target.checked)} />
              <span className="field__label">Permanent address is the same as current address</span>
            </label>
            {!permanentSame && <TextField label="Permanent address" value={permanentAddress} onChange={(event) => setPermanentAddress(event.target.value)} required minLength={5} />}
            <Button type="submit" variant="primary" disabled={saving}>{saving ? "Saving…" : "Save profile"}</Button>
          </form>
          {token && <PhoneVerificationPanel token={token} user={user} updateUser={updateUser} />}
        </Card>
      )}
      {dashboard && <>
        <section className="portal-home__grid" aria-label="Assigned team statistics">
          {[
            ["Assigned Drivers", dashboard.counts.drivers],
            ["Pending cargo requests", dashboard.counts.pending_cargo_requests],
            ["Reports requiring action", dashboard.counts.reports_requiring_action ?? dashboard.counts.live_reports],
            ["Live deliveries", dashboard.counts.current_deliveries],
          ].map(([label, count]) => <Card title={String(label)} key={String(label)}>
            <p className="owner-stat">{Number(count ?? 0).toLocaleString()}</p>
            <ButtonLink to={
              label === "Assigned Drivers" ? "/company/admin/drivers"
                : label === "Pending cargo requests" ? "/company/admin/cargo-requests"
                  : label === "Live deliveries" ? "/company/admin/deliveries/live"
                    : "/company/admin/reports"
            }>Open</ButtonLink>
          </Card>)}
        </section>
        <section className="detail-grid">
          <Card title="Driver requests">
            <p className="muted">Review route-checked cargo requests from Drivers assigned to your team.</p>
            <ButtonLink to="/company/admin/cargo-requests">Review requests ({dashboard.counts.pending_cargo_requests ?? 0})</ButtonLink>
          </Card>
          <Card title="Assigned Drivers">
            <p className="muted">Search and open the profiles of Drivers assigned to your Admin account.</p>
            <ButtonLink to="/company/admin/drivers">Open Driver list ({dashboard.counts.drivers ?? 0})</ButtonLink>
          </Card>
          <Card title="Deliveries">
            <p className="muted">Track assigned Driver deliveries and review private delivery evidence.</p>
            <div className="row">
              <ButtonLink to="/company/admin/deliveries/live">Live</ButtonLink>
              <ButtonLink to="/company/admin/deliveries/completed">Completed</ButtonLink>
              <ButtonLink to="/company/admin/deliveries/pending_cancelled">Pending / cancelled</ButtonLink>
              <ButtonLink to="/staff/verify">Proof review</ButtonLink>
            </div>
          </Card>
          <Card title="Driver safety">
            <p className="muted">Review assigned Driver reports and strike challenges, and manage authorized restrictions.</p>
            <ButtonLink to="/company/admin/reports">Review reports ({dashboard.counts.reports_requiring_action ?? 0})</ButtonLink>
          </Card>
          <Card title="Fleet records">
            <p className="muted">Inspect assigned fleet resources and update operating details.</p>
            <ButtonLink to="/fleet">Open fleet</ButtonLink>
          </Card>
        </section>
        <Card title="Recent notifications">
          {dashboard.notifications.length === 0 ? <p className="empty">No team notifications.</p> : (
            <div className="portal-operations__list">{dashboard.notifications.map((item) => {
              const destination = notificationRoute(item, "admin");
              return <article className="portal-operations__item" key={item.id}>
                <div className="portal-operations__item-head"><strong>{item.title}</strong>
                  <span className="badge">{item.read_at ? "Read" : "Unread"}</span></div>
                <p>{item.message}</p><p className="small muted">{new Date(item.created_at).toLocaleString()}</p>
                {destination && <ButtonLink to={destination}>Review request</ButtonLink>}
              </article>;
            })}</div>
          )}
        </Card>
      </>}
    </main>
  );
}
