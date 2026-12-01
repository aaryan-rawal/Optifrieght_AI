import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { listCompanyDeliveries, type CompanyDelivery } from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

interface Props {
  role: "owner" | "admin";
  phase: "live" | "completed" | "pending_cancelled";
}

const PHASE_LABELS = {
  live: "Live deliveries",
  completed: "Completed deliveries",
  pending_cancelled: "Pending / cancelled deliveries",
} as const;

export function CompanyDeliveriesPage({ role, phase }: Props) {
  const { user, token } = useAuth();
  const expectedRole = role === "owner" ? "organization_owner" : "organization_admin";
  const title = PHASE_LABELS[phase];
  usePageTitle(title);
  const [items, setItems] = useState<CompanyDelivery[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function load(nextOffset = offset) {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      const result = await listCompanyDeliveries(token, role, phase, search.trim(), nextOffset);
      setItems(result.items);
      setTotal(result.total);
      setOffset(result.offset);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Deliveries could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(0); }, [token, role, phase]);

  if (user?.role !== expectedRole) return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Company deliveries">
      <p className="banner banner--demo">Delivery records require the authenticated company API.</p>
    </Card></main>;
  }

  const detailBase = `/company/${role}/deliveries/${phase}`;
  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">{role === "owner" ? "Company Owner" : "Company Admin"} · read only</span>
          <h1>{title}</h1>
          <p className="muted">Persisted shipment activity is read-only here. Opening a delivery shows its timeline and assignment details.</p>
        </div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
      </header>
      <form className="row" onSubmit={(event: FormEvent<HTMLFormElement>) => { event.preventDefault(); void load(0); }}>
        <TextField label="Search deliveries" value={search} onChange={(event) => setSearch(event.target.value)}
          placeholder="Client, Driver, Admin, route, or shipment ID" />
        <Button type="submit" disabled={loading}>Search</Button>
      </form>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && <p className="empty" role="status">Loading deliveries…</p>}
      {!loading && items.length === 0 && <p className="empty">No deliveries match this search.</p>}
      {items.length > 0 && <Card title={`${total.toLocaleString()} matching deliveries`}>
        <div className="table-scroll"><table className="table">
          <thead><tr><th>Shipment</th><th>Client</th><th>Company</th><th>Cargo</th><th>Route</th><th>Driver</th><th>Status</th><th>Details</th></tr></thead>
          <tbody>{items.map((item) => (
            <tr key={item.id}>
              <td>{item.id.slice(0, 8)}</td>
              <td>{item.client_names.join(", ") || "Client unavailable"}</td>
              <td>{item.company_name || "Company unavailable"}</td>
              <td>{item.cargo_title}</td>
              <td>{item.route_name}</td>
              <td>{item.assigned_driver_name || "Not assigned"}</td>
              <td><span className="badge">{item.status.replace(/_/g, " ")}</span></td>
              <td><Link to={`${detailBase}/${encodeURIComponent(item.id)}`}>Open delivery</Link></td>
            </tr>
          ))}</tbody>
        </table></div>
        <div className="row-between">
          <span className="small muted">Showing {offset + 1}–{Math.min(offset + items.length, total)} of {total}</span>
          <div className="row">
            <Button small disabled={loading || offset === 0} onClick={() => void load(Math.max(0, offset - 50))}>Previous</Button>
            <Button small disabled={loading || offset + items.length >= total} onClick={() => void load(offset + 50)}>Next</Button>
          </div>
        </div>
      </Card>}
    </main>
  );
}
