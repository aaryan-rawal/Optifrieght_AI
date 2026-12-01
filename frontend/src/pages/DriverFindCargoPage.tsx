import { useEffect, useMemo, useState, type FormEvent } from "react";
import { CircleMarker, Polyline, Tooltip } from "react-leaflet";
import { Navigate } from "react-router-dom";
import {
  findDriverCargo,
  requestDriverCargo,
  type DriverCargoMatch,
} from "../api/companyPortals";
import { api } from "../api/client";
import type { Place, Shipment } from "../api/types";
import { useAuth } from "../auth/AuthProvider";
import { MapView } from "../components/map/MapView";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

export function DriverFindCargoPage() {
  usePageTitle("Find cargo");
  const { user, token } = useAuth();
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [shipmentId, setShipmentId] = useState("");
  const [location, setLocation] = useState<Place>({ name: "Selected location", lat: 0, lng: 0 });
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [locationSet, setLocationSet] = useState(false);
  const locationSource = "manual";
  const [offRouteEnabled, setOffRouteEnabled] = useState(false);
  const [result, setResult] = useState<DriverCargoMatch | null>(null);
  const [requestedIds, setRequestedIds] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [requestingId, setRequestingId] = useState("");

  useEffect(() => {
    if (!token || api.mode !== "http") return;
    let active = true;
    void api.listShipments(token).then((rows) => {
      if (!active) return;
      const available = rows.filter((item) =>
        ["accepted", "heading_to_pickup", "loaded", "in_transit"].includes(item.status)
        && Boolean(item.assigned_driver_id)
        && Boolean(item.fleet_container_id),
      );
      setShipments(available);
      setShipmentId((current) => available.some((item) => item.id === current) ? current : available[0]?.id || "");
    }).catch((caught: unknown) => {
      if (active) setError(caught instanceof Error ? caught.message : "Assigned routes could not be loaded.");
    });
    return () => { active = false; };
  }, [token]);

  const selectedShipment = useMemo(
    () => shipments.find((item) => item.id === shipmentId) || null,
    [shipments, shipmentId],
  );

  if (user?.role !== "driver") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Find cargo">
      <p className="banner banner--demo">Route matching requires live Client listings, assigned fleet records, and a verified road route.</p>
    </Card></main>;
  }

  function useEnteredCoordinates() {
    setError("");
    if (!latitude.trim() || !longitude.trim()) {
      setError("Enter both latitude and longitude.");
      return;
    }
    const lat = Number(latitude);
    const lng = Number(longitude);
    if (!Number.isFinite(lat) || lat < -90 || lat > 90 || !Number.isFinite(lng) || lng < -180 || lng > 180) {
      setError("Enter a valid latitude between -90 and 90 and longitude between -180 and 180.");
      return;
    }
    setLocation({ name: "Manually entered location", lat, lng });
    setLocationSet(true);
    setResult(null);
  }

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !selectedShipment || !selectedShipment.fleet_container_id || !locationSet) return;
    setLoading(true);
    setError("");
    setNotice("");
    setRequestedIds([]);
    try {
      setResult(await findDriverCargo(token, {
        route_plan_shipment_id: selectedShipment.id,
        truck_container_id: selectedShipment.fleet_container_id,
        location,
        location_source: locationSource,
        off_route_enabled: offRouteEnabled,
      }));
    } catch (caught) {
      setResult(null);
      setError(caught instanceof Error ? caught.message : "Cargo could not be matched to the assigned route.");
    } finally {
      setLoading(false);
    }
  }

  async function requestCargo(candidateId: string) {
    if (!token || !result) return;
    setRequestingId(candidateId);
    setError("");
    setNotice("");
    try {
      const created = await requestDriverCargo(token, candidateId, result.run_id);
      setRequestedIds((current) => [...new Set([...current, candidateId])]);
      setNotice(`Request ${created.id} submitted to your assigned Company Admin.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Cargo request could not be submitted.");
    } finally {
      setRequestingId("");
    }
  }

  return (
    <main className="page stack-lg">
      <header className="page-head"><div><span className="eyebrow">Driver portal</span><h1>Find cargo</h1>
        <p className="muted">Search Client cargo against your original assigned route. The route will not be changed.</p></div></header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      <Card title="Route and location">
        {shipments.length === 0 ? <p className="empty">No active assigned shipment with a truck is available for route matching.</p> : (
          <form className="stack" onSubmit={(event) => void search(event)}>
            <label className="field">
              <span className="field__label">Assigned original route</span>
              <select className="field__control" value={shipmentId} onChange={(event) => { setShipmentId(event.target.value); setResult(null); }}>
                {shipments.map((shipment) => <option key={shipment.id} value={shipment.id}>
                  {shipment.route_name} · {shipment.status.replace(/_/g, " ")} · {shipment.id.slice(0, 8)}
                </option>)}
              </select>
            </label>
            {selectedShipment && selectedShipment.route_polyline.length > 1 && <MapView
              fit={selectedShipment.route_polyline}
              label="Assigned route and current Driver location"
              height="24rem"
              onPick={(point) => {
                setLocation({ name: "Map-selected location", ...point });
                setLatitude(String(point.lat));
                setLongitude(String(point.lng));
                setLocationSet(true);
                setResult(null);
              }}
            >
              <Polyline positions={selectedShipment.route_polyline.map((point) => [point.lat, point.lng])} pathOptions={{ color: "#147a70", weight: 5 }} />
              <CircleMarker center={[selectedShipment.origin.lat, selectedShipment.origin.lng]} radius={6} pathOptions={{ color: "#147a70" }}>
                <Tooltip>Original route start</Tooltip>
              </CircleMarker>
              <CircleMarker center={[selectedShipment.destination.lat, selectedShipment.destination.lng]} radius={6} pathOptions={{ color: "#b44f42" }}>
                <Tooltip>Original route destination</Tooltip>
              </CircleMarker>
              {locationSet && <CircleMarker center={[location.lat, location.lng]} radius={8} pathOptions={{ color: "#2563eb" }}>
                <Tooltip>Reported Driver location</Tooltip>
              </CircleMarker>}
            </MapView>}
            <div className="row">
              <label className="field">
                <span className="field__label">Latitude</span>
                <input className="field__control" type="number" step="any" min="-90" max="90"
                  value={latitude} onChange={(event) => setLatitude(event.target.value)} />
              </label>
              <label className="field">
                <span className="field__label">Longitude</span>
                <input className="field__control" type="number" step="any" min="-180" max="180"
                  value={longitude} onChange={(event) => setLongitude(event.target.value)} />
              </label>
              <Button type="button" onClick={useEnteredCoordinates}>Use entered coordinates</Button>
            </div>
            <p className="small muted" role="status">{locationSet
              ? `${location.name} (${location.lat.toFixed(5)}, ${location.lng.toFixed(5)})`
              : "Select a point on the map or enter simulated coordinates."}</p>
            <p className="field__hint">Location is explicitly selected or entered by the Driver. The backend checks that it lies within 500 metres of the assigned route; this is not GPS tracking.</p>
            <label className="row">
              <input type="checkbox" checked={offRouteEnabled} onChange={(event) => setOffRouteEnabled(event.target.checked)} />
              <span className="field__label">Allow checked road excursions (pickup and drop combined must remain within 40 km)</span>
            </label>
            <Button type="submit" variant="primary" disabled={loading || !selectedShipment?.fleet_container_id || !locationSet}>
              {loading ? "Checking route and cargo…" : "Find eligible cargo"}
            </Button>
          </form>
        )}
      </Card>
      {result && <>
        <Card title={`Route match · ${result.route.name}`}>
          <p>Verified original road distance: {result.route.distance_km.toLocaleString()} km</p>
          <p className="small muted">Current reported route position: {(result.current_route_fraction * 100).toFixed(1)}% · cross-track {result.current_cross_track_km.toFixed(2)} km</p>
          {result.notices.map((item) => <p className="small muted" key={item}>{item}</p>)}
        </Card>
        {result.candidates.length === 0 ? <p className="empty">No open, approved Client listings were found.</p> : (
          <section className="stack" aria-label="Client cargo candidates">
            {result.candidates.map((candidate) => (
              <Card title={candidate.title} key={candidate.id}>
                <div className="portal-operations__item-head">
                  <span>{candidate.category} · {candidate.weight_kg?.toLocaleString() ?? "Weight unknown"} kg</span>
                  <span className={`badge ${candidate.eligible === "pass" ? "badge--info" : "badge--demo"}`}>{candidate.eligible}</span>
                </div>
                <p><strong>Pickup:</strong> {candidate.pickup.name}</p>
                <p><strong>Drop:</strong> {candidate.drop.name}</p>
                <p>Combined road detour: {candidate.total_excursion_km === null ? "unknown" : `${candidate.total_excursion_km.toFixed(2)} km`}</p>
                <details>
                  <summary>Eligibility checks</summary>
                  <ul>{candidate.checks.map((check) => <li key={check.rule_code}>
                    <strong>{check.label}</strong>: {check.verdict} — {check.message}
                  </li>)}</ul>
                </details>
                <Button variant="primary" disabled={candidate.eligible !== "pass" || !!requestingId || requestedIds.includes(candidate.id)}
                  onClick={() => void requestCargo(candidate.id)}>
                  {requestingId === candidate.id ? "Submitting…" : requestedIds.includes(candidate.id) ? "Request submitted" : "Request Admin review"}
                </Button>
              </Card>
            ))}
          </section>
        )}
      </>}
    </main>
  );
}
