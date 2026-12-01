import { useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import type { OwnerCompanyPerson, OwnerDriverProfile } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

type DirectoryKind = "admins" | "drivers";

export function OwnerCompanyPeoplePage({ kind }: { kind: DirectoryKind }) {
  const { user, token } = useAuth();
  const { id } = useParams();
  const [query, setQuery] = useState("");
  const [admins, setAdmins] = useState<OwnerCompanyPerson[]>([]);
  const [drivers, setDrivers] = useState<OwnerDriverProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const title = kind === "admins" ? "Company admins" : "Company drivers";
  usePageTitle(title);

  useEffect(() => {
    let active = true;
    if (!token || !id || user?.role !== "platform_owner") {
      setLoading(false);
      return () => { active = false; };
    }
    const timer = window.setTimeout(() => {
      setLoading(true);
      setError("");
      void (async () => {
        try {
          if (kind === "admins") {
            const rows = await api.listOwnerCompanyAdmins(token, id, query.trim());
            if (active) setAdmins(rows);
          } else {
            const rows = await api.listOwnerCompanyDrivers(token, id, query.trim());
            if (active) setDrivers(rows);
          }
        } catch (cause) {
          if (active) setError(cause instanceof Error ? cause.message : `${title} could not be loaded.`);
        } finally {
          if (active) setLoading(false);
        }
      })();
    }, 200);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [id, kind, query, title, token, user?.role]);

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;

  return (
    <div className="page stack-lg">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform Owner · Companies</span>
          <h1>{title}</h1>
          <p className="muted">Search company accounts by name, email, phone or identifier.</p>
        </div>
        <Link to={`/owner/companies/${id ?? ""}`}>Back to company profile</Link>
      </header>
      <TextField
        label={`Search ${kind}`}
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Name, email, phone or ID"
      />
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading ? (
        <Card title={`Loading ${title.toLowerCase()}`}><p className="muted" role="status">Loading server results…</p></Card>
      ) : kind === "admins" ? (
        admins.length === 0 ? (
          <Card title="No company admins"><p className="empty">No matching company administrator records were found.</p></Card>
        ) : (
          <div className="owner-directory">
            {admins.map((admin) => (
              <Card key={admin.id} title={admin.name} className="owner-directory__card">
                <p>{admin.email}</p>
                <p>{admin.phone || "Phone not provided"} · {admin.role.replace(/_/g, " ")}</p>
                <span className="badge">{admin.banned ? "banned" : admin.blacklisted ? "blacklisted" : admin.approval_status}</span>
                <Link to={`/owner/companies/${id}/admins/${admin.id}`}>Open profile</Link>
              </Card>
            ))}
          </div>
        )
      ) : drivers.length === 0 ? (
        <Card title="No company drivers"><p className="empty">No matching driver records were found.</p></Card>
      ) : (
        <div className="owner-directory">
          {drivers.map((driver) => (
            <Card key={driver.id} title={driver.name} className="owner-directory__card">
              <p>{driver.email}</p>
              <p>{driver.phone || "Phone not provided"} · Verification: {driver.verification_status.replace(/_/g, " ")}</p>
              <span className="badge">{driver.banned ? "banned" : driver.blacklisted ? "blacklisted" : "active"}</span>
              <Link to={`/owner/companies/${id}/drivers/${driver.id}`}>Open profile</Link>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
