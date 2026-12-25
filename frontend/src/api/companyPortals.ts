import { apiUrl } from "./apiUrl";
import type { DemoTracking, LatLng, Place, Shipment, ShipmentStatus, Verdict } from "./types";

export interface PortalNotification {
  id: string;
  kind: string;
  title: string;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
  read_at: string | null;
}

export interface CompanyDashboard {
  counts: Record<string, number>;
  reports?: Record<string, number>;
  notifications: PortalNotification[];
}

export interface CompanyDelivery {
  id: string;
  status: ShipmentStatus;
  status_history: Array<{ status: string; at: string }>;
  created_at: string;
  route_id: string;
  route_name: string;
  route_version: number;
  origin: Place;
  destination: Place;
  route_polyline: LatLng[];
  demo_tracking?: DemoTracking | null;
  cargo_title: string;
  cargo_category: string | null;
  candidate: Record<string, unknown>;
  assigned_driver_id: string | null;
  assigned_driver_name: string | null;
  assigned_driver_user_id: string | null;
  assigned_admin_user_id: string | null;
  assigned_admin_name: string | null;
  fleet_container_id: string | null;
  assigned_by_user_id: string | null;
  assigned_by_name: string | null;
  assigned_at: string | null;
  company_name: string | null;
  client_names: string[];
  started_at: string | null;
  completed_at: string | null;
  delivery_proof: {
    id: string;
    status: string;
    submitted_at: string;
    reviewed_at: string | null;
    review_note: string | null;
  } | null;
}

export interface CompanyAdminProfile {
  id: string;
  name: string;
  email: string;
  phone: string;
  phone_verified: boolean;
  current_address: string | null;
  permanent_address: string | null;
  permanent_same_as_current: boolean;
  profile_complete: boolean;
}

export interface CompanyOwnerProfile {
  id: string;
  name: string;
  owner_email: string;
  owner_phone: string | null;
  approval_status: string;
  status: string;
  profile: {
    logo_data_url: string | null;
    headquarters_address: string | null;
    branch_office_address: string | null;
    branch_office_same_as_headquarters: boolean;
  };
  profile_complete: boolean;
}

export interface CompanyTeamMember {
  id: string;
  user_id?: string;
  name: string;
  email: string;
  phone: string | null;
  phone_verified: boolean;
  role?: string;
  approval_status?: string;
  license_number?: string | null;
  date_of_birth?: string | null;
  address?: string | null;
  verification_status?: string;
  organization_id: string;
  organization_name: string;
  current_address?: string | null;
  permanent_address?: string | null;
  permanent_same_as_current?: boolean;
  profile_complete: boolean;
  assigned_admin_user_id?: string | null;
  assigned_admin_name?: string | null;
  assigned_driver_count?: number;
  active_strikes?: number;
  blacklisted: boolean;
  blacklist_reason?: string | null;
  banned: boolean;
  ban_reason?: string | null;
  created_at: string;
  trucks?: Array<{
    id: string;
    registration_number: string;
    truck: Record<string, unknown>;
  }>;
}

export interface CompanyDriverReport {
  id: string;
  shipment_id: string;
  driver_id: string;
  driver_name: string | null;
  organization_id: string;
  reason: string | null;
  status: string;
  review_note: string | null;
  resolver_role: string | null;
  created_at: string;
  reviewed_at: string | null;
  client_challenge?: {
    id: string;
    explanation: string;
    status: string;
    review_note: string | null;
    created_at: string;
    reviewed_at: string | null;
  } | null;
}

export interface CompanyStrikeChallenge {
  id: string;
  strike_id: string;
  driver_id: string;
  driver_name: string | null;
  strike_reason: string;
  strike_active: boolean;
  explanation: string;
  status: string;
  effective_status: string;
  review_note: string | null;
  owner_decision: "accept" | "reject" | null;
  owner_review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
  owner_reviewed_at: string | null;
}

export interface CompanyStrike {
  id: string;
  driver_id: string;
  reason: string;
  active: boolean;
  challenge_expires_at: string | null;
  created_at: string;
  removal_reason: string | null;
}

export interface DriverStrikeDetail {
  id: string;
  driver_id: string;
  organization_id: string;
  report_id: string | null;
  reason: string;
  client_reason: string | null;
  active: boolean;
  created_at: string;
  challenge_expires_at: string | null;
  shipment: {
    id: string;
    status: string;
    route_name: string;
    cargo: string | null;
  } | null;
}

