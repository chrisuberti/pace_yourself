import type {
  CourseDetail,
  CoursePoint,
  ManualRiderInput,
  ManualRiderPreview,
  OptimizationJob,
  SegmentationInput,
  SegmentationSummary,
  SessionResponse,
  StarterCourseDetail,
  StarterCourseSummary,
} from "../domain";

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

async function request(path: string, init: RequestInit = {}): Promise<unknown> {
  const response = await fetch(path, {
    ...init,
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    let message = `Request failed with status ${response.status}.`;
    if (isRecord(payload) && typeof payload.detail === "string") {
      message = payload.detail;
    } else if (isRecord(payload) && Array.isArray(payload.detail)) {
      const messages = payload.detail
        .filter(isRecord)
        .map((detail) => typeof detail.msg === "string" ? detail.msg : null)
        .filter((detail): detail is string => detail !== null);
      if (messages.length > 0) {
        message = [...new Set(messages)].join(" ");
      }
    }
    throw new ApiError(message, response.status);
  }
  return payload;
}

function parseCourseSummary(value: unknown): StarterCourseSummary {
  if (!isRecord(value)
    || typeof value.slug !== "string"
    || typeof value.name !== "string"
    || typeof value.location !== "string"
    || typeof value.description !== "string"
    || !isFiniteNumber(value.distance_m)
    || !isFiniteNumber(value.elevation_gain_m)
    || typeof value.elevation_source !== "string"
    || typeof value.source_url !== "string"
    || typeof value.research_url !== "string"
    || typeof value.is_virtual !== "boolean") {
    throw new ApiError("The course catalog returned an invalid record.", 502);
  }
  return value as unknown as StarterCourseSummary;
}

function parsePoint(value: unknown): CoursePoint {
  if (!isRecord(value)
    || !isFiniteNumber(value.lat)
    || !isFiniteNumber(value.lon)
    || !isFiniteNumber(value.distance_m)
    || !isFiniteNumber(value.elevation_m)
    || !isFiniteNumber(value.gradient_pct)) {
    throw new ApiError("The course geometry contains an invalid point.", 502);
  }
  return value as unknown as CoursePoint;
}

export function parseCourseDetail(value: unknown): StarterCourseDetail {
  const summary = parseCourseSummary(value);
  if (!isRecord(value)
    || !Number.isInteger(value.point_count)
    || !isFiniteNumber(value.elevation_min_m)
    || !isFiniteNumber(value.elevation_max_m)
    || typeof value.is_loop !== "boolean"
    || !Array.isArray(value.points)
    || value.points.length < 2) {
    throw new ApiError("The course geometry response is incomplete.", 502);
  }
  const points = value.points.map(parsePoint);
  if (value.point_count !== points.length) {
    throw new ApiError(
      "The course geometry point count does not agree with its data.",
      502,
    );
  }
  if (points.some((point, index) => (
    index > 0 && point.distance_m < points[index - 1].distance_m
  ))) {
    throw new ApiError("The course geometry is not ordered by distance.", 502);
  }
  return {
    ...summary,
    point_count: value.point_count as number,
    elevation_min_m: value.elevation_min_m,
    elevation_max_m: value.elevation_max_m,
    is_loop: value.is_loop,
    points,
  };
}

export async function getSession(): Promise<SessionResponse> {
  const payload = await request("/api/session");
  if (!isRecord(payload)
    || typeof payload.authenticated !== "boolean"
    || !isRecord(payload.capabilities)
    || Object.values(payload.capabilities).some(
      (value) => typeof value !== "boolean",
    )) {
    throw new ApiError("The session response is invalid.", 502);
  }
  return payload as unknown as SessionResponse;
}

export async function getStarterCourses(): Promise<StarterCourseSummary[]> {
  const payload = await request("/api/courses/starter");
  if (!Array.isArray(payload)) {
    throw new ApiError("The course catalog is invalid.", 502);
  }
  return payload.map(parseCourseSummary);
}

export async function getStarterCourse(slug: string): Promise<StarterCourseDetail> {
  return parseCourseDetail(
    await request(`/api/courses/starter/${encodeURIComponent(slug)}`),
  );
}

export async function uploadCourse(
  name: string,
  csv: string,
): Promise<CourseDetail> {
  return parseCourseDetail(await request("/api/courses/upload", {
    method: "POST",
    body: JSON.stringify({ name, csv }),
  }));
}

export async function previewSegmentation(
  slug: string,
  segmentation: SegmentationInput,
): Promise<SegmentationSummary> {
  const payload = await request(
    `/api/courses/starter/${encodeURIComponent(slug)}/segmentation/preview`,
    { method: "POST", body: JSON.stringify(segmentation) },
  );
  if (!isRecord(payload)
    || !["terrain", "equal", "clustering"].includes(String(payload.method))
    || !Array.isArray(payload.point_segment_ids)
    || !Array.isArray(payload.segments)
    || !Number.isInteger(payload.segment_count)
    || !Number.isInteger(payload.occurrence_count)) {
    throw new ApiError("The segmentation preview is invalid.", 502);
  }
  return payload as unknown as SegmentationSummary;
}

export async function previewCourseSegmentation(
  course: CourseDetail,
  segmentation: SegmentationInput,
): Promise<SegmentationSummary> {
  const payload = await request("/api/courses/segmentation/preview", {
    method: "POST",
    body: JSON.stringify({ course, segmentation }),
  });
  if (!isRecord(payload)
    || !["terrain", "equal", "clustering"].includes(String(payload.method))
    || !Array.isArray(payload.point_segment_ids)
    || !Array.isArray(payload.segments)
    || !Number.isInteger(payload.segment_count)
    || !Number.isInteger(payload.occurrence_count)) {
    throw new ApiError("The segmentation preview is invalid.", 502);
  }
  return payload as unknown as SegmentationSummary;
}

export async function previewManualRider(
  rider: ManualRiderInput,
): Promise<ManualRiderPreview> {
  const payload = await request("/api/riders/manual/preview", {
    method: "POST",
    body: JSON.stringify(rider),
  });
  if (!isRecord(payload)
    || !isFiniteNumber(payload.system_mass_kg)
    || !isFiniteNumber(payload.cda_m2)
    || !isFiniteNumber(payload.watts_per_kg)
    || !isFiniteNumber(payload.critical_power_w)) {
    throw new ApiError("The rider response is invalid.", 502);
  }
  return payload as unknown as ManualRiderPreview;
}

function parseJob(payload: unknown): OptimizationJob {
  if (!isRecord(payload)
    || typeof payload.job_id !== "string"
    || typeof payload.stage !== "string"
    || !["queued", "running", "succeeded", "failed"].includes(String(payload.status))
    || (payload.result !== null && !isRecord(payload.result))) {
    throw new ApiError("The optimization job response is invalid.", 502);
  }
  if (payload.result !== null) {
    const result = payload.result;
    if (!Array.isArray(result.recommended_points)
      || !Array.isArray(result.time_comparison_points)
      || !isRecord(result.constant)
      || !isRecord(result.variable)
      || !isRecord(result.rider)
      || typeof result.headline !== "string") {
      throw new ApiError("The optimization result is incomplete.", 502);
    }
  }
  return payload as unknown as OptimizationJob;
}

export async function submitOptimization(input: {
  course?: CourseDetail;
  course_slug?: string;
  rider: ManualRiderInput;
  segmentation: SegmentationInput;
}): Promise<OptimizationJob> {
  return parseJob(await request("/api/plans/jobs", {
    method: "POST",
    body: JSON.stringify(input),
  }));
}

export async function getOptimizationJob(jobId: string): Promise<OptimizationJob> {
  return parseJob(
    await request(`/api/plans/jobs/${encodeURIComponent(jobId)}`),
  );
}
