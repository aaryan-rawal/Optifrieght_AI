// Types for the API contract. They mirror docs/DATA_MODEL.md.
// Unknown values are null, never 0.

export type Verdict = "pass" | "fail" | "unknown";
export type ClaimTag = "fact" | "calculation" | "estimate" | "recommendation" | "ml_estimate";
export type SourceType = "synthetic" | "manual" | "csv_import" | "public_api";
export type RouteClass = "on_route" | "off_route";
export type ListingStatus = "open" | "cancelled" | "expired" | "unavailable";
export type RegistrationAccountType = "client" | "organization_owner" | "organization_admin" | "driver";
export type UserRole =
  | RegistrationAccountType
  | "cargo_owner"
  | "organization_staff"
  | "organization_manager"
  | "organization_admin"
  | "organization_owner"
  | "platform_owner"
  | "platform_admin"
  | "admin";
export type ShipmentStatus =
  | "accepted"
  | "heading_to_pickup"
  | "loaded"
  | "in_transit"
  | "delivered"
  | "cancelled";
export type BodyType =
  | "open_body"
  | "closed_body"
  | "flatbed_trailer"
  | "container_carrier"
  | "tanker"
  | "reefer"
  | "tipper";

export interface LatLng {
  lat: number;
  lng: number;
}
export interface Place extends LatLng {
  name: string;
}

export interface DemoCheckpoint {
  name: string;
  location: LatLng;
  crossed: boolean;
}

export interface DemoNearbyTruck {
  name: string;
  vehicle_type: string;
  capacity_kg: number;
  location: Place;
  matches_cargo: boolean;
}

export interface DemoTracking {
  is_demo: true;
  source: "synthetic_demo";
  notice: string;
  last_checkpoint_index: number;
  checkpoints: DemoCheckpoint[];
  truck_location: Place;
  nearby_trucks: DemoNearbyTruck[];
  detour_required: boolean;
  detour_polyline: LatLng[];
}

export interface User {
  id: string;
  email: string;
  phone?: string;
  phone_verified?: boolean;
  name: string;
  role: UserRole;
  portal_tier?: 1 | 2 | 3 | 4;
  tier: "basic" | "plus" | "pro" | "ultra" | "professional" | "enterprise";
  organization_id?: string;
  organization_name?: string;
  approval_status?: "pending" | "approved" | "denied";
}
export type SubscriptionStatus = "demo" | "active" | "trialing" | "past_due" | "cancelled";
export type PlanCode = "basic" | "plus" | "pro" | "ultra";
export type SubscriptionAccountType = "company" | "client";
export interface Subscription {
  id: string;
  plan: PlanCode;
  status: SubscriptionStatus;
  billing_cycle: "monthly";
  current_period_start: string;
  current_period_end: string;
  cancel_at_period_end: boolean;
  current_price_inr?: number | null;
  pending_price_inr?: number | null;
  pending_price_effective_at?: string | null;
}
export interface DemoSubscriptionSelection {
  plan: Subscription["plan"];
  billing_cycle: "monthly";
}
export interface SubscriptionPlanPrice {
  plan: PlanCode;
  name: string;
  monthly_price_inr: number | null;
}
export interface SubscriptionPlanPrices {
  account_type: SubscriptionAccountType;
  billing_cycle: "monthly";
  plans: SubscriptionPlanPrice[];
}
export interface SubscriptionPriceChange {
  id: string;
  account_type: SubscriptionAccountType;
  plan: PlanCode;
  previous_price_inr: number | null;
  new_price_inr: number;
  changed_at: string;
}
export interface SubscriptionPriceUpdateResult {
  changed: boolean;
  event_id?: string;
  account_type: SubscriptionAccountType;
  plan: PlanCode;
  previous_price_inr?: number | null;
  monthly_price_inr: number | null;
  notified_recipients: number;
}
export type OwnerNotificationCategory =
  | "company_registration"
  | "client_registration"
  | "company_branding"
  | "company_detail_change";
