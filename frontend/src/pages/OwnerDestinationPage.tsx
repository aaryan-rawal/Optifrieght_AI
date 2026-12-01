import { useEffect, useState } from "react";
import { Link, Navigate, useLocation, useParams, useSearchParams } from "react-router-dom";
import type { OwnerClient, OwnerCompany, OwnerNotification } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

export function OwnerDestinationPage() {
  const { user, token } = useAuth();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const { id } = useParams();
  const company = location.pathname.startsWith("/owner/companies/");
  const title = company ? "Company profile" : "Client profile";
  const [companyRecord, setCompanyRecord] = useState<OwnerCompany | null>(null);
  const [clientRecord, setClientRecord] = useState<OwnerClient | null>(null);
  const [requestNotice, setRequestNotice] = useState<OwnerNotification | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  usePageTitle(title);

  useEffect(() => {
    let active = true;
    if (!token || user?.role !== "platform_owner") {
      setLoading(false);
      return () => { active = false; };
    }
    const requestId = searchParams.get("request");
    const tasks: Promise<void>[] = [];
    if (company && id) {
      tasks.push(api.listOwnerCompanies(token).then((rows) => {
        if (active) setCompanyRecord(rows.find((item) => item.id === id) ?? null);
      }));
    } else if (id) {
      tasks.push(api.listOwnerClients(token).then((rows) => {
        if (active) setClientRecord(rows.find((item) => item.id === id) ?? null);
      }));
    }
    if (requestId) {
      tasks.push(api.getOwnerDashboard(token).then((data) => {
        const notice = Object.values(data.notifications)
          .flatMap((category) => category.items)
          .find((item) => item.id === requestId) ?? null;
        if (active) setRequestNotice(notice);
      }));
    }
    void Promise.all(tasks)
      .then(() => { if (active) setError(""); })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "The record could not be loaded.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [company, id, searchParams, token, user?.role]);

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;

  return (
    <div className="page stack-lg">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform Owner</span>
          <h1>{title}</h1>
        </div>
        <Link to={company ? "/owner/companies" : "/owner/clients"}>
          Back to {company ? "companies" : "clients"}
        </Link>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      <Card title="Profile details">
        {loading ? <p className="muted" role="status">Loading record…</p> : (
          <>
            {companyRecord && (
              <dl className="kv">
                <dt>Company</dt><dd>{companyRecord.name}</dd>
                <dt>Status</dt><dd>{companyRecord.status.replace(/_/g, " ")}</dd>
                <dt>Owner</dt><dd>{companyRecord.owner_name} · {companyRecord.owner_email}</dd>
              </dl>
            )}
            {clientRecord && (
              <dl className="kv">
                <dt>Client</dt><dd>{clientRecord.name}</dd>
                <dt>Email</dt><dd>{clientRecord.email}</dd>
                <dt>Phone</dt><dd>{clientRecord.phone || "Not provided"}</dd>
                <dt>Approval</dt><dd>{clientRecord.approval_status}</dd>
              </dl>
            )}
            {requestNotice && (
              <section className="stack" aria-label="Request notification">
                <h3>{requestNotice.title}</h3>
                <p>{requestNotice.message}</p>
              </section>
            )}
            {!companyRecord && !clientRecord && !requestNotice && (
              <p className="empty">The requested record is no longer available.</p>
            )}
            <p className="muted">Detailed profile and approval controls are reserved for a later stage.</p>
            {id && <p className="small muted">Record ID: {id}</p>}
          </>
        )}
      </Card>
    </div>
  );
}
