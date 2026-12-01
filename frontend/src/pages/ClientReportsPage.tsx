import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { listCompanyDriverReports, submitClientReportChallenge, type CompanyDriverReport } from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextAreaField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

export function ClientReportsPage() {
  usePageTitle("My Driver reports");
  const { user, token } = useAuth();
  const [reports, setReports] = useState<CompanyDriverReport[]>([]);
  const [explanations, setExplanations] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      setReports(await listCompanyDriverReports(token));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Your Driver reports could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  if (user?.role !== "client") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="My Driver reports">
      <p className="banner banner--demo">Reports require your authenticated account and persisted shipment records.</p>
    </Card></main>;
  }

  async function challenge(report: CompanyDriverReport) {
    if (!token) return;
    const explanation = (explanations[report.id] || "").trim();
    if (explanation.length < 10) return;
    setBusy(report.id);
    setError("");
    setNotice("");
    try {
      await submitClientReportChallenge(token, report.id, explanation);
      setNotice("Your challenge was submitted for Company Owner review.");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The report challenge could not be submitted.");
    } finally {
      setBusy("");
    }
  }

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Client portal · safety</span><h1>My Driver reports</h1>
          <p className="muted">Review the status of reports you submitted. An Admin no-strike decision can be challenged in writing.</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {loading && <p className="empty" role="status">Loading your reports…</p>}
      {!loading && reports.length === 0 && <p className="empty">You have not submitted a Driver report.</p>}
      {reports.map((report) => {
        const explanation = explanations[report.id] || "";
        const canChallenge = report.status === "resolved_admin_no_strike" && !report.client_challenge;
        return <Card key={report.id} title={`${report.driver_name || "Driver"} · shipment ${report.shipment_id}`}>
          <div className="stack">
            <p><strong>Status:</strong> <span className="badge">{report.status.replace(/_/g, " ")}</span></p>
            <p><strong>Your report:</strong> {report.reason || "No report details available."}</p>
            <p><strong>Submitted:</strong> {new Date(report.created_at).toLocaleString()}</p>
            {report.review_note && <p><strong>Review note:</strong> {report.review_note}</p>}
            {report.client_challenge && <>
              <p><strong>Challenge status:</strong> {report.client_challenge.status}</p>
              <p><strong>Your challenge:</strong> {report.client_challenge.explanation}</p>
              {report.client_challenge.review_note && <p><strong>Owner decision note:</strong> {report.client_challenge.review_note}</p>}
            </>}
            {canChallenge && <>
              <TextAreaField label="Written reason for challenging the no-strike decision" value={explanation}
                onChange={(event) => setExplanations((current) => ({ ...current, [report.id]: event.target.value }))}
                minLength={10} maxLength={4000} required
                hint="At least 10 characters. Your challenge is sent to the Company Owner for review." />
              <Button variant="primary" disabled={busy === report.id || explanation.trim().length < 10}
                onClick={() => void challenge(report)}>
                {busy === report.id ? "Submitting…" : "Challenge no-strike decision"}
              </Button>
            </>}
          </div>
        </Card>;
      })}
    </main>
  );
}
