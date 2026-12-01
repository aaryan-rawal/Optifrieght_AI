import { useQueryClient } from "@tanstack/react-query";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { useBranding } from "../state/BrandingProvider";
import { useTheme } from "../state/ThemeProvider";
import { useWorkspace } from "../state/WorkspaceContext";
import { LanguageSelector } from "./LanguageSelector";
import { DemoStrip } from "./DemoBanner";
import { ErrorBoundary } from "./ErrorBoundary";
import { canAccessAdminProfile, hasPermission } from "../auth/permissions";
import { api } from "../api/client";

function BrandMark() {
  return (
    <svg className="brand__mark" viewBox="0 0 128 128" aria-hidden="true">
      <rect width="128" height="128" rx="26" fill="#101722" />
      <path d="M22 84h58V44H22z" fill="none" stroke="#52dcca" strokeWidth="7" strokeLinejoin="round" />
      <path d="M80 56h18l12 14v14H80z" fill="none" stroke="#52dcca" strokeWidth="7" strokeLinejoin="round" />
      <circle cx="40" cy="90" r="9" fill="#e3b95d" stroke="#101722" strokeWidth="4" />
      <circle cx="98" cy="90" r="9" fill="#e3b95d" stroke="#101722" strokeWidth="4" />
    </svg>
  );
}

const THEME_LABEL = { system: "Theme: auto", light: "Theme: light", dark: "Theme: dark" } as const;

