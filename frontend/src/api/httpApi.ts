import type { Api } from "./client";
import { apiUrl } from "./apiUrl";
import {
  ApiError,
  type AcceptRequest,
  type AuthSession,
  type CompanyBranding,
  type CompanyBrandingRequestInput,
  type CompanyDetailChangeRequestInput,
  type CompanyRequestReceipt,
  ClientShipment,
  ClientShipmentDetails,
  CargoCsvImportResult,
  DemoSubscriptionSelection,
  type FleetContainer,
  type FleetContainerInput,
  type FleetDriver,
  type FleetDriverInput,
  type ManualCargoInput,
  type ManualListing,
  type MatchRequest,
  type MatchResponse,
  type MfaEnrollment,
  type MfaLoginChallenge,
  type MfaStatus,
  OwnerClient,
  OwnerClientProfile,
  OwnerClientShipment,
  OwnerClientShipmentDetails,
  OwnerCompany,
  OwnerCompanyPerson,
  OwnerCompanyProfile,
  OwnerCompanyRequestDecisionResult,
  OwnerDashboard,
  OwnerDriverProfile,
  OwnerAccountTarget,
  OTPChallenge,
  type RouteInfo,
  type ShipmentAssignment,
  type Shipment,
  type SubscriptionAccountType,
  type SubscriptionPlanPrices,
  type SubscriptionPriceChange,
  type SubscriptionPriceUpdateResult,
  Subscription,
  type User,
} from "./types";

// HTTP adapter for the FastAPI backend under /api. Keep request/response contracts aligned with backend schemas.

async function call<T>(path: string, init: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(init.headers);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(apiUrl(`/api${path}`), { ...init, headers });
  } catch {
    throw new ApiError("Cannot reach the server. Check that the backend is running.", 0);
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* keep the default message */
    }
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });
const put = (body: unknown): RequestInit => ({ method: "PUT", body: JSON.stringify(body) });

