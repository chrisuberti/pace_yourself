import { describe, expect, it } from "vitest";
import type { CoursePoint } from "./domain";
import { elevationPath, nearestPointIndex, routePath } from "./domain";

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
});