export interface OwnerNotification {
  id: string;
  title: string;
  message: string;
  created_at: string;
  href: string;
}
export interface OwnerDashboard {
  counts: {
    companies: number;
    clients: number;
    active_subscriptions: number;
  };
  subscriptions: {
    plans: ("basic" | "plus" | "pro" | "ultra")[];
    accounts: ("company" | "client")[];
    matrix: Record<"basic" | "plus" | "pro" | "ultra", Record<"company" | "client", number>>;
  };
  notifications: Record<OwnerNotificationCategory, { count: number; items: OwnerNotification[] }>;
}
export type OwnerAccountTarget = "company" | "client" | "admin" | "driver";
export interface OwnerCompany {
  id: string;
  name: string;
  status: string;
  approval_status: "pending" | "approved" | "denied";
  created_at: string;
  logo_url: string | null;
  owner_name: string;
  owner_email: string;
  profile: Record<string, unknown>;
  banned?: boolean;
}
export interface OwnerRequestField {
  old_value: string | null;
  proposed_value: string;
  status: "pending" | "approved" | "denied";
  decision?: "accept" | "deny";
  decision_by_user_id?: string;
  decided_at?: string;
  note?: string | null;
}
export interface OwnerCompanyRequest {
  id: string;
  kind: "branding" | "detail_change";
  status: "pending" | "approved" | "changes_requested" | "rejected";
  details: {
    description?: string;
    fields?: Record<string, OwnerRequestField>;
  };
  created_at: string;
  reviewed_at: string | null;
}
export interface OwnerSubscription {
  plan: string;
  status: string;
  current_period_start: string;
  current_period_end: string;
}
export interface OwnerAccountIdentity {
  id: string;
  name: string;
  email: string;
  phone: string | null;
  phone_verified: boolean;
  role: UserRole;
  organization_id: string | null;
  organization_name: string | null;
  approval_status: "pending" | "approved" | "denied";
  blacklisted: boolean;
  blacklist_reason: string | null;
  banned: boolean;
  ban_reason: string | null;
  created_at: string;
}
export interface OwnerCompanyProfile extends OwnerCompany {
  owner: OwnerAccountIdentity;
  profile: Record<string, unknown> & {
    legal_name: string | null;
    registered_address: string | null;
    branch_addresses: unknown;
    contact_email: string | null;
    contact_phone: string | null;
    website: string | null;
    logo_url: string | null;
  };
  profile_completion_percent: number;
  profile_submitted: boolean;
  profile_complete: boolean;
  admin_count: number;
  driver_count: number;
  subscription: OwnerSubscription | null;
  blacklisted: boolean;
  blacklist_reason: string | null;
  banned: boolean;
  ban_reason: string | null;
  requests: OwnerCompanyRequest[];
}
export interface OwnerClient {
  id: string;
  name: string;
  email: string;
  phone: string | null;
  approval_status: "pending" | "approved" | "denied";
  created_at: string;
  blacklisted?: boolean;
  blacklist_reason?: string | null;
  banned?: boolean;
  ban_reason?: string | null;
  organization_name?: string | null;
}
export interface OwnerClientProfile extends OwnerClient {
  phone_verified: boolean;
  address: string | null;
  company_name: string | null;
  company_address: string | null;
  logo_url: string | null;
  subscription: OwnerSubscription | null;
}
export interface OwnerCompanyPerson extends Pick<User, "id" | "name" | "email" | "role"> {
  phone: string | null;
  phone_verified: boolean;
  organization_id: string | null;
  organization_name: string | null;
  approval_status: "pending" | "approved" | "denied";
  blacklisted: boolean;
  blacklist_reason: string | null;
  banned: boolean;
  ban_reason: string | null;
  created_at: string;
  address?: string | null;
}
export interface OwnerDriverProfile {
  id: string;
  user_id: string | null;
  name: string;
  email: string;
  phone: string | null;
  phone_verified: boolean;
  address: string | null;
  date_of_birth?: string | null;
  verification_status: string;
  organization_id: string;
  organization_name: string;
  blacklisted: boolean;
  blacklist_reason: string | null;
  banned: boolean;
  ban_reason: string | null;
  created_at: string;
}
export interface OwnerClientShipment {
  id: string;
  status: ShipmentStatus;
  created_at: string;
  route_name: string;
  cargo_title: string;
  cargo_category: string;
}
export interface ClientShipment extends OwnerClientShipment {}
export interface ClientShipmentDetails extends ClientShipment {
  status_history: Array<{ status: string; at: string }>;
  origin: Place;
  destination: Place;
  route_polyline: LatLng[];
  demo_tracking: DemoTracking | null;
  accepted_company: string | null;
  assigned_driver: { id: string; name: string } | null;
  cargo_details: OwnerCargoDetails[];
}
export interface OwnerCargoDetails {
  id: string;
  title: string;
  category: string;
  weight_kg: number | null;
  rate_inr: number | null;
  pickup: Record<string, unknown>;
  drop: Record<string, unknown>;
  pickup_window_start: string | null;
  pickup_window_end: string | null;
  hazardous: boolean;
  hazardous_details: Record<string, unknown> | null;
  package_count: number | null;
  cargo_dimensions: Record<string, unknown> | null;
  volume_m3: number | null;
  required_vehicle_type: string | null;
  special_handling: string | null;
  created_at: string;
}
export interface OwnerClientShipmentDetails extends OwnerClientShipment {
  status_history: Array<{ status: string; at: string }>;
  origin: Record<string, unknown>;
  destination: Record<string, unknown>;
  posted_by: { id: string; name: string; email: string };
  cargo_details: OwnerCargoDetails[];
  accepted_company: { id: string | null; name: string } | null;
  assigned_admin: { id: string; name: string; email: string } | null;
  assigned_at: string | null;
  assigned_driver: { id: string; name: string; email: string } | null;
  started_at: string | null;
  delivered_at: string | null;
  completed_by_driver: { id: string; name: string } | null;
  completed_by_admin: { id: string; name: string } | null;
}
export interface CompanyBranding {
  organization_id: string;
  website_name: string | null;
  website_logo_data_url: string | null;
}
export interface CompanyBrandingRequestInput {
  website_name?: string;
  website_logo_data_url?: string;
}
export interface CompanyDetailChangeRequestInput {
  company_name?: string;
  registered_email?: string;
  registered_phone?: string;
  company_logo_data_url?: string;
}
export interface OwnerCompanyRequestDecisionResult {
  id: string;
  field: string;
  status: "approved" | "denied";
  request_status: "pending" | "approved" | "changes_requested" | "rejected";
}
export interface CompanyRequestReceipt {
  id: string;
  kind: "branding" | "detail_change";
  status: "pending" | "approved" | "changes_requested" | "rejected";
  created_at: string;
}
export interface AuthSession {
  token: string;
  user: User;
}

