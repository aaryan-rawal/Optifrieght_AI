import { useState } from "react";
import type { OwnerAccountTarget } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "./ui/Button";
import { TextField } from "./ui/Field";

interface OwnerAccountControlsProps {
  targetType: OwnerAccountTarget;
  targetId: string;
  blacklisted: boolean;
  banned: boolean;
  blacklistReason?: string | null;
  banReason?: string | null;
  onChanged: () => void | Promise<void>;
}

export function OwnerAccountControls({
  targetType,
  targetId,
  blacklisted,
  banned,
  blacklistReason,
  banReason,
  onChanged,
}: OwnerAccountControlsProps) {
  const { token } = useAuth();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const changeBlacklist = async () => {
    if (!token) {
      setError("Sign in again before changing account restrictions.");
      return;
    }
    if (!blacklisted && reason.trim().length < 5) {
      setError("Enter a reason of at least five characters before blacklisting.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.changeOwnerAccountBlacklist(
        token,
        targetType,
        targetId,
        blacklisted ? "reinstate" : "blacklist",
        reason.trim() || undefined,
      );
      setReason("");
      await onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The blacklist action could not be saved.");
    } finally {
      setBusy(false);
    }
  };

  const permanentlyBan = async () => {
    if (!token) {
      setError("Sign in again before permanently banning an account.");
      return;
    }
    if (reason.trim().length < 5) {
      setError("Enter a reason of at least five characters before permanently banning.");
      return;
    }
    if (!window.confirm("This ban is permanent and cannot be reversed. Continue?")) return;
    setBusy(true);
    setError("");
    try {
      await api.banOwnerAccount(token, targetType, targetId, reason.trim());
      setReason("");
      await onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The permanent ban could not be saved.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="owner-account-controls stack" aria-label="Account controls">
      <div>
        <h3>Account controls</h3>
        {banned ? (
          <p className="banner banner--warn">Permanently banned{banReason ? `: ${banReason}` : "."}</p>
        ) : blacklisted ? (
          <p className="banner banner--warn">Blacklisted{blacklistReason ? `: ${blacklistReason}` : "."}</p>
        ) : (
          <p className="muted small">Blacklist access temporarily or apply a permanent ban.</p>
        )}
      </div>
      {!banned && (
        <>
          <TextField
            label="Reason"
            value={reason}
            maxLength={2000}
            onChange={(event) => setReason(event.target.value)}
          />
          <div className="row">
            <Button
              variant={blacklisted ? "primary" : "danger"}
              onClick={() => void changeBlacklist()}
              disabled={busy || (!blacklisted && reason.trim().length < 5)}
            >
              {blacklisted ? "Remove blacklist" : "Blacklist"}
            </Button>
            <Button
              variant="danger"
              onClick={() => void permanentlyBan()}
              disabled={busy || reason.trim().length < 5}
            >
              {busy ? "Saving…" : "Permanently ban"}
            </Button>
          </div>
        </>
      )}
      {error && <p className="form-error" role="alert">{error}</p>}
    </section>
  );
}
