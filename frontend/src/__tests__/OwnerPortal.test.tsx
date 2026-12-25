import type { ReactNode } from "react";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "../auth/AuthProvider";
import { OwnerDashboardPage } from "../pages/OwnerDashboardPage";
import { OwnerCompaniesPage } from "../pages/OwnerCompaniesPage";
import { OwnerClientsPage } from "../pages/OwnerClientsPage";
import { OwnerCompanyProfilePage } from "../pages/OwnerCompanyProfilePage";
import { OwnerClientProfilePage } from "../pages/OwnerClientProfilePage";
import { CustomizationRequestPage } from "../pages/CustomizationRequestPage";

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  vi.unstubAllGlobals();
});

function renderOwner(element: ReactNode) {
  window.sessionStorage.setItem("of_session", JSON.stringify({
    token: "owner-token",
    user: {
      id: "owner-id",
      email: "owner@example.test",
      name: "Platform Owner",
      role: "platform_owner",
      tier: "basic",
    },
  }));
  return render(
    <AuthProvider>
      <MemoryRouter>{element}</MemoryRouter>
    </AuthProvider>,
  );
}

function renderOwnerRoute(
  routePath: string,
  element: ReactNode,
  user: {
    id: string;
    email: string;
    name: string;
    role: string;
    tier: string;
    organization_id?: string;
  } = {
  id: "owner-id",
  email: "owner@example.test",
  name: "Platform Owner",
  role: "platform_owner",
  tier: "basic",
  },
  initialEntry = routePath,
) {
  window.sessionStorage.setItem("of_session", JSON.stringify({ token: "owner-token", user }));
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes><Route path={routePath} element={element} /></Routes>
      </MemoryRouter>
    </AuthProvider>,
  );
}

function jsonResponse(body: unknown) {
  return { ok: true, status: 200, json: async () => body } as Response;
}