export const httpApi: Api = {
  mode: "http",
  registerStart: (input) => call<OTPChallenge>("/auth/register/start", post(input)),
  verifyRegistration: (input) => call<AuthSession>("/auth/register/verify", post(input)),
  startPhoneChange: (token, phone) =>
    call<OTPChallenge>("/auth/phone/change/start", post({ phone }), token),
  verifyPhoneChange: (token, input) =>
    call<User>("/auth/phone/change/verify", post(input), token),
  login: (input) => call<AuthSession | MfaLoginChallenge>("/auth/login", post(input)),
  completeMfaLogin: (input) => call<AuthSession>("/auth/mfa/login/complete", post(input)),
  getMfaStatus: (token) => call<MfaStatus>("/auth/mfa", {}, token),
  startMfaEnrollment: (token) => call<MfaEnrollment>("/auth/mfa/enrollment/start", post({}), token),
  confirmMfaEnrollment: (token, input) =>
    call<{ enabled: true; recovery_codes: string[] }>("/auth/mfa/enrollment/confirm", post(input), token),
  disableMfa: (token, input) =>
    call<{ enabled: false }>("/auth/mfa/disable", post(input), token),
  getSubscription: (token) => call<Subscription>("/billing/subscription", {}, token),
  saveDemoSubscription: (token, input) =>
    call<Subscription>("/billing/subscription", post(input), token),
  cancelDemoSubscription: (token) =>
    call<Subscription>("/billing/subscription/cancel", { method: "POST" }, token),
  getPlanPrices: (token, accountType) =>
    call<SubscriptionPlanPrices>(`/billing/plan-prices?account_type=${accountType}`, {}, token),
  updatePlanPrice: (token, accountType, plan, monthlyPriceInr) =>
    call<SubscriptionPriceUpdateResult>(
      `/billing/plan-prices/${accountType}/${plan}`,
      put({ monthly_price_inr: monthlyPriceInr }),
      token,
    ),
  listPlanPriceChanges: (token) => call<SubscriptionPriceChange[]>("/billing/plan-price-changes", {}, token),
  listAvailableCompanies: () => call<{ id: string; name: string }[]>("/companies/available"),
  listAvailableCompanyAdmins: (organizationId) =>
    call<{ id: string; name: string; assigned_driver_count: number }[]>(`/companies/${organizationId}/admins`),
  getAdminProfile: (token) => call<User>("/admin/profile", {}, token),
  getOwnerDashboard: (token) => call<OwnerDashboard>("/platform/dashboard", {}, token),
  listOwnerCompanies: (token, search = "") =>
    call<OwnerCompany[]>(`/companies${search ? `?search=${encodeURIComponent(search)}` : ""}`, {}, token),
  getOwnerCompany: (token, id) => call<OwnerCompanyProfile>(`/platform/companies/${id}`, {}, token),
  reviewOwnerCompany: (token, id, decision) =>
    call<{ id: string; status: string }>(`/platform/companies/${id}/review`, put({ decision }), token),
  listOwnerCompanyAdmins: (token, organizationId, search = "") =>
    call<OwnerCompanyPerson[]>(
      `/platform/companies/${organizationId}/admins${search ? `?search=${encodeURIComponent(search)}` : ""}`,
      {},
      token,
    ),
  getOwnerCompanyAdmin: (token, organizationId, adminId) =>
    call<OwnerCompanyPerson>(`/platform/companies/${organizationId}/admins/${adminId}`, {}, token),
  listOwnerCompanyDrivers: (token, organizationId, search = "") =>
    call<OwnerDriverProfile[]>(
      `/platform/companies/${organizationId}/drivers${search ? `?search=${encodeURIComponent(search)}` : ""}`,
      {},
      token,
    ),
  getOwnerCompanyDriver: (token, organizationId, driverId) =>
    call<OwnerDriverProfile>(`/platform/companies/${organizationId}/drivers/${driverId}`, {}, token),
  listOwnerClients: (token, search = "") =>
    call<OwnerClient[]>(`/platform/clients${search ? `?search=${encodeURIComponent(search)}` : ""}`, {}, token),
  getOwnerClient: (token, id) => call<OwnerClientProfile>(`/platform/clients/${id}`, {}, token),
  listOwnerClientShipments: (token, clientId, phase, search = "") => {
    const query = new URLSearchParams({ phase });
    if (search) query.set("search", search);
    return call<OwnerClientShipment[]>(`/platform/clients/${clientId}/shipments?${query}`, {}, token);
  },
  getOwnerClientShipment: (token, clientId, shipmentId) =>
    call<OwnerClientShipmentDetails>(`/platform/clients/${clientId}/shipments/${shipmentId}`, {}, token),
  listClientShipments: (token, phase, search = "") => {
    const query = new URLSearchParams({ phase });
    if (search) query.set("search", search);
    return call<ClientShipment[]>(`/client/shipments?${query}`, {}, token);
  },
  getClientShipment: (token, shipmentId) =>
    call<ClientShipmentDetails>(`/client/shipments/${shipmentId}`, {}, token),
  reviewOwnerClient: (token, id, decision) =>
    call<{ id: string; approval_status: string }>(`/platform/clients/${id}/review`, put({ decision }), token),
  reviewOwnerCompanyRequest: (token, requestId, field, decision, note) =>
    call<OwnerCompanyRequestDecisionResult>(
      `/platform/company-requests/${requestId}/decision`,
      put({ field, decision, note }),
      token,
    ),
  changeOwnerAccountBlacklist: (token, targetType: OwnerAccountTarget, targetId, action, reason) =>
    call<{ target_type: string; target_id: string; blacklisted: boolean }>(
      `/blacklists/${targetType}/${targetId}`,
      post({ action, reason }),
      token,
    ),
  banOwnerAccount: (token, targetType: OwnerAccountTarget, targetId, reason) =>
    call<{ id: string; target_type: string; target_id: string; banned: boolean }>(
      `/bans/${targetType}/${targetId}`,
      post({ reason }),
      token,
    ),
  submitCompanyBrandingRequest: (token, input) =>
    call<CompanyRequestReceipt>("/company/requests/branding", post(input), token),
  submitCompanyDetailChangeRequest: (token, input) =>
    call<CompanyRequestReceipt>("/company/requests/details", post(input), token),
  getCompanyBranding: (token) => call<CompanyBranding>("/company/branding", {}, token),
  listRoutes: () => call<RouteInfo[]>("/routes"),
  runMatching: (token, request: MatchRequest) => call<MatchResponse>("/matching/run", post(request), token),
  listManualCargo: (token) => call<ManualListing[]>("/cargo/manual", {}, token),
  addManualCargo: (token, input: ManualCargoInput) => call<ManualListing>("/cargo/manual", post(input), token),
  importManualCargoCsv: (token, file) => {
    const body = new FormData();
    body.append("file", file);
    return call<CargoCsvImportResult>("/cargo/import/csv", { method: "POST", body }, token);
  },
  deleteManualCargo: (token, id) => call<void>(`/cargo/manual/${id}`, { method: "DELETE" }, token),
  acceptCandidate: (token, request: AcceptRequest) => call<Shipment>("/shipments", post(request), token),
  listShipments: (token) => call<Shipment[]>("/shipments", {}, token),
  getShipment: (token, id) => call<Shipment>(`/shipments/${id}`, {}, token),
  listFleetDrivers: (token) => call<FleetDriver[]>("/fleet/drivers", {}, token),
  addFleetDriver: (token, input) => call<FleetDriver>("/fleet/drivers", post(input), token),
  deleteFleetDriver: (token, id) => call<void>(`/fleet/drivers/${id}`, { method: "DELETE" }, token),
  listFleetContainers: (token) => call<FleetContainer[]>("/fleet/containers", {}, token),
  addFleetContainer: (token, input) => call<FleetContainer>("/fleet/containers", post(input), token),
  updateFleetContainer: (token, id, input) => call<FleetContainer>(`/fleet/containers/${id}`, { ...post(input), method: "PUT" }, token),
  deleteFleetContainer: (token, id) => call<void>(`/fleet/containers/${id}`, { method: "DELETE" }, token),
  assignShipment: (token, id, assignment) => call<Shipment>(`/shipments/${id}/assignment`, post(assignment), token),
  advanceShipment: (token, id) => call<Shipment>(`/shipments/${id}/advance`, { method: "POST" }, token),
  cancelShipment: (token, id) => call<Shipment>(`/shipments/${id}/cancel`, { method: "POST" }, token),
};
