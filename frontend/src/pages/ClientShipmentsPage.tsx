import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import type { ClientShipment, ClientShipmentDetails } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { DemoDeliveryMap } from "../components/map/DemoDeliveryMap";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";
import { buildDemoRoutePlan } from "../lib/demoRoute";

interface ListProps {
  phase: "current" | "past";
}

export function ClientShipmentsPage({ phase }: ListProps) {
  const { user, token } = useAuth();
  const [shipments, setShipments] = useState<ClientShipment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const title = phase === "current" ? "Live Shipments" : "Past Shipments";
  usePageTitle(title);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      setShipments(await api.listClientShipments(token, phase));
    } catch (cause) {
      setShipments([]);
      setError(cause instanceof Error ? cause.message : `${title} could not be loaded.`);
    } finally {
      setLoading(false);
    }
  }, [phase, title, token]);

  useEffect(() => { void load(); }, [load]);
  if (user?.role !== "client") return <Navigate to="/" replace />;

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Client portal</span><h1>{title}</h1>
          <p className="muted">Shipments connected to your cargo listings.</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && <p className="empty" role="status">Loading shipments…</p>}
      {!loading && shipments.length === 0 && <Card title={title}>
        <p className="empty">No {phase === "current" ? "live" : "past"} shipments are connected to your cargo yet.</p>
        {phase === "current" && <ButtonLink to="/client/jobs">Add New Shipment</ButtonLink>}
      </Card>}
      {shipments.length > 0 && <Card title={`${shipments.length} ${title.toLowerCase()}`}>
        <div className="table-scroll"><table className="table">
          <thead><tr><th>Cargo</th><th>Category</th><th>Route</th><th>Status</th><th>Created</th><th>Details</th></tr></thead>
          <tbody>{shipments.map((shipment) => (
            <tr key={shipment.id}>
              <td>{shipment.cargo_title}</td>
              <td>{shipment.cargo_category}</td>
              <td>{shipment.route_name}</td>
              <td><span className="badge">{shipment.status.replace(/_/g, " ")}</span></td>
              <td>{new Date(shipment.created_at).toLocaleString()}</td>
              <td><Link to={`/client/shipments/${encodeURIComponent(shipment.id)}`}>Open shipment</Link></td>
            </tr>
          ))}</tbody>
        </table></div>
      </Card>}
    </main>
  );
}

export function ClientShipmentDetailPage() {
  const { user, token } = useAuth();
  const { shipmentId } = useParams();
  const [shipment, setShipment] = useState<ClientShipmentDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [showLiveLocation, setShowLiveLocation] = useState(false);
  const [error, setError] = useState("");
  usePageTitle(shipment ? `Shipment ${shipment.id}` : "Shipment details");

  const load = useCallback(async () => {
    if (!token || !shipmentId) return;
    setLoading(true);
    setError("");
    try {
      setShipment(await api.getClientShipment(token, shipmentId));
    } catch (cause) {
      setShipment(null);
      setError(cause instanceof Error ? cause.message : "Shipment details could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [shipmentId, token]);

  useEffect(() => { void load(); }, [load]);
  if (user?.role !== "client") return <Navigate to="/" replace />;

  const tracking = shipment?.demo_tracking;
  const demoRoute = shipment ? buildDemoRoutePlan({
    route: shipment.route_polyline,
    origin: shipment.origin,
    destination: shipment.destination,
    pickup: shipment.origin,
    drop: shipment.destination,
    tracking,
  }) : null;
  const lastCheckpoint = demoRoute && demoRoute.checkpoints[demoRoute.lastCheckpointIndex];

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Client portal · shipment tracking</span>
          <h1>{shipment?.cargo_title ?? "Shipment details"}</h1>
          {shipment && <p className="muted">{shipment.route_name} · {shipment.status.replace(/_/g, " ")}</p>}
        </div>
        <div className="row">
          <ButtonLink to="/client/live">Back to live shipments</ButtonLink>
          <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
        </div>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && <p className="empty" role="status">Loading shipment…</p>}
      {shipment && <>
        <section className="detail-grid">
          <Card title="Shipment overview">
            <p><strong>Status:</strong> <span className="badge">{shipment.status.replace(/_/g, " ")}</span></p>
            <p><strong>Category:</strong> {shipment.cargo_category}</p>
            <p><strong>Route:</strong> {shipment.route_name}</p>
            <p><strong>Company:</strong> {shipment.accepted_company ?? "Not yet accepted"}</p>
            <p><strong>Driver:</strong> {shipment.assigned_driver?.name ?? "Not yet assigned"}</p>
            <p><strong>Origin:</strong> {shipment.origin.name}</p>
            <p><strong>Destination:</strong> {shipment.destination.name}</p>
          </Card>
          <Card title="Checkpoint progress">
            {demoRoute && <>
              <p className="banner banner--demo">{demoRoute.notice}</p>
              <p><strong>Last checkpoint crossed:</strong> {lastCheckpoint?.name ?? "None recorded"}</p>
              <ol>{demoRoute.checkpoints.map((checkpoint) => <li key={checkpoint.name}>
                <strong>{checkpoint.name}</strong> · {checkpoint.crossed ? "Crossed in demo" : "Upcoming in demo"}
              </li>)}</ol>
            </>}
          </Card>
        </section>
        <Card title="Live location">
          <p className="muted">The button opens the illustrative route map and matching nearby demo trucks.</p>
          <Button onClick={() => setShowLiveLocation((shown) => !shown)}>
            {showLiveLocation ? "Hide Live Location" : "Live Location"}
          </Button>
          {showLiveLocation && demoRoute && <>
            <p className="banner banner--demo">{demoRoute.notice}</p>
            {shipment.route_polyline.length > 1 && <DemoDeliveryMap
              route={shipment.route_polyline}
              origin={shipment.origin}
              destination={shipment.destination}
              pickup={shipment.origin}
              drop={shipment.destination}
              tracking={tracking}
              label="Client shipment demo location"
              height="24rem"
            />}
            <h3>Nearby cargo-compatible demo trucks</h3>
            {!demoRoute.nearbyTrucks.some((truck) => truck.matches_cargo)
              ? <p className="muted">No matching demo trucks are listed.</p>
              : <ul>{demoRoute.nearbyTrucks.filter((truck) => truck.matches_cargo).map((truck) => (
                <li key={truck.name}>{truck.name} · {truck.vehicle_type} · {truck.capacity_kg.toLocaleString()} kg · {truck.location.name}</li>
              ))}</ul>}
          </>}
        </Card>
      </>}
    </main>
  );
}
