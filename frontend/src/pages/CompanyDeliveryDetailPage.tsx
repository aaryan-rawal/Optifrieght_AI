import { useEffect, useState } from "react";
import { Navigate, useParams } from "react-router-dom";
import { getCompanyDelivery, type CompanyDelivery } from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { DemoDeliveryMap } from "../components/map/DemoDeliveryMap";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";
import { buildDemoRoutePlan, candidatePlace } from "../lib/demoRoute";

interface Props {
  role: "owner" | "admin";
}

const VALID_PHASES = ["live", "completed", "pending_cancelled"] as const;
type DeliveryPhase = typeof VALID_PHASES[number];

export function CompanyDeliveryDetailPage({ role }: Props) {
  const { phase: rawPhase, shipmentId } = useParams();
  const phase = VALID_PHASES.includes(rawPhase as DeliveryPhase) ? rawPhase as DeliveryPhase : "live";
  const { user, token } = useAuth();
  const expectedRole = role === "owner" ? "organization_owner" : "organization_admin";
  usePageTitle("Delivery details");
  const [delivery, setDelivery] = useState<CompanyDelivery | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [showLiveLocation, setShowLiveLocation] = useState(false);

  async function load() {
    if (!token || !shipmentId || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      setDelivery(await getCompanyDelivery(token, role, shipmentId));
      setShowLiveLocation(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Delivery details could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token, role, shipmentId]);

  if (user?.role !== expectedRole) return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Delivery details">
      <p className="banner banner--demo">Delivery details require the authenticated company API.</p>
    </Card></main>;
  }

  const backPath = `/company/${role}/deliveries/${phase}`;
  const tracking = delivery?.demo_tracking;
  const pickup = delivery ? candidatePlace(delivery.candidate, "pickup") : undefined;
  const drop = delivery ? candidatePlace(delivery.candidate, "drop") : undefined;
  const demoRoute = delivery ? buildDemoRoutePlan({
    route: delivery.route_polyline,
    origin: delivery.origin,
    destination: delivery.destination,
    pickup,
    drop,
    tracking,
  }) : null;
  const lastCheckpoint = demoRoute && demoRoute.checkpoints[demoRoute.lastCheckpointIndex];
  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">{role === "owner" ? "Company Owner" : "Company Admin"} · read only</span>
          <h1>Delivery details</h1>
          {delivery && <p className="muted">Shipment {delivery.id}</p>}
        </div>
        <div className="row">
          <ButtonLink to={backPath}>Back to list</ButtonLink>
          <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
        </div>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && !delivery && <p className="empty" role="status">Loading delivery…</p>}
      {delivery && <>
        <section className="detail-grid">
          <Card title="Delivery and cargo">
            <div className="stack">
              <p><strong>Status:</strong> <span className="badge">{delivery.status.replace(/_/g, " ")}</span></p>
              <p><strong>Shipment:</strong> {delivery.id}</p>
              <p><strong>Cargo:</strong> {delivery.cargo_title}</p>
              <p><strong>Category:</strong> {delivery.cargo_category || "Unavailable"}</p>
              <p><strong>Client:</strong> {delivery.client_names.join(", ") || "Client unavailable"}</p>
              <p><strong>Company:</strong> {delivery.company_name || "Company unavailable"}</p>
            </div>
          </Card>
          <Card title="People and timeline">
            <div className="stack">
              <p><strong>Assigned Driver:</strong> {delivery.assigned_driver_name || "Not assigned"}</p>
              <p><strong>Assigned Driver account:</strong> {delivery.assigned_driver_user_id || "Not assigned"}</p>
              <p><strong>Assigned Company Admin:</strong> {delivery.assigned_admin_name || "Not assigned"}</p>
              <p><strong>Assigned by:</strong> {delivery.assigned_by_name || "Not recorded"}</p>
              <p><strong>Created:</strong> {new Date(delivery.created_at).toLocaleString()}</p>
              <p><strong>Delivery start:</strong> {delivery.started_at ? new Date(delivery.started_at).toLocaleString() : "Not started"}</p>
              <p><strong>Completed:</strong> {delivery.completed_at ? new Date(delivery.completed_at).toLocaleString() : "Not completed"}</p>
            </div>
          </Card>
        </section>
        <section className="detail-grid">
          <Card title="Route">
            <div className="stack">
              <p><strong>Route:</strong> {delivery.route_name} · version {delivery.route_version}</p>
              <p><strong>Origin:</strong> {delivery.origin.name}</p>
              <p><strong>Destination:</strong> {delivery.destination.name}</p>
              <p><strong>Last checkpoint crossed:</strong> {lastCheckpoint?.name ?? "None recorded"}</p>
            </div>
            <Button onClick={() => setShowLiveLocation((shown) => !shown)}>
              {showLiveLocation ? "Hide Live Location" : "Live Location"}
            </Button>
            {showLiveLocation && demoRoute && <>
              <p className="banner banner--demo">{demoRoute.notice}</p>
              {delivery.route_polyline.length > 1 && <DemoDeliveryMap
                route={delivery.route_polyline}
                origin={delivery.origin}
                destination={delivery.destination}
                pickup={pickup}
                drop={drop}
                tracking={tracking}
                label="Company delivery route and demo location"
                height="22rem"
              />}
              {demoRoute.detourRequired && <p><strong>Highlighted demo detour:</strong> amber dashed line.</p>}
            </>}
          </Card>
          <Card title="Delivery evidence">
            {!delivery.delivery_proof ? <p className="muted">No delivery proof has been submitted.</p> : (
              <div className="stack">
                <p><strong>Status:</strong> {delivery.delivery_proof.status}</p>
                <p><strong>Submitted:</strong> {new Date(delivery.delivery_proof.submitted_at).toLocaleString()}</p>
                <p><strong>Reviewed:</strong> {delivery.delivery_proof.reviewed_at
                  ? new Date(delivery.delivery_proof.reviewed_at).toLocaleString()
                  : "Not reviewed"}</p>
                {delivery.delivery_proof.review_note && <p><strong>Review note:</strong> {delivery.delivery_proof.review_note}</p>}
              </div>
            )}
          </Card>
        </section>
        <Card title="Status history">
          {delivery.status_history.length === 0 ? <p className="muted">No status history is available.</p> : (
            <ol>{delivery.status_history.map((event, index) => <li key={`${event.status}-${event.at}-${index}`}>
              {event.status.replace(/_/g, " ")} · {new Date(event.at).toLocaleString()}
            </li>)}</ol>
          )}
        </Card>
      </>}
    </main>
  );
}
