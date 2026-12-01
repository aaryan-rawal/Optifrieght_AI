import { useEffect, useMemo, useState } from "react";
import { CircleMarker, Polyline, Tooltip } from "react-leaflet";
import { Navigate } from "react-router-dom";
import { api } from "../api/client";
import type { Place, Shipment } from "../api/types";
import { useAuth } from "../auth/AuthProvider";
import { GoogleMapsButton } from "../components/GoogleMapsButton";
import { DemoDeliveryMap } from "../components/map/DemoDeliveryMap";
import { MapView } from "../components/map/MapView";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";
import { buildDemoRoutePlan } from "../lib/demoRoute";

type ItineraryStop = { shipment: Shipment; kind: "pickup" | "drop"; point: Place };
const ACTIVE_STATUSES = ["accepted", "heading_to_pickup", "loaded", "in_transit"];

export function DriverAssignmentsPage() {
  usePageTitle("My assignments");
  const { user, token } = useAuth();
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [selected, setSelected] = useState<Shipment | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [selectionNotice, setSelectionNotice] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function load() {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const current = await api.listShipments(token);
      setShipments(current);
      setSelectedIds((ids) => ids.filter((id) => current.some((shipment) => shipment.id === id)));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Assignments could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  const activeShipments = useMemo(() => shipments.filter((shipment) =>
    !!shipment.assigned_driver_id && ACTIVE_STATUSES.includes(shipment.status)
  ), [shipments]);
  const itinerary = useMemo(() => selectedIds
    .map((id) => activeShipments.find((shipment) => shipment.id === id))
    .filter((shipment): shipment is Shipment => !!shipment), [activeShipments, selectedIds]);
  const itineraryStops = useMemo<ItineraryStop[]>(() => itinerary.flatMap((shipment) => [
    { shipment, kind: "pickup", point: shipment.candidate.pickup },
    { shipment, kind: "drop", point: shipment.candidate.drop },
  ]), [itinerary]);
  const selectedTracking = selected?.candidate.demo_tracking;
  const selectedDemoRoute = selected ? buildDemoRoutePlan({
    route: selected.route_polyline,
    origin: selected.origin,
    destination: selected.destination,
    pickup: selected.candidate.pickup,
    drop: selected.candidate.drop,
    tracking: selectedTracking,
  }) : null;

  function toggleItinerary(shipment: Shipment) {
    setSelectionNotice("");
    if (selectedIds.includes(shipment.id)) {
      setSelectedIds(selectedIds.filter((id) => id !== shipment.id));
      return;
    }
    const currentRoute = selectedIds
      .map((id) => activeShipments.find((item) => item.id === id))
      .find((item) => !!item);
    if (currentRoute && (currentRoute.route_id !== shipment.route_id || currentRoute.route_version !== shipment.route_version)) {
      setSelectionNotice("The selected Driver route changed; selections from the previous route version were cleared.");
      setSelectedIds([shipment.id]);
      return;
    }
    setSelectedIds([...selectedIds, shipment.id]);
  }

  if (user?.role !== "driver") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="My assignments">
      <p className="banner banner--demo">Assignments require authenticated shipment records.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head"><div><span className="eyebrow">Driver portal</span><h1>My assignments</h1>
        <p className="muted">Shipments explicitly assigned to your Driver profile.</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button></header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && <p className="empty" role="status">Loading assignments…</p>}
      {!loading && shipments.length === 0 && <p className="empty">No shipments are assigned to your account.</p>}
      {shipments.length > 0 && <Card title={`${shipments.length} assigned shipments`}>
        <div className="table-scroll"><table className="table">
          <thead><tr><th>Select trip stop</th><th>Cargo</th><th>Route</th><th>Status</th><th>Created</th><th>Details</th></tr></thead>
          <tbody>{shipments.map((shipment) => <tr key={shipment.id}>
            <td><input
              type="checkbox"
              aria-label={`Add ${shipment.candidate.title} to Google Maps route`}
              checked={selectedIds.includes(shipment.id)}
              disabled={!shipment.assigned_driver_id || !ACTIVE_STATUSES.includes(shipment.status)}
              onChange={() => toggleItinerary(shipment)}
            /></td>
            <td>{shipment.candidate.title}</td>
            <td>{shipment.route_name} · v{shipment.route_version}</td>
            <td><span className="badge">{shipment.status.replace(/_/g, " ")}</span></td>
            <td>{new Date(shipment.created_at).toLocaleString()}</td>
            <td><Button small onClick={() => setSelected(shipment)}>Inspect route</Button></td>
          </tr>)}</tbody>
        </table></div>
      </Card>}
      {selectionNotice && <p className="banner banner--info" role="status">{selectionNotice}</p>}
      {itinerary.length > 0 && <Card title={`Multi-delivery route · ${itinerary.length} selected`}>
        <p className="muted">Selected deliveries must share the same original route version. Stops are ordered as each shipment’s pickup followed by its drop, in the order selected.</p>
        <div className="row"><Button small onClick={() => setSelectedIds([])}>Clear route selection</Button></div>
        <ol>{itineraryStops.map((stop, index) => <li key={`${stop.shipment.id}-${stop.kind}`}>
          <strong>{stop.kind === "pickup" ? "Pickup" : "Drop"}:</strong> {stop.point.name} · {stop.shipment.candidate.title}
        </li>)}</ol>
        <GoogleMapsButton
          origin={itinerary[0].origin}
          destination={itinerary[0].destination}
          waypoints={itineraryStops.map((stop) => stop.point)}
        />
        {itinerary[0].route_polyline.length > 1 && <MapView
          fit={[
            ...itinerary[0].route_polyline,
            ...itineraryStops.map((stop) => stop.point),
            ...itinerary.flatMap((shipment) => shipment.candidate.demo_tracking?.detour_polyline ?? []),
          ]}
          label="Selected multi-delivery route"
          height="22rem"
        >
          <Polyline positions={itinerary[0].route_polyline.map((point) => [point.lat, point.lng])}
            pathOptions={{ color: "#147a70", weight: 5 }} />
          {itinerary.map((shipment) => {
            const tracking = shipment.candidate.demo_tracking;
            return tracking?.detour_required && tracking.detour_polyline.length > 1
              ? <Polyline
                key={`detour-${shipment.id}`}
                positions={tracking.detour_polyline.map((point) => [point.lat, point.lng])}
                pathOptions={{ color: "#d97706", weight: 7, dashArray: "10 8" }}
              >
                <Tooltip>DEMO detour · {shipment.candidate.title}</Tooltip>
              </Polyline>
              : null;
          })}
          {itineraryStops.map((stop, index) => <CircleMarker
            key={`${stop.shipment.id}-${stop.kind}`}
            center={[stop.point.lat, stop.point.lng]}
            radius={6}
            pathOptions={{ color: stop.kind === "pickup" ? "#147a70" : "#b44f42" }}
          >
            <Tooltip>{index + 1}. {stop.kind}: {stop.point.name} · {stop.shipment.candidate.title}</Tooltip>
          </CircleMarker>)}
        </MapView>}
      </Card>}
      {selected && <Card title={selected.candidate.title}>
        <p>{selected.route_name} · {selected.status.replace(/_/g, " ")}</p>
        <p><strong>Pickup:</strong> {selected.candidate.pickup.name}</p>
        <p><strong>Drop:</strong> {selected.candidate.drop.name}</p>
        {selectedDemoRoute && <>
          <p className="banner banner--demo">{selectedDemoRoute.notice}</p>
          <p><strong>Last checkpoint crossed:</strong> {
            selectedDemoRoute.checkpoints[selectedDemoRoute.lastCheckpointIndex]?.name ?? "None recorded"
          }</p>
          {selectedDemoRoute.detourRequired && <p><strong>Detour:</strong> highlighted amber dashed line.</p>}
        </>}
        {selected.route_polyline.length > 1 && <DemoDeliveryMap
          route={selected.route_polyline}
          origin={selected.origin}
          destination={selected.destination}
          pickup={selected.candidate.pickup}
          drop={selected.candidate.drop}
          tracking={selectedTracking}
          label="Assigned shipment route and demo detour"
          height="22rem"
        />}
      </Card>}
    </main>
  );
}
