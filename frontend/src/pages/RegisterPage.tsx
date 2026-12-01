import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { OTPChallenge, RegistrationAccountType } from "../api/types";
import { useAuth } from "../auth/AuthProvider";
import { AuthAppearanceControl } from "../components/AuthAppearanceControl";
import { Button } from "../components/ui/Button";
import { TextField } from "../components/ui/Field";
import { usePageTitle } from "../hooks/usePageTitle";
import { isValidEmail, passwordProblem } from "../lib/validate";

export function RegisterPage() {
  usePageTitle("Create account");
  const { user, completeRegistration } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState(""); const [email, setEmail] = useState("");
  const [phone, setPhone] = useState(""); const [password, setPassword] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [headquartersAddress, setHeadquartersAddress] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [adminUserId, setAdminUserId] = useState("");
  const [aadhaarNumber, setAadhaarNumber] = useState("");
  const [panNumber, setPanNumber] = useState("");
  const [licenseNumber, setLicenseNumber] = useState("");
  const [identityUseConfirmed, setIdentityUseConfirmed] = useState(false);
  const [companies, setCompanies] = useState<{ id: string; name: string }[]>([]);
  const [companyAdmins, setCompanyAdmins] = useState<{ id: string; name: string; assigned_driver_count: number }[]>([]);
  const [companiesLoading, setCompaniesLoading] = useState(false);
  const [companiesError, setCompaniesError] = useState<string | null>(null);
  const [adminsLoading, setAdminsLoading] = useState(false);
  const [adminsError, setAdminsError] = useState<string | null>(null);
  const [accountType, setAccountType] = useState<RegistrationAccountType>("client");
  const [challenge, setChallenge] = useState<OTPChallenge | null>(null);
  const [otp, setOtp] = useState(""); const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [resendSeconds, setResendSeconds] = useState(0);

  useEffect(() => {
    if (!challenge) return;
    const expiresAt = Date.now() + challenge.expires_in_seconds * 1000;
    const resendAt = Date.now() + challenge.resend_after_seconds * 1000;
    const tick = () => {
      setSecondsLeft(Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000)));
      setResendSeconds(Math.max(0, Math.ceil((resendAt - Date.now()) / 1000)));
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [challenge]);

  useEffect(() => {
    if (accountType !== "organization_admin" && accountType !== "driver") return;
    let active = true;
    setCompaniesLoading(true);
    setCompaniesError(null);
    api.listAvailableCompanies()
      .then((items) => {
        if (!active) return;
        setCompanies(items);
        if (!items.some((item) => item.id === organizationId)) setOrganizationId("");
      })
      .catch((error: unknown) => {
        if (active) setCompaniesError(error instanceof Error ? error.message : "Could not load approved companies.");
      })
      .finally(() => {
        if (active) setCompaniesLoading(false);
      });
    return () => { active = false; };
  }, [accountType]);

  useEffect(() => {
    if (accountType !== "driver" || !organizationId) {
      setCompanyAdmins([]);
      setAdminUserId("");
      setAdminsError(null);
      return;
    }
    let active = true;
    setAdminsLoading(true);
    setAdminsError(null);
    setAdminUserId("");
    api.listAvailableCompanyAdmins(organizationId)
      .then((items) => {
        if (!active) return;
        setCompanyAdmins(items);
      })
      .catch((error: unknown) => {
        if (active) setAdminsError(error instanceof Error ? error.message : "Could not load eligible Company Admins.");
      })
      .finally(() => {
        if (active) setAdminsLoading(false);
      });
    return () => { active = false; };
  }, [accountType, organizationId]);

  if (user) return <Navigate to="/" replace />;

  const sendCode = async () => {
    setFormError(null);
    setBusy(true);
    const identityFields = accountType === "organization_admin"
      ? { aadhaar_number: aadhaarNumber, pan_number: panNumber, identity_use_confirmed: identityUseConfirmed }
      : accountType === "driver"
        ? { license_number: licenseNumber, identity_use_confirmed: identityUseConfirmed }
        : {};
    try { const result = await api.registerStart({
      name,
      email,
      phone,
      password,
      account_type: accountType,
      organization_name: accountType === "organization_owner" ? organizationName.trim() : undefined,
      headquarters_address: accountType === "client" ? headquartersAddress.trim() : undefined,
      organization_id: accountType === "organization_admin" || accountType === "driver" ? organizationId : undefined,
      admin_user_id: accountType === "driver" && adminUserId ? adminUserId : undefined,
      ...identityFields,
    }); setChallenge(result); }
    catch (error) { setFormError(error instanceof Error ? error.message : "Could not start registration."); }
    finally { setBusy(false); }
  };
  const start = async (event: FormEvent) => {
    event.preventDefault(); setFormError(null);
    if (name.trim().length < 2) return setFormError("Enter your name.");
    if (!isValidEmail(email)) return setFormError("Enter a valid email address.");
    if (phone.replace(/\D/g, "").length < 10) return setFormError("Enter a valid phone number.");
    const pw = passwordProblem(password); if (pw) return setFormError(pw);
    if (accountType === "organization_owner" && organizationName.trim().length < 2) return setFormError("Enter your organization name.");
    if (accountType === "client" && headquartersAddress.trim().length < 5) return setFormError("Enter the complete client headquarters/business address.");
    if ((accountType === "organization_admin" || accountType === "driver")
      && (!organizationId || !companies.some((company) => company.id === organizationId))) {
      return setFormError("Select an approved company.");
    }
    if (accountType === "driver" && adminUserId && !companyAdmins.some((admin) => admin.id === adminUserId)) {
      return setFormError("Select an eligible Company Admin with fewer than 200 assigned Drivers, or choose automatic assignment.");
    }
    if (accountType === "organization_admin" && !/^\d{12}$/.test(aadhaarNumber)) {
      return setFormError("Aadhaar must contain exactly 12 digits.");
    }
    if (accountType === "organization_admin" && !/^[A-Za-z]{5}\d{4}[A-Za-z]$/.test(panNumber)) {
      return setFormError("Enter PAN in the format ABCDE1234F.");
    }
    if (accountType === "driver" && licenseNumber.trim().length < 3) return setFormError("Enter your driving licence number.");
    if ((accountType === "organization_admin" || accountType === "driver") && !identityUseConfirmed) {
      return setFormError("Confirm the identity-data use notice to continue.");
    }
    await sendCode();
  };
  const resend = async () => {
    if (resendSeconds > 0 || busy) return;
    await sendCode();
  };
  const verify = async (event: FormEvent) => {
    event.preventDefault(); setFormError(null); setBusy(true);
    try { const session = await api.verifyRegistration({ challenge_id:challenge!.challenge_id, otp }); completeRegistration(session); navigate("/", {replace:true}); }
    catch (error) { setFormError(error instanceof Error ? error.message : "OTP verification failed."); }
    finally { setBusy(false); }
  };

  return <div className="auth-wrap auth-wrap--register"><AuthAppearanceControl /><div className="card auth-card auth-card--register stack-lg">
    <div className="stack"><span className="eyebrow">OptiFreight AI</span><h1>{challenge ? "Verify your phone" : "Create your account"}</h1>
      <p className="muted">{challenge ? "Enter the one-time code to finish your first-time registration." : "Phone verification is required once, during registration. You can sign in later using your name, phone number or email and password."}</p></div>
    {!challenge ? <form className="stack" onSubmit={start} noValidate>
      <TextField label="Your name" autoComplete="name" value={name} onChange={e=>setName(e.target.value)} />
      <TextField label="Email" type="email" autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} />
      <TextField label="Phone number" type="tel" autoComplete="tel" hint="Include country code, for example +91." value={phone} onChange={e=>setPhone(e.target.value)} />
      <TextField label="Password" type="password" autoComplete="new-password" hint="At least 8 characters." value={password} onChange={e=>setPassword(e.target.value)} />
      <label className="field"><span className="field__label">Account type</span><select className="field__control" value={accountType} onChange={e=>setAccountType(e.target.value as RegistrationAccountType)}><option value="client">Client</option><option value="organization_owner">Company</option><option value="organization_admin">Company Admin</option><option value="driver">Driver</option></select></label>
      {accountType === "organization_owner" && <TextField label="Organization name" value={organizationName} onChange={e=>setOrganizationName(e.target.value)} />}
      {accountType === "client" && <TextField label="Complete headquarters/business address" value={headquartersAddress} onChange={e=>setHeadquartersAddress(e.target.value)} />}
      {(accountType === "organization_admin" || accountType === "driver") && <label className="field"><span className="field__label">Approved company</span><select className="field__control" value={organizationId} onChange={e=>setOrganizationId(e.target.value)} disabled={companiesLoading || !!companiesError || companies.length === 0}><option value="">{companiesLoading ? "Loading approved companies…" : companiesError ? "Companies unavailable" : "Select a company"}</option>{companies.map((company)=><option key={company.id} value={company.id}>{company.name}</option>)}</select>{companiesError && <span className="field__hint" role="alert">{companiesError}</span>}{!companiesLoading && !companiesError && companies.length === 0 && <span className="field__hint">No approved companies are currently accepting registrations.</span>}</label>}
      {accountType === "driver" && <label className="field"><span className="field__label">Company Admin</span><select className="field__control" value={adminUserId} onChange={e=>setAdminUserId(e.target.value)} disabled={!organizationId || adminsLoading}><option value="">{adminsLoading ? "Loading eligible Admins…" : "Automatic assignment at profile completion"}</option>{companyAdmins.map((admin)=><option key={admin.id} value={admin.id}>{admin.name} · {admin.assigned_driver_count}/200 Drivers</option>)}</select>{adminsError && <span className="field__hint" role="alert">{adminsError}</span>}{!adminsLoading && !adminsError && organizationId && companyAdmins.length === 0 && <span className="field__hint">No Company Admin currently has capacity; an Admin must become eligible before Driver setup can be completed.</span>}<span className="field__hint">You may select an eligible Admin now or let the company assign the least-loaded eligible Admin when you complete your Driver profile.</span></label>}
      {accountType === "organization_admin" && <>
        <p className="field__hint">Required for Company Admin ban-reuse prevention. Values are converted to keyed fingerprints and are not retained or sent to a verification API.</p>
        <TextField label="Aadhaar" inputMode="numeric" maxLength={12} value={aadhaarNumber} onChange={e=>setAadhaarNumber(e.target.value.replace(/\D/g, "").slice(0, 12))} />
        <TextField label="PAN" maxLength={10} value={panNumber} onChange={e=>setPanNumber(e.target.value.toUpperCase().slice(0, 10))} />
      </>}
      {accountType === "driver" && <>
        <p className="field__hint">Required for driver ban-reuse prevention. Only a keyed fingerprint and a masked display value are retained; this is not government verification.</p>
        <TextField label="Driving licence number" maxLength={40} value={licenseNumber} onChange={e=>setLicenseNumber(e.target.value)} />
      </>}
      {(accountType === "organization_admin" || accountType === "driver") && (
        <label className="row">
          <input type="checkbox" checked={identityUseConfirmed} onChange={(event) => setIdentityUseConfirmed(event.target.checked)} />
          <span className="field__label">I understand these identity values are used only for ban-reuse prevention and are not government-verified.</span>
        </label>
      )}
      {formError && <p className="form-error" role="alert">{formError}</p>}
      <Button type="submit" variant="primary" block disabled={busy}>{busy ? "Starting…" : "Send verification code"}</Button>
    </form> : <form className="stack" onSubmit={verify}>
      <p className="small" role="status">
        If a code can be sent, it will arrive shortly. Handset delivery is not confirmed.
      </p>
      <p className="small" aria-live="polite">
        {secondsLeft > 0 ? `Code expires in ${Math.floor(secondsLeft / 60)}:${String(secondsLeft % 60).padStart(2, "0")}.` : "Code expired. Request a new one."}
      </p>
      <TextField label="6-digit OTP" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={otp} onChange={e=>setOtp(e.target.value.replace(/\D/g,"").slice(0,6))} />
      {formError && <p className="form-error" role="alert">{formError}</p>}
      <Button type="submit" variant="primary" block disabled={busy || otp.length !== 6 || secondsLeft === 0}>{busy ? "Verifying…" : "Verify and create account"}</Button>
      <Button type="button" block onClick={() => void resend()} disabled={busy || resendSeconds > 0}>
        {resendSeconds > 0 ? `Resend code in ${resendSeconds}s` : "Resend code"}
      </Button>
      <button type="button" className="button button--secondary" onClick={()=>{setChallenge(null);setOtp("");}}>Back</button>
    </form>}
    <p className="small">Already have an account? <Link to="/login">Sign in</Link><span aria-hidden="true"> · </span><Link to="/">Explore OptiFreight</Link></p>
  </div></div>;
}
