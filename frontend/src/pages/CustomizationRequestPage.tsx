import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";
import { readJson, writeJson } from "../lib/storage";
import { readJpegDataUrl } from "../lib/readJpegDataUrl";

export interface CustomizationRequest {
  id: string;
  account_name: string;
  account_email: string;
  organization: string;
  scope: "company" | "client" | "driver";
  description: string;
  reference_url: string;
  created_at: string;
  status: "pending" | "approved" | "changes_requested" | "rejected";
}

const REQUEST_KEY = "of_customization_requests";
export const REQUEST_RECIPIENT = "optifreight.ai@gmail.com";

export function CustomizationRequestPage() {
  usePageTitle("Customization request");
  const { user, token } = useAuth();
  const [organization, setOrganization] = useState(user?.organization_id ? `Organization ${user.organization_id}` : "");
  const [scope, setScope] = useState<CustomizationRequest["scope"]>(
    user?.role === "client" || user?.role === "cargo_owner" ? "client" : user?.role === "driver" ? "driver" : "company",
  );
  const [description, setDescription] = useState("");
  const [referenceUrl, setReferenceUrl] = useState("");
  const [websiteName, setWebsiteName] = useState("");
  const [websiteLogo, setWebsiteLogo] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (user?.role === "organization_owner") {
      if (!websiteName.trim() && !websiteLogo) {
        setError("Provide a website name, a JPG logo, or both.");
        return;
      }
      if (!token) {
        setError("Sign in again before sending a company branding request.");
        return;
      }
      setSaving(true);
      setError("");
      try {
        await api.submitCompanyBrandingRequest(token, {
          ...(websiteName.trim() ? { website_name: websiteName.trim() } : {}),
          ...(websiteLogo ? { website_logo_data_url: websiteLogo } : {}),
        });
        setSent(true);
        setWebsiteName("");
        setWebsiteLogo(null);
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "The branding request could not be saved.");
      } finally {
        setSaving(false);
      }
      return;
    }
    if (description.trim().length < 20) {
      setError("Describe the required UI changes in at least 20 characters.");
      return;
    }
    const request: CustomizationRequest = {
      id: `ui-${Date.now()}`,
      account_name: user?.name ?? "Unknown",
      account_email: user?.email ?? "",
      organization: organization.trim(),
      scope,
      description: description.trim(),
      reference_url: referenceUrl.trim(),
      created_at: new Date().toISOString(),
      status: "pending",
    };
    writeJson(REQUEST_KEY, [request, ...readJson<CustomizationRequest[]>(REQUEST_KEY, [])]);
    const subject = encodeURIComponent(`UI customization request ${request.id}`);
    const body = encodeURIComponent([
      `Request ID: ${request.id}`,
      `Account: ${request.account_name} (${request.account_email})`,
      `Organization: ${request.organization || "None"}`,
      `Scope: ${request.scope}`,
      `Reference: ${request.reference_url || "None"}`,
      "",
      "Requested changes:",
      request.description,
    ].join("\n"));
    window.location.href = `mailto:${REQUEST_RECIPIENT}?subject=${subject}&body=${body}`;
    setSent(true);
    setError("");
  };

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <span className="eyebrow">Customization service</span>
          <h1>{user?.role === "organization_owner" ? "Request website branding" : "Request a UI change"}</h1>
          <p className="muted">
            {user?.role === "organization_owner"
              ? "A Platform Owner reviews website-name and logo requests before they appear in your company portal."
              : "Requests are reviewed before any high-level UI changes are implemented."}
          </p>
        </div>
      </div>
      <Card title="Request details">
        {user?.role === "organization_owner" ? (
          <form className="stack" onSubmit={(event) => void submit(event)}>
            <p className="muted small">
              Company requests are limited to the website name and JPG logo shown in the top-left header. Layout, colors, typography, and other interface changes are not available.
            </p>
            <TextField
              label="Website name"
              value={websiteName}
              maxLength={80}
              onChange={(event) => setWebsiteName(event.target.value)}
            />
            <label className="field">
              <span className="field__label">Website logo (JPG)</span>
              <input
                className="input"
                type="file"
                accept="image/jpeg,.jpg,.jpeg"
                aria-label="Website logo (JPG)"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  setWebsiteLogo(null);
                  if (!file) return;
                  void readJpegDataUrl(file)
                    .then((dataUrl) => {
                      setWebsiteLogo(dataUrl);
                      setError("");
                    })
                    .catch((cause: unknown) => setError(
                      cause instanceof Error ? cause.message : "The website logo could not be read.",
                    ));
                }}
              />
              <span className="field__hint">Optional. JPG only, up to 512 KB.</span>
            </label>
            {websiteLogo && <img className="owner-directory__logo" src={websiteLogo} alt="New website logo preview" />}
            {error && <p className="form-error" role="alert">{error}</p>}
            {sent && <p className="banner banner--info" role="status">Website branding request saved for Platform Owner review.</p>}
            <Button type="submit" variant="ink" disabled={saving}>{saving ? "Submitting…" : "Send branding request"}</Button>
          </form>
        ) : (
          <form className="stack" onSubmit={(event) => void submit(event)}>
            <TextField label="Organization name" value={organization} onChange={(event) => setOrganization(event.target.value)} />
            <label className="field">
              <span className="field__label">Request scope</span>
              <select className="field__control" value={scope} onChange={(event) => setScope(event.target.value as CustomizationRequest["scope"])}>
                <option value="company">Company interface</option>
                <option value="client">Client interface</option>
                <option value="driver">Driver interface</option>
              </select>
            </label>
            <TextField label="Reference URL or screenshot link" hint="Optional inspiration or existing design reference." value={referenceUrl} onChange={(event) => setReferenceUrl(event.target.value)} />
            <label className="field">
              <span className="field__label">Requested changes</span>
              <textarea
                className="field__control textarea"
                rows={8}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Describe the requested changes and priorities."
              />
            </label>
            {error && <p className="form-error" role="alert">{error}</p>}
            {sent && <p className="banner banner--info" role="status">
              Request saved. Your email application will open with it addressed to {REQUEST_RECIPIENT}.
            </p>}
            <Button type="submit" variant="ink" disabled={saving}>{saving ? "Submitting…" : "Send review request"}</Button>
          </form>
        )}
      </Card>
    </div>
  );
}
