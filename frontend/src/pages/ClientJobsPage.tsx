import { ManualCargoForm } from "../components/ManualCargoForm";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";
import { Navigate } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";

export function ClientJobsPage() {
  usePageTitle("Client cargo portal");
  const { user } = useAuth();
  if (user?.role !== "client") return <Navigate to="/" replace />;
  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <span className="eyebrow">Tier {user?.portal_tier ?? 2} portal · Peer to Company</span>
          <h1>Client Cargo Portal</h1>
          <p className="muted">Publish cargo, provide shipment requirements and track each listing’s validity. The Client Portal is independent of the Company Portal, with separate data access and permissions.</p>
        </div>
      </div>
      <Card title="Create and manage cargo listings">
        <ManualCargoForm />
      </Card>
      <p className="field__hint">Cargo listings expire automatically: non-refrigerated food cargo remains active for 12 hours; all other cargo remains active for 24 hours. Expiry is enforced by the backend.</p>
    </div>
  );
}
