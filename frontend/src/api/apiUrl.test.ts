import { describe, expect, it } from "vitest";
import { apiUrl } from "./apiUrl";

describe("apiUrl", () => {
  it("keeps local API requests same-origin when no hosted origin is set", () => {
    expect(apiUrl("/api/health")).toBe("/api/health");
  });
});
