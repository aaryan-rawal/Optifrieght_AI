import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { RequireAuth } from "./auth/RequireAuth";
import { RequirePortalAccess } from "./auth/RequirePortalAccess";
import { AppShell } from "./components/AppShell";
import { RequirePermission } from "./auth/RequirePermission";
import { RequireRole } from "./auth/RequireRole";
import { useAuth } from "./auth/AuthProvider";
import { LoadingPage } from "./components/LoadingPage";

const ComparePage = lazy(() => import("./pages/ComparePage").then((module) => ({ default: module.ComparePage })));
const HistoryPage = lazy(() => import("./pages/HistoryPage").then((module) => ({ default: module.HistoryPage })));
const LoginPage = lazy(() => import("./pages/LoginPage").then((module) => ({ default: module.LoginPage })));
const MatchDetailPage = lazy(() => import("./pages/MatchDetailPage").then((module) => ({ default: module.MatchDetailPage })));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage").then((module) => ({ default: module.NotFoundPage })));
const ProfilePage = lazy(() => import("./pages/ProfilePage").then((module) => ({ default: module.ProfilePage })));
const RegisterPage = lazy(() => import("./pages/RegisterPage").then((module) => ({ default: module.RegisterPage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then((module) => ({ default: module.SettingsPage })));
const WebsiteCustomizationPage = lazy(() => import("./pages/WebsiteCustomizationPage").then((module) => ({ default: module.WebsiteCustomizationPage })));
const ShipmentPage = lazy(() => import("./pages/ShipmentPage").then((module) => ({ default: module.ShipmentPage })));
const TripSheetPage = lazy(() => import("./pages/TripSheetPage").then((module) => ({ default: module.TripSheetPage })));
const WorkspacePage = lazy(() => import("./pages/WorkspacePage").then((module) => ({ default: module.WorkspacePage })));
const ClientJobsPage = lazy(() => import("./pages/ClientJobsPage").then((module) => ({ default: module.ClientJobsPage })));
const OrganizationPage = lazy(() => import("./pages/OrganizationPage").then((module) => ({ default: module.OrganizationPage })));
const DeliveryProofPage = lazy(() => import("./pages/DeliveryProofPage").then((module) => ({ default: module.DeliveryProofPage })));
const StaffVerificationPage = lazy(() => import("./pages/StaffVerificationPage").then((module) => ({ default: module.StaffVerificationPage })));
const PortalHome = lazy(() => import("./pages/PortalHome").then((module) => ({ default: module.PortalHome })));
const CustomizationRequestPage = lazy(() => import("./pages/CustomizationRequestPage").then((module) => ({ default: module.CustomizationRequestPage })));
const CustomizationAdminPage = lazy(() => import("./pages/CustomizationAdminPage").then((module) => ({ default: module.CustomizationAdminPage })));
const SubscriptionPage = lazy(() => import("./pages/SubscriptionPage").then((module) => ({ default: module.SubscriptionPage })));
const FleetPage = lazy(() => import("./pages/FleetPage").then((module) => ({ default: module.FleetPage })));
const AdminProfilePage = lazy(() => import("./pages/AdminProfilePage").then((module) => ({ default: module.AdminProfilePage })));
const DriverRestPage = lazy(() => import("./pages/DriverRestPage").then((module) => ({ default: module.DriverRestPage })));
const PortalsPage = lazy(() => import("./pages/PortalsPage").then((module) => ({ default: module.PortalsPage })));
const LandingPage = lazy(() => import("./pages/LandingPage").then((module) => ({ default: module.LandingPage })));
const EnforcementPage = lazy(() => import("./pages/EnforcementPage").then((module) => ({ default: module.EnforcementPage })));
const OwnerDashboardPage = lazy(() => import("./pages/OwnerDashboardPage").then((module) => ({ default: module.OwnerDashboardPage })));
const OwnerCompaniesPage = lazy(() => import("./pages/OwnerCompaniesPage").then((module) => ({ default: module.OwnerCompaniesPage })));
const OwnerClientsPage = lazy(() => import("./pages/OwnerClientsPage").then((module) => ({ default: module.OwnerClientsPage })));
const OwnerDestinationPage = lazy(() => import("./pages/OwnerDestinationPage").then((module) => ({ default: module.OwnerDestinationPage })));
const OwnerPlanPricesPage = lazy(() => import("./pages/OwnerPlanPricesPage").then((module) => ({ default: module.OwnerPlanPricesPage })));
const OwnerCompanyProfilePage = lazy(() => import("./pages/OwnerCompanyProfilePage").then((module) => ({ default: module.OwnerCompanyProfilePage })));
const OwnerCompanyPeoplePage = lazy(() => import("./pages/OwnerCompanyPeoplePage").then((module) => ({ default: module.OwnerCompanyPeoplePage })));
const OwnerCompanyPersonPage = lazy(() => import("./pages/OwnerCompanyPersonPage").then((module) => ({ default: module.OwnerCompanyPersonPage })));
const OwnerClientProfilePage = lazy(() => import("./pages/OwnerClientProfilePage").then((module) => ({ default: module.OwnerClientProfilePage })));
const OwnerClientShipmentPage = lazy(() => import("./pages/OwnerClientShipmentPage").then((module) => ({ default: module.OwnerClientShipmentPage })));
const CompanyOwnerDashboardPage = lazy(() => import("./pages/CompanyOwnerDashboardPage").then((module) => ({ default: module.CompanyOwnerDashboardPage })));
const CompanyAdminDashboardPage = lazy(() => import("./pages/CompanyAdminDashboardPage").then((module) => ({ default: module.CompanyAdminDashboardPage })));
const CompanyDeliveriesPage = lazy(() => import("./pages/CompanyDeliveriesPage").then((module) => ({ default: module.CompanyDeliveriesPage })));
const CompanyDeliveryDetailPage = lazy(() => import("./pages/CompanyDeliveryDetailPage").then((module) => ({ default: module.CompanyDeliveryDetailPage })));
const CompanyOwnerProfilePage = lazy(() => import("./pages/CompanyOwnerProfilePage").then((module) => ({ default: module.CompanyOwnerProfilePage })));
const CompanyTeamPage = lazy(() => import("./pages/CompanyTeamPage").then((module) => ({ default: module.CompanyTeamPage })));
const CompanyTeamMemberPage = lazy(() => import("./pages/CompanyTeamMemberPage").then((module) => ({ default: module.CompanyTeamMemberPage })));
const CompanyReportsPage = lazy(() => import("./pages/CompanyReportsPage").then((module) => ({ default: module.CompanyReportsPage })));
const ClientReportsPage = lazy(() => import("./pages/ClientReportsPage").then((module) => ({ default: module.ClientReportsPage })));
const ClientDashboardPage = lazy(() => import("./pages/ClientDashboardPage").then((module) => ({ default: module.ClientDashboardPage })));
const ClientShipmentsPage = lazy(() => import("./pages/ClientShipmentsPage").then((module) => ({ default: module.ClientShipmentsPage })));
const ClientShipmentDetailPage = lazy(() => import("./pages/ClientShipmentsPage").then((module) => ({ default: module.ClientShipmentDetailPage })));
const AdminCargoRequestsPage = lazy(() => import("./pages/AdminCargoRequestsPage").then((module) => ({ default: module.AdminCargoRequestsPage })));
const DriverDashboardPage = lazy(() => import("./pages/DriverDashboardPage").then((module) => ({ default: module.DriverDashboardPage })));
const DriverFindCargoPage = lazy(() => import("./pages/DriverFindCargoPage").then((module) => ({ default: module.DriverFindCargoPage })));
const DriverAssignmentsPage = lazy(() => import("./pages/DriverAssignmentsPage").then((module) => ({ default: module.DriverAssignmentsPage })));
const DriverCargoRequestsPage = lazy(() => import("./pages/DriverCargoRequestsPage").then((module) => ({ default: module.DriverCargoRequestsPage })));
const DriverStrikeChallengePage = lazy(() => import("./pages/DriverStrikeChallengePage").then((module) => ({ default: module.DriverStrikeChallengePage })));

function OrganizationPortalRoute() {
  const { user } = useAuth();
  return user?.role === "organization_owner"
    ? <Navigate to="/company/owner/profile" replace />
    : <OrganizationPage />;
}

function HomeRoute() {
  const { user } = useAuth();
  return user ? <Navigate to="/portal" replace /> : <LandingPage />;
}

export default function App() {
  return (
    <Suspense fallback={<LoadingPage />}>
      <Routes>
      <Route path="/" element={<HomeRoute />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/landing" element={<LandingPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route element={<RequirePortalAccess />}>
          <Route path="portal" element={<PortalHome />} />
          <Route path="owner/dashboard" element={<OwnerDashboardPage />} />
          <Route path="owner/companies" element={<OwnerCompaniesPage />} />
          <Route path="owner/clients" element={<OwnerClientsPage />} />
          <Route path="owner/companies/:id/admins/:personId" element={<OwnerCompanyPersonPage />} />
          <Route path="owner/companies/:id/drivers/:personId" element={<OwnerCompanyPersonPage />} />
          <Route path="owner/companies/:id/admins" element={<OwnerCompanyPeoplePage kind="admins" />} />
          <Route path="owner/companies/:id/drivers" element={<OwnerCompanyPeoplePage kind="drivers" />} />
          <Route path="owner/companies/:id" element={<OwnerCompanyProfilePage />} />
          <Route path="owner/clients/:id/shipments/:shipmentId" element={<OwnerClientShipmentPage />} />
          <Route path="owner/clients/:id" element={<OwnerClientProfilePage />} />
          <Route element={<RequireRole roles={["platform_owner"]} />}>
            <Route path="owner/subscriptions" element={<OwnerPlanPricesPage />} />
          </Route>
          <Route element={<RequireRole roles={["organization_owner"]} />}>
            <Route path="company/owner/dashboard" element={<CompanyOwnerDashboardPage />} />
            <Route path="company/owner/profile" element={<CompanyOwnerProfilePage />} />
            <Route path="company/owner/team/admins" element={<CompanyTeamPage role="owner" kind="admins" />} />
            <Route path="company/owner/team/admins/:memberId" element={<CompanyTeamMemberPage role="owner" kind="admins" />} />
            <Route path="company/owner/team/drivers" element={<CompanyTeamPage role="owner" kind="drivers" />} />
            <Route path="company/owner/team/drivers/:memberId" element={<CompanyTeamMemberPage role="owner" kind="drivers" />} />
            <Route path="company/owner/reports" element={<CompanyReportsPage role="owner" />} />
            <Route path="company/owner/deliveries/live" element={<CompanyDeliveriesPage role="owner" phase="live" />} />
            <Route path="company/owner/deliveries/completed" element={<CompanyDeliveriesPage role="owner" phase="completed" />} />
            <Route path="company/owner/deliveries/pending_cancelled" element={<CompanyDeliveriesPage role="owner" phase="pending_cancelled" />} />
            <Route path="company/owner/deliveries/:phase/:shipmentId" element={<CompanyDeliveryDetailPage role="owner" />} />
            <Route path="company/owner/deliveries/current" element={<Navigate to="/company/owner/deliveries/live" replace />} />
            <Route path="company/owner/deliveries/past" element={<Navigate to="/company/owner/deliveries/completed" replace />} />
          </Route>
          <Route element={<RequireRole roles={["client"]} />}>
            <Route path="client/dashboard" element={<ClientDashboardPage />} />
            <Route path="client/live" element={<ClientShipmentsPage phase="current" />} />
            <Route path="client/past" element={<ClientShipmentsPage phase="past" />} />
            <Route path="client/shipments/:shipmentId" element={<ClientShipmentDetailPage />} />
            <Route path="client/reports" element={<ClientReportsPage />} />
          </Route>
          <Route element={<RequireRole roles={["organization_admin"]} />}>
            <Route path="company/admin/dashboard" element={<CompanyAdminDashboardPage />} />
            <Route path="company/admin/cargo-requests" element={<AdminCargoRequestsPage />} />
            <Route path="company/admin/drivers" element={<CompanyTeamPage role="admin" kind="drivers" />} />
            <Route path="company/admin/drivers/:memberId" element={<CompanyTeamMemberPage role="admin" kind="drivers" />} />
            <Route path="company/admin/reports" element={<CompanyReportsPage role="admin" />} />
            <Route path="company/admin/deliveries/live" element={<CompanyDeliveriesPage role="admin" phase="live" />} />
            <Route path="company/admin/deliveries/completed" element={<CompanyDeliveriesPage role="admin" phase="completed" />} />
            <Route path="company/admin/deliveries/pending_cancelled" element={<CompanyDeliveriesPage role="admin" phase="pending_cancelled" />} />
            <Route path="company/admin/deliveries/:phase/:shipmentId" element={<CompanyDeliveryDetailPage role="admin" />} />
            <Route path="company/admin/deliveries/current" element={<Navigate to="/company/admin/deliveries/live" replace />} />
            <Route path="company/admin/deliveries/past" element={<Navigate to="/company/admin/deliveries/completed" replace />} />
          </Route>
          <Route element={<RequireRole roles={["driver"]} />}>
            <Route path="driver/dashboard" element={<DriverDashboardPage />} />
            <Route path="driver/find-cargo" element={<DriverFindCargoPage />} />
            <Route path="driver/assignments" element={<DriverAssignmentsPage />} />
            <Route path="driver/cargo-requests" element={<DriverCargoRequestsPage />} />
            <Route path="driver/strike-challenges/:strikeId" element={<DriverStrikeChallengePage />} />
          </Route>
          <Route path="portals" element={<PortalsPage />} />
          <Route path="workspace" element={<WorkspacePage />} />
          <Route element={<RequirePermission permission="jobs:create" />}>
            <Route path="client" element={<ClientJobsPage />} />
            <Route path="client/portal" element={<ClientJobsPage />} />
            <Route path="client/jobs" element={<ClientJobsPage />} />
          </Route>
          <Route element={<RequirePermission permission="organization:manage" />}>
            <Route path="organization" element={<OrganizationPortalRoute />} />
          </Route>
          <Route element={<RequirePermission permission="fleet:manage" />}>
            <Route path="fleet" element={<FleetPage />} />
          </Route>
          <Route element={<RequirePermission permission="portal:driver" />}>
            <Route path="deliveries" element={<DeliveryProofPage />} />
            <Route path="driver/rest" element={<DriverRestPage />} />
          </Route>
          <Route element={<RequirePermission permission="deliveries:verify" />}>
            <Route path="staff/verify" element={<StaffVerificationPage />} />
          </Route>
          <Route path="match/:id" element={<MatchDetailPage />} />
          <Route path="compare" element={<ComparePage />} />
          <Route path="shipments/:id" element={<ShipmentPage />} />
          <Route path="shipments/:id/sheet" element={<TripSheetPage />} />
          <Route path="history" element={<HistoryPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route element={<RequirePermission permission="branding:platform" />}>
            <Route path="settings/website" element={<WebsiteCustomizationPage />} />
          </Route>
          <Route path="settings/customization-request" element={<CustomizationRequestPage />} />
          <Route path="subscription" element={<SubscriptionPage />} />
          <Route element={<RequirePermission permission="branding:platform" />}>
            <Route path="admin/customization" element={<CustomizationAdminPage />} />
          </Route>
          <Route element={<RequirePermission permission="branding:platform" />}>
            <Route path="admin/profile" element={<AdminProfilePage />} />
          </Route>
          <Route path="profile" element={<ProfilePage />} />
          <Route path="enforcement" element={<EnforcementPage />} />
          </Route>
        </Route>
      </Route>
      <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
}