export interface DriverProfile {
  id: string;
  user_id: string;
  name: string;
  email: string;
  phone: string | null;
  phone_verified: boolean;
  license_number: string | null;
  date_of_birth: string | null;
  address: string | null;
  organization_id: string;
  organization_name: string;
  selected_admin_user_id: string | null;
  assigned_admin_user_id: string | null;
  assigned_admin_name: string | null;
  profile_complete: boolean;
  active_strikes: number;
  blacklisted: boolean;
  banned: boolean;
}

export interface AvailableCompanyAdmin {
  id: string;
  name: string;
  assigned_driver_count: number;
}

export interface DriverCargoCheck {
  rule_code: string;
  label: string;
  verdict: Verdict;
  value: unknown;
  threshold: unknown;
  unit: string | null;
  message: string;
}

export interface DriverCargoCandidate {
  id: string;
  title: string;
  category: string;
  weight_kg: number | null;
  rate_inr: number | null;
  pickup: Place;
  drop: Place;
  pickup_window_start: string | null;
  pickup_window_end: string | null;
  eligible: "pass" | "fail" | "unknown";
  checks: DriverCargoCheck[];
  source_type: string;
  total_excursion_km: number | null;
  extra_distance_km: number | null;
  extra_active_minutes: number | null;
}

export interface DriverCargoMatch {
  run_id: string;
  route_plan_shipment_id: string;
  truck_container_id: string;
  route: {
    id: string;
    name: string;
    version: number;
    verified: boolean;
    distance_km: number;
    polyline: Place[];
  };
  current_location: Place;
  location_source: "device" | "manual";
  current_route_fraction: number;
  current_cross_track_km: number;
  candidates: DriverCargoCandidate[];
  notices: string[];
}

export interface DriverCargoRequest {
  id: string;
  cargo_id: string;
  cargo_title: string;
  category: string;
  status: string;
  requested_at: string;
  reviewed_at: string | null;
  review_note: string | null;
}

export interface AdminCargoRequest extends DriverCargoRequest {
  driver_user_id: string;
  driver_name: string;
  weight_kg: number | null;
  pickup: Place;
  drop: Place;
  route_name: string | null;
  route_plan_shipment_id: string | null;
  match: DriverCargoCandidate | null;
}

