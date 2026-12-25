import { useEffect, useMemo, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import {
  getDriverStrike,
  listCompanyStrikeChallenges,
  listPortalNotifications,
  submitDriverStrikeChallenge,
  type CompanyStrikeChallenge,
  type DriverStrikeDetail,
  type PortalNotification,
} from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextAreaField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

export function DriverStrikeChallengePage() {
  usePageTitle("Challenge a strike");
  const { user, token } = useAuth();
  const { strikeId } = useParams();
  const [strike, setStrike] = useState<DriverStrikeDetail | null>(null);
  const [notifications, setNotifications] = useState<PortalNotification[]>([]);
  const [challenges, setChallenges] = useState<CompanyStrikeChallenge[]>([]);
  const [explanation, setExplanation] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  async function load() {
    if (!token || !strikeId || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      const [currentStrike, notificationList, challengeList] = await Promise.all([
        getDriverStrike(token, strikeId),
        listPortalNotifications(token),
        listCompanyStrikeChallenges(token),
      ]);
      setStrike(currentStrike);
      setNotifications(notificationList.items);
      setChallenges(challengeList);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Strike details could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token, strikeId]);

  const notification = useMemo(() => notifications.find((item) =>
    item.kind === "driver_strike" && item.payload.strike_id === strikeId
  ) || null, [notifications, strikeId]);
  const challenge = challenges.find((item) => item.strike_id === strikeId);
  const expired = !strike?.challenge_expires_at || Date.parse(strike.challenge_expires_at) <= Date.now();
  const canSubmit = !!strike?.active && !expired && !!notification && !challenge && explanation.trim().length >= 10;

  if (user?.role !== "driver") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Strike challenge">
      <p className="banner banner--demo">Strike challenges require the authenticated backend.</p>
    </Card></main>;
  }

  async function submit() {
    if (!token || !strikeId || !notification || !canSubmit) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await submitDriverStrikeChallenge(token, strikeId, notification.id, explanation.trim());
      setNotice("Your written challenge was submitted for company review.");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The strike challenge could not be submitted.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Driver portal · written review</span><h1>Challenge a strike</h1>
          <p className="muted">Use the original strike notification and submit within 24 hours.</p></div>
        <Link to="/driver/dashboard">Back to dashboard</Link>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {loading && !strike && <p className="empty" role="status">Loading strike details…</p>}
      {strike && <>
        <Card title="Strike details">
          <div className="stack">
            <p><strong>Status:</strong> {strike.active ? "Active" : "Removed"}</p>
            <p><strong>Strike reason:</strong> {strike.reason}</p>
            {strike.client_reason && <p><strong>Original Client report:</strong> {strike.client_reason}</p>}
            <p><strong>Recorded:</strong> {new Date(strike.created_at).toLocaleString()}</p>
            <p><strong>Challenge deadline:</strong> {strike.challenge_expires_at
              ? new Date(strike.challenge_expires_at).toLocaleString()
              : "Unavailable"}</p>
            {strike.shipment && <p><strong>Shipment:</strong> {strike.shipment.id} · {strike.shipment.route_name}
              {strike.shipment.cargo ? ` · ${strike.shipment.cargo}` : ""}</p>}
          </div>
        </Card>
        <Card title="Written challenge">
          {challenge ? <>
            <p className="banner banner--info">A challenge has already been submitted for this strike.</p>
            <p>{challenge.explanation}</p>
            <p><strong>Review status:</strong> {challenge.effective_status.replace(/_/g, " ")}</p>
            {challenge.review_note && <p><strong>Company Admin note:</strong> {challenge.review_note}</p>}
            {challenge.owner_review_note && <p><strong>Company Owner note:</strong> {challenge.owner_review_note}</p>}
          </> : <>
            {!notification && <p className="banner banner--warn">The original strike notification is unavailable, so the server will not accept a challenge without it.</p>}
            {expired && <p className="banner banner--warn">The 24-hour challenge window has expired.</p>}
            {!strike.active && <p className="banner banner--warn">This strike is no longer active and cannot be challenged.</p>}
            <TextAreaField label="Explain why you are challenging this strike" value={explanation}
              onChange={(event) => setExplanation(event.target.value)} minLength={10} maxLength={4000} required
              hint="At least 10 characters. Your explanation is stored and reviewed by your Company Admin and Owner." />
            <Button onClick={() => void submit()} disabled={saving || !canSubmit}>
              {saving ? "Submitting…" : "Submit challenge"}
            </Button>
          </>}
        </Card>
      </>}
    </main>
  );
}