export function AppShell() {
  const { user, logout } = useAuth();
  const { settings: branding, error: brandingError } = useBranding();
  const { state, dispatch } = useWorkspace();
  const { choice, cycle } = useTheme();
  const client = useQueryClient();
  const navigate = useNavigate();

  const signOut = () => {
    navigate("/login", { replace: true, state: null });
    logout();
    dispatch({ type: "reset" });
    client.clear();
  };

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="header">
        <div className="header__inner">
          <NavLink to="/" className="brand" aria-label="OptiFreight AI home">
            {branding.logoDataUrl ? (
              <img className="brand__logo" src={branding.logoDataUrl} alt="" />
            ) : (
              <BrandMark />
            )}
            <span>
              {branding.organizationName}
              <span className="brand__sub">{branding.tagline}</span>
            </span>
          </NavLink>
          <nav className="nav" aria-label="Main">
            {user?.role === "platform_owner" ? (
              <>
                <NavLink to="/owner/dashboard">Dashboard</NavLink>
                <NavLink to="/owner/companies">Companies</NavLink>
                <NavLink to="/owner/clients">Clients</NavLink>
                <NavLink to="/owner/subscriptions">Subscriptions</NavLink>
              </>
            ) : user?.role === "organization_owner" ? (
              <>
                <NavLink to="/company/owner/dashboard">Dashboard</NavLink>
                <NavLink to="/company/owner/team/admins">Admins</NavLink>
                <NavLink to="/company/owner/team/drivers">Drivers</NavLink>
                <NavLink to="/company/owner/deliveries/live">Live deliveries</NavLink>
                <NavLink to="/company/owner/deliveries/completed">Completed deliveries</NavLink>
                <NavLink to="/company/owner/deliveries/pending_cancelled">Pending / cancelled</NavLink>
                <NavLink to="/company/owner/reports">Reports and challenges</NavLink>
                <NavLink to="/company/owner/profile">Company profile</NavLink>
                <NavLink to="/settings/customization-request">Branding request</NavLink>
                <NavLink to="/subscription">Subscription</NavLink>
                <NavLink to="/profile">Profile</NavLink>
                <NavLink to="/settings">Settings</NavLink>
              </>
            ) : user?.role === "organization_admin" ? (
              <>
                <NavLink to="/company/admin/dashboard">Dashboard</NavLink>
                <NavLink to="/company/admin/drivers">Assigned Drivers</NavLink>
                <NavLink to="/company/admin/cargo-requests">Driver requests</NavLink>
                <NavLink to="/company/admin/deliveries/live">Live deliveries</NavLink>
                <NavLink to="/company/admin/deliveries/completed">Completed deliveries</NavLink>
                <NavLink to="/company/admin/deliveries/pending_cancelled">Pending / cancelled</NavLink>
                <NavLink to="/company/admin/reports">Reports and challenges</NavLink>
                <NavLink to="/fleet">Fleet</NavLink>
                <NavLink to="/staff/verify">Delivery proof review</NavLink>
                <NavLink to="/profile">Profile</NavLink>
                <NavLink to="/settings">Settings</NavLink>
              </>
            ) : user?.role === "driver" ? (
              <>
                <NavLink to="/driver/dashboard">Dashboard</NavLink>
                <NavLink to="/driver/find-cargo">Find cargo</NavLink>
                <NavLink to="/driver/cargo-requests">Cargo requests</NavLink>
                <NavLink to="/driver/assignments">My assignments</NavLink>
                <NavLink to="/deliveries">Delivery proof</NavLink>
                <NavLink to="/driver/rest">Rest records</NavLink>
                <NavLink to="/enforcement">Strikes and challenges</NavLink>
                <NavLink to="/profile">Profile</NavLink>
                <NavLink to="/settings">Settings</NavLink>
              </>
            ) : user?.role === "client" ? (
              <>
            {user.approval_status === "approved" ? <>
              <NavLink to="/client/dashboard">Dashboard</NavLink>
              <NavLink to="/client/jobs">Add New Shipment</NavLink>
              <NavLink to="/client/live">Live Shipments</NavLink>
              <NavLink to="/client/past">Past Shipments</NavLink>
              <NavLink to="/client/reports">Reports</NavLink>
              <NavLink to="/profile">Profile</NavLink>
              <NavLink to="/subscription">Subscription</NavLink>
            </> : null}
              </>
            ) : (
              <>
            {hasPermission(user, "jobs:accept") && (
              <>
                <NavLink to="/workspace">Cargo matching</NavLink>
                <NavLink to="/compare">Compare{state.compareIds.length > 0 && <span className="nav-count">{state.compareIds.length}</span>}</NavLink>
              </>
            )}
            {hasPermission(user, "portal:driver") && <><NavLink to="/deliveries">Driver Portal</NavLink><NavLink to="/driver/rest">Driver rest</NavLink></>}
            {hasPermission(user, "deliveries:verify") && <NavLink to="/staff/verify">Verify deliveries</NavLink>}
            {["organization_staff", "organization_admin", "organization_manager", "organization_owner", "cargo_owner", "platform_owner", "platform_admin", "admin"].includes(user?.role ?? "") && <NavLink to="/organization">Organization</NavLink>}
            {hasPermission(user, "fleet:manage") && <NavLink to="/fleet">Fleet</NavLink>}
            {hasPermission(user, "branding:platform") && <NavLink to="/admin/customization">UI Requests</NavLink>}
            {canAccessAdminProfile(user, api.mode === "http") && <NavLink to="/admin/profile">Admin profile</NavLink>}
            {(hasPermission(user, "organization:billing") || user?.role === "cargo_owner") && <NavLink to="/subscription">Subscription</NavLink>}
            <NavLink to="/history">Shipments</NavLink>
            <NavLink to="/settings">Settings</NavLink>
            <NavLink to="/profile">Profile</NavLink>
              </>
            )}
          </nav>
          <div className="header__preferences">
            <LanguageSelector />
            <button type="button" className="btn btn--small" onClick={cycle} aria-label={`${THEME_LABEL[choice]}. Change theme`}>
              {THEME_LABEL[choice]}
            </button>
          </div>
          {user && <button type="button" className="btn btn--small" onClick={signOut}>Sign out ({user.name.split(" ")[0]})</button>}
        </div>
      </header>
      {brandingError && <p className="banner banner--warn" role="alert">{brandingError}</p>}
      <DemoStrip />
      <main id="main" className="main">
        <ErrorBoundary>
          <Outlet />
        </ErrorBoundary>
      </main>
    </div>
  );
}
