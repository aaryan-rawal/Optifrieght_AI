import QRCode from "qrcode";
import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { MfaEnrollment, MfaStatus } from "../api/types";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "./ui/Button";
import { Card } from "./ui/Card";
import { TextField } from "./ui/Field";

export function MfaSettingsPanel() {
  const { token } = useAuth();
  const [status, setStatus] = useState<MfaStatus | null>(null);
  const [enrollment, setEnrollment] = useState<MfaEnrollment | null>(null);
  const [qrCode, setQrCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    if (!token) return () => { active = false; };
    void api.getMfaStatus(token).then((next) => {
      if (active) setStatus(next);
    }).catch((error: unknown) => {
      if (active) setMessage(error instanceof Error ? error.message : "Could not load MFA status.");
    });
    return () => { active = false; };
  }, [token]);

  const startEnrollment = async () => {
    if (!token) return;
    setBusy(true);
    setMessage("");
    try {
      const next = await api.startMfaEnrollment(token);
      setEnrollment(next);
      setQrCode(await QRCode.toDataURL(next.otpauth_uri, { width: 220, margin: 1 }));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not start MFA enrollment.");
    } finally {
      setBusy(false);
    }
  };

  const confirmEnrollment = async (event: FormEvent) => {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await api.confirmMfaEnrollment(token, { code: code.trim() });
      setRecoveryCodes(result.recovery_codes);
      setStatus({ enabled: true, available: true });
      setEnrollment(null);
      setQrCode("");
      setCode("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not confirm MFA enrollment.");
    } finally {
      setBusy(false);
    }
  };

  const disableMfa = async (event: FormEvent) => {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    setMessage("");
    try {
      await api.disableMfa(token, { password, code: code.trim() });
      setStatus({ enabled: false, available: true });
      setPassword("");
      setCode("");
      setRecoveryCodes([]);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not disable MFA.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Two-factor authentication">
      <div className="stack">
        <p className="muted small">
          Protect server sign-ins with a time-based authenticator code. Save the one-time recovery codes somewhere private.
        </p>
        {message && <p className="form-error" role="alert">{message}</p>}
        {!status && !message && <p className="muted small">Loading MFA status…</p>}
        {status && !status.available && (
          <p className="banner banner--warn">
            {api.mode === "mock"
              ? "MFA requires the live server and is not simulated in demonstration mode."
              : "MFA is unavailable until the server has a persistent MFA_ENCRYPTION_KEY configured."}
          </p>
        )}
        {status?.available && !status.enabled && !enrollment && (
          <div className="stack">
            <p className="small">MFA is currently off.</p>
            <Button variant="ink" disabled={busy} onClick={() => void startEnrollment()}>
              {busy ? "Starting…" : "Set up authenticator"}
            </Button>
          </div>
        )}
        {enrollment && (
          <div className="mfa-enrollment stack">
            <p className="small">Scan this code in an authenticator app, or enter the setup key manually.</p>
            {qrCode && <img className="mfa-enrollment__qr" src={qrCode} alt="Authenticator setup QR code" />}
            <p className="mfa-enrollment__secret">{enrollment.secret}</p>
            <form className="stack" onSubmit={confirmEnrollment}>
              <TextField
                label="Authenticator code"
                autoComplete="one-time-code"
                inputMode="numeric"
                value={code}
                onChange={(event) => setCode(event.target.value)}
              />
              <div className="row">
                <Button type="submit" variant="ink" disabled={busy || code.trim().length < 6}>
                  {busy ? "Verifying…" : "Verify and enable"}
                </Button>
                <Button
                  disabled={busy}
                  onClick={() => {
                    setEnrollment(null);
                    setQrCode("");
                    setCode("");
                  }}
                >
                  Cancel
                </Button>
              </div>
            </form>
          </div>
        )}
        {status?.enabled && recoveryCodes.length > 0 && (
          <div className="banner banner--warn stack">
            <strong>Save these recovery codes now. They will not be shown again.</strong>
            <ul className="mfa-recovery-codes">
              {recoveryCodes.map((item) => <li key={item}>{item}</li>)}
            </ul>
            <Button onClick={() => setRecoveryCodes([])}>I saved the codes</Button>
          </div>
        )}
        {status?.enabled && (
          <form className="stack" onSubmit={disableMfa}>
            <p className="small">MFA is enabled. Disabling it requires your password and a current authenticator or unused recovery code.</p>
            <TextField
              label="Password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <TextField
              label="Authenticator or recovery code"
              autoComplete="one-time-code"
              value={code}
              onChange={(event) => setCode(event.target.value)}
            />
            <Button type="submit" variant="danger" disabled={busy || password.length === 0 || code.trim().length < 6}>
              Disable MFA
            </Button>
          </form>
        )}
      </div>
    </Card>
  );
}
