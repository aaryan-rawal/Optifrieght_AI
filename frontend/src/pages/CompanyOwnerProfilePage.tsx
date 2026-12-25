import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { getCompanyOwnerProfile, saveCompanyOwnerProfile, type CompanyOwnerProfile } from "../api/companyPortals";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";

export function CompanyOwnerProfilePage() {
  usePageTitle("Company profile");
  const { user, token } = useAuth();
  const [profile, setProfile] = useState<CompanyOwnerProfile | null>(null);
  const [logoDataUrl, setLogoDataUrl] = useState("");
  const [headquarters, setHeadquarters] = useState("");
  const [branchOffice, setBranchOffice] = useState("");
  const [branchSame, setBranchSame] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  async function load() {
    if (!token || api.mode !== "http") return;
    setLoading(true);
    setError("");
    try {
      const current = await getCompanyOwnerProfile(token);
      setProfile(current);
      setLogoDataUrl(current.profile.logo_data_url || "");
      setHeadquarters(current.profile.headquarters_address || "");
      setBranchOffice(current.profile.branch_office_address || "");
      setBranchSame(current.profile.branch_office_same_as_headquarters);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Company profile could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [token]);

  function chooseLogo(event: ChangeEvent<HTMLInputElement>) {
    setError("");
    const file = event.target.files?.[0];
    if (!file) return;
    const isJpeg = file.type === "image/jpeg" || /\.(jpe?g)$/i.test(file.name);
    if (!isJpeg || file.size > 500_000) {
      setError("Choose a JPG/JPEG logo no larger than 500 KB.");
      event.target.value = "";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result !== "string" || !reader.result.startsWith("data:image/jpeg;base64,")) {
        setError("The selected logo could not be read as a JPEG.");
        return;
      }
      setLogoDataUrl(reader.result);
    };
    reader.onerror = () => setError("The selected logo could not be read.");
    reader.readAsDataURL(file);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const updated = await saveCompanyOwnerProfile(token, {
        logo_data_url: logoDataUrl || null,
        headquarters_address: headquarters.trim() || null,
        branch_office_address: branchSame ? null : branchOffice.trim() || null,
        branch_office_same_as_headquarters: branchSame,
      });
      setProfile(updated);
      setLogoDataUrl(updated.profile.logo_data_url || "");
      setHeadquarters(updated.profile.headquarters_address || "");
      setBranchOffice(updated.profile.branch_office_address || "");
      setBranchSame(updated.profile.branch_office_same_as_headquarters);
      setNotice(updated.profile_complete ? "Company profile saved and completion confirmed." : "Company profile saved.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Company profile could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  if (user?.role !== "organization_owner") return <Navigate to="/" replace />;
  if (api.mode !== "http") {
    return <main className="page"><Card title="Company profile">
      <p className="banner banner--demo">Company profile completion requires the authenticated backend.</p>
    </Card></main>;
  }

  return (
    <main className="page stack-lg">
      <header className="page-head">
        <div><span className="eyebrow">Company Owner portal</span><h1>Company profile</h1>
          <p className="muted">Complete the required logo and office addresses before operational access can be enabled.</p></div>
        <Button onClick={() => void load()} disabled={loading}>Refresh</Button>
      </header>
      {error && <p className="banner banner--warn" role="alert">{error}</p>}
      {notice && <p className="banner banner--info" role="status">{notice}</p>}
      {loading && !profile && <p className="empty" role="status">Loading company profile…</p>}
      {profile && <>
        <Card title="Approval and access">
          <div className="detail-grid">
            <p><strong>Company:</strong> {profile.name}</p>
            <p><strong>Approval:</strong> {profile.approval_status}</p>
            <p><strong>Operational status:</strong> {profile.status.replace(/_/g, " ")}</p>
            <p><strong>Profile completion:</strong> {profile.profile_complete ? "Complete" : "Required"}</p>
          </div>
          <p className="muted">Completing this profile does not bypass Platform Owner approval or the active-subscription requirement.</p>
        </Card>
        <Card title="Required company information">
          <form className="stack" onSubmit={(event) => void save(event)}>
            <div className="field">
              <label className="field__label" htmlFor="company-logo">Company logo (JPG/JPEG, up to 500 KB)</label>
              <input id="company-logo" className="input" type="file" accept=".jpg,.jpeg,image/jpeg" onChange={chooseLogo} />
            </div>
            {logoDataUrl && <img className="brand__logo" src={logoDataUrl} alt={`${profile.name} logo preview`} />}
            <TextField label="Headquarters address" value={headquarters} onChange={(event) => setHeadquarters(event.target.value)} required minLength={5} />
            <label className="row">
              <input type="checkbox" checked={branchSame} onChange={(event) => setBranchSame(event.target.checked)} />
              <span className="field__label">Branch office is the same as headquarters</span>
            </label>
            {!branchSame && <TextField label="Branch office address" value={branchOffice} onChange={(event) => setBranchOffice(event.target.value)} required minLength={5} />}
            <div className="row">
              <Button type="submit" variant="primary" disabled={saving}>{saving ? "Saving…" : "Save company profile"}</Button>
              <ButtonLink to="/subscription">View subscription</ButtonLink>
            </div>
          </form>
        </Card>
      </>}
    </main>
  );
}
