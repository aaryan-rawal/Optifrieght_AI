import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { OTPChallenge, User } from "../api/types";
import { Button } from "./ui/Button";
import { Card } from "./ui/Card";
import { TextField } from "./ui/Field";

interface Props {
  token: string;
  user: User;
  updateUser: (user: User) => void;
}

export function PhoneVerificationPanel({ token, user, updateUser }: Props) {
  const [phone, setPhone] = useState(user.phone ?? "");
  const [challenge, setChallenge] = useState<OTPChallenge | null>(null);
  const [otp, setOtp] = useState("");
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [resendSeconds, setResendSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!challenge) return;
    const expiresAt = Date.now() + challenge.expires_in_seconds * 1000;
    const resendAt = Date.now() + challenge.resend_after_seconds * 1000;
    const tick = () => {
      setSecondsLeft(Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000)));
      setResendSeconds(Math.max(0, Math.ceil((resendAt - Date.now()) / 1000)));
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [challenge]);

  const requestCode = async () => {
    setError(null);
    setBusy(true);
    try {
      setChallenge(await api.startPhoneChange(token, phone));
      setOtp("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not request phone verification.");
    } finally {
      setBusy(false);
    }
  };

  const start = async (event: FormEvent) => {
    event.preventDefault();
    await requestCode();
  };

  const verify = async (event: FormEvent) => {
    event.preventDefault();
    if (!challenge) return;
    setError(null);
    setBusy(true);
    try {
      const next = await api.verifyPhoneChange(token, {
        challenge_id: challenge.challenge_id,
        otp,
      });
      updateUser(next);
      setPhone(next.phone ?? "");
      setChallenge(null);
      setOtp("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Phone verification failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Phone verification">
      {!challenge ? (
        <form className="stack" onSubmit={start} noValidate>
          <p className="muted small">
            {user.phone_verified
              ? `Verified phone: ${user.phone ?? "not set"}. Changing it requires a new code.`
              : "A verified phone number is required to use phone sign-in."}
          </p>
          <TextField
            label="New phone number"
            type="tel"
            autoComplete="tel"
            hint="Use an Indian mobile number or an international number with country code."
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
          />
          {error && <p className="form-error" role="alert">{error}</p>}
          <Button type="submit" variant="ink" disabled={busy || !phone.trim()}>
            {busy ? "Requesting…" : "Send phone verification code"}
          </Button>
        </form>
      ) : (
        <form className="stack" onSubmit={verify}>
          <p className="muted small">
            If a code can be sent, it will arrive shortly. Handset delivery is not confirmed.
          </p>
          <p className="small" aria-live="polite">
            {secondsLeft > 0
              ? `Code expires in ${Math.floor(secondsLeft / 60)}:${String(secondsLeft % 60).padStart(2, "0")}.`
              : "Code expired. Request a new one."}
          </p>
          <TextField
            label="6-digit OTP"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={otp}
            onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))}
          />
          {error && <p className="form-error" role="alert">{error}</p>}
          <Button type="submit" variant="ink" disabled={busy || otp.length !== 6 || secondsLeft === 0}>
            {busy ? "Verifying…" : "Verify new phone"}
          </Button>
          <Button type="button" onClick={() => void requestCode()} disabled={busy || resendSeconds > 0}>
            {resendSeconds > 0 ? `Resend code in ${resendSeconds}s` : "Resend code"}
          </Button>
          <Button
            type="button"
            onClick={() => {
              setChallenge(null);
              setOtp("");
              setError(null);
            }}
          >
            Cancel
          </Button>
        </form>
      )}
    </Card>
  );
}
