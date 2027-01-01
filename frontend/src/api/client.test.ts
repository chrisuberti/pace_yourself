import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  parseCourseDetail,
  previewPowerProfile,
  previewSegmentation,
} from "./client";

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
  afterEach(() => {
    vi.unstubAllGlobals();
  });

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

  it("surfaces FastAPI validation detail arrays", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({
        detail: [
          { msg: "Steep threshold must exceed the flat threshold." },
          { msg: "Gradient and bearing weights must sum to 1." },
        ],
      }),
      { status: 422, headers: { "Content-Type": "application/json" } },
    )));
    await expect(previewSegmentation("course", {
      method: "terrain",
      flat_threshold: 6,
      steep_threshold: 2,
      min_segment_distance_m: 200,
      n_segments: 8,
      max_clusters: 4,
      gradient_weight: 1,
      bearing_weight: 0,
      smoothing_distance_m: 150,
      gradient_clip: 12,
    })).rejects.toThrow(
      "Steep threshold must exceed the flat threshold. Gradient and bearing weights must sum to 1.",
    );
  });
});


describe("power profile response parsing", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("accepts a complete power profile preview", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({
        source: "best_efforts",
        critical_power_w: 280,
        w_prime_j: 20000,
        efforts: [{ duration_s: 300, power_w: 346.7 }],
        curve: [
          { duration_s: 60, power_w: 613.3 },
          { duration_s: 3600, power_w: 280 },
        ],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    )));
    const preview = await previewPowerProfile({
      source: "best_efforts",
      best_efforts: { 300: 346.7 },
    });
    expect(preview.critical_power_w).toBe(280);
    expect(preview.curve).toHaveLength(2);
    expect(preview.efforts[0].duration_s).toBe(300);
  });

  it("rejects a malformed power profile preview", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({
        source: "direct",
        critical_power_w: 280,
        w_prime_j: 20000,
        efforts: [],
        curve: [{ duration_s: 60, power_w: 613.3 }],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    )));
    await expect(previewPowerProfile({
      source: "direct",
      critical_power_w: 280,
      w_prime_j: 20000,
    })).rejects.toThrow(ApiError);
  });
});
