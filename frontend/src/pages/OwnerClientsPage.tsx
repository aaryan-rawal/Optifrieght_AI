import { useEffect, useMemo, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import type { OwnerClient } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

export function OwnerClientsPage() {
  usePageTitle("Clients");
  const { user, token } = useAuth();
  const [clients, setClients] = useState<OwnerClient[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function load() {
    if (!token) return;
    setError("");
    try {
      setClients(await api.listOwnerClients(token));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Client registrations could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  const visible = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    if (!term) return clients;
    return clients.filter((client) => [
      client.name,
      client.email,
      client.phone,
      client.id,
    ].some((value) => String(value ?? "").toLocaleLowerCase().includes(term)));
  }, [clients, search]);

  async function decide(clientId: string, decision: "approve" | "deny") {
    if (!token) return;
    setBusy(clientId);
    setError("");
    try {
      await api.reviewOwnerClient(token, clientId, decision);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The client decision could not be saved.");
    } finally {
      setBusy("");
    }
  }

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;

  return (
    <div className="page stack-lg">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform Owner</span>
          <h1>Clients</h1>
          <p className="muted">Search client accounts and review pending registrations once.</p>
        </div>
      </header>
      <TextField label="Search clients" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name, email, phone, or ID" />
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading ? <p className="empty" role="status">Loading clients…</p> : visible.length === 0 ? (
        <p className="empty">{clients.length === 0 ? "No clients found." : "No clients match this search."}</p>
      ) : (
        <div className="owner-directory">
          {visible.map((client) => (
            <Card key={client.id} className="owner-directory__card">
              <div className="owner-directory__identity">
                <div className="profile-avatar" aria-hidden="true">{client.name.trim().slice(0, 1).toUpperCase()}</div>
                <div>
                  <h2><Link to={`/owner/clients/${client.id}`}>{client.name}</Link></h2>
                  <p className="small muted">{client.email}{client.phone ? ` · ${client.phone}` : ""}</p>
                  <p className="small muted">ID: {client.id}</p>
                </div>
                <span className="badge">{client.approval_status}</span>
              </div>
              {client.approval_status === "pending" && (
                <div className="row">
                  <Button variant="primary" className="owner-approval-button" disabled={!!busy} onClick={() => void decide(client.id, "approve")}>
                    {busy === client.id ? "Saving…" : "APPROVE"}
                  </Button>
                  <Button variant="danger" className="owner-deny-button" disabled={!!busy} onClick={() => void decide(client.id, "deny")}>
                    DENY
                  </Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
