import { useEffect, useMemo, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import type { OwnerCompany } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

export function OwnerCompaniesPage() {
  usePageTitle("Companies");
  const { user, token } = useAuth();
  const [companies, setCompanies] = useState<OwnerCompany[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function load() {
    if (!token) return;
    setError("");
    try {
      setCompanies(await api.listOwnerCompanies(token));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Company registrations could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  const visible = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    if (!term) return companies;
    return companies.filter((company) => [
      company.name,
      company.id,
      company.owner_name,
      company.owner_email,
      company.profile.contact_email,
      company.profile.contact_phone,
    ].some((value) => String(value ?? "").toLocaleLowerCase().includes(term)));
  }, [companies, search]);

  async function decide(companyId: string, decision: "approve" | "reject") {
    if (!token) return;
    setBusy(companyId);
    setError("");
    try {
      await api.reviewOwnerCompany(token, companyId, decision);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The company decision could not be saved.");
    } finally {
      setBusy("");
    }
  }

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;

  return (
    <div className="page stack-lg">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform Owner</span>
          <h1>Companies</h1>
          <p className="muted">Search registered companies and review pending registrations once.</p>
        </div>
      </header>
      <TextField label="Search companies" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Company, owner, email, phone, or ID" />
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading ? <p className="empty" role="status">Loading companies…</p> : visible.length === 0 ? (
        <p className="empty">{companies.length === 0 ? "No companies found." : "No companies match this search."}</p>
      ) : (
        <div className="owner-directory">
          {visible.map((company) => (
            <Card key={company.id} className="owner-directory__card">
              <div className="owner-directory__identity">
                {company.logo_url ? (
                  <img className="owner-directory__logo" src={company.logo_url} alt={`${company.name} logo`} />
                ) : (
                  <div className="owner-directory__logo owner-directory__logo--empty" aria-label="No company logo provided">—</div>
                )}
                <div>
                  <h2><Link to={`/owner/companies/${company.id}`}>{company.name}</Link></h2>
                  <p className="small muted">{company.owner_name} · {company.owner_email}</p>
                  <p className="small muted">ID: {company.id}</p>
                </div>
                <span className="badge">{company.status.replace(/_/g, " ")}</span>
              </div>
              {company.approval_status === "pending" && (
                <div className="row">
                  <Button variant="primary" className="owner-approval-button" disabled={!!busy} onClick={() => void decide(company.id, "approve")}>
                    {busy === company.id ? "Saving…" : "APPROVE"}
                  </Button>
                  <Button variant="danger" className="owner-deny-button" disabled={!!busy} onClick={() => void decide(company.id, "reject")}>
                    DENY
                  </Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
