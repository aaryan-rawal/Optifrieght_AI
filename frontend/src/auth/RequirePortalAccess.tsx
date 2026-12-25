import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "./AuthProvider";

const PLATFORM_ROLES = ["platform_owner", "platform_admin", "admin"];
const COMPANY_ROLES = ["organization_owner", "organization_admin", "organization_manager", "organization_staff", "cargo_owner"];

/** Enforces portal boundaries at the application router, independently of menu visibility. */
export function RequirePortalAccess() {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (user.role === "client" && ["pending", "denied"].includes(user.approval_status ?? "")) {
    const denied = user.approval_status === "denied";
    return (
      <section className="page stack-lg" aria-live="polite">
        <h1>{denied ? "Registration denied" : "Registration awaiting approval"}</h1>
        <p className="muted">
          {denied
            ? "This client account was denied by the Platform Owner and cannot enter the portal."
            : "Your client account is pending Platform Owner approval. Portal access will be available after approval."}
        </p>
      </section>
    );
  }

  const path = location.pathname;
  const isClientArea = path === "/client" || path.startsWith("/client/");
  const isSharedAccountArea = ["/profile", "/settings", "/subscription"].includes(path);
  const isPlatform = PLATFORM_ROLES.includes(user.role);
  const isCompany = COMPANY_ROLES.includes(user.role);

  if (user.role === "platform_owner") {
    const ownerArea = path === "/"
      || path === "/owner/dashboard"
      || path === "/owner/companies"
      || path.startsWith("/owner/companies/")
      || path === "/owner/clients"
      || path.startsWith("/owner/clients/")
      || path === "/owner/subscriptions";
    return ownerArea ? <Outlet /> : <Navigate to="/owner/dashboard" replace />;
  }

  if (user.role === "organization_owner") {
    const ownerArea = path === "/"
      || path.startsWith("/company/owner/")
      || ["/organization", "/enforcement", "/profile", "/settings", "/subscription", "/settings/customization-request"].includes(path);
    return ownerArea ? <Outlet /> : <Navigate to="/company/owner/dashboard" replace />;
  }

  if (user.role === "organization_admin") {
    const adminArea = path === "/"
      || path.startsWith("/company/admin/")
      || path === "/fleet"
      || path === "/staff/verify"
      || path === "/enforcement"
      || path === "/profile"
      || path === "/settings";
    return adminArea ? <Outlet /> : <Navigate to="/company/admin/dashboard" replace />;
  }

  if (user.role === "driver") {
    const driverArea = path === "/"
      || path.startsWith("/driver/")
      || ["/deliveries", "/driver/rest", "/enforcement", "/profile", "/settings"].includes(path)
      || path.startsWith("/shipments/");
    return driverArea ? <Outlet /> : <Navigate to="/driver/dashboard" replace />;
  }

  if (user.role === "client") {
    if (path === "/portal" || isClientArea || isSharedAccountArea || path === "/" || path === "/history") {
      return <Outlet />;
    }
    if (path === "/portals") return <Navigate to="/" replace />;
    return <Navigate to="/" replace />;
  }

  if (isPlatform || isCompany) {
    // Company accounts may enter company-owner, administrator and driver portal areas.
    // API-level role checks still control which operations they may perform.
    if (isClientArea) return <Navigate to="/organization" replace />;
    return <Outlet />;
  }

  return <Navigate to="/login" replace />;
}
