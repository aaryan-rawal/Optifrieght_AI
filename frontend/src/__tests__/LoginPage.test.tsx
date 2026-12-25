import { LocaleProvider } from "../state/LocaleProvider";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LoginPage } from "../pages/LoginPage";
import { ThemeProvider } from "../state/ThemeProvider";

const mocks = vi.hoisted(() => ({
  login: vi.fn(),
  completeMfaLogin: vi.fn(),
}));

vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({ user: null, login: mocks.login, completeMfaLogin: mocks.completeMfaLogin }),
}));

vi.mock("../api/client", () => ({ api: { mode: "mock" } }));

describe("LoginPage", () => {
  beforeEach(() => {
    mocks.login.mockReset().mockResolvedValue(null);
    mocks.completeMfaLogin.mockReset();
  });

  it("sends a successful sign-in to the protected portal home", async () => {
    render(
      <LocaleProvider>
        <ThemeProvider>
          <MemoryRouter initialEntries={["/login"]}>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/portal" element={<p>Portal destination</p>} />
            </Routes>
          </MemoryRouter>
        </ThemeProvider>
      </LocaleProvider>,
    );

    fireEvent.change(screen.getByLabelText("Name, phone number or email"), { target: { value: "driver@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "secret" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Portal destination")).toBeTruthy();
    expect(mocks.login).toHaveBeenCalledWith("driver@example.com", "secret");
  });
});
