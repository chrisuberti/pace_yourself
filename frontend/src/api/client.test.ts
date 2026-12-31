import { describe, expect, it } from "vitest";
import { ApiError, parseCourseDetail } from "./client";

const point = {
  lat: 47.58,
  lon: -122.23,
  distance_m: 0,
  elevation_m: 22,
  gradient_pct: 0,
};

const summary = {
  slug: "course",
  name: "Course",
  location: "Somewhere",
  description: "A course.",
  distance_m: 100,
  elevation_gain_m: 10,
  elevation_source: "fixture",
  source_url: "https://example.test/source",
  research_url: "https://example.test/research",
  is_virtual: false,
};

describe("course response parsing", () => {
  it("preserves a complete course geometry response", () => {
    const course = parseCourseDetail({
      ...summary,
      point_count: 2,
      elevation_min_m: 22,
      elevation_max_m: 23,
      is_loop: false,
      points: [
        point,
        { ...point, distance_m: 100, elevation_m: 23 },
      ],
    });
    expect(course.points).toHaveLength(2);
    expect(course.distance_m).toBe(100);
  });

  it("rejects inconsistent point counts and descending distance", () => {
    expect(() => parseCourseDetail({
      ...summary,
      point_count: 3,
      elevation_min_m: 22,
      elevation_max_m: 23,
      is_loop: false,
      points: [point, { ...point, distance_m: 100 }],
    })).toThrow(ApiError);

    expect(() => parseCourseDetail({
      ...summary,
      point_count: 2,
      elevation_min_m: 22,
      elevation_max_m: 23,
      is_loop: false,
      points: [
        { ...point, distance_m: 100 },
        point,
      ],
    })).toThrow("not ordered by distance");
  });
});