async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(apiUrl(`/api${path}`), { ...init, headers });
  } catch {
    throw new Error("Cannot reach the server. Check that the backend is running.");
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json() as { detail?: string };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // Keep the HTTP status when the server does not return JSON.
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function getCompanyOwnerDashboard(token: string): Promise<CompanyDashboard> {
  return request("/company/owner/dashboard", token);
}

export function getCompanyAdminDashboard(token: string): Promise<CompanyDashboard> {
  return request("/company/admin/dashboard", token);
}

export function getCompanyAdminProfile(token: string): Promise<CompanyAdminProfile> {
  return request("/company/admin/profile", token);
}

export function getCompanyOwnerProfile(token: string): Promise<CompanyOwnerProfile> {
  return request("/company/owner/profile", token);
}

export function saveCompanyOwnerProfile(
  token: string,
  input: CompanyOwnerProfile["profile"],
): Promise<CompanyOwnerProfile> {
  return request("/company/owner/profile", token, { method: "PUT", body: JSON.stringify(input) });
}

export function saveCompanyAdminProfile(
  token: string,
  input: Pick<CompanyAdminProfile, "name" | "email" | "current_address" | "permanent_address" | "permanent_same_as_current">,
): Promise<CompanyAdminProfile> {
  return request("/company/admin/profile", token, { method: "PUT", body: JSON.stringify(input) });
}

export function listCompanyDeliveries(
  token: string,
  role: "owner" | "admin",
  phase: "live" | "completed" | "pending_cancelled",
  search = "",
  offset = 0,
): Promise<{ items: CompanyDelivery[]; total: number; limit: number; offset: number }> {
  const query = new URLSearchParams({ phase, search, limit: "50", offset: String(offset) });
  return request(`/company/${role}/deliveries?${query}`, token);
}

export function getCompanyDelivery(
  token: string,
  role: "owner" | "admin",
  shipmentId: string,
): Promise<CompanyDelivery> {
  return request(`/company/${role}/deliveries/${encodeURIComponent(shipmentId)}`, token);
}

export function listCompanyTeam(
  token: string,
  role: "owner" | "admin",
  kind: "admins" | "drivers",
  search = "",
  offset = 0,
): Promise<{ items: CompanyTeamMember[]; total: number; limit: number; offset: number }> {
  const query = new URLSearchParams({ search, limit: "50", offset: String(offset) });
  const path = role === "owner" ? `/company/owner/team/${kind}` : "/company/admin/drivers";
  return request(`${path}?${query}`, token);
}

export function getCompanyTeamMember(
  token: string,
  role: "owner" | "admin",
  kind: "admins" | "drivers",
  memberId: string,
): Promise<CompanyTeamMember> {
  const path = role === "owner"
    ? `/company/owner/team/${kind}/${encodeURIComponent(memberId)}`
    : `/company/admin/drivers/${encodeURIComponent(memberId)}`;
  return request(path, token);
}

export function changeCompanyMemberBlacklist(
  token: string,
  kind: "admins" | "drivers",
  memberId: string,
  blacklisted: boolean,
  reason: string,
): Promise<unknown> {
  const targetType = kind === "admins" ? "admin" : "driver";
  return request(`/blacklists/${targetType}/${encodeURIComponent(memberId)}`, token, {
    method: "POST",
    body: JSON.stringify({ action: blacklisted ? "blacklist" : "reinstate", reason }),
  });
}

export function permanentlyBanCompanyMember(
  token: string,
  kind: "admins" | "drivers",
  memberId: string,
  reason: string,
): Promise<unknown> {
  const targetType = kind === "admins" ? "admin" : "driver";
  return request(`/bans/${targetType}/${encodeURIComponent(memberId)}`, token, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function listCompanyDriverReports(token: string): Promise<CompanyDriverReport[]> {
  return request("/reports", token);
}

export function listCompanyStrikeChallenges(token: string): Promise<CompanyStrikeChallenge[]> {
  return request("/challenges", token);
}

export function getDriverStrike(token: string, strikeId: string): Promise<DriverStrikeDetail> {
  return request(`/strikes/${encodeURIComponent(strikeId)}`, token);
}

export function submitDriverStrikeChallenge(
  token: string,
  strikeId: string,
  notificationId: string,
  explanation: string,
): Promise<{ id: string; status: string }> {
  return request(`/strikes/${encodeURIComponent(strikeId)}/challenge`, token, {
    method: "POST",
    body: JSON.stringify({ notification_id: notificationId, explanation }),
  });
}

export function listCompanyStrikes(token: string): Promise<CompanyStrike[]> {
  return request("/strikes", token);
}

export function reviewCompanyDriverReport(
  token: string,
  reportId: string,
  decision: "accept" | "reject",
  note: string,
): Promise<{ id: string; status: string }> {
  return request(`/reports/${encodeURIComponent(reportId)}/review`, token, {
    method: "POST",
    body: JSON.stringify({ decision, note }),
  });
}

export function reviewOwnerDriverReport(
  token: string,
  reportId: string,
  decision: "strike" | "no_strike",
  note?: string,
): Promise<{ id: string; status: string }> {
  return request(`/company/owner/reports/${encodeURIComponent(reportId)}/review`, token, {
    method: "POST",
    body: JSON.stringify({ decision, note: note || null }),
  });
}

export function reviewCompanyStrikeChallenge(
  token: string,
  challengeId: string,
  decision: "accept" | "reject",
  note: string,
): Promise<{ id: string; status: string; strike_active: boolean }> {
  return request(`/challenges/${encodeURIComponent(challengeId)}/review`, token, {
    method: "POST",
    body: JSON.stringify({ decision, note }),
  });
}

export function reviewOwnerStrikeChallenge(
  token: string,
  challengeId: string,
  decision: "accept" | "reject",
  note?: string,
): Promise<{ id: string; admin_status: string; owner_decision: string; strike_active: boolean }> {
  return request(`/company/owner/challenges/${encodeURIComponent(challengeId)}/review`, token, {
    method: "POST",
    body: JSON.stringify({ decision, note: note || null }),
  });
}

export function submitClientReportChallenge(
  token: string,
  reportId: string,
  explanation: string,
): Promise<{ id: string; report_id: string; status: string }> {
  return request(`/reports/${encodeURIComponent(reportId)}/challenge`, token, {
    method: "POST",
    body: JSON.stringify({ explanation }),
  });
}

export function listAdminCargoRequests(token: string): Promise<AdminCargoRequest[]> {
  return request("/company/cargo-requests", token);
}

export function reviewAdminCargoRequest(
  token: string,
  requestId: string,
  decision: "approve" | "reject",
  note?: string,
): Promise<{ id: string; status: string; shipment_id: string | null }> {
  return request(`/company/cargo-requests/${encodeURIComponent(requestId)}/review`, token, {
    method: "POST",
    body: JSON.stringify({ decision, note: note || null }),
  });
}

export function getDriverProfile(token: string): Promise<DriverProfile> {
  return request("/driver/profile", token);
}

export function listAvailableCompanyAdmins(organizationId: string): Promise<AvailableCompanyAdmin[]> {
  return request(`/companies/${encodeURIComponent(organizationId)}/admins`, "");
}

export function updateDriverAdminSelection(token: string, adminUserId: string | null): Promise<DriverProfile> {
  return request("/driver/profile", token, {
    method: "PUT",
    body: JSON.stringify({ admin_user_id: adminUserId }),
  });
}

export function completeDriverProfile(token: string): Promise<DriverProfile> {
  return request("/driver/profile/complete", token, { method: "POST" });
}

export function findDriverCargo(
  token: string,
  input: {
    route_plan_shipment_id: string;
    truck_container_id: string;
    location: Place;
    location_source: "device" | "manual";
    off_route_enabled: boolean;
  },
): Promise<DriverCargoMatch> {
  return request("/matching/driver/find-cargo", token, { method: "POST", body: JSON.stringify(input) });
}

export function requestDriverCargo(token: string, cargoId: string, matchRunId: string): Promise<{ id: string; status: string }> {
  return request(`/driver/cargo/${encodeURIComponent(cargoId)}/request`, token, {
    method: "POST",
    body: JSON.stringify({ match_run_id: matchRunId }),
  });
}

export function listDriverCargoRequests(token: string): Promise<DriverCargoRequest[]> {
  return request("/driver/cargo-requests", token);
}

export function cancelDriverCargoRequest(token: string, requestId: string): Promise<{ id: string; status: string }> {
  return request(`/driver/cargo-requests/${encodeURIComponent(requestId)}/cancel`, token, { method: "POST" });
}

export function listDriverAssignments(token: string): Promise<Array<{ id: string; title: string; assignment_status: string }>> {
  return request("/driver/assignments", token);
}

export function listPortalNotifications(token: string): Promise<{ unread_count: number; items: PortalNotification[] }> {
  return request("/notifications", token);
}

export function markPortalNotificationRead(token: string, notificationId: string): Promise<void> {
  return request(`/notifications/${encodeURIComponent(notificationId)}/read`, token, { method: "POST" });
}

export function getOwnedShipment(token: string, shipmentId: string): Promise<Shipment> {
  return request(`/shipments/${encodeURIComponent(shipmentId)}`, token);
}

export function notificationRoute(notification: PortalNotification, role: "owner" | "admin" | "driver" | "client"): string | null {
  if (notification.kind === "subscription_price_changed") return "/subscription";
  const shipmentId = notification.payload.shipment_id;
  const reportId = notification.payload.report_id;
  const challengeId = notification.payload.challenge_id;
  if (role === "owner" && typeof shipmentId === "string" && notification.kind.includes("delivery")) {
    const status = notification.payload.status;
    const phase = status === "delivered" ? "completed"
      : status === "cancelled" || status === "pending" ? "pending_cancelled" : "live";
    return `/company/owner/deliveries/${phase}/${encodeURIComponent(shipmentId)}`;
  }
  if (role === "owner" && [
    "driver_report", "driver_report_reviewed", "client_report_challenge",
    "strike_challenge", "strike_challenge_admin_reviewed", "strike_challenge_owner_review",
  ].includes(notification.kind)) {
    if (typeof reportId === "string") return `/company/owner/reports?report_id=${encodeURIComponent(reportId)}`;
    if (typeof challengeId === "string") return `/company/owner/reports?challenge_id=${encodeURIComponent(challengeId)}`;
    return "/company/owner/reports";
  }
  if (role === "admin" && notification.kind === "cargo_request") return "/company/admin/cargo-requests";
  if (role === "admin" && ["driver_report", "strike_challenge", "strike_challenge_admin_reviewed"].includes(notification.kind)) {
    if (typeof reportId === "string") return `/company/admin/reports?report_id=${encodeURIComponent(reportId)}`;
    if (typeof challengeId === "string") return `/company/admin/reports?challenge_id=${encodeURIComponent(challengeId)}`;
    return "/company/admin/reports";
  }
  if (role === "driver" && notification.kind === "driver_strike" && typeof notification.payload.strike_id === "string") {
    return `/driver/strike-challenges/${encodeURIComponent(notification.payload.strike_id)}`;
  }
  if (role === "driver" && notification.kind.includes("strike")) return "/enforcement";
  if (role === "driver" && notification.kind === "cargo_request_decision") return "/driver/cargo-requests";
  return null;
}
