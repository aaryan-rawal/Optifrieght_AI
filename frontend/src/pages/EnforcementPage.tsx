import { useCallback, useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { api } from "../api/client";
import { apiUrl } from "../api/apiUrl";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

type Profile = {
  id: string;
  name: string;
  role: string;
  organization_id?: string | null;
  organization_name?: string | null;
  driver_id?: string;
  blacklisted: boolean;
  banned: boolean;
  active_strikes?: number;
};
type Company = { id: string; name: string; status: string; banned?: boolean };
type Report = { id: string; shipment_id: string; driver_id: string; reason?: string | null; status: string; created_at: string };
type Strike = { id: string; driver_id: string; reason: string; active: boolean; created_at: string; challenge_expires_at?: string | null; removal_reason?: string | null };
type Challenge = { id: string; strike_id: string; explanation: string; status: string; review_note?: string | null };
type StrikeNotification = { id: string; kind: string; payload: { strike_id?: string } };
type ShipmentOption = {
  shipment_id: string;
  shipment_status: string;
  driver_id: string;
  driver_name: string;
  company_id: string;
  driver_user_id?: string | null;
  company_owner_user_id: string;
};

async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (init.body) headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(apiUrl(`/api${path}`), { ...init, headers });
  } catch {
    throw new Error("Cannot reach the server. Check that the backend is running.");
  }
  const body: unknown = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body && typeof body === "object" && "detail" in body
      ? (body as { detail?: unknown }).detail
      : undefined;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  return body as T;
}

function blacklistTarget(profile: Profile): string | null {
  if (profile.role === "driver") return profile.driver_id ? `driver/${profile.driver_id}` : null;
  if (["organization_admin", "organization_manager", "organization_staff"].includes(profile.role)) {
    return `admin/${profile.id}`;
  }
  return null;
}

function banTarget(profile: Profile, platform: boolean): string | null {
  if (profile.role === "driver") return profile.driver_id ? `driver/${profile.driver_id}` : null;
  if (profile.role === "client") return platform ? `client/${profile.id}` : null;
  if (["organization_admin", "organization_manager", "organization_staff"].includes(profile.role)) {
    return `admin/${profile.id}`;
  }
  return platform ? `user/${profile.id}` : null;
}

