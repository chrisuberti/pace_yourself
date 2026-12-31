import { describe, expect, it } from "vitest";
import type { CoursePoint, RacePlanResult } from "./domain";
import {
  elevationPath,
  groupedCategoryTargets,
  nearestPointIndex,
  routePath,
} from "./domain";

const points: CoursePoint[] = [
  { lat: 47.0, lon: -122.1, distance_m: 0, elevation_m: 10, gradient_pct: 0 },
  { lat: 47.1, lon: -122.0, distance_m: 500, elevation_m: 40, gradient_pct: 6 },
  { lat: 47.2, lon: -122.2, distance_m: 1000, elevation_m: 20, gradient_pct: -4 },
];

describe("course geometry helpers", () => {
  it("finds the closest point by progress", () => {
    expect(nearestPointIndex(points, 0)).toBe(0);
    expect(nearestPointIndex(points, 0.48)).toBe(1);
    expect(nearestPointIndex(points, 1)).toBe(2);
  });

  it("projects route and elevation geometry to finite SVG paths", () => {
    const route = routePath(points, 120, 70);
    const elevation = elevationPath(points, 1000, 120);

    expect(route).toMatch(/^M/);
    expect(elevation).toMatch(/^M/);
    expect(route).not.toContain("NaN");
    expect(elevation).not.toContain("Infinity");
  });

  it("duration-weights category targets and rounds them to 5 watts", () => {
    const result = {
      recommended_points: [
        { distance_m: 0, elevation_m: 0, gradient_pct: 3, power_w: 300, speed_kmh: 20, w_remaining_j: 20000, cumulative_time_s: 0 },
        { distance_m: 100, elevation_m: 3, gradient_pct: 3, power_w: 340, speed_kmh: 20, w_remaining_j: 19000, cumulative_time_s: 10 },
        { distance_m: 200, elevation_m: 6, gradient_pct: 3, power_w: 340, speed_kmh: 20, w_remaining_j: 17000, cumulative_time_s: 40 },
      ],
    } as RacePlanResult;
    expect(groupedCategoryTargets(result)).toEqual([{
      id: "climb",
      label: "Climb",
      color: "#d9481f",
      power_w: 330,
      duration_s: 40,
      distance_m: 200,
      occurrences: 1,
    }]);
  });
});
