import { LocaleProvider } from "../state/LocaleProvider";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RegisterPage } from "../pages/RegisterPage";
import { ThemeProvider } from "../state/ThemeProvider";

const mocks = vi.hoisted(() => ({
  registerStart: vi.fn(),
  listAvailableCompanies: vi.fn(),
  listAvailableCompanyAdmins: vi.fn(),
  completeRegistration: vi.fn(),
}));

vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({ user: null, completeRegistration: mocks.completeRegistration }),
}));
vi.mock("../api/client", () => ({
  api: {
    registerStart: mocks.registerStart,
    listAvailableCompanies: mocks.listAvailableCompanies,
    listAvailableCompanyAdmins: mocks.listAvailableCompanyAdmins,
  },
}));

describe("RegisterPage", () => {
  beforeEach(() => {
    mocks.listAvailableCompanies.mockReset().mockResolvedValue([{ id: "company-1", name: "Approved Freight Co." }]);
    mocks.listAvailableCompanyAdmins.mockReset().mockResolvedValue([
      { id: "admin-1", name: "Approved Admin", assigned_driver_count: 7 },
    ]);
    mocks.registerStart.mockReset().mockResolvedValue({
      challenge_id: "challenge-1",
      expires_in_seconds: 300,
      resend_after_seconds: 60,
      delivery_status: "pending",
    });
    mocks.completeRegistration.mockReset();
  });

  it("shows only the four public registration roles", () => {
    render(
      <LocaleProvider>
        <ThemeProvider>
          <MemoryRouter>
            <RegisterPage />
          </MemoryRouter>
        </ThemeProvider>
      </LocaleProvider>,
    );

    expect(
      within(screen.getByRole("combobox", { name: "Account type" })).getAllByRole("option").map((option) => option.textContent),
    ).toEqual(["Client", "Company", "Company Admin", "Driver"]);
  });

  it("registers a Company account as an organization owner", async () => {
    render(
      <LocaleProvider>
        <ThemeProvider>
          <MemoryRouter>
            <RegisterPage />
          </MemoryRouter>
        </ThemeProvider>
      </LocaleProvider>,
    );

    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Fleet Owner" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "owner@example.com" } });
    fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "+919876543210" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "password123" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Account type" }), { target: { value: "organization_owner" } });
    expect(screen.getByRole("option", { name: "Company" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Organization name"), { target: { value: "OptiFreight" } });
    fireEvent.click(screen.getByRole("button", { name: "Send verification code" }));

    await waitFor(() => {
      expect(mocks.registerStart).toHaveBeenCalledWith({
        name: "Fleet Owner",
        email: "owner@example.com",
        phone: "+919876543210",
        password: "password123",
        account_type: "organization_owner",
        organization_name: "OptiFreight",
        organization_id: undefined,
        admin_user_id: undefined,
      });
    });
  });

  it("does not display an OTP returned by an API", async () => {
    render(
      <LocaleProvider>
        <ThemeProvider>
          <MemoryRouter>
            <RegisterPage />
          </MemoryRouter>
        </ThemeProvider>
      </LocaleProvider>,
    );

    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Test User" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "user@example.com" } });
    fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "9876543210" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "password123" } });
    fireEvent.change(screen.getByLabelText("Complete headquarters/business address"), {
      target: { value: "123 Test Street, Bengaluru, Karnataka, 560001" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send verification code" }));

    expect(await screen.findByText(/If a code can be sent/)).toBeTruthy();
    expect(screen.queryByText(/Local development OTP/)).toBeNull();
  });

  it("registers a Company Admin only against an approved company", async () => {
    render(
      <LocaleProvider>
        <ThemeProvider>
          <MemoryRouter>
            <RegisterPage />
          </MemoryRouter>
        </ThemeProvider>
      </LocaleProvider>,
    );

    fireEvent.change(screen.getByRole("combobox", { name: "Account type" }), { target: { value: "organization_admin" } });
    expect(await screen.findByRole("option", { name: "Approved Freight Co." })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Company Admin" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "admin@example.com" } });
    fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "+919876543210" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "password123" } });
    fireEvent.change(screen.getByLabelText("Approved company"), { target: { value: "company-1" } });
    fireEvent.change(screen.getByLabelText("Aadhaar"), { target: { value: "123456789012" } });
    fireEvent.change(screen.getByLabelText("PAN"), { target: { value: "ABCDE1234F" } });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Send verification code" }));

    await waitFor(() => {
      expect(mocks.registerStart).toHaveBeenCalledWith({
        name: "Company Admin",
        email: "admin@example.com",
        phone: "+919876543210",
        password: "password123",
        account_type: "organization_admin",
        organization_name: undefined,
        organization_id: "company-1",
        admin_user_id: undefined,
        aadhaar_number: "123456789012",
        pan_number: "ABCDE1234F",
        identity_use_confirmed: true,
      });
    });
  });

  it("requires and submits an approved company for driver registration", async () => {
    render(
      <LocaleProvider>
        <ThemeProvider>
          <MemoryRouter>
            <RegisterPage />
          </MemoryRouter>
        </ThemeProvider>
      </LocaleProvider>,
    );

    fireEvent.change(screen.getByRole("combobox", { name: "Account type" }), { target: { value: "driver" } });
    expect(await screen.findByRole("option", { name: "Approved Freight Co." })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Test Driver" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "driver@example.com" } });
    fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "+919876543210" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "password123" } });
    fireEvent.change(screen.getByLabelText("Approved company"), { target: { value: "company-1" } });
    expect(await screen.findByRole("option", { name: "Approved Admin · 7/200 Drivers" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Company Admin/), { target: { value: "admin-1" } });
    fireEvent.change(screen.getByLabelText("Driving licence number"), { target: { value: "DL123456789" } });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Send verification code" }));

    await waitFor(() => {
      expect(mocks.registerStart).toHaveBeenCalledWith({
        name: "Test Driver",
        email: "driver@example.com",
        phone: "+919876543210",
        password: "password123",
        account_type: "driver",
        organization_name: undefined,
        organization_id: "company-1",
        admin_user_id: "admin-1",
        license_number: "DL123456789",
        identity_use_confirmed: true,
      });
    });
  });
});
