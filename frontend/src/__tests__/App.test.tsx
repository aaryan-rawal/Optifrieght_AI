import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import App from "../App";
import { AuthProvider } from "../auth/AuthProvider";
import { LocaleProvider } from "../state/LocaleProvider";
import { ThemeProvider } from "../state/ThemeProvider";

describe("public home navigation", () => {
  it("opens the landing page at / and follows its sign-in link", async () => {
    const user = userEvent.setup();
    render(
      <LocaleProvider>
        <ThemeProvider>
          <AuthProvider>
            <MemoryRouter initialEntries={["/"]}>
              <App />
            </MemoryRouter>
          </AuthProvider>
        </ThemeProvider>
      </LocaleProvider>,
    );

    expect(await screen.findByRole("heading", { name: /make the miles you already drive/i })).toBeTruthy();
    const language = screen.getByRole("combobox", { name: "Language" });
    await user.selectOptions(language, "hi");
    expect(await screen.findByRole("heading", { name: /आपकी रोज़ की यात्रा को/ })).toBeTruthy();
    expect(localStorage.getItem("of_locale")).toBe('"hi"');
    await user.selectOptions(language, "en");
    expect(await screen.findByRole("heading", { name: /make the miles you already drive/i })).toBeTruthy();
    await user.selectOptions(language, "hi");

    await user.click((await screen.findAllByRole("link", { name: /साइन इन/i }))[0]);
    expect(await screen.findByRole("heading", { name: /साइन इन/i })).toBeTruthy();
  });
});
