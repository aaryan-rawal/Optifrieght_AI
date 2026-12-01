import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

export function ClientDashboardPage() {
  usePageTitle("Client dashboard");
  const { user, token } = useAuth();
  const [shipmentCounts, setShipmentCounts] = useState<{ live: number; past: number } | null>(null);
  const [shipmentError, setShipmentError] = useState("");
  useEffect(() => {
    if (!token || api.mode !== "http") return;
    let active = true;
    void Promise.all([
      api.listClientShipments(token, "current"),
      api.listClientShipments(token, "past"),
    ]).then(([live, past]) => {
      if (active) setShipmentCounts({ live: live.length, past: past.length });
    }).catch((cause: unknown) => {
      if (active) setShipmentError(cause instanceof Error ? cause.message : "Shipment counts could not be loaded.");
    });
    return () => { active = false; };
  }, [token]);
  if (user?.role !== "client") return <Navigate to="/" replace />;

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Client portal</span><h1>Dashboard</h1></div>
      </header>
      <div className="detail-grid">
        <Card title="Add New Shipment">
          <p className="muted">Post shipment cargo with complete pickup and delivery addresses.</p>
          <Link className="btn btn--primary" to="/client/jobs">Add New Shipment</Link>
        </Card>
        <Card title="Live Shipments">
          <h2>{shipmentCounts?.live ?? "—"}</h2>
          <Link className="btn btn--ink" to="/client/live">Open Live Shipments</Link>
        </Card>
        <Card title="Past Shipments">
          <h2>{shipmentCounts?.past ?? "—"}</h2>
          <Link className="btn btn--ink" to="/client/past">Open Past Shipments</Link>
        </Card>
      </div>
      {shipmentError && <p className="banner banner--warn" role="alert">{shipmentError}</p>}
      <Card title="Reports">
        <p className="muted">Create and review reports for eligible shipments.</p>
        <Link className="btn btn--ink" to="/client/reports">Open Reports</Link>
      </Card>
    </main>
  );
}
