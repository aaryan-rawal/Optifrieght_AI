import { describe, expect, it } from "vitest";
import { buildDemoRoutePlan } from "../lib/demoRoute";

describe("demo delivery route", () => {
  it("places the main route, cargo stops, and intermediate checkpoints on one route", () => {
    const plan = buildDemoRoutePlan({
      route: [{ lat: 20, lng: 78 }, { lat: 21, lng: 79 }],
      origin: { name: "Main origin", lat: 20, lng: 78 },
      destination: { name: "Main destination", lat: 21, lng: 79 },
      pickup: { name: "Cargo pickup", lat: 20.35, lng: 78.35 },
      drop: { name: "Cargo delivery", lat: 20.65, lng: 78.65 },
    });

    expect(plan.checkpoints).toHaveLength(7);
    expect(plan.checkpoints.map((checkpoint) => checkpoint.name)).toEqual([
      "Main route start: Main origin",
      "Additional shipment pickup: Cargo pickup",
      "Checkpoint 1",
      "Checkpoint 2",
      "Checkpoint 3",
      "Additional shipment delivery: Cargo delivery",
      "Main route end: Main destination",
    ]);
    expect(plan.checkpoints.every((checkpoint) =>
      Math.abs(checkpoint.location.lat - checkpoint.location.lng + 58) < 0.0001
    )).toBe(true);
    expect(plan.checkpoints[plan.lastCheckpointIndex].name).toBe("Checkpoint 2");
    expect(plan.detourRequired).toBe(true);
    expect(plan.detourPolyline).toHaveLength(3);
  });
});
