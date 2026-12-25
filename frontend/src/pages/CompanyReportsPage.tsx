import { useEffect, useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import {
  listCompanyDriverReports,
  listCompanyStrikeChallenges,
  listCompanyStrikes,
  reviewCompanyDriverReport,
  reviewCompanyStrikeChallenge,
  reviewOwnerDriverReport,
  reviewOwnerStrikeChallenge,
  type CompanyDriverReport,
  type CompanyStrike,
  type CompanyStrikeChallenge,
} from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextAreaField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

interface Props {
  role: "owner" | "admin";
}

export function CompanyReportsPage({ role }: Props) {
  const { user, token } = useAuth();
  const [searchParams] = useSearchParams();
  const expectedRole = role === "owner" ? "organization_owner" : "organization_admin";
  usePageTitle(role === "owner" ? "Company reports" : "Assigned Driver reports");
  const [reports, setReports] = useState<CompanyDriverReport[]>([]);
  const [challenges, setChallenges] = useState<CompanyStrikeChallenge[]>([]);
  const [strikes, setStrikes] = useState<CompanyStrike[]>([]);
  const [reportNotes, setReportNotes] = useState<Record<string, string>>({});
  const [challengeNotes, setChallengeNotes] = useState<Record<string, string>>({});
  const [strikeReason, setStrikeReason] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      const [nextReports, nextChallenges, nextStrikes] = await Promise.all([
        listCompanyDriverReports(token),
        listCompanyStrikeChallenges(token),
        listCompanyStrikes(token),
      ]);
      setReports(nextReports);
      setChallenges(nextChallenges);
      setStrikes(nextStrikes);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Report and challenge records could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token, role]);

  if (user?.role !== expectedRole) return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Reports and challenges">
      <p className="banner banner--demo">Reports and strike decisions require authenticated persisted records.</p>
    </Card></main>;
  }

  async function act(key: string, operation: () => Promise<unknown>) {
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await operation();
      setNotice("Decision recorded.");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The decision could not be recorded.");
    } finally {
      setBusy("");
    }
  }

  const targetReportId = searchParams.get("report_id");
  const targetChallengeId = searchParams.get("challenge_id");
  const reportCanBeReviewedByOwner = (report: CompanyDriverReport) =>
    report.status === "pending"
    || report.status === "owner_review_pending"
    || report.status === "resolved_admin_strike"
    || report.status === "resolved_admin_no_strike";

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">{role === "owner" ? "Company Owner" : "Company Admin"} · safety</span>
          <h1>Reports and strike challenges</h1>
          <p className="muted">{role === "owner"
            ? "Review Client reports and issue a final Company Owner decision when needed."
            : "Review reports and challenges only for Drivers assigned to your Admin account."}</p>
        </div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {loading && <p className="empty" role="status">Loading report records…</p>}
      <Card title="Driver reports">
        {reports.length === 0 ? <p className="empty">No Driver reports are available.</p> : (
          <div className="portal-operations__list">{reports.map((report) => {
            const note = reportNotes[report.id] || "";
            const ownerReview = role === "owner" && reportCanBeReviewedByOwner(report);
            const adminReview = role === "admin" && report.status === "pending";
            return <article className="portal-operations__item" key={report.id} id={report.id}>
              <div className="portal-operations__item-head">
                <strong>{report.driver_name || "Driver"} · shipment {report.shipment_id}</strong>
                <span className="badge">{report.status.replace(/_/g, " ")}</span>
              </div>
              <p><strong>Client report:</strong> {report.reason || "Report details are not available to this role."}</p>
              <p className="small muted">Submitted {new Date(report.created_at).toLocaleString()}</p>
              {report.review_note && <p><strong>Prior review note:</strong> {report.review_note}</p>}
              {report.client_challenge && <section className="portal-operations__item">
                <strong>Client challenge · {report.client_challenge.status}</strong>
                <p>{report.client_challenge.explanation}</p>
                {report.client_challenge.review_note && <p><strong>Resolution note:</strong> {report.client_challenge.review_note}</p>}
              </section>}
              {ownerReview && <div className="stack">
                <TextAreaField label="Owner no-strike reason (required for no-strike)" value={note}
                  onChange={(event) => setReportNotes((current) => ({ ...current, [report.id]: event.target.value }))} />
                <div className="row">
                  <Button variant="ink" disabled={!!busy}
                    onClick={() => void act(`owner-report-strike-${report.id}`, () =>
                      reviewOwnerDriverReport(token!, report.id, "strike", note.trim() || undefined))}>
                    Record strike
                  </Button>
                  <Button variant="danger" disabled={!!busy || note.trim().length < 3}
                    onClick={() => void act(`owner-report-no-strike-${report.id}`, () =>
                      reviewOwnerDriverReport(token!, report.id, "no_strike", note.trim()))}>
                    Decide no strike
                  </Button>
                </div>
              </div>}
              {adminReview && <div className="stack">
                <TextAreaField label="Written Admin review note" value={note}
                  onChange={(event) => setReportNotes((current) => ({ ...current, [report.id]: event.target.value }))} required minLength={3} />
                <div className="row">
                  <Button variant="ink" disabled={!!busy || note.trim().length < 3}
                    onClick={() => void act(`admin-report-accept-${report.id}`, () =>
                      reviewCompanyDriverReport(token!, report.id, "accept", note.trim()))}>
                    Accept as strike
                  </Button>
                  <Button variant="danger" disabled={!!busy || note.trim().length < 3}
                    onClick={() => void act(`admin-report-reject-${report.id}`, () =>
                      reviewCompanyDriverReport(token!, report.id, "reject", note.trim()))}>
                    Reject report
                  </Button>
                </div>
              </div>}
            </article>;
          })}</div>
        )}
      </Card>
      <Card title="Driver strike challenges">
        {challenges.length === 0 ? <p className="empty">No Driver strike challenges are available.</p> : (
          <div className="portal-operations__list">{challenges.map((challenge) => {
            const note = challengeNotes[challenge.id] || "";
            const adminCanReview = role === "admin" && challenge.status === "pending" && !challenge.owner_decision;
            const ownerCanReview = role === "owner" && !challenge.owner_decision
              && ["pending", "accepted", "rejected"].includes(challenge.status);
            return <article className="portal-operations__item" key={challenge.id} id={challenge.id}>
              <div className="portal-operations__item-head">
                <strong>{challenge.driver_name || "Driver"} · strike {challenge.strike_id}</strong>
                <span className="badge">{challenge.effective_status.replace(/_/g, " ")}</span>
              </div>
              <p><strong>Strike reason:</strong> {challenge.strike_reason}</p>
              <p><strong>Driver challenge:</strong> {challenge.explanation}</p>
              {challenge.review_note && <p><strong>Company Admin decision:</strong> {challenge.status} · {challenge.review_note}</p>}
              {challenge.owner_decision && <p><strong>Final Owner intervention:</strong> {challenge.owner_decision}
                {challenge.owner_review_note ? ` · ${challenge.owner_review_note}` : " · no additional note"}</p>}
              {adminCanReview && <div className="stack">
                <TextAreaField label="Written Admin review note" value={note}
                  onChange={(event) => setChallengeNotes((current) => ({ ...current, [challenge.id]: event.target.value }))} required minLength={3} />
                <div className="row">
                  <Button variant="ink" disabled={!!busy || note.trim().length < 3}
                    onClick={() => void act(`admin-challenge-accept-${challenge.id}`, () =>
                      reviewCompanyStrikeChallenge(token!, challenge.id, "accept", note.trim()))}>
                    Accept challenge and remove strike
                  </Button>
                  <Button variant="danger" disabled={!!busy || note.trim().length < 3}
                    onClick={() => void act(`admin-challenge-reject-${challenge.id}`, () =>
                      reviewCompanyStrikeChallenge(token!, challenge.id, "reject", note.trim()))}>
                    Reject challenge
                  </Button>
                </div>
              </div>}
              {ownerCanReview && <div className="stack">
                <TextAreaField label="Owner reason (required to remove the strike)" value={note}
                  onChange={(event) => setChallengeNotes((current) => ({ ...current, [challenge.id]: event.target.value }))} />
                <div className="row">
                  <Button variant="ink" disabled={!!busy || note.trim().length < 3}
                    onClick={() => void act(`owner-challenge-accept-${challenge.id}`, () =>
                      reviewOwnerStrikeChallenge(token!, challenge.id, "accept", note.trim()))}>
                    Accept challenge and remove strike
                  </Button>
                  <Button variant="danger" disabled={!!busy}
                    onClick={() => void act(`owner-challenge-reject-${challenge.id}`, () =>
                      reviewOwnerStrikeChallenge(token!, challenge.id, "reject", note.trim() || undefined))}>
                    Reject challenge / retain strike
                  </Button>
                </div>
              </div>}
            </article>;
          })}</div>
        )}
      </Card>
      <Card title="Strike history">
        {strikes.length === 0 ? <p className="empty">No strike history is available.</p> : (
          <div className="portal-operations__list">{strikes.map((strike) => (
            <article className="portal-operations__item" key={strike.id}>
              <div className="portal-operations__item-head"><strong>Strike {strike.id}</strong>
                <span className="badge">{strike.active ? "active" : "removed"}</span></div>
              <p>Driver {strike.driver_id} · {strike.reason}</p>
              <p className="small muted">Recorded {new Date(strike.created_at).toLocaleString()}</p>
              {strike.challenge_expires_at && strike.active
                && <p className="small">Driver challenge deadline: {new Date(strike.challenge_expires_at).toLocaleString()}</p>}
              {strike.removal_reason && <p><strong>Removal reason:</strong> {strike.removal_reason}</p>}
            </article>
          ))}</div>
        )}
      </Card>
      {role === "owner" && targetReportId && <p className="small muted">Opened from a report notification: {targetReportId}</p>}
      {role === "owner" && targetChallengeId && <p className="small muted">Opened from a challenge notification: {targetChallengeId}</p>}
      {role === "admin" && <div className="row"><ButtonLink to="/company/admin/drivers">Assigned Driver list</ButtonLink></div>}
    </main>
  );
}
