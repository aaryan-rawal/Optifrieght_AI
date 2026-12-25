import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import type { OwnerClientShipmentDetails } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

function valueOrMissing(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "Not provided";
  return String(value);
}

function placeName(value: Record<string, unknown> | null | undefined): string {
  if (!value) return "Not provided";
  return [value.name, value.address, value.lat && value.lng ? `${value.lat}, ${value.lng}` : null]
    .filter((item): item is string | number => typeof item === "string" || typeof item === "number")
    .join(" · ") || "Not provided";
}

export function OwnerClientShipmentPage() {
  const { user, token } = useAuth();
  const { id: clientId, shipmentId } = useParams();
  const [shipment, setShipment] = useState<OwnerClientShipmentDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  usePageTitle(shipment ? `Shipment ${shipment.id}` : "Shipment inspection");

  const load = useCallback(async () => {
    if (!token || !clientId || !shipmentId) return;
    setLoading(true);
    setError("");
    try {
      setShipment(await api.getOwnerClientShipment(token, clientId, shipmentId));
    } catch (cause) {
      setShipment(null);
      setError(cause instanceof Error ? cause.message : "The shipment could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [clientId, shipmentId, token]);

  useEffect(() => { void load(); }, [load]);

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;

  return (
    <div className="page stack-lg">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform Owner · Read-only shipment inspection</span>
          <h1>{shipment?.id ?? "Shipment details"}</h1>
          <p className="muted">Inspect persisted cargo, acceptance, assignment and delivery records. Shipment acceptance is not available here.</p>
        </div>
        <Link to={`/owner/clients/${clientId ?? ""}`}>Back to client profile</Link>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading ? (
        <Card title="Loading shipment"><p className="muted" role="status">Loading persisted shipment details…</p></Card>
      ) : !shipment ? (
        <Card title="Shipment unavailable"><p className="empty">The shipment was not found for this client.</p></Card>
      ) : (
        <>
          <div className="owner-detail-grid">
            <Card title="Shipment overview">
              <dl className="kv">
                <dt>Shipment ID</dt><dd>{shipment.id}</dd>
                <dt>Status</dt><dd>{shipment.status.replace(/_/g, " ")}</dd>
                <dt>Route</dt><dd>{shipment.route_name}</dd>
                <dt>Origin</dt><dd>{placeName(shipment.origin)}</dd>
                <dt>Destination</dt><dd>{placeName(shipment.destination)}</dd>
                <dt>Record created</dt><dd>{new Date(shipment.created_at).toLocaleString()}</dd>
                <dt>Posted by</dt><dd>{shipment.posted_by.name} · {shipment.posted_by.email}</dd>
                <dt>Shipment started</dt>
                <dd>{shipment.started_at ? new Date(shipment.started_at).toLocaleString() : "Not started yet"}</dd>
                {shipment.delivered_at && (
                  <>
                    <dt>Delivered</dt><dd>{new Date(shipment.delivered_at).toLocaleString()}</dd>
                  </>
                )}
              </dl>
            </Card>
            <Card title="Acceptance and assignment">
              <dl className="kv">
                <dt>Accepted by company</dt>
                <dd>{shipment.accepted_company?.name ?? "Not yet accepted"}</dd>
                <dt>Assigned by admin</dt>
                <dd>{shipment.assigned_admin?.name
                  ?? (shipment.assigned_at ? "Not recorded for this assignment" : "Not yet accepted")}</dd>
                <dt>Assignment time</dt>
                <dd>{shipment.assigned_at ? new Date(shipment.assigned_at).toLocaleString() : "Not recorded"}</dd>
                <dt>Assigned driver</dt>
                <dd>{shipment.assigned_driver?.name ?? "Not yet accepted"}</dd>
                {shipment.delivered_at && (
                  <>
                    <dt>Completed by driver</dt><dd>{shipment.completed_by_driver?.name ?? "Not recorded"}</dd>
                    <dt>Verified by company admin</dt><dd>{shipment.completed_by_admin?.name ?? "Not recorded"}</dd>
                  </>
                )}
              </dl>
            </Card>
          </div>

          <Card title="Cargo details">
            {shipment.cargo_details.length === 0 ? (
              <p className="empty">No persisted cargo details are available for this shipment.</p>
            ) : (
              <div className="owner-detail-grid">
                {shipment.cargo_details.map((cargo) => (
                  <article className="owner-cargo-card stack" key={cargo.id}>
                    <h3>{cargo.title}</h3>
                    <dl className="kv">
                      <dt>Category</dt><dd>{cargo.category}</dd>
                      <dt>Weight</dt><dd>{valueOrMissing(cargo.weight_kg)} kg</dd>
                      <dt>Rate</dt><dd>{valueOrMissing(cargo.rate_inr)}</dd>
                      <dt>Pickup</dt><dd>{placeName(cargo.pickup)}</dd>
                      <dt>Drop</dt><dd>{placeName(cargo.drop)}</dd>
                      <dt>Pickup window</dt>
                      <dd>{cargo.pickup_window_start
                        ? `${cargo.pickup_window_start}${cargo.pickup_window_end ? ` – ${cargo.pickup_window_end}` : ""}`
                        : "Not provided"}</dd>
                      <dt>Packages</dt><dd>{valueOrMissing(cargo.package_count)}</dd>
                      <dt>Dimensions</dt><dd>{cargo.cargo_dimensions ? JSON.stringify(cargo.cargo_dimensions) : "Not provided"}</dd>
                      <dt>Volume</dt><dd>{valueOrMissing(cargo.volume_m3)} m³</dd>
                      <dt>Hazardous</dt><dd>{cargo.hazardous ? "Yes" : "No"}</dd>
                      {cargo.hazardous && (
                        <><dt>Hazard details</dt><dd>{cargo.hazardous_details ? JSON.stringify(cargo.hazardous_details) : "Not provided"}</dd></>
                      )}
                      <dt>Vehicle type</dt><dd>{valueOrMissing(cargo.required_vehicle_type)}</dd>
                      <dt>Special handling</dt><dd>{valueOrMissing(cargo.special_handling)}</dd>
                      <dt>Cargo record created</dt><dd>{new Date(cargo.created_at).toLocaleString()}</dd>
                    </dl>
                  </article>
                ))}
              </div>
            )}
          </Card>

          <Card title="Shipment status history">
            {shipment.status_history.length === 0 ? <p className="empty">No status history is recorded.</p> : (
              <ol className="owner-status-history">
                {shipment.status_history.map((item, index) => (
                  <li key={`${item.status}-${item.at}-${index}`}>
                    <strong>{item.status.replace(/_/g, " ")}</strong>
                    <time dateTime={item.at}>{new Date(item.at).toLocaleString()}</time>
                  </li>
                ))}
              </ol>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
