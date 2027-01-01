import { describe, expect, it } from "vitest";
import { steppedIntervalPath } from "./chart-layout";
import type { CoursePoint } from "./domain";
import {
  elevationPath,
  groupedCategoryTargets,
  intervalEndIndex,
  intervalWeightedPower,
  nearestGeographicPoint,
  nearestPointIndex,
  powerDurationGeometry,
  routePath,
  segmentAtPoint,
  segmentForPointIndex,
  segmentVisual,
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

  it("finds map points by geographic rather than degree distance", () => {
    const nearRoutePoints: CoursePoint[] = [
      { lat: 47.00008, lon: 0, distance_m: 0, elevation_m: 0, gradient_pct: 0 },
      { lat: 47, lon: 0.0001, distance_m: 8, elevation_m: 0, gradient_pct: 0 },
    ];

    expect(nearestGeographicPoint(nearRoutePoints, 47, 0)).toBe(1);
  });

  it("projects route and elevation geometry to finite SVG paths", () => {
    const route = routePath(points, 120, 70);
    const elevation = elevationPath(points, 1000, 120);

    expect(route).toMatch(/^M/);
    expect(elevation).toMatch(/^M/);
    expect(route).not.toContain("NaN");
    expect(elevation).not.toContain("Infinity");
  });

  it("groups traveled intervals only and duration-weights targets to the nearest 5 watts", () => {
    const result = {
      recommended_points: [
        { distance_m: 0, elevation_m: 0, gradient_pct: 0, power_w: 200, speed_kmh: 20, w_remaining_j: 20000, cumulative_time_s: 0 },
        { distance_m: 0, elevation_m: 0, gradient_pct: -3, power_w: 200, speed_kmh: 20, w_remaining_j: 20000, cumulative_time_s: 0 },
        { distance_m: 100, elevation_m: 3, gradient_pct: 3, power_w: 310, speed_kmh: 20, w_remaining_j: 19000, cumulative_time_s: 10 },
        { distance_m: 200, elevation_m: 6, gradient_pct: 3, power_w: 340, speed_kmh: 20, w_remaining_j: 17000, cumulative_time_s: 40 },
      ],
    };
    expect(groupedCategoryTargets(result)).toEqual([{
      id: "climb",
      label: "Climb",
      color: "#ff7f0e",
      power_w: 335,
      duration_s: 40,
      distance_m: 200,
      occurrences: 1,
    }]);
  });

  it("uses the result sample ending the interval, including exact boundaries", () => {
    const samples = [{ distance_m: 0 }, { distance_m: 100 }, { distance_m: 220 }];
    expect(intervalEndIndex(samples, 25)).toBe(1);
    expect(intervalEndIndex(samples, 100)).toBe(1);
    expect(intervalEndIndex(samples, 101, 1)).toBe(2);
  });

  it("holds each power target over its preceding interval without drawing ramps", () => {
    expect(steppedIntervalPath([200, 300, 260], (index) => index * 10, (value) => 400 - value))
      .toBe("M0.00,100.00H10.00V140.00H20.00");
  });

  it("uses recurring terrain IDs instead of occurrence order", () => {
    const summary = {
      method: "terrain" as const,
      params: {},
      segment_count: 2,
      occurrence_count: 3,
      point_segment_ids: [2, 2, 3, 2],
      segments: [
        { sequence: 1, segment_id: 2, occurrence: 1, terrain: "flat", start_m: 0, end_m: 100, distance_m: 100, gradient_pct: 0, elevation_m: 1 },
        { sequence: 2, segment_id: 3, occurrence: 1, terrain: "climb", start_m: 100, end_m: 150, distance_m: 50, gradient_pct: 3, elevation_m: 2 },
        { sequence: 3, segment_id: 2, occurrence: 2, terrain: "flat", start_m: 150, end_m: 250, distance_m: 100, gradient_pct: 0, elevation_m: 1 },
      ],
    };
    const flatFirst = segmentVisual(summary, summary.segments[0]);
    const flatAgain = segmentVisual(summary, summary.segments[2]);
    const climb = segmentVisual(summary, summary.segments[1]);

    expect(flatAgain).toEqual(flatFirst);
    expect(flatFirst).toMatchObject({ number: 3, color: "#95a5a6", label: "Flat" });
    expect(climb).toMatchObject({ number: 4, color: "#ff7f0e", label: "Climb" });
    expect(segmentAtPoint(summary, 3)).toBe(summary.segments[1]);
  });

  it("weights the interval ending at each result point and clips section overlap", () => {
    const points = [
      { distance_m: 0, elevation_m: 0, gradient_pct: 0, power_w: 200, speed_kmh: 20, w_remaining_j: 20000, cumulative_time_s: 0 },
      { distance_m: 100, elevation_m: 0, gradient_pct: 0, power_w: 300, speed_kmh: 20, w_remaining_j: 19000, cumulative_time_s: 10 },
      { distance_m: 200, elevation_m: 0, gradient_pct: 0, power_w: 400, speed_kmh: 20, w_remaining_j: 18000, cumulative_time_s: 30 },
    ];
    expect(intervalWeightedPower(points, 0, 200)).toBeCloseTo(366.667, 3);
    expect(intervalWeightedPower(points, 50, 150)).toBeCloseTo(366.667, 3);
  });

  it("resolves the selected point's segment for each segmentation method", () => {
    const terrain = {
      method: "terrain" as const,
      params: {},
      segment_count: 2,
      occurrence_count: 3,
      point_segment_ids: [2, 2, 3, 2],
      segments: [
        { sequence: 1, segment_id: 2, occurrence: 1, terrain: "flat", start_m: 0, end_m: 100, distance_m: 100, gradient_pct: 0, elevation_m: 1 },
        { sequence: 2, segment_id: 3, occurrence: 1, terrain: "climb", start_m: 100, end_m: 150, distance_m: 50, gradient_pct: 3, elevation_m: 2 },
        { sequence: 3, segment_id: 2, occurrence: 2, terrain: "flat", start_m: 150, end_m: 250, distance_m: 100, gradient_pct: 0, elevation_m: 1 },
      ],
    };
    expect(segmentForPointIndex(terrain, 0, 0)).toBe(terrain.segments[0]);
    expect(segmentForPointIndex(terrain, 2, 100)).toBe(terrain.segments[1]);
    expect(segmentForPointIndex(terrain, 3, 250)).toBe(terrain.segments[2]);

    const equal = {
      method: "equal" as const,
      params: {},
      segment_count: 2,
      occurrence_count: 2,
      point_segment_ids: [1, 2, 2],
      segments: [
        { sequence: 1, segment_id: 1, occurrence: null, terrain: "flat", start_m: 0, end_m: 100, distance_m: 100, gradient_pct: 0, elevation_m: 1 },
        { sequence: 2, segment_id: 2, occurrence: null, terrain: "climb", start_m: 100, end_m: 250, distance_m: 150, gradient_pct: 3, elevation_m: 2 },
      ],
    };
    // Equal sections use the assigned sequence even near an idealized boundary.
    expect(segmentForPointIndex(equal, 0, 0)).toBe(equal.segments[0]);
    expect(segmentForPointIndex(equal, 1, 99)).toBe(equal.segments[1]);
    expect(segmentVisual(equal, equal.segments[0])).toMatchObject({ number: 1, label: "Section 1" });
    expect(segmentVisual(equal, equal.segments[1])).toMatchObject({ number: 2, label: "Section 2" });
  });

  it("returns undefined for a point with no segment mapping", () => {
    const summary = {
      method: "clustering" as const,
      params: {},
      segment_count: 1,
      occurrence_count: 1,
      point_segment_ids: [0, 99],
      segments: [
        { sequence: 1, segment_id: 0, occurrence: 1, terrain: "flat", start_m: 0, end_m: 100, distance_m: 100, gradient_pct: 0, elevation_m: 1 },
      ],
    };
    expect(segmentForPointIndex(summary, 0, 0)).toBe(summary.segments[0]);
    expect(segmentForPointIndex(summary, 1, 50)).toBeUndefined();
    expect(segmentForPointIndex(summary, 5, 50)).toBeUndefined();
    expect(segmentForPointIndex(summary, -1, 50)).toBeUndefined();
  });
});


