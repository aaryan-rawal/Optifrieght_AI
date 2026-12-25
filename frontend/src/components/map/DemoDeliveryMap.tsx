import { useEffect, useMemo, useState } from "react";
import { CircleMarker, Polyline, Tooltip } from "react-leaflet";
import type { DemoTracking, LatLng, Place } from "../../api/types";
import { buildDemoRoutePlan } from "../../lib/demoRoute";
import { pointAlong } from "../../lib/geo";
import { MapView } from "./MapView";

function AnimatedTruckMarker({
  route,
  range,
}: {
  route: LatLng[];
  range: [number, number];
}) {
  const [fraction, setFraction] = useState((range[0] + range[1]) / 2);

  useEffect(() => {
    let direction = 1;
    const timer = window.setInterval(() => {
      setFraction((current) => {
        const next = current + direction * (range[1] - range[0]) / 8;
        if (next >= range[1] || next <= range[0]) direction *= -1;
        return Math.min(range[1], Math.max(range[0], next));
      });
    }, 900);
    return () => window.clearInterval(timer);
  }, [range]);

  const location = pointAlong(route, fraction);
  return (
    <CircleMarker center={[location.lat, location.lng]} radius={9}
      pathOptions={{ color: "#2563eb", fillColor: "#2563eb", fillOpacity: 0.95 }}>
      <Tooltip>Demo delivery truck · synthetic moving position</Tooltip>
    </CircleMarker>
  );
}

export function DemoDeliveryMap({
  route,
  origin,
  destination,
  pickup,
  drop,
  tracking,
  label,
  height = "24rem",
}: {
  route: LatLng[];
  origin: Place;
  destination: Place;
  pickup?: Place;
  drop?: Place;
  tracking?: DemoTracking | null;
  label: string;
  height?: string;
}) {
  const plan = useMemo(() => buildDemoRoutePlan({
    route, origin, destination, pickup, drop, tracking,
  }), [route, origin, destination, pickup, drop, tracking]);

  return (
    <MapView fit={[
      ...plan.route,
      ...plan.detourPolyline,
      ...plan.checkpoints.map((checkpoint) => checkpoint.location),
      ...plan.nearbyTrucks.filter((truck) => truck.matches_cargo).map((truck) => truck.location),
    ]} label={label} height={height}>
      <Polyline positions={plan.route.map((point) => [point.lat, point.lng])}
        pathOptions={{ color: "#147a70", weight: 5 }} />
      {plan.detourRequired && plan.detourPolyline.length > 1 && <Polyline
        positions={plan.detourPolyline.map((point) => [point.lat, point.lng])}
        pathOptions={{ color: "#d97706", weight: 7, dashArray: "10 8" }}>
        <Tooltip>Illustrative driver detour · demo only</Tooltip>
      </Polyline>}
      {plan.checkpoints.map((checkpoint, index) => <CircleMarker
        key={checkpoint.name}
        center={[checkpoint.location.lat, checkpoint.location.lng]}
        radius={index === 0 || index === plan.checkpoints.length - 1 ? 7 : checkpoint.crossed ? 7 : 5}
        pathOptions={{
          color: index === 0 ? "#147a70"
            : index === plan.checkpoints.length - 1 ? "#b44f42"
              : checkpoint.crossed ? "#147a70" : "#596579",
        }}>
        <Tooltip>{checkpoint.name} · {checkpoint.crossed ? "Demo checkpoint crossed" : "Upcoming demo checkpoint"}</Tooltip>
      </CircleMarker>)}
      {plan.nearbyTrucks.filter((truck) => truck.matches_cargo).map((truck) => (
        <CircleMarker key={truck.name} center={[truck.location.lat, truck.location.lng]} radius={6}
          pathOptions={{ color: "#7c3aed", fillColor: "#7c3aed", fillOpacity: 0.75 }}>
          <Tooltip>{truck.name} · cargo-compatible demo vehicle</Tooltip>
        </CircleMarker>
      ))}
      <AnimatedTruckMarker route={plan.route} range={plan.animationRange} />
    </MapView>
  );
}
