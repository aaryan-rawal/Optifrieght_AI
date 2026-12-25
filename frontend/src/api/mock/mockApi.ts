import type { Api } from "../client";
import { readJson, removeKey, writeJson } from "../../lib/storage";
import {
  ApiError,
  type AcceptRequest,
  type AuthSession,
  type CargoCsvImportResult,
  type FleetContainer,
  type FleetContainerInput,
  type FleetDriver,
  type FleetDriverInput,
  type ManualCargoInput,
  type ManualListing,
  type MatchRequest,
  type MatchResponse,
  type ShipmentAssignment,
  type Shipment,
  type ShipmentStatus,
  type Subscription,
  type DemoSubscriptionSelection,
  type User,
} from "../types";
import { runDemoMatching, tripCaps } from "./demoEngine";
import { ROUTES, findRoute } from "./routes";
import { isActive } from "../../lib/shipment";
import { getPlan } from "../../lib/subscriptions";

// DEMONSTRATION API. Everything is stored in this browser only. Passwords are hashed with
// SHA-256 for the demo and this is NOT real security. The real backend will replace all of it.

interface StoredUser extends User {
  password_hash: string;
}

const USERS_KEY = "of_users";
const sleep = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms));
const newId = (prefix: string): string => `${prefix}-${Math.random().toString(36).slice(2, 10)}`;
const driversKey = (orgId: string): string => `of_fleet_drivers_${orgId}`;
const containersKey = (orgId: string): string => `of_fleet_containers_${orgId}`;
const subscriptionKey = (uid: string): string => `of_subscription_${uid}`;

async function hash(text: string): Promise<string> {
  try {
    const data = new TextEncoder().encode(text);
    const digest = await crypto.subtle.digest("SHA-256", data);
    return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("");
  } catch {
    return `plain:${text}`; // only if the browser blocks crypto in an insecure context
  }
}

function session(user: StoredUser): AuthSession {
  const { password_hash: _ignored, ...safe } = user;
  return {
    token: `demo-${user.id}`,
    user: {
      ...safe,
      role: safe.role === "cargo_owner" ? "organization_owner" : safe.role ?? "client",
      tier: safe.tier ?? "basic",
    },
  };
}

function userIdFrom(token: string): string {
  if (!token.startsWith("demo-")) throw new ApiError("Please sign in again.", 401);
  return token.slice(5);
}

function storedUserFrom(token: string): StoredUser {
  const id = userIdFrom(token);
  const user = readJson<StoredUser[]>(USERS_KEY, []).find((item) => item.id === id);
  if (!user) throw new ApiError("Please sign in again.", 401);
  return user;
}

function organizationOwnerFrom(token: string): StoredUser {
  const user = storedUserFrom(token);
  if (user.role !== "organization_owner" && user.role !== "cargo_owner") {
    throw new ApiError("Only organization owners can manage fleet operations.", 403);
  }
  return user;
}

function organizationId(user: StoredUser): string {
  return user.organization_id ?? user.id;
}

const manualKey = (uid: string): string => `of_manual_${uid}`;
const shipKey = (uid: string): string => `of_ships_${uid}`;

const ORDER: ShipmentStatus[] = ["accepted", "heading_to_pickup", "loaded", "in_transit", "delivered"];