export interface OTPChallenge {
  challenge_id: string;
  expires_in_seconds: number;
  resend_after_seconds: number;
  delivery_status: "pending";
}

export interface MfaLoginChallenge {
  status: "mfa_required";
  challenge_id: string;
  expires_in_seconds: number;
}

export interface MfaStatus {
  enabled: boolean;
  available: boolean;
}

export interface MfaEnrollment {
  secret: string;
  otpauth_uri: string;
}

export interface TruckInput {
  vehicle_class: string;
  body_type: BodyType;
  max_payload_kg: number;
  available_payload_kg: number;
  available_volume_m3: number | null;
  location: Place;
  available_from: string; // ISO 8601 date-time
  handling_equipment: string[];
  vehicle_name?: string | null;
  min_payload_kg?: number | null;
  legal_max_gvw_kg?: number | null;
  vehicle_gvw_kg?: number | null;
  length_m?: number | null;
  width_m?: number | null;
  height_m?: number | null;
  axle_count?: number | null;
  vehicle_form?: "rigid" | "semi_articulated" | null;
  axle_groups?: { kind: string; count: number }[];
  type_approved_gvw_kg?: number | null;
  tyre_capacity_gvw_kg?: number | null;
  pneumatic_suspension?: boolean;
  legal_load_assessment?: { status: string; maximum_gvw_kg: number | null; reasons: string[] } | null;
  permitted_states?: string[];
  restricted_cities?: string[];
  city_access_windows?: Record<string, unknown>[];
}

export interface FleetDriver {
  id: string;
  name: string;
  email: string;
  license_number?: string | null;
  date_of_birth?: string | null;
  address?: string | null;
  verification_status?: string;
  blacklisted?: boolean;
  blacklist_reason?: string | null;
  created_at: string;
}
export type FleetDriverInput = Omit<FleetDriver, "id" | "created_at" | "verification_status" | "blacklisted" | "blacklist_reason" | "license_number"> & { license_number: string };

export interface FleetContainer {
  id: string;
  registration_number: string;
  truck: TruckInput;
  driver_id: string | null;
  created_at: string;
}
export type FleetContainerInput = Omit<FleetContainer, "id" | "created_at">;

export interface ShipmentAssignment {
  driver_id: string | null;
  container_id: string | null;
}

export interface RouteInfo {
  id: string;
  corridor_id: string;
  name: string;
  origin: Place;
  destination: Place;
  polyline: LatLng[];
  distance_km: number;
  baseline_driving_minutes: number;
  verified: boolean; // true only when measured by a real road-network engine
  version: number;
}

export interface TripCaps {
  max_jobs_total: number;
  max_jobs_per_day: number | null;
  band_label: string;
}

export interface BudgetStatus {
  multiplier: number;
  distance_limit_km: number; // extra distance allowed over the whole trip
  time_limit_minutes: number; // extra active minutes allowed over the whole trip
  distance_used_fraction: number | null;
  time_used_fraction: number | null;
}

