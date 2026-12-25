import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import {
  completeDriverProfile,
  getDriverProfile,
  listAvailableCompanyAdmins,
  listDriverCargoRequests,
  listPortalNotifications,
  notificationRoute,
  updateDriverAdminSelection,
  type AvailableCompanyAdmin,
  type DriverCargoRequest,
  type DriverProfile,
  type PortalNotification,
} from "../api/companyPortals";
import { api } from "../api/client";
import type { Shipment } from "../api/types";
import { useAuth } from "../auth/AuthProvider";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

export function DriverDashboardPage() {
  usePageTitle("Driver dashboard");
  const { user, token } = useAuth();
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [admins, setAdmins] = useState<AvailableCompanyAdmin[]>([]);
  const [adminId, setAdminId] = useState("");
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [requests, setRequests] = useState<DriverCargoRequest[]>([]);
  const [notifications, setNotifications] = useState<PortalNotification[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      const current = await getDriverProfile(token);
      setProfile(current);
      setAdminId(current.selected_admin_user_id || "");
      if (current.profile_complete) {
        const [shipmentRows, requestRows, notificationRows] = await Promise.all([
          api.listShipments(token),
          listDriverCargoRequests(token),
          listPortalNotifications(token),
        ]);
        setShipments(shipmentRows);
        setRequests(requestRows);
        setNotifications(notificationRows.items);
      } else {
        setShipments([]);
        setRequests([]);
        setNotifications([]);
        setAdmins(await listAvailableCompanyAdmins(current.organization_id));
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Driver portal data could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  async function finishSetup() {
    if (!token || !adminId) return;
    setSaving(true);
    setError("");
    try {
      await updateDriverAdminSelection(token, adminId || null);
      setProfile(await completeDriverProfile(token));
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Driver setup could not be completed.");
    } finally {
      setSaving(false);
    }
  }

  if (user?.role !== "driver") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Driver portal">
      <p className="banner banner--demo">Driver operations require server-backed assignment and cargo records.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head"><div><span className="eyebrow">Driver portal</span><h1>{profile?.name || user.name}</h1>
        <p className="muted">{profile?.organization_name || user.organization_name || "Company Driver"}{profile?.assigned_admin_name ? ` · Admin ${profile.assigned_admin_name}` : ""}</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button></header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && !profile && <p className="empty" role="status">Loading Driver profile…</p>}
      {profile && !profile.profile_complete && <Card title="Complete Driver setup">
        <p className="muted">Choose an eligible Company Admin, or let the company assign the least-loaded eligible Admin. Assignment and profile completion are saved before operations unlock.</p>
        <label className="field">
          <span className="field__label">Company Admin</span>
          <select className="field__control" value={adminId} onChange={(event) => setAdminId(event.target.value)} disabled={saving || admins.length === 0}>
            <option value="">Automatic assignment</option>
            {admins.map((admin) => <option key={admin.id} value={admin.id}>
              {admin.name} · {admin.assigned_driver_count}/200 Drivers
            </option>)}
          </select>
        </label>
        {admins.length === 0 && <p className="banner banner--warn">No Admin currently has capacity. Contact the Company Owner.</p>}
        <Button variant="primary" disabled={saving || admins.length === 0} onClick={() => void finishSetup()}>{saving ? "Saving…" : adminId ? "Save Admin and complete setup" : "Auto-assign Admin and complete setup"}</Button>
      </Card>}
      {profile?.profile_complete && <>
        <section className="portal-home__grid" aria-label="Driver summary">
          <Card title="Assigned deliveries"><p className="owner-stat">{shipments.length}</p></Card>
          <Card title="Cargo requests"><p className="owner-stat">{requests.length}</p><ButtonLink to="/driver/cargo-requests">View requests</ButtonLink></Card>
          <Card title="Active strikes"><p className="owner-stat">{profile.active_strikes}</p></Card>
        </section>
        <section className="detail-grid">
          <Card title="Find cargo on your assigned route">
            <p className="muted">Only eligible Client listings on the original verified road route can be requested.</p>
            <ButtonLink to="/driver/find-cargo">Find cargo</ButtonLink>
          </Card>
          <Card title="Deliveries and proof">
            <p className="muted">Review assignments and submit delivery evidence for in-transit shipments.</p>
            <div className="row"><ButtonLink to="/driver/assignments">My assignments</ButtonLink><ButtonLink to="/deliveries">Delivery proof</ButtonLink></div>
          </Card>
          <Card title="Safety and rest">
            <p className="muted">Review safety notices and maintain rest records.</p>
            <div className="row"><ButtonLink to="/enforcement">Strikes and challenges</ButtonLink><ButtonLink to="/driver/rest">Rest records</ButtonLink></div>
          </Card>
        </section>
        <Card title="Current assignments">
          {shipments.length === 0 ? <p className="empty">No shipments are assigned to your account.</p> : (
            <div className="portal-operations__list">{shipments.slice(0, 5).map((shipment) => (
              <article className="portal-operations__item" key={shipment.id}>
                <strong>{shipment.candidate.title}</strong>
                <p>{shipment.route_name} · {shipment.status.replace(/_/g, " ")}</p>
                <p className="small muted">{shipment.candidate.pickup.name} → {shipment.candidate.drop.name}</p>
              </article>
            ))}</div>
          )}
        </Card>
        <Card title="Cargo request status">
          {requests.length === 0 ? <p className="empty">No cargo requests submitted.</p> : (
            <div className="portal-operations__list">{requests.slice(0, 5).map((request) => (
              <article className="portal-operations__item" key={request.id}>
                <div className="portal-operations__item-head"><strong>{request.cargo_title}</strong><span className="badge">{request.status}</span></div>
                {request.review_note && <p>{request.review_note}</p>}
              </article>
            ))}</div>
          )}
        </Card>
        <Card title="Notifications">
          {notifications.length === 0 ? <p className="empty">No notifications.</p> : (
            <div className="portal-operations__list">{notifications.slice(0, 10).map((item) => {
              const destination = notificationRoute(item, "driver");
              return <article className="portal-operations__item" key={item.id}>
                <strong>{item.title}</strong><p>{item.message}</p>
                <p className="small muted">{new Date(item.created_at).toLocaleString()}</p>
                {destination && <ButtonLink to={destination}>Review notification</ButtonLink>}
              </article>;
            })}</div>
          )}
        </Card>
      </>}
    </main>
  );
}
