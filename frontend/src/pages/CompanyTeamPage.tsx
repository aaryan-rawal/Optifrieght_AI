import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { listCompanyTeam, type CompanyTeamMember } from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

interface Props {
  role: "owner" | "admin";
  kind: "admins" | "drivers";
}

export function CompanyTeamPage({ role, kind }: Props) {
  const { user, token } = useAuth();
  const expectedRole = role === "owner" ? "organization_owner" : "organization_admin";
  const title = kind === "admins" ? "Company Admins" : "Drivers";
  usePageTitle(title);
  const [items, setItems] = useState<CompanyTeamMember[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function load(nextOffset = offset) {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      const result = await listCompanyTeam(token, role, kind, search.trim(), nextOffset);
      setItems(result.items);
      setTotal(result.total);
      setOffset(result.offset);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : `${title} could not be loaded.`);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(0); }, [token, role, kind]);

  if (user?.role !== expectedRole) return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title={title}>
      <p className="banner banner--demo">Team records require the authenticated company API.</p>
    </Card></main>;
  }

  const basePath = role === "owner"
    ? `/company/owner/team/${kind}`
    : "/company/admin/drivers";
  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">{role === "owner" ? "Company Owner" : "Company Admin"} · team</span>
          <h1>{title}</h1>
          <p className="muted">{role === "owner" ? "Search every registered member of this company." : "Search only Drivers assigned to your Admin account."}</p>
        </div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
      </header>
      <form className="row" onSubmit={(event: FormEvent<HTMLFormElement>) => { event.preventDefault(); void load(0); }}>
        <TextField label={`Search ${title.toLowerCase()}`} value={search} onChange={(event) => setSearch(event.target.value)}
          placeholder="Name, email, phone, or identifier" />
        <Button type="submit" disabled={loading}>Search</Button>
      </form>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading && <p className="empty" role="status">Loading {title.toLowerCase()}…</p>}
      {!loading && items.length === 0 && <p className="empty">No {title.toLowerCase()} match this search.</p>}
      {items.length > 0 && <Card title={`${total.toLocaleString()} matching ${title.toLowerCase()}`}>
        <div className="table-scroll"><table className="table">
          <thead><tr>
            <th>Name</th><th>Email</th><th>Phone</th>
            {kind === "admins" ? <th>Assigned Drivers</th> : <><th>Assigned Admin</th><th>Active strikes</th><th>Verification</th></>}
            <th>Account</th><th>Profile</th><th>Details</th>
          </tr></thead>
          <tbody>{items.map((item) => (
            <tr key={item.id}>
              <td>{item.name}</td><td>{item.email}</td><td>{item.phone || "Not provided"}</td>
              {kind === "admins" ? <td>{item.assigned_driver_count ?? 0}</td> : <>
                <td>{item.assigned_admin_name || "Not assigned"}</td>
                <td>{item.active_strikes ?? 0}</td>
                <td>{item.verification_status?.replace(/_/g, " ") || "Not submitted"}</td>
              </>}
              <td><span className="badge">{item.banned ? "banned" : item.blacklisted ? "blacklisted" : item.approval_status || "active"}</span></td>
              <td>{item.profile_complete ? "Complete" : "Incomplete"}</td>
              <td><Link to={`${basePath}/${encodeURIComponent(item.id)}`}>Open profile</Link></td>
            </tr>
          ))}</tbody>
        </table></div>
        <div className="row-between">
          <span className="small muted">Showing {offset + 1}–{Math.min(offset + items.length, total)} of {total}</span>
          <div className="row">
            <Button small disabled={loading || offset === 0} onClick={() => void load(Math.max(0, offset - 50))}>Previous</Button>
            <Button small disabled={loading || offset + items.length >= total} onClick={() => void load(offset + 50)}>Next</Button>
          </div>
        </div>
      </Card>}
    </main>
  );
}
