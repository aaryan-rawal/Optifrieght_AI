import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CompanyOwnerDashboardPage } from "../pages/CompanyOwnerDashboardPage";
import { CompanyDeliveryDetailPage } from "../pages/CompanyDeliveryDetailPage";
import { ClientShipmentDetailPage } from "../pages/ClientShipmentsPage";
import { DriverAssignmentsPage } from "../pages/DriverAssignmentsPage";
import { DriverCargoRequestsPage } from "../pages/DriverCargoRequestsPage";
import { DriverFindCargoPage } from "../pages/DriverFindCargoPage";
import { Route, Routes } from "react-router-dom";

const mocks = vi.hoisted(() => ({
  user: { role: "organization_owner", name: "Owner", organization_name: "Freight Co." },
  getCompanyOwnerDashboard: vi.fn(),
  getCompanyDelivery: vi.fn(),
  listShipments: vi.fn(),
  findDriverCargo: vi.fn(),
  requestDriverCargo: vi.fn(),
  listDriverCargoRequests: vi.fn(),
  cancelDriverCargoRequest: vi.fn(),
  getClientShipment: vi.fn(),
  listClientShipments: vi.fn(),
}));

vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({ user: mocks.user, token: "test-token" }),
}));

vi.mock("../api/client", () => ({
  api: {
    mode: "http",
    listShipments: mocks.listShipments,
    getClientShipment: mocks.getClientShipment,
    listClientShipments: mocks.listClientShipments,
  },
}));

vi.mock("../api/companyPortals", () => ({
  getCompanyDelivery: mocks.getCompanyDelivery,
  getCompanyOwnerDashboard: mocks.getCompanyOwnerDashboard,
  findDriverCargo: mocks.findDriverCargo,
  requestDriverCargo: mocks.requestDriverCargo,
  listDriverCargoRequests: mocks.listDriverCargoRequests,
  cancelDriverCargoRequest: mocks.cancelDriverCargoRequest,
}));

vi.mock("../components/map/MapView", () => ({
  MapView: ({ onPick, label }: { onPick?: (point: { lat: number; lng: number }) => void; label: string }) => (
    <div role="region" aria-label={label}>
      <button type="button" onClick={() => onPick?.({ lat: 20, lng: 78 })}>Select map location</button>
    </div>
  ),
}));

vi.mock("react-leaflet", () => ({
  CircleMarker: () => null,
  Polyline: () => null,
  Tooltip: () => null,
}));

