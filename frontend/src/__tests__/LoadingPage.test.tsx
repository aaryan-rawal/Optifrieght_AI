import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LoadingPage } from "../components/LoadingPage";

describe("LoadingPage", () => {
  it("announces that the workspace is loading", () => {
    render(<LoadingPage />);
    expect(screen.getByRole("status")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByText(/loading your optifreight workspace/i)).toBeTruthy();
  });
});
