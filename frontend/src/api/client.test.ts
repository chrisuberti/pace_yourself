import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  parseCourseDetail,
  previewSegmentation,
  uploadCourse,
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

  it("uploads a course and validates the returned geometry", async () => {
    const course = {
      ...summary,
      slug: "upload-synthetic",
      point_count: 2,
      elevation_min_m: 22,
      elevation_max_m: 23,
      is_loop: false,
      points: [point, { ...point, distance_m: 100, elevation_m: 23 }],
    };
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify(course),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);

    await expect(uploadCourse("Synthetic course", "lat,lon,ele\n..."))
      .resolves.toMatchObject({ slug: "upload-synthetic" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/courses/upload",
      expect.objectContaining({
        method: "POST",
        credentials: "same-origin",
        body: JSON.stringify({
          name: "Synthetic course",
          csv: "lat,lon,ele\n...",
        }),
      }),
    );
  });

  it("surfaces actionable CSV validation feedback to the upload form", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({
        detail: "CSV must include latitude and longitude columns (`lat`, `lon`) and an elevation column (`altitude` or `ele`).",
      }),
      { status: 422, headers: { "Content-Type": "application/json" } },
    )));

    await expect(uploadCourse("Broken course", "not a course"))
      .rejects.toThrow(
        "CSV must include latitude and longitude columns (`lat`, `lon`) and an elevation column (`altitude` or `ele`).",
      );
  });
});
