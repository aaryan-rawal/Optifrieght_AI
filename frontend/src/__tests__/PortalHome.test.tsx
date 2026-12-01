import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import type { UserRole } from "../api/types";
import { AuthProvider } from "../auth/AuthProvider";
import { PortalHome } from "../pages/PortalHome";

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
});

function renderPortal(role: UserRole) {
  window.sessionStorage.setItem(
    "of_session",
    JSON.stringify({
      token: "test-token",
      user: {
        id: "test-user",
        email: "test@example.com",
        name: "Test User",
        role,
        tier: "basic",
      },
    }),
  );
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<PortalHome />} />
          <Route path="/company/owner/dashboard" element={<Destination />} />
          <Route path="/company/admin/dashboard" element={<Destination />} />
          <Route path="/driver/dashboard" element={<Destination />} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  );
}

function Destination() {
  return <output>{useLocation().pathname}</output>;
}

describe("role-specific portal home", () => {
  it.each([
    ["organization_owner", "/company/owner/dashboard"],
    ["organization_admin", "/company/admin/dashboard"],
    ["driver", "/driver/dashboard"],
  ] as [UserRole, string][])("routes %s to its dedicated portal", (role, path) => {
    renderPortal(role);
    expect(screen.getByText(path)).toBeTruthy();
  });

  it("preserves the Client portal home", () => {
    renderPortal("client");
    expect(screen.getByRole("heading", { name: "Client Portal" })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "Open" }).some((link) => link.getAttribute("href") === "/client/jobs")).toBe(true);
  });
});