export const mockApi: Api = {
  mode: "mock",

  async getSubscription(token) {
    const user = storedUserFrom(token);
    const current = readJson<Subscription | null>(subscriptionKey(user.id), null);
    if (current) return { ...current, plan: getPlan(current.plan).id, billing_cycle: "monthly" };
    const start = new Date();
    const end = new Date(start);
    end.setDate(end.getDate() + 14);
    return {
      id: `demo-${user.id}`,
      plan: getPlan(user.tier).id,
      status: "demo",
      billing_cycle: "monthly",
      current_period_start: start.toISOString(),
      current_period_end: end.toISOString(),
      cancel_at_period_end: false,
    };
  },

  async saveDemoSubscription(token, input: DemoSubscriptionSelection) {
    const user = storedUserFrom(token);
    const start = new Date();
    const end = new Date(start);
    end.setDate(end.getDate() + 14);
    const next: Subscription = {
      id: `demo-${user.id}`,
      ...input,
      status: "demo",
      current_period_start: start.toISOString(),
      current_period_end: end.toISOString(),
      cancel_at_period_end: false,
    };
    writeJson(subscriptionKey(user.id), next);
    return next;
  },

  async cancelDemoSubscription(token) {
    const user = storedUserFrom(token);
    const current = readJson<Subscription | null>(subscriptionKey(user.id), null);
    if (!current) throw new ApiError("No saved demo plan selection exists.", 404);
    const next = { ...current, cancel_at_period_end: true };
    writeJson(subscriptionKey(user.id), next);
    return next;
  },

  async getPlanPrices() {
    throw new ApiError("Subscription prices require authenticated database records.", 501);
  },

  async updatePlanPrice() {
    throw new ApiError("Plan price management requires the authenticated backend.", 501);
  },

  async listPlanPriceChanges() {
    throw new ApiError("Plan price history requires the authenticated backend.", 501);
  },

  async listAvailableCompanies() {
    await sleep(100);
    return [{ id: "demo-company", name: "Demonstration Freight Company" }];
  },

  async listAvailableCompanyAdmins(organizationId) {
    await sleep(100);
    if (organizationId !== "demo-company") return [];
    return [{ id: "demo-admin", name: "Demonstration Company Admin", assigned_driver_count: 0 }];
  },

  async registerStart(input) {
    void input;
    throw new ApiError("Phone verification requires the server-backed SMS service.", 501);
  },

  async verifyRegistration() {
    throw new ApiError("Phone verification requires the server-backed SMS service.", 501);
  },

  async startPhoneChange() {
    throw new ApiError("Phone verification requires the server-backed SMS service.", 501);
  },

  async verifyPhoneChange() {
    throw new ApiError("Phone verification requires the server-backed SMS service.", 501);
  },

  async login({ identifier, password }) {
    await sleep(250);
    const users = readJson<StoredUser[]>(USERS_KEY, []);
    const value = identifier.trim();
    const user = users.find((u) => u.email === value.toLowerCase() || u.name.toLowerCase() === value.toLowerCase() || (u as StoredUser & { phone?: string }).phone === value.replace(/\D/g, ""));
    if (!user || user.password_hash !== (await hash(password))) throw new ApiError("Name, phone number or email and password do not match.", 401);
    return session(user);
  },

  async completeMfaLogin() {
    throw new ApiError("Server-backed MFA is unavailable in demonstration mode.", 501);
  },

  async getMfaStatus() {
    return { enabled: false, available: false };
  },

  async startMfaEnrollment() {
    throw new ApiError("Server-backed MFA is unavailable in demonstration mode.", 501);
  },

  async confirmMfaEnrollment() {
    throw new ApiError("Server-backed MFA is unavailable in demonstration mode.", 501);
  },

  async disableMfa() {
    throw new ApiError("Server-backed MFA is unavailable in demonstration mode.", 501);
  },

  async getAdminProfile() {
    throw new ApiError("Admin profiles require server-verified administrator access.", 403);
  },

  async getOwnerDashboard() {
    throw new ApiError("Platform Owner dashboards require the authenticated server API.", 501);
  },

  async listOwnerCompanies() {
    throw new ApiError("Platform Owner company queues require the authenticated server API.", 501);
  },

  async getOwnerCompany() {
    throw new ApiError("Platform Owner company profiles require the authenticated server API.", 501);
  },

  async reviewOwnerCompany() {
    throw new ApiError("Platform Owner company approvals require the authenticated server API.", 501);
  },

  async listOwnerCompanyAdmins() {
    throw new ApiError("Company administrator directories require the authenticated server API.", 501);
  },

  async getOwnerCompanyAdmin() {
    throw new ApiError("Company administrator profiles require the authenticated server API.", 501);
  },

  async listOwnerCompanyDrivers() {
    throw new ApiError("Company driver directories require the authenticated server API.", 501);
  },

  async getOwnerCompanyDriver() {
    throw new ApiError("Company driver profiles require the authenticated server API.", 501);
  },

  async listOwnerClients() {
    throw new ApiError("Platform Owner client queues require the authenticated server API.", 501);
  },

  async getOwnerClient() {
    throw new ApiError("Platform Owner client profiles require the authenticated server API.", 501);
  },

  async listOwnerClientShipments() {
    throw new ApiError("Platform Owner shipment inspection requires the authenticated server API.", 501);
  },

  async getOwnerClientShipment() {
    throw new ApiError("Platform Owner shipment inspection requires the authenticated server API.", 501);
  },

  async listClientShipments() {
    throw new ApiError("Client shipment tracking requires the authenticated server API.", 501);
  },

  async getClientShipment() {
    throw new ApiError("Client shipment tracking requires the authenticated server API.", 501);
  },

  async reviewOwnerClient() {
    throw new ApiError("Platform Owner client approvals require the authenticated server API.", 501);
  },

  async reviewOwnerCompanyRequest() {
    throw new ApiError("Company request decisions require the authenticated server API.", 501);
  },

  async changeOwnerAccountBlacklist() {
    throw new ApiError("Platform Owner account controls require the authenticated server API.", 501);
  },

  async banOwnerAccount() {
    throw new ApiError("Platform Owner account controls require the authenticated server API.", 501);
  },

  async submitCompanyBrandingRequest() {
    throw new ApiError("Company branding requests require the authenticated server API.", 501);
  },

  async submitCompanyDetailChangeRequest() {
    throw new ApiError("Company detail-change requests require the authenticated server API.", 501);
  },

  async getCompanyBranding() {
    throw new ApiError("Company branding requires the authenticated server API.", 501);
  },

  async listRoutes() {
    await sleep(120);
    return ROUTES;
  },

  async runMatching(token: string, request: MatchRequest): Promise<MatchResponse> {
    const uid = userIdFrom(token);
    await sleep(600);
    return runDemoMatching(request, readJson<ManualListing[]>(manualKey(uid), []));
  },

  async listManualCargo(token) {
    const now = Date.now();
    return readJson<ManualListing[]>(manualKey(userIdFrom(token)), []).map((listing) => {
      const validityHours = listing.food_storage_type === "non_refrigerated" ? 12 : 24;
      const expiresAt = listing.expires_at ?? new Date(Date.parse(listing.created_at) + validityHours * 60 * 60 * 1000).toISOString();
      return { ...listing, expires_at: expiresAt, validity_hours: validityHours, listing_status: Date.parse(expiresAt) <= now ? "expired" : "open" };
    });
  },

  async addManualCargo(token, input: ManualCargoInput) {
    const uid = userIdFrom(token);
    await sleep(200);
    const subscription = readJson<Subscription | null>(subscriptionKey(uid), null);
    const limit = getPlan(subscription?.plan ?? "basic").limits.monthlyJobs;
    const now = new Date();
    const month = `${now.getUTCFullYear()}-${now.getUTCMonth()}`;
    const existing = readJson<ManualListing[]>(manualKey(uid), []);
    const usedThisMonth = existing.filter((listing) => {
      const created = new Date(listing.created_at);
      return `${created.getUTCFullYear()}-${created.getUTCMonth()}` === month;
    }).length;
    if (subscription?.status === "past_due" || subscription?.status === "cancelled") {
      throw new ApiError("Your subscription is not active. Update billing to add jobs.", 402);
    }
    if (limit === null) {
      throw new ApiError("The monthly job limit for this plan has not been configured.", 409);
    }
    if (limit !== -1 && usedThisMonth >= limit) {
      throw new ApiError(`This plan allows ${limit} cargo jobs per month. Upgrade for more capacity.`, 402);
    }
    const createdAt = new Date();
    const validityHours = input.food_storage_type === "non_refrigerated" ? 12 : 24;
    const listing: ManualListing = { ...input, id: newId("m"), created_at: createdAt.toISOString(), expires_at: new Date(createdAt.getTime() + validityHours * 60 * 60 * 1000).toISOString(), validity_hours: validityHours, listing_status: "open" };
    writeJson(manualKey(uid), [...existing, listing]);
    return listing;
  },

  async importManualCargoCsv(_token, _file): Promise<CargoCsvImportResult> {
    throw new ApiError("CSV import is only available in server-backed mode.", 501);
  },

  async deleteManualCargo(token, id) {
    const uid = userIdFrom(token);
    writeJson(manualKey(uid), readJson<ManualListing[]>(manualKey(uid), []).filter((m) => m.id !== id));
  },

  async acceptCandidate(token, request: AcceptRequest) {
    const uid = userIdFrom(token);
    await sleep(300);
    const candidate = request.snapshot;
    if (!candidate) throw new ApiError("Missing listing details.", 400);
    if (candidate.eligible !== "pass") throw new ApiError("Only eligible jobs can be accepted.", 409);
    const route = findRoute(request.route_id);
    if (!route) throw new ApiError("Unknown route.", 404);
    const all = readJson<Shipment[]>(shipKey(uid), []);
    const active = all.filter((s) => s.route_id === route.id && isActive(s.status));
    const caps = tripCaps(route.distance_km);
    if (active.length >= caps.max_jobs_total) {
      throw new ApiError(`This trip already has the maximum of ${caps.max_jobs_total} jobs.`, 409);
    }
    if (active.some((s) => s.candidate.id === candidate.id)) throw new ApiError("You already accepted this job.", 409);
    const now = new Date().toISOString();
    const shipment: Shipment = {
      id: newId("s"),
      created_at: now,
      status: "accepted",
      status_history: [{ status: "accepted", at: now }],
      route_id: route.id,
      route_name: route.name,
      route_version: request.route_version,
      origin: request.origin ?? route.origin,
      destination: request.destination ?? route.destination,
      route_polyline: request.route_polyline ?? route.polyline,
      candidate,
      assigned_driver_id: null,
      fleet_container_id: null,
    };
    writeJson(shipKey(uid), [shipment, ...all]);
    return shipment;
  },

  async listShipments(token) {
    await sleep(150);
    return readJson<Shipment[]>(shipKey(userIdFrom(token)), []);
  },

  async getShipment(token, id) {
    const found = readJson<Shipment[]>(shipKey(userIdFrom(token)), []).find((s) => s.id === id);
    if (!found) throw new ApiError("Shipment not found.", 404);
    return found;
  },

  async listFleetDrivers(token) {
    const owner = organizationOwnerFrom(token);
    return readJson<FleetDriver[]>(driversKey(organizationId(owner)), []);
  },

  async addFleetDriver(token, input: FleetDriverInput) {
    const owner = organizationOwnerFrom(token);
    const name = input.name.trim();
    const email = input.email.trim().toLowerCase();
    if (name.length < 2 || !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
      throw new ApiError("Enter a driver name and a valid email address.", 400);
    }
    const key = driversKey(organizationId(owner));
    const drivers = readJson<FleetDriver[]>(key, []);
    if (drivers.some((driver) => driver.email.toLowerCase() === email)) {
      throw new ApiError("A driver with this email is already in your organization.", 409);
    }
    const driver: FleetDriver = { id: newId("driver"), name, email, created_at: new Date().toISOString() };
    writeJson(key, [...drivers, driver]);
    return driver;
  },

  async deleteFleetDriver(token, id) {
    const owner = organizationOwnerFrom(token);
    const orgId = organizationId(owner);
    const containers = readJson<FleetContainer[]>(containersKey(orgId), []);
    if (containers.some((container) => container.driver_id === id)) {
      throw new ApiError("Reassign this driver's containers before removing them.", 409);
    }
    const shipments = readJson<Shipment[]>(shipKey(owner.id), []);
    if (shipments.some((shipment) => shipment.assigned_driver_id === id)) {
      throw new ApiError("Reassign this driver's accepted jobs before removing them.", 409);
    }
    const key = driversKey(orgId);
    writeJson(key, readJson<FleetDriver[]>(key, []).filter((driver) => driver.id !== id));
  },

  async listFleetContainers(token) {
    const owner = organizationOwnerFrom(token);
    return readJson<FleetContainer[]>(containersKey(organizationId(owner)), []);
  },

  async addFleetContainer(token, input: FleetContainerInput) {
    const owner = organizationOwnerFrom(token);
    const registration = input.registration_number.trim().toUpperCase();
    if (registration.length < 3) throw new ApiError("Enter a valid container registration number.", 400);
    const orgId = organizationId(owner);
    const containerKey = containersKey(orgId);
    const containers = readJson<FleetContainer[]>(containerKey, []);
    if (containers.some((container) => container.registration_number.toUpperCase() === registration)) {
      throw new ApiError("This container is already registered to your organization.", 409);
    }
    const drivers = readJson<FleetDriver[]>(driversKey(orgId), []);
    if (input.driver_id && !drivers.some((driver) => driver.id === input.driver_id)) {
      throw new ApiError("Choose a driver in your organization.", 400);
    }
    const container: FleetContainer = {
      ...input,
      registration_number: registration,
      id: newId("container"),
      created_at: new Date().toISOString(),
    };
    writeJson(containerKey, [...containers, container]);
    return container;
  },

  async updateFleetContainer(token, id, input: FleetContainerInput) {
    const owner = organizationOwnerFrom(token);
    const orgId = organizationId(owner);
    const containerKey = containersKey(orgId);
    const containers = readJson<FleetContainer[]>(containerKey, []);
    const index = containers.findIndex((container) => container.id === id);
    if (index < 0) throw new ApiError("Container not found.", 404);
    if (containers[index].driver_id !== input.driver_id) {
      const shipments = readJson<Shipment[]>(shipKey(owner.id), []);
      if (shipments.some((shipment) => shipment.fleet_container_id === id && isActive(shipment.status))) {
        throw new ApiError("Reassign active offers before changing this container's driver.", 409);
      }
    }
    const registration = input.registration_number.trim().toUpperCase();
    if (registration.length < 3) throw new ApiError("Enter a valid container registration number.", 400);
    if (containers.some((container) => container.id !== id && container.registration_number.toUpperCase() === registration)) {
      throw new ApiError("This container is already registered to your organization.", 409);
    }
    const drivers = readJson<FleetDriver[]>(driversKey(orgId), []);
    if (input.driver_id && !drivers.some((driver) => driver.id === input.driver_id)) {
      throw new ApiError("Choose a driver in your organization.", 400);
    }
    const updated: FleetContainer = { ...input, registration_number: registration, id, created_at: containers[index].created_at };
    containers[index] = updated;
    writeJson(containerKey, containers);
    return updated;
  },

  async deleteFleetContainer(token, id) {
    const owner = organizationOwnerFrom(token);
    const shipments = readJson<Shipment[]>(shipKey(owner.id), []);
    if (shipments.some((shipment) => shipment.fleet_container_id === id)) {
      throw new ApiError("Reassign accepted jobs before removing this container.", 409);
    }
    const key = containersKey(organizationId(owner));
    writeJson(key, readJson<FleetContainer[]>(key, []).filter((container) => container.id !== id));
  },

  async assignShipment(token, id, assignment: ShipmentAssignment) {
    const owner = organizationOwnerFrom(token);
    const all = readJson<Shipment[]>(shipKey(owner.id), []);
    const index = all.findIndex((shipment) => shipment.id === id);
    if (index < 0) throw new ApiError("Shipment not found.", 404);
    const shipment = all[index];
    if (!isActive(shipment.status)) throw new ApiError("Only active shipments can be assigned.", 409);
    if (!!assignment.driver_id !== !!assignment.container_id) {
      throw new ApiError("Choose both a driver and a container, or clear both assignments.", 400);
    }
    if (assignment.driver_id && assignment.container_id) {
      const orgId = organizationId(owner);
      const driver = readJson<FleetDriver[]>(driversKey(orgId), []).find((item) => item.id === assignment.driver_id);
      const container = readJson<FleetContainer[]>(containersKey(orgId), []).find((item) => item.id === assignment.container_id);
      if (!driver || !container || container.driver_id !== driver.id) {
        throw new ApiError("Choose a container assigned to the selected driver.", 400);
      }
    }
    const updated = {
      ...shipment,
      assigned_driver_id: assignment.driver_id,
      fleet_container_id: assignment.container_id,
    };
    all[index] = updated;
    writeJson(shipKey(owner.id), all);
    return updated;
  },

  async advanceShipment(token, id) {
    const uid = userIdFrom(token);
    const all = readJson<Shipment[]>(shipKey(uid), []);
    const index = all.findIndex((s) => s.id === id);
    if (index < 0) throw new ApiError("Shipment not found.", 404);
    const current = all[index];
    const pos = ORDER.indexOf(current.status);
    if (pos < 0 || pos >= ORDER.length - 1) throw new ApiError("This shipment cannot move further.", 409);
    const next = ORDER[pos + 1];
    const updated: Shipment = {
      ...current,
      status: next,
      status_history: [...current.status_history, { status: next, at: new Date().toISOString() }],
    };
    all[index] = updated;
    writeJson(shipKey(uid), all);
    return updated;
  },

  async cancelShipment(token, id) {
    const uid = userIdFrom(token);
    const all = readJson<Shipment[]>(shipKey(uid), []);
    const index = all.findIndex((s) => s.id === id);
    if (index < 0) throw new ApiError("Shipment not found.", 404);
    const current = all[index];
    if (current.status === "delivered" || current.status === "cancelled") {
      throw new ApiError("This shipment can no longer be cancelled.", 409);
    }
    const updated: Shipment = {
      ...current,
      status: "cancelled",
      status_history: [...current.status_history, { status: "cancelled", at: new Date().toISOString() }],
    };
    all[index] = updated;
    writeJson(shipKey(uid), all);
    return updated;
  },

  async resetDemoData(token) {
    const uid = userIdFrom(token);
    removeKey(manualKey(uid));
    removeKey(shipKey(uid));
  },
};