describe("Platform Owner portal", () => {
  it("renders three live statistic cards and all four notification categories", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({
      counts: { companies: 8, clients: 12, active_subscriptions: 4 },
      subscriptions: {
        plans: ["basic", "plus", "pro", "ultra"],
        accounts: ["company", "client"],
        matrix: {
          basic: { company: 1, client: 0 },
          plus: { company: 0, client: 1 },
          pro: { company: 1, client: 0 },
          ultra: { company: 0, client: 1 },
        },
      },
      notifications: {
        company_registration: { count: 1, items: [{ id: "company-1", title: "New company registration", message: "North Freight awaits approval.", created_at: "2026-11-24T00:00:00Z", href: "/owner/companies/company-1" }] },
        client_registration: { count: 1, items: [{ id: "client-1", title: "New client registration", message: "Client One awaits approval.", created_at: "2026-11-24T00:00:00Z", href: "/owner/clients/client-1" }] },
        company_branding: { count: 0, items: [] },
        company_detail_change: { count: 0, items: [] },
      },
    })));

    renderOwner(<OwnerDashboardPage />);

    const stats = await screen.findByLabelText("Platform statistics");
    expect(stats.querySelectorAll(".card")).toHaveLength(3);
    expect(within(stats).getByText("8")).toBeTruthy();
    expect(within(stats).getByText("12")).toBeTruthy();
    expect(within(stats).getByText("4")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Company registrations awaiting approval" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Client registrations awaiting approval" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Company branding requests" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Company detail-change requests" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open companies" }).getAttribute("href")).toBe("/owner/companies");
    expect(screen.getByRole("link", { name: "Open clients" }).getAttribute("href")).toBe("/owner/clients");
    expect(screen.getByRole("link", { name: "New company registration" }).getAttribute("href")).toBe("/owner/companies/company-1");
    expect(screen.getByRole("link", { name: "New client registration" }).getAttribute("href")).toBe("/owner/clients/client-1");
  });

  it("removes a client's approve and deny controls after a persisted decision", async () => {
    let approved = false;
    const fetcher = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/review")) {
        expect(init?.method).toBe("PUT");
        approved = true;
        return jsonResponse({ id: "client-1", approval_status: "approved" });
      }
      return jsonResponse([{
        id: "client-1",
        name: "Client One",
        email: "client@example.test",
        phone: "+919876543210",
        approval_status: approved ? "approved" : "pending",
        created_at: "2026-11-24T00:00:00Z",
      }]);
    });
    vi.stubGlobal("fetch", fetcher);

    renderOwner(<OwnerClientsPage />);
    expect(await screen.findByRole("button", { name: "APPROVE" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "DENY" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "APPROVE" }));
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "APPROVE" })).toBeNull();
      expect(screen.queryByRole("button", { name: "DENY" })).toBeNull();
    });
  });

  it("shows owner company search results and only pending registrations have decision controls", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse([{
      id: "company-1",
      name: "North Freight",
      status: "pending_owner_approval",
      approval_status: "pending",
      created_at: "2026-11-24T00:00:00Z",
      logo_url: null,
      owner_name: "Company Owner",
      owner_email: "company@example.test",
      profile: {},
    }, {
      id: "company-2",
      name: "South Freight",
      status: "rejected",
      approval_status: "denied",
      created_at: "2026-11-23T00:00:00Z",
      logo_url: null,
      owner_name: "Other Owner",
      owner_email: "other@example.test",
      profile: {},
    }])));

    renderOwner(<OwnerCompaniesPage />);
    expect(await screen.findByRole("heading", { name: "North Freight" })).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "APPROVE" })).toHaveLength(1);
    fireEvent.change(screen.getByRole("textbox", { name: "Search companies" }), { target: { value: "South" } });
    expect(screen.getByRole("heading", { name: "South Freight" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "North Freight" })).toBeNull();
    expect(screen.queryByRole("button", { name: "APPROVE" })).toBeNull();
  });

  it("persists field-level company request decisions and removes terminal controls", async () => {
    let accepted = false;
    const company = () => ({
      id: "company-1",
      name: "North Freight",
      status: "active",
      approval_status: "approved",
      created_at: "2026-11-24T00:00:00Z",
      logo_url: null,
      owner_name: "Company Owner",
      owner_email: "company@example.test",
      profile: {
        legal_name: "North Freight",
        registered_address: "10 Port Road",
        contact_email: "contact@north.example",
        contact_phone: "+919876543210",
        branch_addresses: ["4 Depot Lane"],
      },
      owner: {
        id: "owner-account",
        name: "Company Owner",
        email: "company@example.test",
        phone: "+919876543210",
        phone_verified: true,
        role: "organization_owner",
        organization_id: "company-1",
        organization_name: "North Freight",
        approval_status: "approved",
        blacklisted: false,
        blacklist_reason: null,
        banned: false,
        ban_reason: null,
        created_at: "2026-11-24T00:00:00Z",
      },
      profile_completion_percent: 100,
      profile_submitted: true,
      profile_complete: true,
      admin_count: 0,
      driver_count: 0,
      subscription: null,
      blacklisted: false,
      blacklist_reason: null,
      banned: false,
      ban_reason: null,
      requests: [{
        id: "request-1",
        kind: "branding",
        status: accepted ? "approved" : "pending",
        details: {
          description: "Requested website name.",
          fields: {
            website_name: {
              old_value: null,
              proposed_value: "North Freight Portal",
              status: accepted ? "approved" : "pending",
              decision: accepted ? "accept" : undefined,
            },
          },
        },
        created_at: "2026-11-24T00:00:00Z",
        reviewed_at: accepted ? "2026-11-24T00:01:00Z" : null,
      }],
    });
    const fetcher = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/company-requests/")) {
        expect(init?.method).toBe("PUT");
        accepted = true;
        return jsonResponse({
          id: "request-1",
          field: "website_name",
          status: "approved",
          request_status: "approved",
        });
      }
      return jsonResponse(company());
    });
    vi.stubGlobal("fetch", fetcher);

    renderOwnerRoute("/owner/companies/:id", <OwnerCompanyProfilePage />, undefined, "/owner/companies/company-1");
    expect(await screen.findByText("North Freight Portal")).toBeTruthy();
    expect(screen.getByRole("button", { name: "ACCEPT" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "DENY" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "ACCEPT" }));
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "ACCEPT" })).toBeNull();
      expect(screen.queryByRole("button", { name: "DENY" })).toBeNull();
    });
  });

  it("shows client shipment inspection without shipment acceptance controls", async () => {
    const fetcher = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/shipments?phase=current")) {
        return jsonResponse([{
          id: "shipment-current",
          status: "in_transit",
          created_at: "2026-11-24T00:00:00Z",
          route_name: "Port to Depot",
          cargo_title: "Machine parts",
          cargo_category: "Industrial",
        }]);
      }
      if (url.includes("/shipments?phase=past")) {
        return jsonResponse([{
          id: "shipment-past",
          status: "delivered",
          created_at: "2026-11-20T00:00:00Z",
          route_name: "Depot to Store",
          cargo_title: "Packed goods",
          cargo_category: "Retail",
        }]);
      }
      return jsonResponse({
        id: "client-1",
        name: "Client One",
        email: "client@example.test",
        phone: null,
        phone_verified: false,
        approval_status: "approved",
        created_at: "2026-11-24T00:00:00Z",
        address: null,
        company_name: null,
        company_address: null,
        logo_url: null,
        subscription: null,
        blacklisted: false,
        blacklist_reason: null,
        banned: false,
        ban_reason: null,
      });
    });
    vi.stubGlobal("fetch", fetcher);

    renderOwnerRoute("/owner/clients/:id", <OwnerClientProfilePage />, undefined, "/owner/clients/client-1");
    expect(await screen.findByText("Current Cargo Shipments")).toBeTruthy();
    expect(await screen.findByText("Machine parts")).toBeTruthy();
    expect(await screen.findByText("Past Cargo Shipments")).toBeTruthy();
    expect(await screen.findByText("Packed goods")).toBeTruthy();
    expect(screen.getAllByText("Not provided").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: /accept shipment/i })).toBeNull();
  });

  it("limits company UI branding requests to website name and JPEG logo", () => {
    renderOwnerRoute("/settings/customization-request", <CustomizationRequestPage />, {
      id: "company-owner-id",
      email: "company@example.test",
      name: "Company Owner",
      role: "organization_owner",
      tier: "basic",
      organization_id: "company-1",
    });
    expect(screen.getByRole("heading", { name: "Request website branding" })).toBeTruthy();
    expect(screen.getByRole("textbox", { name: "Website name" })).toBeTruthy();
    expect(screen.getByLabelText("Website logo (JPG)").getAttribute("accept")).toContain("image/jpeg");
    expect(screen.queryByLabelText("Request scope")).toBeNull();
    expect(screen.queryByLabelText("Requested changes")).toBeNull();
  });
});
