import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { listAdminCargoRequests, reviewAdminCargoRequest, type AdminCargoRequest } from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

export function AdminCargoRequestsPage() {
  usePageTitle("Driver cargo requests");
  const { user, token } = useAuth();
  const [requests, setRequests] = useState<AdminCargoRequest[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState("");

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      setRequests(await listAdminCargoRequests(token));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Cargo requests could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  async function decide(item: AdminCargoRequest, decision: "approve" | "reject") {
    if (!token) return;
    setBusy(item.id);
    setError("");
    setNotice("");
    try {
      const result = await reviewAdminCargoRequest(token, item.id, decision, notes[item.id]?.trim());
      setNotice(result.status === "approved"
        ? `Request approved and shipment ${result.shipment_id || ""} assigned.`
        : "Request rejected.");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Cargo request could not be reviewed.");
    } finally {
      setBusy("");
    }
  }

  if (user?.role !== "organization_admin") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Driver cargo requests">
      <p className="banner banner--demo">This queue requires persisted Driver requests and verified route records.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head"><div><span className="eyebrow">Assigned Admin team</span><h1>Driver cargo requests</h1>
        <p className="muted">Only requests from Drivers assigned to your team are shown. Approval assigns the cargo and creates a delivery.</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button></header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {loading && <p className="empty" role="status">Loading requests…</p>}
      {!loading && requests.length === 0 && <p className="empty">No Driver cargo requests are available.</p>}
      <section className="stack" aria-label="Requests">
        {requests.map((item) => (
          <Card key={item.id} title={item.cargo_title}>
            <div className="portal-operations__item-head">
              <span className="small">Driver: <strong>{item.driver_name}</strong></span>
              <span className="badge">{item.status}</span>
            </div>
            <p>{item.category} · {item.weight_kg?.toLocaleString() ?? "Weight unknown"} kg</p>
            <p><strong>Pickup:</strong> {item.pickup.name}</p>
            <p><strong>Drop:</strong> {item.drop.name}</p>
            <p><strong>Original route:</strong> {item.route_name || "Unavailable"}</p>
            <p className="small muted">Requested {new Date(item.requested_at).toLocaleString()}</p>
            {item.match && <details>
              <summary>Route eligibility checks · {item.match.eligible}</summary>
              <ul>{item.match.checks.map((check) => <li key={check.rule_code}>
                <strong>{check.label}</strong>: {check.verdict} — {check.message}
              </li>)}</ul>
              <p>Combined road detour: {item.match.total_excursion_km === null ? "unknown" : `${item.match.total_excursion_km.toFixed(2)} km`}</p>
            </details>}
            {item.status === "pending" && <>
              <TextField label="Review note (optional)" value={notes[item.id] || ""}
                onChange={(event) => setNotes((current) => ({ ...current, [item.id]: event.target.value }))} />
              <div className="row">
                <Button variant="primary" disabled={!!busy || !item.match || item.match.eligible !== "pass"}
                  onClick={() => void decide(item, "approve")}>{busy === item.id ? "Saving…" : "Approve and assign"}</Button>
                <Button variant="danger" disabled={!!busy}
                  onClick={() => void decide(item, "reject")}>Reject</Button>
              </div>
            </>}
            {item.status !== "pending" && item.review_note && <p className="muted">Review note: {item.review_note}</p>}
          </Card>
        ))}
      </section>
    </main>
  );
}