describe("power duration chart geometry", () => {
  const curve = [
    { duration_s: 60, power_w: 613 },
    { duration_s: 300, power_w: 347 },
    { duration_s: 3600, power_w: 280 },
    { duration_s: 14400, power_w: 261 },
  ];
  const efforts = [
    { duration_s: 300, power_w: 347 },
    { duration_s: 1200, power_w: 297 },
  ];

  it("builds a path and places CP and effort markers inside the plot", () => {
    const geometry = powerDurationGeometry(curve, efforts, 280, 320, 150);
    expect(geometry.path.startsWith("M")).toBe(true);
    expect(geometry.path.match(/L/g)).toHaveLength(curve.length - 1);
    expect(geometry.cpY).toBeGreaterThan(0);
    expect(geometry.cpY).toBeLessThan(150);
    expect(geometry.markers).toHaveLength(2);
    for (const marker of geometry.markers) {
      expect(marker.x).toBeGreaterThanOrEqual(0);
      expect(marker.x).toBeLessThanOrEqual(320);
      expect(marker.y).toBeGreaterThanOrEqual(0);
      expect(marker.y).toBeLessThanOrEqual(150);
    }
    // Log duration axis: the 20-minute marker sits right of the 5-minute one.
    expect(geometry.markers[1].x).toBeGreaterThan(geometry.markers[0].x);
    // Higher power sits higher on the chart (smaller y).
    expect(geometry.markers[0].y).toBeLessThan(geometry.markers[1].y);
  });

  it("handles an empty profile without NaN geometry", () => {
    const geometry = powerDurationGeometry([], [], 250, 320, 150);
    expect(geometry.path).toBe("");
    expect(geometry.markers).toEqual([]);
    expect(Number.isFinite(geometry.cpY)).toBe(true);
  });
});
