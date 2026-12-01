import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { api } from "../api/client";
import { apiUrl } from "../api/apiUrl";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";
import { roleLabel } from "../auth/roleLabels";

export function ProfilePage() {
  usePageTitle("Profile");
  const { user, token } = useAuth();
  const [safety, setSafety] = useState<{ blacklisted: boolean; banned: boolean; active_strikes?: number; identity_reuse_protected?: boolean } | null>(null);
  const [strikes, setStrikes] = useState<{ id: string; reason: string; active: boolean }[]>([]);
  const [safetyError, setSafetyError] = useState("");
  const [aadhaar, setAadhaar] = useState("");
  const [pan, setPan] = useState("");
  const [identityUseConfirmed, setIdentityUseConfirmed] = useState(false);
  const [identityBusy, setIdentityBusy] = useState(false);
  const [identityError, setIdentityError] = useState("");

  useEffect(() => {
    if (!token || api.mode === "mock") return;
    let active = true;
    void fetch(apiUrl("/api/profiles/me"), { headers: { Authorization: `Bearer ${token}` } })
      .then(async (response) => {
        if (!response.ok) throw new Error(`Profile request failed (${response.status}).`);
        return response.json() as Promise<{ blacklisted: boolean; banned: boolean; active_strikes?: number; identity_reuse_protected?: boolean }>;
      })
      .then((profile) => { if (active) setSafety(profile); })
      .catch((error: unknown) => { if (active) setSafetyError(error instanceof Error ? error.message : "Profile status could not be loaded."); });
    if (user?.role === "driver") {
      void fetch(apiUrl("/api/strikes"), { headers: { Authorization: `Bearer ${token}` } })
        .then(async (response) => {
          if (!response.ok) throw new Error(`Strike request failed (${response.status}).`);
          return response.json() as Promise<{ id: string; reason: string; active: boolean }[]>;
        })
        .then((items) => { if (active) setStrikes(items); })
        .catch((error: unknown) => { if (active) setSafetyError(error instanceof Error ? error.message : "Strike history could not be loaded."); });
    }
    return () => { active = false; };
  }, [token, user?.role]);

  const enrollAdminIdentity = async (event: FormEvent) => {
    event.preventDefault();
    setIdentityError("");
    setIdentityBusy(true);
    try {
      const response = await fetch(apiUrl("/api/auth/identity/admin"), {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          aadhaar_number: aadhaar,
          pan_number: pan,
          identity_use_confirmed: identityUseConfirmed,
        }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Could not save ban-prevention identifiers.");
      setSafety((current) => current ? { ...current, identity_reuse_protected: true } : current);
      setAadhaar("");
      setPan("");
      setIdentityUseConfirmed(false);
    } catch (error) {
      setIdentityError(error instanceof Error ? error.message : "Could not save ban-prevention identifiers.");
    } finally {
      setIdentityBusy(false);
    }
  };

  if (!user) return null;

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <span className="eyebrow">Account</span>
          <h1>Your profile</h1>
        </div>
      </div>

      <div className="detail-grid">
        <Card title="Profile details">
          <div className="profile-summary">
            <div className="profile-avatar" aria-hidden="true">{user.name.trim().slice(0, 1).toUpperCase()}</div>
            <div>
              <h2>{user.name}</h2>
              <p className="muted">{user.email}</p>
            </div>
            {safetyError && <p className="banner banner--warn" role="alert">{safetyError}</p>}
            {safety && <Card title="Safety status">
              <p>Account status: <span className={`badge ${safety.banned ? "badge--rejected" : safety.blacklisted ? "badge--warn" : "badge--info"}`}>
                {safety.banned ? "Permanently banned" : safety.blacklisted ? "Blacklisted" : "Active"}
              </span></p>
              {user.role === "driver" && <p>Active strikes: <strong>{safety.active_strikes ?? 0}</strong></p>}
              {strikes.length > 0 && <div className="stack">
                <h3>Strike history</h3>
                {strikes.map((strike) => <article className="portal-operations__item" key={strike.id}>
                  <strong>{strike.active ? "Active strike" : "Removed strike"}</strong><p>{strike.reason}</p>
                </article>)}
              </div>}
              <p className="small"><Link to="/enforcement">Open reports, challenges, profiles and enforcement</Link></p>
            </Card>}
          </div>
          <dl className="kv profile-details">
            <dt>Account type</dt>
            <dd>{roleLabel(user.role)}</dd>
            <dt>Service tier</dt>
            <dd>{user.tier ? user.tier[0].toUpperCase() + user.tier.slice(1) : "Basic"}</dd>
            <dt>Account ID</dt>
            <dd>{user.id}</dd>
            {user.organization_name && (
              <>
                <dt>Organization</dt>
                <dd>{user.organization_name}</dd>
              </>
            )}
            <dt>Sign-in status</dt>
            <dd><span className="badge badge--info">Signed in</span></dd>
          </dl>
          <p className="field__hint">Profile details are managed by your account provider. Contact your administrator to change them.</p>
        </Card>

        <Card title={user.role === "organization_admin" ? "Ban-reuse protection" : "Identity verification"}>
          {user.role === "organization_admin" ? <>
            <p className="muted">Aadhaar and PAN fingerprints help prevent reuse after a permanent ban. These values are not government-verified.</p>
            {safety?.identity_reuse_protected ? (
              <p><span className="badge badge--info">Ban-reuse protection enabled</span></p>
            ) : (
              <form className="stack" onSubmit={(event) => void enrollAdminIdentity(event)}>
                <p className="field__hint">Values are converted to keyed fingerprints and discarded; they are not shown to company users or sent to government APIs.</p>
                <TextField label="Aadhaar" inputMode="numeric" maxLength={12} required value={aadhaar} onChange={(event) => setAadhaar(event.target.value.replace(/\D/g, "").slice(0, 12))} />
                <TextField label="PAN" maxLength={10} required value={pan} onChange={(event) => setPan(event.target.value.toUpperCase().slice(0, 10))} />
                <label className="row">
                  <input type="checkbox" checked={identityUseConfirmed} onChange={(event) => setIdentityUseConfirmed(event.target.checked)} />
                  <span className="field__label">I agree these values are used only for ban-reuse prevention and are not government-verified.</span>
                </label>
                {identityError && <p className="form-error" role="alert">{identityError}</p>}
                <Button type="submit" variant="primary" disabled={identityBusy || !identityUseConfirmed}>
                  {identityBusy ? "Saving…" : "Enable ban-reuse protection"}
                </Button>
              </form>
            )}
          </> : <>
          <p><span className="badge badge--demo">Not verified</span></p>
          <p className="muted">
            Your account is signed in, but government identity verification is not configured for this workspace.
          </p>
          <div className="banner banner--warn" role="note">
            Ban-prevention identifiers are not government verification. Verification requires an authorized identity provider and server-side integration.
          </div>
          <p className="small"><Link to="/settings">Review your settings</Link></p>
          </>}
        </Card>
      </div>
    </div>
  );
}
