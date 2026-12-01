import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { MfaLoginChallenge } from "../api/types";
import { useAuth } from "../auth/AuthProvider";
import { AuthAppearanceControl } from "../components/AuthAppearanceControl";
import { Button } from "../components/ui/Button";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";


export function LoginPage() {
  usePageTitle("Sign in");
  const { user, login, completeMfaLogin } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/portal";
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<{ identifier?: string; password?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mfaChallenge, setMfaChallenge] = useState<MfaLoginChallenge | null>(null);
  const [mfaCode, setMfaCode] = useState("");

  if (user) return <Navigate to={from} replace />;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const next: typeof errors = {};
    if (identifier.trim().length < 2) next.identifier = "Enter your name, phone number or email.";
    if (password.length === 0) next.password = "Enter your password.";
    setErrors(next);
    setFormError(null);
    if (Object.keys(next).length > 0) return;
    setBusy(true);
    try {
      const challenge = await login(identifier, password);
      if (challenge) {
        setMfaChallenge(challenge);
        setPassword("");
      } else {
        navigate(from, { replace: true });
      }
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "Could not sign in.");
    } finally {
      setBusy(false);
    }
  };

  const verifyMfa = async (event: FormEvent) => {
    event.preventDefault();
    if (!mfaChallenge) return;
    if (mfaCode.trim().length < 6) {
      setFormError("Enter your six-digit authenticator code or a recovery code.");
      return;
    }
    setBusy(true);
    setFormError(null);
    try {
      await completeMfaLogin(mfaChallenge.challenge_id, mfaCode.trim());
      navigate(from, { replace: true });
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "Could not verify the code.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-wrap auth-wrap--login">
      <AuthAppearanceControl />
      <div className="card auth-card stack-lg">
        <div className="stack">
          <span className="eyebrow">OptiFreight AI</span>
          <h1>Sign in</h1>
          <p className="muted">Find compatible extra cargo along the route you are already driving.</p>
        </div>
        {api.mode === "mock" && (
          <p className="banner banner--demo">
            Demonstration mode: accounts are kept in this browser only and are not real security.
          </p>
        )}
        {mfaChallenge ? (
          <form className="stack" onSubmit={verifyMfa} noValidate>
            <p className="muted small">
              Enter a code from your authenticator app or one of your saved recovery codes. This challenge expires in{" "}
              {Math.ceil(mfaChallenge.expires_in_seconds / 60)} minutes.
            </p>
            <TextField
              label="Authenticator or recovery code"
              autoComplete="one-time-code"
              value={mfaCode}
              error={formError ?? undefined}
              onChange={(e) => setMfaCode(e.target.value)}
            />
            <Button type="submit" variant="primary" block disabled={busy}>
              {busy ? "Verifying…" : "Verify and sign in"}
            </Button>
            <Button
              type="button"
              disabled={busy}
              onClick={() => {
                setMfaChallenge(null);
                setMfaCode("");
                setFormError(null);
              }}
            >
              Back to sign in
            </Button>
          </form>
        ) : (
          <>
            <form className="stack" onSubmit={submit} noValidate>
              <TextField label="Name, phone number or email" autoComplete="username" value={identifier} error={errors.identifier} onChange={(e) => setIdentifier(e.target.value)} />
              <TextField label="Password" type="password" autoComplete="current-password" value={password} error={errors.password} onChange={(e) => setPassword(e.target.value)} />
              {formError && (
                <p className="form-error" role="alert">
                  {formError}
                </p>
              )}
              <Button type="submit" variant="primary" block disabled={busy}>
                {busy ? "Signing in…" : "Sign in"}
              </Button>
            </form>
            <p className="small">
              New here? <Link to="/register">Create an account</Link>
              <span aria-hidden="true"> · </span>
              <Link to="/">Explore OptiFreight</Link>
            </p>
          </>
        )}
      </div>
    </div>
  );
}
