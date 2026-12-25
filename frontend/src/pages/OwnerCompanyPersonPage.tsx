import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useLocation, useParams } from "react-router-dom";
import type { OwnerCompanyPerson, OwnerDriverProfile } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { OwnerAccountControls } from "../components/OwnerAccountControls";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

function valueOrMissing(value: string | null | undefined): string {
  return value?.trim() || "Not provided";
}

export function OwnerCompanyPersonPage() {
  const { user, token } = useAuth();
  const { id, personId } = useParams();
  const location = useLocation();
  const isDriver = location.pathname.includes("/drivers/");
  const [admin, setAdmin] = useState<OwnerCompanyPerson | null>(null);
  const [driver, setDriver] = useState<OwnerDriverProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  usePageTitle(isDriver ? driver?.name ?? "Driver profile" : admin?.name ?? "Admin profile");

  const load = useCallback(async (showLoading = true) => {
    if (!token || !id || !personId) return;
    if (showLoading) setLoading(true);
    setError("");
    try {
      if (isDriver) setDriver(await api.getOwnerCompanyDriver(token, id, personId));
      else setAdmin(await api.getOwnerCompanyAdmin(token, id, personId));
    } catch (cause) {
      setAdmin(null);
      setDriver(null);
      setError(cause instanceof Error ? cause.message : "The company profile could not be loaded.");
    } finally {
      if (showLoading) setLoading(false);
    }
  }, [id, isDriver, personId, token]);

  useEffect(() => { void load(); }, [load]);

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;
  const account = isDriver ? driver : admin;
  const accountId = account?.id;
  const accountType = isDriver ? "driver" : "admin";

  return (
    <div className="page stack-lg">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform Owner · {isDriver ? "Drivers" : "Company admins"}</span>
          <h1>{account?.name ?? (isDriver ? "Driver profile" : "Admin profile")}</h1>
        </div>
        <Link to={`/owner/companies/${id ?? ""}/${isDriver ? "drivers" : "admins"}`}>Back to directory</Link>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading ? (
        <Card title="Loading profile"><p className="muted" role="status">Loading persisted profile details…</p></Card>
      ) : !account ? (
        <Card title="Profile unavailable"><p className="empty">The requested profile could not be found.</p></Card>
      ) : (
        <div className="owner-detail-grid">
          <Card title="Account profile">
            <dl className="kv">
              <dt>Name</dt><dd>{account.name}</dd>
              <dt>Email</dt><dd>{account.email}</dd>
              <dt>Phone</dt><dd>{valueOrMissing(account.phone)}</dd>
              <dt>Phone verified</dt><dd>{account.phone_verified ? "Yes" : "No"}</dd>
              <dt>Company</dt><dd>{account.organization_name}</dd>
              <dt>Address</dt><dd>{valueOrMissing(account.address)}</dd>
              <dt>Account created</dt><dd>{new Date(account.created_at).toLocaleString()}</dd>
              {isDriver && driver && (
                <>
                  <dt>Date of birth</dt><dd>{valueOrMissing(driver.date_of_birth)}</dd>
                  <dt>Verification</dt><dd>{driver.verification_status.replace(/_/g, " ")}</dd>
                </>
              )}
              <dt>Access state</dt>
              <dd>{account.banned ? "Permanently banned" : account.blacklisted ? "Blacklisted" : "Available"}</dd>
            </dl>
          </Card>
          {accountId && (
            <OwnerAccountControls
              targetType={accountType}
              targetId={accountId}
              blacklisted={account.blacklisted}
              banned={account.banned}
              blacklistReason={account.blacklist_reason}
              banReason={account.ban_reason}
              onChanged={() => load(false)}
            />
          )}
        </div>
      )}
    </div>
  );
}
