import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import {
  cancelDriverCargoRequest,
  listDriverCargoRequests,
  type DriverCargoRequest,
} from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

export function DriverCargoRequestsPage() {
  usePageTitle("Cargo requests");
  const { user, token } = useAuth();
  const [requests, setRequests] = useState<DriverCargoRequest[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState("");

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      setRequests(await listDriverCargoRequests(token));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Cargo request history could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  async function cancel(item: DriverCargoRequest) {
    if (!token) return;
    setBusy(item.id);
    setError("");
    try {
      await cancelDriverCargoRequest(token, item.id);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Pending request could not be cancelled.");
    } finally {
      setBusy("");
    }
  }

  if (user?.role !== "driver") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Cargo requests">
      <p className="banner banner--demo">Request history requires persisted Driver requests.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head"><div><span className="eyebrow">Driver portal</span><h1>Cargo requests</h1>
        <p className="muted">Follow requests sent to your assigned Company Admin.</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button></header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && <p className="empty" role="status">Loading cargo requests…</p>}
      {!loading && requests.length === 0 && <p className="empty">No cargo requests submitted.</p>}
      <section className="stack">
        {requests.map((item) => <Card title={item.cargo_title} key={item.id}>
          <div className="portal-operations__item-head"><span>{item.category}</span><span className="badge">{item.status}</span></div>
          <p>Requested {new Date(item.requested_at).toLocaleString()}</p>
          {item.reviewed_at && <p>Reviewed {new Date(item.reviewed_at).toLocaleString()}</p>}
          {item.review_note && <p>Admin note: {item.review_note}</p>}
          {item.status === "pending" && <Button variant="danger" disabled={!!busy} onClick={() => void cancel(item)}>
            {busy === item.id ? "Cancelling…" : "Cancel request"}
          </Button>}
        </Card>)}
      </section>
    </main>
  );
}