export interface CheckResult {
  rule_code: string;
  label: string;
  verdict: Verdict;
  value: string | number | null;
  threshold: string | number | null;
  unit: string | null;
  claim_tag: ClaimTag;
  message: string;
}

export interface Claim {
  text: string;
  tag: ClaimTag;
}

export interface Money3 {
  low: number | null;
  expected: number | null;
  high: number | null;
}

export interface LoadPoint {
  km: number;
  load_kg: number;
}

export interface TimelineStop {
  label: string;
  arrival: string; // ISO
  window_start: string | null;
  window_end: string | null;
}

export interface Candidate {
  id: string;
  title: string;
  category: string;
  category_label: string;
  expires_at?: string | null;
  food_storage_type?: "not_food" | "non_refrigerated" | "refrigerated";
  weight_kg: number | null;
  is_bundle: boolean;
  bundle_size: number;
  source_type: SourceType;
  listing_status: ListingStatus;
  pickup: Place;
  drop: Place;
  pickup_address?: string;
  drop_address?: string;
  pickup_at_km: number;
  drop_at_km: number;
  route_class: RouteClass;
  pickup_excursion_km: number | null;
  drop_excursion_km: number | null;
  extra_distance_km: number | null;
  extra_active_minutes: number | null;
  revenue_inr: number | null;
  incremental_cost_inr: number | null;
  net_inr: Money3;
  checks: CheckResult[];
  eligible: Verdict;
  rejection_codes: string[];
  baseline_score: number | null;
  model_score: number | null; // null when no trained model is connected
  explanation: Claim[];
  load_profile: LoadPoint[];
  timeline: TimelineStop[];
  budget_after: BudgetStatus | null;
  demo_tracking?: DemoTracking;
}

export interface CostOverrides {
  diesel_inr_per_l?: number;
  mileage_km_per_l?: number;
  toll_inr_per_km?: number;
  driver_inr_per_hour?: number;
}

export interface MatchRequest {
  route_id: string;
  route_version: number;
  truck: TruckInput;
  off_route_enabled: boolean;
  cost_overrides?: CostOverrides;
}

export interface MatchResponse {
  run_id: string;
  route_id: string;
  route_version: number;
  config_version: number;
  generated_at: string;
  off_route_enabled: boolean;
  routing_source: "osrm" | "cache" | "mock";
  data_label: "demonstration" | "mixed" | "live";
  caps: TripCaps;
  budget: BudgetStatus;
  candidates: Candidate[]; // every candidate, each with its own verdict
  notices: string[];
}

export interface ManualCargoInput {
  title: string;
  category: string;
  weight_kg: number;
  rate_inr: number | null;
  pickup: Place;
  drop: Place;
  pickup_address?: string;
  drop_address?: string;
  pickup_window_start: string | null;
  pickup_window_end: string | null;
  loading_minutes?: number | null;
  unloading_minutes?: number | null;
  waiting_minutes?: number | null;
  hazardous?: boolean;
  hazardous_description?: string | null;
  food_storage_type?: "not_food" | "non_refrigerated" | "refrigerated";
  package_count?: number | null;
  cargo_dimensions?: { length_m?: number; width_m?: number; height_m?: number } | null;
  volume_m3?: number | null;
  required_vehicle_type?: string | null;
  special_handling?: string | null;
}
export interface ManualListing extends ManualCargoInput {
  id: string;
  created_at: string;
  expires_at?: string;
  validity_hours?: number;
  listing_status?: string;
  assignment_status?: "open" | "assigned" | "expired";
  source_type?: SourceType;
  source_record_id?: string | null;
  source_file_sha256?: string | null;
}
export interface CargoCsvImportResult {
  source_type: "csv_import";
  source_file_sha256: string;
  accepted_count: number;
  rejected: {
    row_number: number;
    source_record_id?: string;
    reason: string;
    fields?: string[];
  }[];
}

export interface Shipment {
  id: string;
  created_at: string;
  status: ShipmentStatus;
  status_history: { status: ShipmentStatus; at: string }[];
  route_id: string;
  route_name: string;
  route_version: number;
  origin: Place;
  destination: Place;
  route_polyline: LatLng[];
  candidate: Candidate; // frozen copy of what the driver saw at acceptance
  assigned_driver_id?: string | null;
  fleet_container_id?: string | null;
}

export interface AcceptRequest {
  run_id: string;
  candidate_id: string;
  route_id: string;
  route_version: number;
  snapshot?: Candidate; // used by the demonstration API only
  origin?: Place;
  destination?: Place;
  route_polyline?: LatLng[];
  route_name?: string;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status = 500) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}
