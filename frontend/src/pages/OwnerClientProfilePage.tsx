import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import type { OwnerClientProfile, OwnerClientShipment } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { OwnerAccountControls } from "../components/OwnerAccountControls";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

function valueOrMissing(value: string | null | undefined): string {
  return value?.trim() || "Not provided";
}

function ClientShipmentList({
  clientId,
  phase,
}: {
  clientId: string;
  phase: "current" | "past";
}) {
  const { token } = useAuth();
  const [query, setQuery] = useState("");
  const [shipments, setShipments] = useState<OwnerClientShipment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const title = phase === "current" ? "Current Cargo Shipments" : "Past Cargo Shipments";

  useEffect(() => {
    let active = true;
    if (!token) {
      setLoading(false);
      return () => { active = false; };
    }
    const timer = window.setTimeout(() => {
      setLoading(true);
      setError("");
      void api.listOwnerClientShipments(token, clientId, phase, query.trim())
        .then((rows) => { if (active) setShipments(rows); })
        .catch((cause: unknown) => {
          if (active) setError(cause instanceof Error ? cause.message : `${title} could not be loaded.`);
        })
        .finally(() => { if (active) setLoading(false); });
    }, 200);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [clientId, phase, query, title, token]);

  return (
    <Card title={title}>
      <div className="stack">
        <TextField
          label={`Search ${phase} shipments`}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Cargo, route, status or shipment ID"
        />
        {error && <p className="banner banner--warn" role="alert">{error}</p>}
        {loading ? <p className="muted" role="status">Loading shipments…</p> : shipments.length === 0 ? (
          <p className="empty">No {phase} cargo shipments were found.</p>
        ) : (
          <div className="owner-directory">
            {shipments.map((shipment) => (
              <article className="owner-shipment-row" key={shipment.id}>
                <div>
                  <h3>{shipment.cargo_title || "Cargo shipment"}</h3>
                  <p>{shipment.cargo_category || "Category not provided"} · {shipment.route_name}</p>
                  <p className="small muted">
                    {new Date(shipment.created_at).toLocaleString()} · {shipment.status.replace(/_/g, " ")}
                  </p>
                </div>
                <Link to={`/owner/clients/${clientId}/shipments/${shipment.id}`}>Inspect shipment</Link>
              </article>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}

export function OwnerClientProfilePage() {
  const { user, token } = useAuth();
  const { id } = useParams();
  const [client, setClient] = useState<OwnerClientProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  usePageTitle(client?.name ?? "Client profile");

  const load = useCallback(async (showLoading = true) => {
    if (!token || !id) return;
    if (showLoading) setLoading(true);
    setError("");
    try {
      setClient(await api.getOwnerClient(token, id));
    } catch (cause) {
      setClient(null);
      setError(cause instanceof Error ? cause.message : "The client profile could not be loaded.");
    } finally {
      if (showLoading) setLoading(false);
    }
  }, [id, token]);

  useEffect(() => { void load(); }, [load]);

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;

  const review = async (decision: "approve" | "deny") => {
    if (!token || !id) return;
    setBusy(true);
    setError("");
    try {
      await api.reviewOwnerClient(token, id, decision);
      await load(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The client registration decision could not be saved.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page stack-lg">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform Owner · Clients</span>
          <h1>{client?.name ?? "Client profile"}</h1>
          <p className="muted">Read-only identity and shipment inspection. Shipment acceptance is not managed here.</p>
        </div>
        <Link to="/owner/clients">Back to clients</Link>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading ? (
        <Card title="Loading client"><p className="muted" role="status">Loading persisted client details…</p></Card>
      ) : !client ? (
        <Card title="Client unavailable"><p className="empty">The client could not be found.</p></Card>
      ) : (
        <>
          {client.approval_status === "pending" && (
            <Card title="Registration approval">
              <p>This client registration is pending Platform Owner review.</p>
              <div className="row">
                <Button className="owner-approval-button" disabled={busy} onClick={() => void review("approve")}>APPROVE</Button>
                <Button className="owner-deny-button" disabled={busy} onClick={() => void review("deny")}>DENY</Button>
              </div>
            </Card>
          )}
          <div className="owner-detail-grid">
            <Card title="Client profile">
              {client.logo_url && <img className="owner-directory__logo" src={client.logo_url} alt={`${client.name} logo`} />}
              <dl className="kv">
                <dt>Name</dt><dd>{client.name}</dd>
                <dt>Email</dt><dd>{client.email}</dd>
                <dt>Phone</dt><dd>{valueOrMissing(client.phone)}</dd>
                <dt>Phone verified</dt><dd>{client.phone_verified ? "Yes" : "No"}</dd>
                <dt>Address</dt><dd>{valueOrMissing(client.address)}</dd>
                <dt>Company</dt><dd>{valueOrMissing(client.company_name)}</dd>
                <dt>Company address</dt><dd>{valueOrMissing(client.company_address)}</dd>
                <dt>Registration</dt><dd>{new Date(client.created_at).toLocaleString()}</dd>
                <dt>Approval state</dt><dd>{client.approval_status}</dd>
                <dt>Subscription</dt>
                <dd>{client.subscription
                  ? `${client.subscription.plan} · ${client.subscription.status}`
                  : "No subscription record"}</dd>
              </dl>
            </Card>
            <OwnerAccountControls
              targetType="client"
              targetId={client.id}
              blacklisted={client.blacklisted ?? false}
              banned={client.banned ?? false}
              blacklistReason={client.blacklist_reason}
              banReason={client.ban_reason}
              onChanged={() => load(false)}
            />
          </div>
          <div className="owner-detail-grid owner-detail-grid--shipments">
            <ClientShipmentList clientId={client.id} phase="current" />
            <ClientShipmentList clientId={client.id} phase="past" />
          </div>
        </>
      )}
    </div>
  );
}
