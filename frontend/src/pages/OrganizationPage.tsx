import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import { apiUrl } from "../api/apiUrl";
import { useAuth } from "../auth/AuthProvider";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextAreaField, TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";
import { readJpegDataUrl } from "../lib/readJpegDataUrl";

type CompanyProfile = {
  legal_name: string;
  registered_address: string;
  contact_email: string;
  contact_phone: string;
  gstin: string;
  cin: string;
  website: string;
};

type Organization = {
  id: string;
  name: string;
  status: string;
  approval_status: string;
  created_at: string;
  logo_url: string | null;
  profile: Record<string, unknown>;
};

const EMPTY_PROFILE: CompanyProfile = {
  legal_name: "",
  registered_address: "",
  contact_email: "",
  contact_phone: "",
  gstin: "",
  cin: "",
  website: "",
};

function profileText(profile: Record<string, unknown>, key: string): string {
  const value = profile[key];
  if (typeof value === "string") return value;
  return Array.isArray(value) ? value.map(String).join(", ") : "";
}

async function responseDetail(response: Response): Promise<string> {
  const payload: unknown = await response.json().catch(() => ({}));
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return `Request failed (${response.status}).`;
}

export function OrganizationPage() {
  usePageTitle("Organization");
  const { token, user } = useAuth();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [profile, setProfile] = useState<CompanyProfile>(EMPTY_PROFILE);
  const [loading, setLoading] = useState(api.mode === "http");
  const [saving, setSaving] = useState(false);
  const [requestSaving, setRequestSaving] = useState(false);
  const [identityDraft, setIdentityDraft] = useState({
    company_name: "",
    registered_email: "",
    registered_phone: "",
  });
  const [identityLogo, setIdentityLogo] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    if (!token || api.mode === "mock") {
      setLoading(false);
      return () => { active = false; };
    }
    setLoading(true);
    void fetch(apiUrl("/api/companies"), { headers: { Authorization: `Bearer ${token}` } })
      .then(async (response) => {
        if (!response.ok) throw new Error(await responseDetail(response));
        return response.json() as Promise<Organization[]>;
      })
      .then((items) => {
        if (!active) return;
        setOrganizations(items);
        const own = items[0];
        if (user?.role === "organization_owner" && own) {
          setIdentityDraft({
            company_name: own.name,
            registered_email: profileText(own.profile, "contact_email"),
            registered_phone: profileText(own.profile, "contact_phone"),
          });
          setProfile({
            legal_name: profileText(own.profile, "legal_name"),
            registered_address: profileText(own.profile, "registered_address"),
            contact_email: profileText(own.profile, "contact_email"),
            contact_phone: profileText(own.profile, "contact_phone"),
            gstin: profileText(own.profile, "gstin"),
            cin: profileText(own.profile, "cin"),
            website: profileText(own.profile, "website"),
          });
        }
      })
      .catch((caught: unknown) => {
        if (active) setError(caught instanceof Error ? caught.message : "Could not load organization details.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [token, user?.role]);

  const submitProfile = async (event: FormEvent) => {
    event.preventDefault();
    if (!token) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(apiUrl("/api/company/profile"), {
        method: "PUT",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          ...profile,
          gstin: profile.gstin || null,
          cin: profile.cin || null,
          website: profile.website || null,
        }),
      });
      if (!response.ok) throw new Error(await responseDetail(response));
      const updated = await response.json() as { id: string; status: string; profile: Record<string, unknown> };
      setOrganizations((items) => items.map((item) => item.id === updated.id
        ? { ...item, status: updated.status, profile: updated.profile }
        : item));
      setNotice("Company profile submitted for platform review.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not submit the company profile.");
    } finally {
      setSaving(false);
    }
  };

  const submitChangeRequest = async (event: FormEvent) => {
    event.preventDefault();
    if (!token) return;
    if (!ownOrganization) {
      setError("The company profile is unavailable.");
      return;
    }
    const currentEmail = profileText(ownOrganization.profile, "contact_email");
    const currentPhone = profileText(ownOrganization.profile, "contact_phone");
    const payload = {
      ...(identityDraft.company_name.trim() !== ownOrganization.name
        ? { company_name: identityDraft.company_name.trim() } : {}),
      ...(identityDraft.registered_email.trim() !== currentEmail
        ? { registered_email: identityDraft.registered_email.trim() } : {}),
      ...(identityDraft.registered_phone.trim() !== currentPhone
        ? { registered_phone: identityDraft.registered_phone.trim() } : {}),
      ...(identityLogo ? { company_logo_data_url: identityLogo } : {}),
    };
    if (Object.keys(payload).length === 0) {
      setError("Change at least one company detail before sending the request.");
      return;
    }
    setRequestSaving(true);
    setError("");
    setNotice("");
    try {
      await api.submitCompanyDetailChangeRequest(token, payload);
      setIdentityDraft({
        company_name: ownOrganization.name,
        registered_email: currentEmail,
        registered_phone: currentPhone,
      });
      setIdentityLogo(null);
      setNotice("Company detail-change request saved for Platform Owner review.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not submit the company detail-change request.");
    } finally {
      setRequestSaving(false);
    }
  };

  const isPlatform = ["platform_owner", "platform_admin", "admin"].includes(user?.role ?? "");
  const ownOrganization = organizations[0];
  const canEditProfile = user?.role === "organization_owner"
    && !!ownOrganization
    && ["pending_profile_review", "active"].includes(ownOrganization.status);

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <span className="eyebrow">{isPlatform ? "Platform portal" : "Company portal"}</span>
          <h1>{isPlatform ? "Company oversight" : "Organization profile"}</h1>
          <p className="muted">
            {isPlatform
              ? "View registered companies and continue review in the platform operations workspace."
              : "Review the server-backed company profile, onboarding state, and operational information."}
          </p>
        </div>
        {isPlatform && <ButtonLink to="/portals" variant="ink">Open platform reviews</ButtonLink>}
      </div>

      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}

      {api.mode === "mock" ? (
        <Card title="Organization data requires the live server">
          <p className="banner banner--demo">Demonstration mode does not store or simulate company approvals and organization profiles.</p>
        </Card>
      ) : loading ? (
        <Card title="Loading organization">
          <p className="muted">Loading organization details from the server…</p>
        </Card>
      ) : isPlatform ? (
        <Card title="Registered companies">
          {organizations.length === 0 ? <p className="empty">No companies are registered.</p> : (
            <div className="portal-operations__list">
              {organizations.map((organization) => (
                <article className="portal-operations__item" key={organization.id}>
                  <div className="portal-operations__item-head">
                    <h3>{organization.name}</h3>
                    <span className="badge">{organization.status.replace(/_/g, " ")}</span>
                  </div>
                  <span className="field__hint">Registered {new Date(organization.created_at).toLocaleString()}</span>
                  {profileText(organization.profile, "legal_name") && (
                    <p className="small">{profileText(organization.profile, "legal_name")}</p>
                  )}
                </article>
              ))}
            </div>
          )}
        </Card>
      ) : ownOrganization ? (
        <>
          <Card title={ownOrganization.name}>
            <dl className="kv">
              <dt>Approval status</dt>
              <dd><span className="badge">{ownOrganization.status.replace(/_/g, " ")}</span></dd>
              <dt>Registered</dt>
              <dd>{new Date(ownOrganization.created_at).toLocaleDateString()}</dd>
              <dt>Legal name</dt>
              <dd>{profileText(ownOrganization.profile, "legal_name") || "Not submitted"}</dd>
              <dt>Contact email</dt>
              <dd>{profileText(ownOrganization.profile, "contact_email") || "Not submitted"}</dd>
              <dt>Headquarters</dt>
              <dd>{profileText(ownOrganization.profile, "registered_address") || "Not submitted"}</dd>
              <dt>Branch addresses</dt>
              <dd>{profileText(ownOrganization.profile, "branch_addresses")
                || profileText(ownOrganization.profile, "branch_office_address")
                || "Not provided"}</dd>
            </dl>
            {ownOrganization.status === "pending_owner_approval" && (
              <p className="banner banner--info">Your company is waiting for initial platform approval. The profile form unlocks after approval.</p>
            )}
            {["rejected", "blacklisted"].includes(ownOrganization.status) && (
              <p className="banner banner--warn">Company operations are paused. Contact the platform administrator for next steps.</p>
            )}
          </Card>
          {user?.role === "organization_owner" && (
            <Card title="Company profile submission">
              <p className="muted small">Submit accurate company contact and registration details. Operational access requires an approved complete profile and an active subscription.</p>
              {canEditProfile ? (
                <form className="portal-operations__form" onSubmit={(event) => void submitProfile(event)}>
                  <TextField label="Legal company name" value={profile.legal_name} required minLength={2} maxLength={200} onChange={(event) => setProfile({ ...profile, legal_name: event.target.value })} />
                  <TextAreaField label="Registered address" value={profile.registered_address} required minLength={5} maxLength={1000} onChange={(event) => setProfile({ ...profile, registered_address: event.target.value })} />
                  <TextField label="Contact email" type="email" value={profile.contact_email} required maxLength={320} onChange={(event) => setProfile({ ...profile, contact_email: event.target.value })} />
                  <TextField label="Contact phone" type="tel" value={profile.contact_phone} required minLength={8} maxLength={24} onChange={(event) => setProfile({ ...profile, contact_phone: event.target.value })} />
                  <TextField label="GSTIN (optional)" value={profile.gstin} maxLength={15} onChange={(event) => setProfile({ ...profile, gstin: event.target.value })} />
                  <TextField label="CIN (optional)" value={profile.cin} maxLength={21} onChange={(event) => setProfile({ ...profile, cin: event.target.value })} />
                  <TextField label="Website (optional)" type="url" value={profile.website} maxLength={300} onChange={(event) => setProfile({ ...profile, website: event.target.value })} />
                  <Button type="submit" variant="ink" disabled={saving}>{saving ? "Submitting…" : "Submit for approval"}</Button>
                </form>
              ) : (
                <p className="muted small">The form is available after the company receives initial platform approval.</p>
              )}
            </Card>
          )}
          {user?.role === "organization_owner" && ["pending_profile_review", "active"].includes(ownOrganization.status) && (
            <Card title="Request a company detail change">
              <p className="muted small">
                Request changes to the registered company name, contact email or phone, or company logo. Each field is reviewed separately.
              </p>
              <form className="stack" onSubmit={(event) => void submitChangeRequest(event)}>
                <TextField
                  label="Registered company name"
                  value={identityDraft.company_name}
                  required
                  minLength={2}
                  maxLength={200}
                  onChange={(event) => setIdentityDraft({ ...identityDraft, company_name: event.target.value })}
                />
                <TextField
                  label="Registered contact email"
                  type="email"
                  value={identityDraft.registered_email}
                  required
                  maxLength={320}
                  onChange={(event) => setIdentityDraft({ ...identityDraft, registered_email: event.target.value })}
                />
                <TextField
                  label="Registered contact phone"
                  type="tel"
                  value={identityDraft.registered_phone}
                  required
                  minLength={8}
                  maxLength={24}
                  onChange={(event) => setIdentityDraft({ ...identityDraft, registered_phone: event.target.value })}
                />
                <label className="field">
                  <span className="field__label">Company logo (JPG)</span>
                  <input
                    className="input"
                    type="file"
                    accept="image/jpeg,.jpg,.jpeg"
                    aria-label="Company logo (JPG)"
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      setIdentityLogo(null);
                      if (!file) return;
                      void readJpegDataUrl(file)
                        .then((dataUrl) => {
                          setIdentityLogo(dataUrl);
                          setError("");
                        })
                        .catch((cause: unknown) => setError(
                          cause instanceof Error ? cause.message : "The company logo could not be read.",
                        ));
                    }}
                  />
                  <span className="field__hint">Optional. JPG only, up to 512 KB.</span>
                </label>
                {identityLogo && <img className="owner-directory__logo" src={identityLogo} alt="New company logo preview" />}
                <Button type="submit" variant="ink" disabled={requestSaving}>
                  {requestSaving ? "Submitting…" : "Send detail-change request"}
                </Button>
              </form>
            </Card>
          )}
        </>
      ) : (
        <Card title="Organization unavailable">
          <p className="banner banner--warn">This account is not associated with a company profile. Ask the platform owner to complete company onboarding.</p>
        </Card>
      )}
    </div>
  );
}