export function EnforcementPage() {
  usePageTitle("Safety and profiles");
  const { user, token } = useAuth();
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [shipments, setShipments] = useState<ShipmentOption[]>([]);
  const [acceptedCompanies, setAcceptedCompanies] = useState<Company[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [strikes, setStrikes] = useState<Strike[]>([]);
  const [challenges, setChallenges] = useState<Challenge[]>([]);
  const [strikeNotifications, setStrikeNotifications] = useState<StrikeNotification[]>([]);
  const [blacklists, setBlacklists] = useState<Record<string, unknown>[]>([]);
  const [bans, setBans] = useState<Record<string, unknown>[]>([]);
  const [profileDetail, setProfileDetail] = useState<Record<string, unknown> | null>(null);
  const [reportReasons, setReportReasons] = useState<Record<string, string>>({});
  const [challengeTexts, setChallengeTexts] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  const role = user?.role ?? "";
  const platform = role === "platform_owner";
  const companyOwner = role === "organization_owner";
  const companyAdmin = role === "organization_admin";
  const companyManager = companyOwner || companyAdmin;
  const driver = role === "driver";
  const client = role === "client";

  const load = useCallback(async () => {
    if (!token || api.mode === "mock") return;
    setError("");
    try {
      if (platform || companyManager) setProfiles(await request<Profile[]>("/profiles", token));
      if (platform) {
        setCompanies(await request<Company[]>("/companies", token));
        setReports(await request<Report[]>("/reports", token));
        setStrikes(await request<Strike[]>("/strikes", token));
        setChallenges(await request<Challenge[]>("/challenges", token));
        setBlacklists(await request<Record<string, unknown>[]>("/blacklists", token));
        setBans(await request<Record<string, unknown>[]>("/bans", token));
      } else if (companyManager) {
        setReports(await request<Report[]>("/reports", token));
        setStrikes(await request<Strike[]>("/strikes", token));
        setChallenges(await request<Challenge[]>("/challenges", token));
        setBlacklists(await request<Record<string, unknown>[]>("/blacklists", token));
        setBans(await request<Record<string, unknown>[]>("/bans", token));
      } else if (driver) {
        const [driverStrikes, driverChallenges, notificationList] = await Promise.all([
          request<Strike[]>("/strikes", token),
          request<Challenge[]>("/challenges", token),
          request<{ items: StrikeNotification[] }>("/notifications", token),
        ]);
        setStrikes(driverStrikes);
        setChallenges(driverChallenges);
        setStrikeNotifications(notificationList.items.filter((item) => item.kind === "driver_strike"));
      } else if (client) {
        setShipments(await request<ShipmentOption[]>("/reportable-shipments", token));
        setAcceptedCompanies(await request<Company[]>("/client/accepted-companies", token));
        setReports(await request<Report[]>("/reports", token));
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load safety and profile data.");
    }
  }, [token, platform, companyManager, driver, client]);

  useEffect(() => { void load(); }, [load]);

  async function act(key: string, path: string, body?: unknown, method = "POST") {
    if (!token) return;
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await request(path, token, body === undefined ? { method } : { method, body: JSON.stringify(body) });
      setNotice("Saved.");
      setReason("");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Action failed.");
    } finally {
      setBusy("");
    }
  }

  async function openProfile(path: string) {
    if (!token) return;
    setError("");
    try {
      setProfileDetail(await request<Record<string, unknown>>(path, token));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Profile is unavailable.");
    }
  }

  if (!user || !token) return <Navigate to="/login" replace />;
  if (api.mode === "mock") {
    return <main className="page"><Card title="Server-backed safety workflows">
      <p className="banner banner--demo">Reports, strikes, blacklists, permanent bans, and protected profiles require the live API.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Safety and account access</span><h1>Profiles and enforcement</h1>
          <p className="muted">Actions are role-checked by the backend and recorded as history.</p></div>
        <Button onClick={() => void load()}>Refresh</Button>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {(platform || companyOwner || companyAdmin) && (
        <label className="field">
          <span className="field__label">Reason for blacklist or ban</span>
          <textarea className="textarea" value={reason} onChange={(event) => setReason(event.target.value)} />
        </label>
      )}

      {client && <>
        <Card title="Report an assigned driver">
          <p className="muted small">Only shipments containing your cargo and having an assigned driver are listed. A reason is required; a report becomes a strike only after Company Admin acceptance.</p>
          {shipments.length === 0 ? <p className="empty">No accepted shipment with an assigned driver is currently reportable.</p> : (
            <div className="portal-operations__list">{shipments.map((item) => (
              <article className="portal-operations__item" key={item.shipment_id}>
                <h3>{item.driver_name}</h3>
                <p className="small">Shipment {item.shipment_id} · {item.shipment_status}</p>
                <div className="row">
                  {item.driver_user_id && <Button small onClick={() => void openProfile(`/profiles/${item.driver_user_id}`)}>View driver profile</Button>}
                  <Button small onClick={() => void openProfile(`/profiles/companies/${item.company_id}`)}>View company profile</Button>
                </div>
                <label className="field">
                  <span className="field__label">Report reason</span>
                  <textarea className="textarea" value={reportReasons[item.shipment_id] || ""}
                    onChange={(event) => setReportReasons((current) => ({ ...current, [item.shipment_id]: event.target.value }))} />
                </label>
                <Button variant="danger" disabled={!!busy || (reportReasons[item.shipment_id] || "").trim().length < 5}
                  onClick={() => void act(`report-${item.shipment_id}`, "/reports", {
                    shipment_id: item.shipment_id, reason: reportReasons[item.shipment_id].trim(),
                  })}>Submit report</Button>
              </article>
            ))}</div>
          )}
        </Card>
        <Card title="Companies from accepted shipments">
          {acceptedCompanies.length === 0 ? <p className="empty">No accepted company profiles are available yet.</p> : (
            <div className="portal-operations__list">{acceptedCompanies.map((company) => (
              <article className="portal-operations__item" key={company.id}>
                <strong>{company.name}</strong><p className="small">{company.status.replace(/_/g, " ")}</p>
                <Button small onClick={() => void openProfile(`/profiles/companies/${company.id}`)}>View company profile</Button>
              </article>
            ))}</div>
          )}
        </Card>
        <Card title="My reports">
          {reports.length === 0 ? <p className="empty">No reports submitted.</p> : reports.map((item) => (
            <article key={item.id} className="portal-operations__item">
              <strong>Shipment {item.shipment_id}</strong><p>{item.reason}</p><span className="badge">{item.status}</span>
            </article>
          ))}
        </Card>
      </>}

      {driver && <>
        <Card title="My strikes and challenge history">
          {strikes.length === 0 ? <p className="empty">No strikes recorded.</p> : (
            <div className="portal-operations__list">{strikes.map((strike) => (
              <article className="portal-operations__item" key={strike.id}>
                <div className="portal-operations__item-head"><strong>{strike.active ? "Active strike" : "Removed strike"}</strong>
                  <span className="badge">{new Date(strike.created_at).toLocaleString()}</span></div>
                <p>{strike.reason}</p>
                {strike.active && <p className="small muted">
                  Challenge deadline: {strike.challenge_expires_at ? new Date(strike.challenge_expires_at).toLocaleString() : "Unavailable"}
                </p>}
                {strike.removal_reason && <p className="small">Removal history: {strike.removal_reason}</p>}
                {strike.active && (() => {
                  const notification = strikeNotifications.find((item) => item.payload.strike_id === strike.id);
                  const expired = !strike.challenge_expires_at || Date.parse(strike.challenge_expires_at) <= Date.now();
                  return <label className="field"><span className="field__label">Written challenge</span>
                  <textarea className="textarea" value={challengeTexts[strike.id] || ""}
                    onChange={(event) => setChallengeTexts((current) => ({ ...current, [strike.id]: event.target.value }))} />
                  {!notification && <span className="field__hint">The original strike notification is unavailable; a challenge cannot be submitted without it.</span>}
                  {expired && <span className="field__hint">The 24-hour challenge window has expired.</span>}
                  <Button disabled={!!busy || !notification || expired || (challengeTexts[strike.id] || "").trim().length < 10}
                    onClick={() => void act(`challenge-${strike.id}`, `/strikes/${strike.id}/challenge`, {
                      explanation: challengeTexts[strike.id].trim(),
                      notification_id: notification?.id,
                    })}>Challenge strike</Button>
                </label>;
                })()}
              </article>
            ))}</div>
          )}
        </Card>
        <Card title="My challenge history">
          {challenges.length === 0 ? <p className="empty">No strike challenges submitted.</p> : challenges.map((item) => (
            <article key={item.id} className="portal-operations__item">
              <p>{item.explanation}</p><span className="badge">{item.status}</span>
              {item.review_note && <p className="small">Admin note: {item.review_note}</p>}
            </article>
          ))}
        </Card>
      </>}

      {(platform || companyManager) && <>
        {companyOwner && <Card title="Your company profile">
          <p className="muted small">Private registration identifiers are intentionally excluded from profile responses.</p>
          <Button small onClick={() => void openProfile("/profiles/company")}>View company profile</Button>
        </Card>}
        <Card title="Accessible profiles">
          <p className="muted small">Contact details and identity fingerprints are never shown here.</p>
          {profiles.length === 0 ? <p className="empty">No profiles are available.</p> : (
            <div className="portal-operations__list">{profiles.map((profile) => {
              const blacklist = blacklistTarget(profile);
              const ban = banTarget(profile, platform);
              const canBlacklist = blacklist && (platform || companyOwner && ["driver", "admin"].some((part) => blacklist.startsWith(`${part}/`))
                || companyAdmin && blacklist.startsWith("driver/"));
              const canBan = ban && (platform || companyOwner && ["driver/", "admin/"].some((part) => ban.startsWith(part))
                || companyAdmin && ban.startsWith("driver/"));
              const detailsPath = profile.role === "driver" && profile.driver_id
                ? `/profiles/drivers/${profile.driver_id}` : `/profiles/${profile.id}`;
              return <article className="portal-operations__item" key={profile.id}>
                <div className="portal-operations__item-head">
                  <div><strong>{profile.name}</strong><p className="small muted">{profile.role.replace(/_/g, " ")} · {profile.organization_name || profile.organization_id || "No company"}</p></div>
                  <span className="badge">{profile.banned ? "banned" : profile.blacklisted ? "blacklisted" : `${profile.active_strikes ?? 0} strikes`}</span>
                </div>
                <div className="row">
                  <Button small onClick={() => void openProfile(detailsPath)}>View profile</Button>
                  {canBlacklist && !profile.banned && <Button small variant={profile.blacklisted ? "default" : "danger"}
                    disabled={!!busy || (!profile.blacklisted && reason.trim().length < 5)}
                    onClick={() => void act(`blacklist-${profile.id}`, `/blacklists/${blacklist}`, {
                      action: profile.blacklisted ? "reinstate" : "blacklist", reason: reason || null,
                    })}>{profile.blacklisted ? "Remove blacklist / reinstate" : "Blacklist"}</Button>}
                  {canBan && profile.id !== user.id && !profile.banned && <Button small variant="danger" disabled={!!busy || reason.trim().length < 5}
                    onClick={() => void act(`ban-${profile.id}`, `/bans/${ban}`, { reason })}>Permanent ban</Button>}
                  {!platform && profile.role === "driver" && profile.active_strikes !== undefined && profile.active_strikes > 0
                    && <span className="small">{profile.active_strikes} active strikes</span>}
                </div>
              </article>;
            })}</div>
          )}
        </Card>

        {platform && <Card title="Company blacklist and permanent bans">
          {companies.length === 0 ? <p className="empty">No companies found.</p> : (
            <div className="portal-operations__list">{companies.map((company) => (
              <article className="portal-operations__item" key={company.id}>
                <div className="portal-operations__item-head"><strong>{company.name}</strong><span className="badge">{company.status.replace(/_/g, " ")}</span></div>
                <div className="row">
                  {company.status !== "blacklisted" && company.status !== "banned" && <Button small variant="danger"
                    disabled={!!busy || reason.trim().length < 5}
                    onClick={() => void act(`company-blacklist-${company.id}`, `/blacklists/company/${company.id}`, { action: "blacklist", reason })}>Blacklist company</Button>}
                  {company.status === "blacklisted" && !company.banned && <Button small
                    onClick={() => void act(`company-restore-${company.id}`, `/blacklists/company/${company.id}`, { action: "reinstate" })}>Remove blacklist / reinstate</Button>}
                  {!company.banned && <Button small variant="danger" disabled={!!busy || reason.trim().length < 5}
                    onClick={() => void act(`company-ban-${company.id}`, `/bans/company/${company.id}`, { reason })}>Permanent ban</Button>}
                </div>
              </article>
            ))}</div>
          )}
        </Card>}

        {(companyAdmin || platform) && <>
          <Card title="Driver reports awaiting review">
            {reports.filter((item) => item.status === "pending").length === 0 ? <p className="empty">No pending reports.</p> : (
              <div className="portal-operations__list">{reports.filter((item) => item.status === "pending").map((item) => (
                <article className="portal-operations__item" key={item.id}>
                  <strong>Shipment {item.shipment_id}</strong><p>{item.reason}</p>
                  {companyAdmin && <div className="row">
                    <Button variant="ink" disabled={!!busy} onClick={() => void act(`report-accept-${item.id}`, `/reports/${item.id}/review`, { decision: "accept" })}>Accept as strike</Button>
                    <Button variant="danger" disabled={!!busy} onClick={() => void act(`report-reject-${item.id}`, `/reports/${item.id}/review`, { decision: "reject" })}>Reject report</Button>
                  </div>}
                </article>
              ))}</div>
            )}
          </Card>
          <Card title="Driver report history">
            {reports.length === 0 ? <p className="empty">No driver reports.</p> : (
              <div className="portal-operations__list">{reports.map((item) => (
                <article className="portal-operations__item" key={item.id}>
                  <div className="portal-operations__item-head"><strong>Shipment {item.shipment_id}</strong><span className="badge">{item.status}</span></div>
                  <p>{item.reason}</p><span className="field__hint">{new Date(item.created_at).toLocaleString()}</span>
                </article>
              ))}</div>
            )}
          </Card>
          <Card title="Strike challenges">
            {challenges.length === 0 ? <p className="empty">No strike challenges.</p> : (
              <div className="portal-operations__list">{challenges.map((item) => (
                <article className="portal-operations__item" key={item.id}>
                  <p>{item.explanation}</p><span className="badge">{item.status}</span>
                  {item.status === "pending" && companyAdmin && <div className="row">
                    <Button variant="ink" disabled={!!busy} onClick={() => void act(`challenge-accept-${item.id}`, `/challenges/${item.id}/review`, { decision: "accept", note: "Challenge accepted; strike removed." })}>Accept and remove strike</Button>
                    <Button variant="danger" disabled={!!busy} onClick={() => void act(`challenge-reject-${item.id}`, `/challenges/${item.id}/review`, { decision: "reject", note: "Challenge rejected; strike remains active." })}>Reject challenge</Button>
                  </div>}
                </article>
              ))}</div>
            )}
          </Card>
          <Card title="Strike history">
            {strikes.length === 0 ? <p className="empty">No strikes recorded.</p> : (
              <div className="portal-operations__list">{strikes.map((strike) => (
                <article className="portal-operations__item" key={strike.id}>
                  <div className="portal-operations__item-head"><strong>{strike.active ? "Active strike" : "Removed strike"}</strong><span>{strike.driver_id}</span></div>
                  <p>{strike.reason}</p>
                  {strike.active && companyAdmin && <Button small variant="danger" disabled={!!busy || reason.trim().length < 5}
                    onClick={() => void act(`strike-remove-${strike.id}`, `/strikes/${strike.id}/remove`, { reason })}>Remove strike</Button>}
                  {strike.removal_reason && <p className="small">Removal history: {strike.removal_reason}</p>}
                </article>
              ))}</div>
            )}
          </Card>
        </>}

        <Card title="Blacklist history">
          {blacklists.length === 0 ? <p className="empty">No blacklist events.</p> : blacklists.map((entry, index) => (
            <article className="portal-operations__item" key={String(entry.id || index)}>
              <strong>{String(entry.target_type)} · {String(entry.action)}</strong>
              <p className="small">{String(entry.reason || "No reason recorded")}</p>
              <span className="field__hint">{String(entry.target_id)} · {String(entry.created_at)}</span>
            </article>
          ))}
        </Card>
        <Card title="Permanent ban history">
          {bans.length === 0 ? <p className="empty">No permanent bans.</p> : bans.map((entry, index) => (
            <article className="portal-operations__item" key={String(entry.id || index)}>
              <strong>{String(entry.target_type)} · {String(entry.target_id)}</strong>
              <p>{String(entry.reason)}</p>
              {typeof entry.sms_status === "string" && <span className="badge">Ban SMS: {entry.sms_status}</span>}
              <span className="field__hint">{String(entry.created_at)}</span>
            </article>
          ))}
        </Card>
      </>}

      {profileDetail && <Card title="Profile details" actions={<Button small onClick={() => setProfileDetail(null)}>Close</Button>}>
        <dl className="kv profile-details">{Object.entries(profileDetail).map(([key, value]) => (
          <div key={key}><dt>{key.replace(/_/g, " ")}</dt><dd>{typeof value === "object" ? JSON.stringify(value) : String(value ?? "—")}</dd></div>
        ))}</dl>
      </Card>}
      <p className="small muted">Return to <Link to="/profile">your profile</Link>.</p>
    </main>
  );
}
