import { useCallback, useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "../api/client";
import { apiUrl } from "../api/apiUrl";
import { useAuth } from "../auth/AuthProvider";
import { roleLabel } from "../auth/roleLabels";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

type Company = { id: string; name: string; status: string; created_at: string; profile?: Record<string, unknown> };
type Notice = { id: string; kind: string; title: string; message: string; read_at: string | null; created_at: string };
type CargoRequest = { id: string; driver_user_id: string; cargo_id: string; status: string; requested_at: string; reviewed_by?: string | null; review_note?: string | null };
type DriverRequest = { id: string; cargo_id: string; cargo_title: string; category: string; status: string; requested_at: string; reviewed_at: string | null; review_note: string | null };
type Cargo = { id: string; title: string; category: string; weight_kg: number | null; pickup: Record<string, unknown>; drop: Record<string, unknown>; hazardous: boolean };
type Audit = { id: string; action: string; entity_type: string; entity_id: string; actor_user_id: string | null; created_at: string; details: Record<string, unknown> };

async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (init.body) headers.set("Content-Type", "application/json");
  const response = await fetch(apiUrl(`/api${path}`), { ...init, headers });
  const body: unknown = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body && typeof body === "object" && "detail" in body
      ? (body as { detail?: unknown }).detail
      : undefined;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  return body as T;
}

function locationName(place: Record<string, unknown>): string {
  return typeof place.name === "string" ? place.name : "Location unavailable";
}

