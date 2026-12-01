import type {
  AcceptRequest,
  AuthSession,
  CargoCsvImportResult,
  CompanyBranding,
  CompanyBrandingRequestInput,
  CompanyDetailChangeRequestInput,
  CompanyRequestReceipt,
  ClientShipment,
  ClientShipmentDetails,
  DemoSubscriptionSelection,
  FleetContainer,
  FleetContainerInput,
  FleetDriver,
  FleetDriverInput,
  ManualCargoInput,
  ManualListing,
  MatchRequest,
  MatchResponse,
  MfaEnrollment,
  MfaLoginChallenge,
  MfaStatus,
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
  PlanCode,
  RegistrationAccountType,
  RouteInfo,
  ShipmentAssignment,
  Shipment,
  Subscription,
  SubscriptionAccountType,
  SubscriptionPlanPrices,
  SubscriptionPriceChange,
  SubscriptionPriceUpdateResult,
  User,
} from "./types";
import { httpApi } from "./httpApi";
import { mockApi } from "./mock/mockApi";

/** Everything the interface needs from a server. The mock and HTTP versions both implement it. */
export interface Api {
  mode: "mock" | "http";
  registerStart(input: { name: string; email: string; phone: string; password: string; account_type?: RegistrationAccountType; organization_name?: string; headquarters_address?: string; organization_id?: string; admin_user_id?: string; aadhaar_number?: string; pan_number?: string; license_number?: string; identity_use_confirmed?: boolean }): Promise<OTPChallenge>;
  verifyRegistration(input: { challenge_id: string; otp: string }): Promise<AuthSession>;
  startPhoneChange(token: string, phone: string): Promise<OTPChallenge>;
  verifyPhoneChange(token: string, input: { challenge_id: string; otp: string }): Promise<User>;
  login(input: { identifier: string; password: string }): Promise<AuthSession | MfaLoginChallenge>;
  completeMfaLogin(input: { challenge_id: string; code: string }): Promise<AuthSession>;
  getMfaStatus(token: string): Promise<MfaStatus>;
  startMfaEnrollment(token: string): Promise<MfaEnrollment>;
  confirmMfaEnrollment(token: string, input: { code: string }): Promise<{ enabled: true; recovery_codes: string[] }>;
  disableMfa(token: string, input: { password: string; code: string }): Promise<{ enabled: false }>;
  getSubscription(token: string): Promise<Subscription>;
  saveDemoSubscription(token: string, input: DemoSubscriptionSelection): Promise<Subscription>;
  cancelDemoSubscription(token: string): Promise<Subscription>;
  getPlanPrices(token: string, accountType: SubscriptionAccountType): Promise<SubscriptionPlanPrices>;
  updatePlanPrice(token: string, accountType: SubscriptionAccountType, plan: PlanCode, monthlyPriceInr: number): Promise<SubscriptionPriceUpdateResult>;
  listPlanPriceChanges(token: string): Promise<SubscriptionPriceChange[]>;
  listAvailableCompanies(): Promise<{ id: string; name: string }[]>;
  listAvailableCompanyAdmins(organizationId: string): Promise<{ id: string; name: string; assigned_driver_count: number }[]>;
  getAdminProfile(token: string): Promise<User>;
  getOwnerDashboard(token: string): Promise<OwnerDashboard>;
  listOwnerCompanies(token: string, search?: string): Promise<OwnerCompany[]>;
  getOwnerCompany(token: string, id: string): Promise<OwnerCompanyProfile>;
  reviewOwnerCompany(token: string, id: string, decision: "approve" | "reject"): Promise<{ id: string; status: string }>;
  listOwnerCompanyAdmins(token: string, organizationId: string, search?: string): Promise<OwnerCompanyPerson[]>;
  getOwnerCompanyAdmin(token: string, organizationId: string, adminId: string): Promise<OwnerCompanyPerson>;
  listOwnerCompanyDrivers(token: string, organizationId: string, search?: string): Promise<OwnerDriverProfile[]>;
  getOwnerCompanyDriver(token: string, organizationId: string, driverId: string): Promise<OwnerDriverProfile>;
  listOwnerClients(token: string, search?: string): Promise<OwnerClient[]>;
  getOwnerClient(token: string, id: string): Promise<OwnerClientProfile>;
  listOwnerClientShipments(token: string, clientId: string, phase: "current" | "past", search?: string): Promise<OwnerClientShipment[]>;
  getOwnerClientShipment(token: string, clientId: string, shipmentId: string): Promise<OwnerClientShipmentDetails>;
  listClientShipments(token: string, phase: "current" | "past", search?: string): Promise<ClientShipment[]>;
  getClientShipment(token: string, shipmentId: string): Promise<ClientShipmentDetails>;
  reviewOwnerClient(token: string, id: string, decision: "approve" | "deny"): Promise<{ id: string; approval_status: string }>;
  reviewOwnerCompanyRequest(token: string, requestId: string, field: string, decision: "accept" | "deny", note?: string): Promise<OwnerCompanyRequestDecisionResult>;
  changeOwnerAccountBlacklist(token: string, targetType: OwnerAccountTarget, targetId: string, action: "blacklist" | "reinstate", reason?: string): Promise<{ target_type: string; target_id: string; blacklisted: boolean }>;
  banOwnerAccount(token: string, targetType: OwnerAccountTarget, targetId: string, reason: string): Promise<{ id: string; target_type: string; target_id: string; banned: boolean }>;
  submitCompanyBrandingRequest(token: string, input: CompanyBrandingRequestInput): Promise<CompanyRequestReceipt>;
  submitCompanyDetailChangeRequest(token: string, input: CompanyDetailChangeRequestInput): Promise<CompanyRequestReceipt>;
  getCompanyBranding(token: string): Promise<CompanyBranding>;
  listRoutes(): Promise<RouteInfo[]>;
  runMatching(token: string, request: MatchRequest): Promise<MatchResponse>;
  listManualCargo(token: string): Promise<ManualListing[]>;
  addManualCargo(token: string, input: ManualCargoInput): Promise<ManualListing>;
  importManualCargoCsv(token: string, file: File): Promise<CargoCsvImportResult>;
  deleteManualCargo(token: string, id: string): Promise<void>;
  acceptCandidate(token: string, request: AcceptRequest): Promise<Shipment>;
  listShipments(token: string): Promise<Shipment[]>;
  getShipment(token: string, id: string): Promise<Shipment>;
  listFleetDrivers(token: string): Promise<FleetDriver[]>;
  addFleetDriver(token: string, input: FleetDriverInput): Promise<FleetDriver>;
  deleteFleetDriver(token: string, id: string): Promise<void>;
  listFleetContainers(token: string): Promise<FleetContainer[]>;
  addFleetContainer(token: string, input: FleetContainerInput): Promise<FleetContainer>;
  updateFleetContainer(token: string, id: string, input: FleetContainerInput): Promise<FleetContainer>;
  deleteFleetContainer(token: string, id: string): Promise<void>;
  assignShipment(token: string, id: string, assignment: ShipmentAssignment): Promise<Shipment>;
  /** Moves a shipment to its next status. Simulated progress only: there is no GPS. */
  advanceShipment(token: string, id: string): Promise<Shipment>;
  cancelShipment(token: string, id: string): Promise<Shipment>;
  resetDemoData?(token: string): Promise<void>;
}

export const api: Api = import.meta.env.VITE_API_MODE === "mock" ? mockApi : httpApi;
