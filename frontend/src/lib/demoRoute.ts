import type { DemoCheckpoint, DemoNearbyTruck, DemoTracking, LatLng, Place } from "../api/types";
import { haversineKm, pointAlong } from "./geo";

export interface DemoRoutePlan {
  route: LatLng[];
  checkpoints: DemoCheckpoint[];
  lastCheckpointIndex: number;
  truckLocation: Place;
  truckFraction: number;
  animationRange: [number, number];
  nearbyTrucks: DemoNearbyTruck[];
  detourRequired: boolean;
  detourPolyline: LatLng[];
  notice: string;
}

function nearestRouteFraction(place: Place | undefined, route: LatLng[]): number | null {
  if (!place) return null;
  let nearestFraction = 0;
  let nearestDistance = Infinity;
  for (let index = 0; index <= 100; index++) {
    const fraction = index / 100;
    const distance = haversineKm(place, pointAlong(route, fraction));
    if (distance < nearestDistance) {
      nearestDistance = distance;
      nearestFraction = fraction;
    }
  }
  return nearestFraction;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function buildDemoRoutePlan({
  route,
  origin,
  destination,
  pickup,
  drop,
  tracking,
}: {
  route: LatLng[];
  origin: Place;
  destination: Place;
  pickup?: Place;
  drop?: Place;
  tracking?: DemoTracking | null;
}): DemoRoutePlan {
  const mainRoute = route.length > 1 ? route : [origin, destination];
  const pickupFraction = clamp(nearestRouteFraction(pickup, mainRoute) ?? 0.34, 0.2, 0.42);
  const dropFraction = clamp(nearestRouteFraction(drop, mainRoute) ?? 0.68, pickupFraction + 0.18, 0.84);
  const between = (ratio: number) => pickupFraction + (dropFraction - pickupFraction) * ratio;
  const truckFraction = between(0.6);
  const checkpointStops = [
    { name: `Main route start: ${origin.name}`, fraction: 0, kind: "route start" },
    { name: `Additional shipment pickup: ${pickup?.name ?? "Pickup location"}`, fraction: pickupFraction, kind: "cargo pickup" },
    { name: "Checkpoint 1", fraction: between(0.25), kind: "checkpoint" },
    { name: "Checkpoint 2", fraction: between(0.5), kind: "checkpoint" },
    { name: "Checkpoint 3", fraction: between(0.75), kind: "checkpoint" },
    { name: `Additional shipment delivery: ${drop?.name ?? "Delivery location"}`, fraction: dropFraction, kind: "cargo delivery" },
    { name: `Main route end: ${destination.name}`, fraction: 1, kind: "route end" },
  ];
  const checkpoints = checkpointStops.map(({ name, fraction }) => ({
    name,
    location: pointAlong(mainRoute, fraction),
    crossed: fraction <= truckFraction,
  }));
  const lastCheckpointIndex = checkpoints.reduce(
    (last, checkpoint, index) => checkpoint.crossed ? index : last,
    -1,
  );
  const detourRequired = tracking?.detour_required ?? true;
  const detourPolyline = !detourRequired
    ? []
    : tracking?.detour_polyline.length
      ? tracking.detour_polyline
      : [
        pointAlong(mainRoute, between(0.35)),
        {
          lat: pointAlong(mainRoute, between(0.5)).lat + 0.06,
          lng: pointAlong(mainRoute, between(0.5)).lng + 0.08,
        },
        pointAlong(mainRoute, between(0.65)),
      ];
  const nearbyTrucks = tracking?.nearby_trucks.length
    ? tracking.nearby_trucks
    : [
      {
        name: "Nearby demo truck 1",
        vehicle_type: "General cargo truck",
        capacity_kg: 12000,
        location: { name: "Along the route · nearby", ...pointAlong(mainRoute, 0.16) },
        matches_cargo: true,
      },
      {
        name: "Nearby demo truck 2",
        vehicle_type: "Covered cargo truck",
        capacity_kg: 18000,
        location: { name: "Along the route · nearby", ...pointAlong(mainRoute, 0.82) },
        matches_cargo: true,
      },
    ];

  return {
    route: mainRoute,
    checkpoints,
    lastCheckpointIndex,
    truckLocation: { name: "Demo delivery truck", ...pointAlong(mainRoute, truckFraction) },
    truckFraction,
    animationRange: [between(0.52), between(0.72)],
    nearbyTrucks,
    detourRequired,
    detourPolyline,
    notice: tracking?.notice ?? "Illustrative route, checkpoints, and truck positions only; not live GPS.",
  };
}

export function candidatePlace(candidate: Record<string, unknown>, key: "pickup" | "drop"): Place | undefined {
  const value = candidate[key];
  if (typeof value !== "object" || value === null) return undefined;
  const place = value as Record<string, unknown>;
  if (
    typeof place.name !== "string"
    || typeof place.lat !== "number"
    || !Number.isFinite(place.lat)
    || typeof place.lng !== "number"
    || !Number.isFinite(place.lng)
  ) return undefined;
  return { name: place.name, lat: place.lat, lng: place.lng };
}
