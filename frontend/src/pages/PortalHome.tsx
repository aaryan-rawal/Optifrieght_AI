import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { listPortalNotifications, notificationRoute, type PortalNotification } from "../api/companyPortals";
import { api } from "../api/client";
import { hasPermission } from "../auth/permissions";
import { roleLabel } from "../auth/roleLabels";
import { useAuth } from "../auth/AuthProvider";
import { ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { usePageTitle } from "../hooks/usePageTitle";

type PortalAction = {
  title: string;
  description: string;
  to: string;
};

function ActionCard({ title, description, to }: PortalAction) {
  return (
    <Card title={title}>
      <p className="muted small">{description}</p>
      <ButtonLink to={to} variant="ink">Open</ButtonLink>
    </Card>
  );
}

export function PortalHome() {
  usePageTitle("Portal");
  const { user, token } = useAuth();
  const [notifications, setNotifications] = useState<PortalNotification[]>([]);
  const [notificationError, setNotificationError] = useState("");
  const [notificationsLoading, setNotificationsLoading] = useState(false);

  useEffect(() => {
    if (user?.role !== "client" || !token || api.mode !== "http") return;
    let active = true;
    setNotificationError("");
    setNotificationsLoading(true);
    void listPortalNotifications(token)
      .then((result) => { if (active) setNotifications(result.items); })
      .catch((cause: unknown) => {
        if (active) setNotificationError(cause instanceof Error ? cause.message : "Notifications could not be loaded.");
      })
      .finally(() => { if (active) setNotificationsLoading(false); });
    return () => { active = false; };
  }, [token, user?.role]);

  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "platform_owner") return <Navigate to="/owner/dashboard" replace />;
  if (user.role === "organization_owner") return <Navigate to="/company/owner/dashboard" replace />;
  if (user.role === "organization_admin") return <Navigate to="/company/admin/dashboard" replace />;
  if (user.role === "driver") return <Navigate to="/driver/dashboard" replace />;

  let title = "";
  let description = "";
  let actions: PortalAction[] = [];

  if (["platform_owner", "platform_admin", "admin"].includes(user.role)) {
    title = "Owner Portal";
    description = "Review company onboarding, monitor platform activity, and manage platform-wide controls.";
    actions = [
      { title: "Company approvals and audit", description: "Review company applications and inspect the platform audit trail.", to: "/portals" },
      { title: "Profiles and enforcement", description: "Manage blacklists and permanent bans, and review reports and strike history.", to: "/enforcement" },
      ...(hasPermission(user, "branding:platform")
        ? [{ title: "Platform appearance", description: "Manage approved site-wide branding and customization requests.", to: "/admin/customization" }]
        : []),
    ];
  } else if (user.role === "cargo_owner") {
    title = "Company Portal";
    description = `Manage ${user.organization_name || "your company"} and its freight operations.`;
    actions = [
      { title: "Company profile", description: "Review organization information and approval status.", to: "/organization" },
      ...(hasPermission(user, "fleet:manage")
        ? [{ title: "Fleet and drivers", description: "Maintain fleet vehicles, assigned drivers, and operational details.", to: "/fleet" }]
        : []),
      ...(hasPermission(user, "jobs:accept")
        ? [{ title: "Find backhaul cargo", description: "Check compatible cargo against a fixed route before accepting a shipment.", to: "/workspace" }]
        : []),
      { title: "Operations and notifications", description: "Review company requests and organization notifications.", to: "/portals" },
      { title: "Profiles and enforcement", description: "View company profiles and manage authorized blacklists, bans, reports, and strikes.", to: "/enforcement" },
    ];
  } else if (user.role === "client") {
    title = "Client Portal";
    description = "Publish cargo, manage your listings, and follow accepted shipments.";
    actions = [
      { title: "Cargo listings", description: "Create, update, and remove cargo listings owned by your account.", to: "/client/jobs" },
      { title: "Shipment history", description: "Track accepted jobs and review shipment status.", to: "/history" },
      { title: "Reports and accepted-company profiles", description: "Report drivers on your assigned shipments and view eligible company and driver profiles.", to: "/enforcement" },
    ];
  } else if (["organization_manager", "organization_staff"].includes(user.role)) {
    title = "Company Admin Portal";
    description = `Coordinate staff and delivery operations for ${user.organization_name || "your company"}.`;
    actions = [
      { title: "Driver requests and notifications", description: "Review requests submitted by drivers in your organization.", to: "/portals" },
      { title: "Driver safety and profiles", description: "Review driver reports and strike challenges, and manage authorized blacklist or ban actions.", to: "/enforcement" },
      ...(hasPermission(user, "deliveries:verify")
        ? [{ title: "Delivery-proof review", description: "Verify or reject private delivery evidence for company shipments.", to: "/staff/verify" }]
        : []),
      ...(hasPermission(user, "fleet:manage")
        ? [{ title: "Fleet and drivers", description: "Manage company vehicles and driver profiles.", to: "/fleet" }]
        : []),
      ...(hasPermission(user, "organization:manage")
        ? [{ title: "Organization profile", description: "Maintain company details and operational settings.", to: "/organization" }]
        : []),
    ];
  } else {
    return <Navigate to="/login" replace />;
  }

  return (
    <div className="page stack-lg portal-home">
      <header className="page-head portal-home__head">
        <div>
          <span className="eyebrow">{roleLabel(user.role)}</span>
          <h1>{title}</h1>
          <p className="muted">{description}</p>
        </div>
        <div className="portal-home__account">
          <span className="small muted">Signed in as</span>
          <strong>{user.name}</strong>
        </div>
      </header>
      <section className="portal-home__grid" aria-label={`${title} workflows`}>
        {actions.map((action) => <ActionCard key={action.to} {...action} />)}
      </section>
      {user.role === "client" && <Card title="Recent notifications">
        {api.mode !== "http" && <p className="banner banner--demo">Persisted notifications require the authenticated backend.</p>}
        {notificationError && <p className="banner banner--warn" role="alert">{notificationError}</p>}
        {notificationsLoading && <p className="empty" role="status">Loading notifications…</p>}
        {!notificationsLoading && !notificationError && api.mode === "http" && notifications.length === 0
          && <p className="empty">No client notifications.</p>}
        {notifications.length > 0 && <div className="portal-operations__list">
          {notifications.map((item) => {
            const destination = notificationRoute(item, "client");
            return <article className="portal-operations__item" key={item.id}>
              <div className="portal-operations__item-head"><strong>{item.title}</strong>
                <span className="badge">{item.read_at ? "Read" : "Unread"}</span></div>
              <p>{item.message}</p>
              <p className="small muted">{new Date(item.created_at).toLocaleString()}</p>
              {destination && <ButtonLink to={destination}>View subscription</ButtonLink>}
            </article>;
          })}
        </div>}
      </Card>}
    </div>
  );
}
