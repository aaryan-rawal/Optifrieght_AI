import { LocaleProvider } from "../state/LocaleProvider";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { LandingPage } from "../pages/LandingPage";
import { ThemeProvider } from "../state/ThemeProvider";

describe("LandingPage", () => {
  it("explains the project and links to the existing auth flows", () => {
    render(
      <LocaleProvider>
        <ThemeProvider>
          <MemoryRouter>
            <LandingPage />
          </MemoryRouter>
        </ThemeProvider>
      </LocaleProvider>,
    );

    expect(screen.getByRole("heading", { name: /make the miles you already drive/i })).toBeTruthy();
    expect(screen.getByRole("link", { name: "OptiFreight overview" }).getAttribute("href")).toBe("/");
    expect(screen.getByRole("link", { name: /create an account/i }).getAttribute("href")).toBe("/register");
    expect(screen.getAllByRole("link", { name: "Sign in" }).every((link) => link.getAttribute("href") === "/login")).toBe(true);
    expect(screen.queryByText(/concept|illustration only|not live traffic|demo data|college project/i)).toBeNull();
    expect(screen.getByRole("button", { name: /change theme/i })).toBeTruthy();
  });
});
