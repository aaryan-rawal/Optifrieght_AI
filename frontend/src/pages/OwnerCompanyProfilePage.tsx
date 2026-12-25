import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useParams, useSearchParams } from "react-router-dom";
import type { OwnerCompanyProfile, OwnerRequestField } from "../api/types";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { OwnerAccountControls } from "../components/OwnerAccountControls";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

const FIELD_LABELS: Record<string, string> = {
  website_name: "Website name",
  website_logo_data_url: "Website logo",
  company_name: "Registered company name",
  registered_email: "Registered contact email",
  registered_phone: "Registered contact phone",
  company_logo_data_url: "Company logo",
};

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "Not provided";
  if (Array.isArray(value)) return value.map(String).join(", ");
  if (typeof value === "string") return value;
  return String(value);
}

function RequestValue({ field, value, label }: { field: string; value: string | null; label: string }) {
  if (value && field.includes("logo") && /^(data:image\/|https?:\/\/)/i.test(value)) {
    return <img className="owner-request__image" src={value} alt={label} />;
  }
  return <p>{displayValue(value)}</p>;
}

export function OwnerCompanyProfilePage() {
  const { user, token } = useAuth();
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const requestedRequestId = searchParams.get("request");
  const [company, setCompany] = useState<OwnerCompanyProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  usePageTitle(company?.name ?? "Company profile");

  const load = useCallback(async (showLoading = true) => {
    if (!token || !id) return;
    if (showLoading) setLoading(true);
    setError("");
    try {
      setCompany(await api.getOwnerCompany(token, id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The company profile could not be loaded.");
      setCompany(null);
    } finally {
      if (showLoading) setLoading(false);
    }
  }, [id, token]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!loading && requestedRequestId) {
      document.getElementById(`owner-request-${requestedRequestId}`)?.scrollIntoView?.({ block: "center" });
    }
  }, [loading, requestedRequestId, company?.requests]);

  if (!user || user.role !== "platform_owner") return <Navigate to="/" replace />;

  const reviewRegistration = async (decision: "approve" | "reject") => {
    if (!token || !id) return;
    setBusy(true);
    setError("");
    try {
      await api.reviewOwnerCompany(token, id, decision);
      await load(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The company registration decision could not be saved.");
    } finally {
      setBusy(false);
    }
  };

  const decideField = async (requestId: string, field: string, decision: "accept" | "deny") => {
    if (!token) return;
    setBusy(true);
    setError("");
    try {
      await api.reviewOwnerCompanyRequest(token, requestId, field, decision);
      await load(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The company request decision could not be saved.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page stack-lg">
      <header className="page-head">
        <div>
          <span className="eyebrow">Platform Owner · Companies</span>
          <h1>{company?.name ?? "Company profile"}</h1>
          <p className="muted">Company registration, profile completion, subscription and request review.</p>
        </div>
        <Link to="/owner/companies">Back to companies</Link>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {loading ? (
        <Card title="Loading company"><p className="muted" role="status">Loading persisted company details…</p></Card>
      ) : !company ? (
        <Card title="Company unavailable"><p className="empty">The company could not be found.</p></Card>
      ) : (
        <>
          {company.approval_status === "pending" && (
            <Card title="Registration approval">
              <p>This company registration is pending Platform Owner review.</p>
              <div className="row">
                <Button className="owner-approval-button" disabled={busy} onClick={() => void reviewRegistration("approve")}>
                  APPROVE
                </Button>
                <Button className="owner-deny-button" disabled={busy} onClick={() => void reviewRegistration("reject")}>
                  DENY
                </Button>
              </div>
            </Card>
          )}

          <div className="owner-detail-grid">
            <Card title="Company profile">
              {company.profile.logo_url && (
                <img className="owner-directory__logo" src={company.profile.logo_url} alt={`${company.name} logo`} />
              )}
              <dl className="kv">
                <dt>Company</dt><dd>{company.name}</dd>
                <dt>Owner</dt><dd>{company.owner.name}</dd>
                <dt>Owner email</dt><dd>{company.owner.email}</dd>
                <dt>Registered email</dt><dd>{displayValue(company.profile.contact_email)}</dd>
                <dt>Registered phone</dt><dd>{displayValue(company.profile.contact_phone)}</dd>
                <dt>Headquarters</dt><dd>{displayValue(company.profile.registered_address)}</dd>
                <dt>Branch addresses</dt><dd>{displayValue(company.profile.branch_addresses)}</dd>
                <dt>Legal name</dt><dd>{displayValue(company.profile.legal_name)}</dd>
                <dt>Registered</dt><dd>{new Date(company.created_at).toLocaleString()}</dd>
                <dt>Approval state</dt><dd>{company.approval_status}</dd>
                <dt>Operational state</dt><dd>{company.status.replace(/_/g, " ")}</dd>
                <dt>Profile completion</dt><dd>{company.profile_completion_percent}% — {company.profile_complete ? "complete" : "incomplete"}</dd>
                <dt>Subscription</dt>
                <dd>{company.subscription
                  ? `${company.subscription.plan} · ${company.subscription.status}`
                  : "No subscription record"}</dd>
              </dl>
            </Card>
            <div className="stack">
              <Card title="Company admins">
                <p className="owner-dashboard__number">{company.admin_count}</p>
                <ButtonLink to={`/owner/companies/${company.id}/admins`} variant="ink">Open admins</ButtonLink>
              </Card>
              <Card title="Drivers">
                <p className="owner-dashboard__number">{company.driver_count}</p>
                <ButtonLink to={`/owner/companies/${company.id}/drivers`} variant="ink">Open drivers</ButtonLink>
              </Card>
              <OwnerAccountControls
                targetType="company"
                targetId={company.id}
                blacklisted={company.blacklisted}
                banned={company.banned}
                blacklistReason={company.blacklist_reason}
                banReason={company.ban_reason}
                onChanged={() => load(false)}
              />
            </div>
          </div>

          <section className="stack-lg" aria-labelledby="owner-requests-title">
            <div>
              <span className="eyebrow">Field-level decisions</span>
              <h2 id="owner-requests-title">Company requests</h2>
            </div>
            {company.requests.length === 0 ? (
              <Card title="No company requests"><p className="empty">No persisted branding or detail-change requests were found.</p></Card>
            ) : company.requests.map((request) => (
              <Card
                key={request.id}
                title={request.kind === "branding" ? "Website branding request" : "Company detail-change request"}
                className={requestedRequestId === request.id ? "owner-request owner-request--highlight" : "owner-request"}
              >
                <div id={`owner-request-${request.id}`} className="stack">
                  <p>{request.details.description ?? "Request submitted for review."}</p>
                  <p className="small muted">
                    Submitted {new Date(request.created_at).toLocaleString()} · Status: {request.status.replace(/_/g, " ")}
                  </p>
                  {request.details.fields ? (
                    <div className="stack">
                      {Object.entries(request.details.fields).map(([field, proposal]: [string, OwnerRequestField]) => (
                        <article className="owner-request__field" key={field}>
                          <h3>{FIELD_LABELS[field] ?? field.replace(/_/g, " ")}</h3>
                          <div className="owner-request__values">
                            <div>
                              <strong>Current value</strong>
                              <RequestValue field={field} value={proposal.old_value} label="Current logo" />
                            </div>
                            <div>
                              <strong>Proposed value</strong>
                              <RequestValue field={field} value={proposal.proposed_value} label="Proposed logo" />
                            </div>
                          </div>
                          <p className="small">Field status: {proposal.status}</p>
                          {proposal.status === "pending" && (
                            <div className="row">
                              <Button
                                className="owner-approval-button"
                                disabled={busy}
                                onClick={() => void decideField(request.id, field, "accept")}
                              >
                                ACCEPT
                              </Button>
                              <Button
                                className="owner-deny-button"
                                disabled={busy}
                                onClick={() => void decideField(request.id, field, "deny")}
                              >
                                DENY
                              </Button>
                            </div>
                          )}
                        </article>
                      ))}
                    </div>
                  ) : (
                    <p className="banner banner--info">
                      This request predates field-level review. Ask the company to submit the supported structured fields again.
                    </p>
                  )}
                </div>
              </Card>
            ))}
          </section>
        </>
      )}
    </div>
  );
}