export function PortalsPage() {
  usePageTitle("Role operations");
  const { user, token } = useAuth();
  const [companies, setCompanies] = useState<Company[]>([]);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [cargo, setCargo] = useState<Cargo[]>([]);
  const [requests, setRequests] = useState<CargoRequest[]>([]);
  const [driverRequests, setDriverRequests] = useState<DriverRequest[]>([]);
  const [assignments, setAssignments] = useState<Cargo[]>([]);
  const [audit, setAudit] = useState<Audit[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");

  const role = user?.role ?? "";
  const platform = ["platform_owner", "platform_admin", "admin"].includes(role);
  const driver = role === "driver";
  const companyAdmin = ["organization_owner", "organization_admin", "organization_manager", "organization_staff", "cargo_owner"].includes(role);

  const load = useCallback(async () => {
    if (!token || api.mode === "mock") return;
    setError("");
    try {
      const notificationResponse = await request<{ items: Notice[] }>("/notifications", token);
      setNotices(notificationResponse.items || []);
      if (platform) {
        setCompanies(await request<Company[]>("/companies", token));
        setAudit(await request<Audit[]>("/platform/audit?limit=100", token));
      }
      if (companyAdmin) setRequests(await request<CargoRequest[]>("/company/cargo-requests", token));
      if (driver) {
        setCargo(await request<Cargo[]>("/driver/cargo", token));
        setAssignments(await request<Cargo[]>("/driver/assignments", token));
        setDriverRequests(await request<DriverRequest[]>("/driver/cargo-requests", token));
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load portal data.");
    }
  }, [token, platform, companyAdmin, driver]);

  useEffect(() => {
    if (api.mode === "mock") return;
    void load();
    const intervalId = window.setInterval(() => void load(), 15_000);
    return () => window.clearInterval(intervalId);
  }, [load]);

  async function review(id: string, decision: string) {
    if (!token) return;
    setBusy(id);
    setError("");
    try {
      const path = platform ? `/platform/companies/${id}/review` : `/company/cargo-requests/${id}/review`;
      await request(path, token, {
        method: platform ? "PUT" : "POST",
        body: JSON.stringify({ decision, note: note || null }),
      });
      setNote("");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Action failed.");
    } finally {
      setBusy("");
    }
  }

  async function markNoticeRead(id: string) {
    if (!token) return;
    try {
      await request(`/notifications/${id}/read`, token, { method: "POST" });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to mark notification read.");
    }
  }

  async function markAllNoticesRead() {
    if (!token) return;
    setBusy("notifications");
    try {
      await request("/notifications/read-all", token, { method: "POST" });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to mark notifications read.");
    } finally {
      setBusy("");
    }
  }

  async function requestCargo(id: string) {
    if (!token) return;
    setBusy(id);
    setError("");
    try {
      await request(`/driver/cargo/${id}/request`, token, { method: "POST" });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to request cargo.");
    } finally {
      setBusy("");
    }
  }

  async function cancelDriverRequest(id: string) {
    if (!token) return;
    setBusy(id);
    setError("");
    try {
      await request(`/driver/cargo-requests/${id}/cancel`, token, { method: "POST" });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to cancel cargo request.");
    } finally {
      setBusy("");
    }
  }

  if (!user || !token) return <Navigate to="/login" replace />;
  const title = platform
    ? "Platform operations"
    : driver
      ? "Driver operations"
      : companyAdmin
        ? "Company operations"
        : "Role operations";

  return (
    <div className="page stack-lg portal-operations">
      <header className="page-head">
        <div>
          <span className="eyebrow">Role workspace</span>
          <h1>{title}</h1>
          <p className="muted">Signed in as {user.name} · {roleLabel(user.role)}</p>
        </div>
      </header>

      {error && <p className="banner banner--warn" role="alert">{error}</p>}

      {api.mode === "mock" ? (
        <Card title="Server-backed role workflows">
          <p className="banner banner--demo">
            Company approvals, driver requests, assignments, notifications, and audit history require the live API. Demo mode only stores standalone matching data in this browser.
          </p>
          <p className="small">Set <code>VITE_API_MODE=http</code> and start the backend to use these workflows.</p>
        </Card>
      ) : (
        <>
          {platform && (
            <Card title="Company approvals and access">
              <p className="muted small">Review applications and company profile submissions. Decisions are recorded by the server.</p>
              <label className="field">
                <span className="field__label">Review note (optional)</span>
                <textarea className="textarea" value={note} onChange={(event) => setNote(event.target.value)} />
              </label>
              {companies.length === 0 ? <p className="empty">No companies found.</p> : (
                <div className="portal-operations__list">
                  {companies.map((company) => (
                    <article key={company.id} className="portal-operations__item">
                      <div className="portal-operations__item-head">
                        <div>
                          <h3>{company.name}</h3>
                          <p className="small muted">Registered {new Date(company.created_at).toLocaleString()}</p>
                        </div>
                        <span className="badge">{company.status.replace(/_/g, " ")}</span>
                      </div>
                      <div className="row">
                        {company.status === "pending_owner_approval" && <Button disabled={!!busy} onClick={() => void review(company.id, "approve")}>Approve initial</Button>}
                        {company.status === "pending_profile_review" && <Button disabled={!!busy} onClick={() => void review(company.id, "approve")}>Approve profile</Button>}
                        {!["rejected", "blacklisted"].includes(company.status) && <Button variant="danger" disabled={!!busy} onClick={() => void review(company.id, "blacklist")}>Blacklist</Button>}
                        {["blacklisted", "rejected"].includes(company.status) && <Button disabled={!!busy} onClick={() => void review(company.id, "restore")}>Restore</Button>}
                        {company.status !== "rejected" && <Button disabled={!!busy} onClick={() => void review(company.id, "reject")}>Reject</Button>}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </Card>
          )}

          {platform && (
            <Card title="Platform audit history">
              {audit.length === 0 ? <p className="empty">No audit events recorded.</p> : (
                <div className="portal-operations__list">
                  {audit.map((entry) => (
                    <article key={entry.id} className="portal-operations__item">
                      <strong>{entry.action.replace(/_/g, " ")}</strong>
                      <p className="small">{entry.entity_type} · {entry.entity_id}</p>
                      <span className="field__hint">{entry.actor_user_id || "System"} · {new Date(entry.created_at).toLocaleString()}</span>
                    </article>
                  ))}
                </div>
              )}
            </Card>
          )}

          {companyAdmin && (
            <Card title="Driver cargo requests">
              <p className="muted small">Requests are scoped to your company. Review each pending request once.</p>
              {requests.length === 0 ? <p className="empty">No driver requests yet.</p> : (
                <div className="portal-operations__list">
                  {requests.map((requestItem) => (
                    <article key={requestItem.id} className="portal-operations__item">
                      <div className="portal-operations__item-head">
                        <strong>Cargo request</strong>
                        <span className="badge">{requestItem.status}</span>
                      </div>
                      <p className="small">Driver {requestItem.driver_user_id} · Cargo {requestItem.cargo_id}</p>
                      <span className="field__hint">{new Date(requestItem.requested_at).toLocaleString()}</span>
                      {requestItem.status === "pending" && (
                        <div className="row">
                          <Button variant="ink" disabled={!!busy} onClick={() => void review(requestItem.id, "approve")}>Approve</Button>
                          <Button variant="danger" disabled={!!busy} onClick={() => void review(requestItem.id, "reject")}>Reject</Button>
                        </div>
                      )}
                      {requestItem.review_note && <p className="small">Review note: {requestItem.review_note}</p>}
                    </article>
                  ))}
                </div>
              )}
            </Card>
          )}

          {driver && (
            <Card title="Approved cargo assignments">
              {assignments.length === 0 ? <p className="empty">No approved cargo assignments yet.</p> : (
                <div className="portal-operations__list">
                  {assignments.map((item) => (
                    <article key={item.id} className="portal-operations__item">
                      <div className="portal-operations__item-head">
                        <h3>{item.title}</h3><span className="badge badge--info">Assigned</span>
                      </div>
                      <p className="small">{item.category} · {item.weight_kg ?? "Weight not provided"} kg</p>
                      <p className="small">{locationName(item.pickup)} → {locationName(item.drop)}</p>
                    </article>
                  ))}
                </div>
              )}
            </Card>
          )}

          {driver && (
            <Card title="My cargo requests">
              {driverRequests.length === 0 ? <p className="empty">You have not requested cargo yet.</p> : (
                <div className="portal-operations__list">
                  {driverRequests.map((item) => (
                    <article key={item.id} className="portal-operations__item">
                      <div className="portal-operations__item-head">
                        <h3>{item.cargo_title}</h3><span className="badge">{item.status}</span>
                      </div>
                      <p className="small">{item.category} · Requested {new Date(item.requested_at).toLocaleString()}</p>
                      {item.review_note && <p className="small">{item.review_note}</p>}
                      {item.status === "pending" && <Button disabled={!!busy} onClick={() => void cancelDriverRequest(item.id)}>Cancel request</Button>}
                    </article>
                  ))}
                </div>
              )}
            </Card>
          )}

          {driver && (
            <Card title="Company cargo listings">
              <p className="muted small">Request a listing from your organization. Assignment requires administrator approval.</p>
              {cargo.length === 0 ? <p className="empty">No available company cargo is listed.</p> : (
                <div className="portal-operations__list">
                  {cargo.map((item) => (
                    <article key={item.id} className="portal-operations__item">
                      <div className="portal-operations__item-head">
                        <h3>{item.title}</h3>
                        {item.hazardous && <span className="badge badge--rejected">Hazardous</span>}
                      </div>
                      <p className="small">{item.category} · {item.weight_kg ?? "Weight not provided"} kg</p>
                      <p className="small">{locationName(item.pickup)} → {locationName(item.drop)}</p>
                      <Button variant="ink" disabled={!!busy} onClick={() => void requestCargo(item.id)}>Request cargo</Button>
                    </article>
                  ))}
                </div>
              )}
            </Card>
          )}

          <Card
            title="In-portal notifications"
            actions={notices.some((item) => !item.read_at) ? (
              <Button small disabled={busy === "notifications"} onClick={() => void markAllNoticesRead()}>
                {busy === "notifications" ? "Updating…" : "Mark all as read"}
              </Button>
            ) : undefined}
          >
            <p className="muted small">Refreshes automatically every 15 seconds.</p>
            {notices.length === 0 ? <p className="empty">No notifications.</p> : (
              <div className="portal-operations__list">
                {notices.map((item) => (
                  <article key={item.id} className={`portal-operations__item ${item.read_at ? "portal-operations__item--read" : ""}`}>
                    <div className="portal-operations__item-head">
                      <strong>{item.title}</strong>
                      {!item.read_at && <Button small onClick={() => void markNoticeRead(item.id)}>Mark read</Button>}
                    </div>
                    <p className="small">{item.message}</p>
                    <span className="field__hint">{new Date(item.created_at).toLocaleString()} · {item.kind.replace(/_/g, " ")}</span>
                  </article>
                ))}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