describe("role portal acceptance", () => {
  beforeEach(() => {
    mocks.getCompanyOwnerDashboard.mockReset().mockResolvedValue({
      counts: {
        total_deliveries: 12,
        live_deliveries: 4,
        completed_deliveries: 8,
        pending_cancelled_deliveries: 0,
        drivers: 6,
        admins: 2,
      },
      reports: { live: 1, resolved_by_admin: 3, resolved_by_owner: 2 },
      notifications: [],
    });
    mocks.listShipments.mockReset().mockResolvedValue([{
      id: "route-shipment",
      status: "accepted",
      route_name: "North route",
      route_polyline: [{ lat: 20, lng: 78 }, { lat: 21, lng: 79 }],
      origin: { name: "Origin", lat: 20, lng: 78 },
      destination: { name: "Destination", lat: 21, lng: 79 },
      candidate: {
        title: "Assigned cargo",
        pickup: { name: "Pickup", lat: 20.2, lng: 78.2 },
        drop: { name: "Drop", lat: 20.8, lng: 78.8 },
      },
      assigned_driver_id: "driver-id",
      fleet_container_id: "truck-id",
      created_at: "2026-01-01T00:00:00Z",
      route_id: "route-id",
      route_version: 1,
      status_history: [],
    }]);
    mocks.findDriverCargo.mockReset().mockResolvedValue({
      run_id: "match-run-id",
      route_plan_shipment_id: "route-shipment",
      truck_container_id: "truck-id",
      route: { id: "route-id", name: "North route", version: 1, verified: true, distance_km: 420, polyline: [] },
      current_location: { name: "Reported", lat: 20, lng: 78 },
      location_source: "manual",
      current_route_fraction: 0.1,
      current_cross_track_km: 0,
      candidates: [
        {
          id: "eligible-cargo", title: "Eligible cargo", category: "fmcg_packaged", weight_kg: 50,
          rate_inr: null, pickup: { name: "P", lat: 20.2, lng: 78.2 }, drop: { name: "D", lat: 20.8, lng: 78.8 },
          pickup_window_start: null, pickup_window_end: null, eligible: "pass", checks: [], source_type: "manual",
          total_excursion_km: 10, extra_distance_km: 10, extra_active_minutes: 20,
        },
        {
          id: "unknown-cargo", title: "Unknown cargo", category: "fmcg_packaged", weight_kg: 50,
          rate_inr: null, pickup: { name: "P", lat: 20.2, lng: 78.2 }, drop: { name: "D", lat: 20.8, lng: 78.8 },
          pickup_window_start: null, pickup_window_end: null, eligible: "unknown", checks: [], source_type: "manual",
          total_excursion_km: null, extra_distance_km: null, extra_active_minutes: null,
        },
      ],
      notices: [],
    });
    mocks.requestDriverCargo.mockReset().mockResolvedValue({ id: "request-id", status: "pending" });
    mocks.listDriverCargoRequests.mockReset().mockResolvedValue([]);
    mocks.cancelDriverCargoRequest.mockReset().mockResolvedValue({ id: "request-id", status: "cancelled" });
    mocks.getClientShipment.mockReset();
    mocks.listClientShipments.mockReset();
  });

  it("renders exactly five Owner statistic cards with backend counts and list links", async () => {
    mocks.user.role = "organization_owner";
    render(<MemoryRouter><CompanyOwnerDashboardPage /></MemoryRouter>);

    const stats = await screen.findByLabelText("Company statistics");
    expect(within(stats).getAllByRole("heading", { level: 2 })).toHaveLength(5);
    expect(within(stats).getByText("Live deliveries")).toBeTruthy();
    expect(within(stats).getByText("Completed deliveries")).toBeTruthy();
    expect(within(stats).getByText("Pending / cancelled deliveries")).toBeTruthy();
    expect(within(stats).getByText("4")).toBeTruthy();
    expect(within(stats).getByText("6")).toBeTruthy();
    expect(within(stats).getAllByRole("link", { name: /^Open list$/ })[0]).toHaveAttribute("href", "/company/owner/deliveries/live");
    expect(mocks.getCompanyOwnerDashboard).toHaveBeenCalledWith("test-token");
  });

  it("submits only eligible Driver cargo with the persisted route match id", async () => {
    mocks.user.role = "driver";
    render(<MemoryRouter><DriverFindCargoPage /></MemoryRouter>);

    await screen.findByRole("option", { name: /North route/ });
    fireEvent.click(screen.getByRole("button", { name: "Select map location" }));
    fireEvent.click(screen.getByRole("button", { name: "Find eligible cargo" }));

    const eligible = await screen.findByText("Eligible cargo");
    expect(mocks.findDriverCargo).toHaveBeenCalledWith("test-token", expect.objectContaining({
      location_source: "manual",
      location: { name: "Map-selected location", lat: 20, lng: 78 },
    }));
    const eligibleCard = eligible.closest(".card");
    expect(eligibleCard).toBeTruthy();
    fireEvent.click(within(eligibleCard as HTMLElement).getByRole("button", { name: "Request Admin review" }));

    await waitFor(() => {
      expect(mocks.requestDriverCargo).toHaveBeenCalledWith("test-token", "eligible-cargo", "match-run-id");
    });
    const unknown = screen.getByText("Unknown cargo").closest(".card");
    expect(within(unknown as HTMLElement).getByRole("button", { name: "Request Admin review" })).toHaveProperty("disabled", true);
  });

  it("accepts valid manually entered route coordinates and rejects out-of-range values", async () => {
    mocks.user.role = "driver";
    render(<MemoryRouter><DriverFindCargoPage /></MemoryRouter>);
    await screen.findByRole("option", { name: /North route/ });

    fireEvent.change(screen.getByLabelText("Latitude"), { target: { value: "91" } });
    fireEvent.change(screen.getByLabelText("Longitude"), { target: { value: "78" } });
    fireEvent.click(screen.getByRole("button", { name: "Use entered coordinates" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/latitude between -90 and 90/);

    fireEvent.change(screen.getByLabelText("Latitude"), { target: { value: "20.5" } });
    fireEvent.click(screen.getByRole("button", { name: "Use entered coordinates" }));
    expect(screen.getByText(/Manually entered location \(20\.50000, 78\.00000\)/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Find eligible cargo" }));

    await waitFor(() => expect(mocks.findDriverCargo).toHaveBeenCalledWith("test-token", expect.objectContaining({
      location_source: "manual",
      location: { name: "Manually entered location", lat: 20.5, lng: 78 },
    })));
  });

  it("shows persisted Driver request status and lets the Driver cancel a pending request", async () => {
    mocks.user.role = "driver";
    mocks.listDriverCargoRequests
      .mockResolvedValueOnce([{
        id: "request-id",
        cargo_title: "Northbound cargo",
        category: "fmcg_packaged",
        status: "pending",
        requested_at: "2026-04-12T10:00:00Z",
        reviewed_at: null,
        review_note: null,
      }])
      .mockResolvedValueOnce([{
        id: "request-id",
        cargo_title: "Northbound cargo",
        category: "fmcg_packaged",
        status: "cancelled",
        requested_at: "2026-04-12T10:00:00Z",
        reviewed_at: null,
        review_note: null,
      }]);

    render(<MemoryRouter><DriverCargoRequestsPage /></MemoryRouter>);

    expect(await screen.findByText("pending")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel request" }));
    await waitFor(() => {
      expect(mocks.cancelDriverCargoRequest).toHaveBeenCalledWith("test-token", "request-id");
      expect(screen.getByText("cancelled")).toBeTruthy();
    });
  });

  it("builds an ordered Google Maps itinerary for selected deliveries on the same route version", async () => {
    mocks.user.role = "driver";
    const first = {
      id: "shipment-one",
      status: "accepted",
      route_name: "North route",
      route_polyline: [{ lat: 20, lng: 78 }, { lat: 21, lng: 79 }],
      origin: { name: "Origin", lat: 20, lng: 78 },
      destination: { name: "Destination", lat: 21, lng: 79 },
      candidate: {
        title: "First cargo",
        pickup: { name: "First pickup", lat: 20.1, lng: 78.1 },
        drop: { name: "First drop", lat: 20.2, lng: 78.2 },
      },
      assigned_driver_id: "driver-id",
      created_at: "2026-01-01T00:00:00Z",
      route_id: "route-id",
      route_version: 1,
      status_history: [],
    };
    const second = {
      ...first,
      id: "shipment-two",
      candidate: {
        title: "Second cargo",
        pickup: { name: "Second pickup", lat: 20.3, lng: 78.3 },
        drop: { name: "Second drop", lat: 20.4, lng: 78.4 },
      },
    };
    mocks.listShipments.mockResolvedValueOnce([first, second]);
    render(<MemoryRouter><DriverAssignmentsPage /></MemoryRouter>);

    fireEvent.click(await screen.findByRole("checkbox", { name: "Add First cargo to Google Maps route" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Add Second cargo to Google Maps route" }));

    expect(screen.getByText("Multi-delivery route · 2 selected")).toBeTruthy();
    const mapsLink = screen.getByRole("link", { name: "Open in Google Maps" });
    const mapsUrl = new URL(mapsLink.getAttribute("href")!);
    expect(mapsUrl.searchParams.get("waypoints")).toBe(
      "20.10000,78.10000|20.20000,78.20000|20.30000,78.30000|20.40000,78.40000"
    );
  });

  it("shows a highlighted detour for a Driver assignment marked as requiring one", async () => {
    mocks.user.role = "driver";
    mocks.listShipments.mockResolvedValueOnce([{
      id: "detour-shipment",
      status: "accepted",
      route_name: "North route",
      route_polyline: [{ lat: 20, lng: 78 }, { lat: 21, lng: 79 }],
      origin: { name: "Origin", lat: 20, lng: 78 },
      destination: { name: "Destination", lat: 21, lng: 79 },
      candidate: {
        title: "Detour cargo",
        pickup: { name: "Pickup", lat: 20.2, lng: 78.2 },
        drop: { name: "Drop", lat: 20.8, lng: 78.8 },
        demo_tracking: {
          is_demo: true,
          source: "synthetic_demo",
          notice: "Illustrative demo location.",
          last_checkpoint_index: 0,
          checkpoints: [{ name: "Checkpoint A", location: { lat: 20.5, lng: 78.5 }, crossed: true }],
          truck_location: { name: "Demo truck", lat: 20.5, lng: 78.5 },
          nearby_trucks: [],
          detour_required: true,
          detour_polyline: [{ lat: 20.3, lng: 78.3 }, { lat: 20.6, lng: 78.6 }],
        },
      },
      assigned_driver_id: "driver-id",
      created_at: "2026-01-01T00:00:00Z",
      route_id: "route-id",
      route_version: 1,
      status_history: [],
    }]);

    render(<MemoryRouter><DriverAssignmentsPage /></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "Inspect route" }));

    expect(screen.getByText("Detour:").closest("p")).toHaveTextContent("highlighted amber dashed line.");
    expect(screen.getByText("Illustrative demo location.")).toBeTruthy();
  });

  it("opens the Client shipment demo map from its Live Location button", async () => {
    mocks.user.role = "client";
    mocks.getClientShipment.mockResolvedValueOnce({
      id: "client-shipment",
      status: "accepted",
      created_at: "2026-01-01T00:00:00Z",
      route_name: "North route",
      cargo_title: "Client cargo",
      cargo_category: "General cargo",
      status_history: [],
      origin: { name: "Origin", lat: 20, lng: 78 },
      destination: { name: "Destination", lat: 21, lng: 79 },
      route_polyline: [{ lat: 20, lng: 78 }, { lat: 21, lng: 79 }],
      demo_tracking: {
        is_demo: true,
        source: "synthetic_demo",
        notice: "Demo checkpoints, not live GPS.",
        last_checkpoint_index: 0,
        checkpoints: [{ name: "Checkpoint A", location: { lat: 20.5, lng: 78.5 }, crossed: true }],
        truck_location: { name: "Demo truck", lat: 20.5, lng: 78.5 },
        nearby_trucks: [{
          name: "Matching demo truck",
          vehicle_type: "General cargo truck",
          capacity_kg: 5000,
          location: { name: "Nearby", lat: 20.6, lng: 78.6 },
          matches_cargo: true,
        }],
        detour_required: false,
        detour_polyline: [],
      },
      accepted_company: "Demo Company",
      assigned_driver: { id: "driver-id", name: "Demo Driver" },
      cargo_details: [],
    });

    render(<MemoryRouter initialEntries={["/client/shipments/client-shipment"]}>
      <Routes><Route path="/client/shipments/:shipmentId" element={<ClientShipmentDetailPage />} /></Routes>
    </MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "Live Location" }));
    expect(screen.getByRole("region", { name: "Client shipment demo location" })).toBeTruthy();
    expect(screen.getByText("Matching demo truck · General cargo truck · 5,000 kg · Nearby")).toBeTruthy();
  });

  it("shows a demo route and driver detour in the Admin live delivery detail", async () => {
    mocks.user.role = "organization_admin";
    mocks.getCompanyDelivery.mockResolvedValueOnce({
      id: "admin-shipment",
      status: "in_transit",
      status_history: [],
      created_at: "2026-01-01T00:00:00Z",
      route_id: "route-id",
      route_name: "North route",
      route_version: 1,
      origin: { name: "Main origin", lat: 20, lng: 78 },
      destination: { name: "Main destination", lat: 21, lng: 79 },
      route_polyline: [{ lat: 20, lng: 78 }, { lat: 21, lng: 79 }],
      candidate: {
        pickup: { name: "Cargo pickup", lat: 20.3, lng: 78.3 },
        drop: { name: "Cargo delivery", lat: 20.7, lng: 78.7 },
      },
      assigned_driver_id: "driver-id",
      assigned_driver_name: "Demo Driver",
      assigned_driver_user_id: "driver-user",
      assigned_admin_user_id: "admin-user",
      assigned_admin_name: "Demo Admin",
      fleet_container_id: null,
      assigned_by_user_id: null,
      assigned_by_name: null,
      assigned_at: null,
      company_name: "Demo Company",
      client_names: ["Demo Client"],
      started_at: null,
      completed_at: null,
      delivery_proof: null,
    });

    render(<MemoryRouter initialEntries={["/company/admin/deliveries/live/admin-shipment"]}>
      <Routes>
        <Route path="/company/admin/deliveries/:phase/:shipmentId"
          element={<CompanyDeliveryDetailPage role="admin" />} />
      </Routes>
    </MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "Live Location" }));
    expect(screen.getByRole("region", { name: "Company delivery route and demo location" })).toBeTruthy();
    expect(screen.getByText("Highlighted demo detour:").closest("p")).toHaveTextContent("amber dashed line.");
    expect(screen.getByText("Checkpoint 2")).toBeTruthy();
  });
});
