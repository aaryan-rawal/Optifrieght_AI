import { useEffect, useState } from "react";
import { Navigate, useParams } from "react-router-dom";
import {
  changeCompanyMemberBlacklist,
  getCompanyTeamMember,
  permanentlyBanCompanyMember,
  type CompanyTeamMember,
} from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextAreaField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

interface Props {
  role: "owner" | "admin";
  kind: "admins" | "drivers";
}

export function CompanyTeamMemberPage({ role, kind }: Props) {
  const { user, token } = useAuth();
  const { memberId } = useParams();
  const expectedRole = role === "owner" ? "organization_owner" : "organization_admin";
  const title = kind === "admins" ? "Company Admin profile" : "Driver profile";
  usePageTitle(title);
  const [member, setMember] = useState<CompanyTeamMember | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  async function load() {
    if (!token || !memberId || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      setMember(await getCompanyTeamMember(token, role, kind, memberId));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : `${title} could not be loaded.`);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token, role, kind, memberId]);

  if (user?.role !== expectedRole) return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title={title}>
      <p className="banner banner--demo">Team member information requires the authenticated company API.</p>
    </Card></main>;
  }

  const listPath = role === "owner" ? `/company/owner/team/${kind}` : "/company/admin/drivers";
  async function changeBlacklist(blacklisted: boolean) {
    if (!token || !member || !memberId) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await changeCompanyMemberBlacklist(token, kind, member.id, blacklisted, reason.trim());
      setNotice(blacklisted ? "Account blacklisted." : "Account reinstated.");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Account status could not be changed.");
    } finally {
      setBusy(false);
    }
  }

  async function ban() {
    if (!token || !member || reason.trim().length < 5) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await permanentlyBanCompanyMember(token, kind, member.id, reason.trim());
      setNotice("Permanent ban recorded.");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Permanent ban could not be recorded.");
    } finally {
      setBusy(false);
    }
  }

  const trucks = member?.trucks || [];
  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">{role === "owner" ? "Company Owner" : "Company Admin"} · team</span>
          <h1>{member?.name || title}</h1>
          <p className="muted">{member?.organization_name || "Company member details"}</p>
        </div>
        <div className="row">
          <ButtonLink to={listPath}>Back to {kind === "admins" ? "Admins" : "Drivers"}</ButtonLink>
          <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
        </div>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {loading && !member && <p className="empty" role="status">Loading profile…</p>}
      {member && <>
        <section className="detail-grid">
          <Card title="Identity and contact">
            <div className="stack">
              <p><strong>Name:</strong> {member.name}</p>
              <p><strong>Role:</strong> {kind === "admins" ? "Company Admin" : "Driver"}</p>
              <p><strong>Email:</strong> {member.email}</p>
              <p><strong>Phone:</strong> {member.phone || "Not provided"}</p>
              <p><strong>Phone verification:</strong> {member.phone_verified ? "Verified" : "Not verified"}</p>
              <p><strong>Registered:</strong> {new Date(member.created_at).toLocaleString()}</p>
            </div>
          </Card>
          <Card title="Account and assignment">
            <div className="stack">
              <p><strong>Company:</strong> {member.organization_name}</p>
              {member.approval_status && <p><strong>Approval:</strong> {member.approval_status}</p>}
              <p><strong>Profile:</strong> {member.profile_complete ? "Complete" : "Incomplete"}</p>
              {kind === "admins"
                ? <p><strong>Assigned Drivers:</strong> {member.assigned_driver_count ?? 0}</p>
                : <>
                  <p><strong>Driver verification:</strong> {member.verification_status?.replace(/_/g, " ") || "Not submitted"}</p>
                  <p><strong>Assigned Admin:</strong> {member.assigned_admin_name || "Not assigned"}</p>
                  <p><strong>Active strikes:</strong> {member.active_strikes ?? 0}</p>
                </>}
              <p><strong>Account status:</strong> {member.banned ? "Permanently banned" : member.blacklisted ? "Blacklisted" : "Active"}</p>
              {member.ban_reason && <p><strong>Ban reason:</strong> {member.ban_reason}</p>}
              {member.blacklist_reason && <p><strong>Blacklist reason:</strong> {member.blacklist_reason}</p>}
            </div>
          </Card>
        </section>
        <section className="detail-grid">
          <Card title="Address and registration">
            {kind === "admins" ? (
              <div className="stack">
                <p><strong>Current address:</strong> {member.current_address || "Not provided"}</p>
                <p><strong>Permanent address:</strong> {member.permanent_same_as_current ? "Same as current address" : member.permanent_address || "Not provided"}</p>
              </div>
            ) : (
              <div className="stack">
                <p><strong>Address:</strong> {member.address || "Not provided"}</p>
                <p><strong>License:</strong> {member.license_number || "Not provided"}</p>
                <p><strong>Date of birth:</strong> {member.date_of_birth || "Not provided"}</p>
              </div>
            )}
          </Card>
          {kind === "drivers" && <Card title="Assigned truck">
            {trucks.length === 0 ? <p className="empty">No truck is currently assigned.</p> : trucks.map((item) => (
              <article className="portal-operations__item" key={item.id}>
                <strong>{item.registration_number}</strong>
                <p>{Object.entries(item.truck).filter(([, value]) => typeof value === "string" || typeof value === "number")
                  .map(([key, value]) => `${key.replace(/_/g, " ")}: ${String(value)}`).join(" · ") || "Truck details unavailable"}</p>
              </article>
            ))}
          </Card>}
        </section>
        <Card title="Account controls">
          {member.banned ? <p className="muted">A permanent ban is terminal and cannot be reversed here.</p> : (
            <div className="stack">
              <p className="muted">Changes are recorded by the backend and apply only to accounts this role is authorized to manage.</p>
              <TextAreaField label="Reason for account action" value={reason} onChange={(event) => setReason(event.target.value)} minLength={5} required />
              <div className="row">
                {member.blacklisted
                  ? <Button variant="primary" disabled={busy || reason.trim().length < 5} onClick={() => void changeBlacklist(false)}>Reinstate account</Button>
                  : <Button variant="danger" disabled={busy || reason.trim().length < 5} onClick={() => void changeBlacklist(true)}>Blacklist account</Button>}
                <Button variant="danger" disabled={busy || reason.trim().length < 5} onClick={() => void ban()}>Permanently ban</Button>
              </div>
            </div>
          )}
        </Card>
      </>}
    </main>
  );
}
