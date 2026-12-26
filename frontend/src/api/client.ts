import type {
  ManualRiderInput,
  ManualRiderPreview,
  SessionResponse,
  StarterCourseDetail,
  StarterCourseSummary,
  SegmentationInput,
  SegmentationSummary,
  OptimizationJob,
} from '../domain';

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message);
  }
}

async function request(path: string, init: RequestInit = {}): Promise<unknown> {
  const response = await fetch(path, {
    ...init,
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
      ...(init.body ? { 'Content-Type': 'application/json' } : {}),
      ...init.headers,
    },
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    let detail = `Request failed with status ${response.status}.`;
    if (isRecord(payload) && typeof payload.detail === 'string') {
      detail = payload.detail;
    } else if (isRecord(payload) && Array.isArray(payload.detail) && payload.detail.length > 0) {
      const first = payload.detail.find(isRecord);
      if (first && typeof first.msg === 'string') detail = first.msg;
    }
    throw new ApiError(detail, response.status);
  }
  return payload;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function parseCourseSummary(value: unknown): StarterCourseSummary {
  if (!isRecord(value)
    || typeof value.slug !== 'string'
    || typeof value.name !== 'string'
    || typeof value.location !== 'string'
    || typeof value.description !== 'string'
    || !isFiniteNumber(value.distance_m)
    || !isFiniteNumber(value.elevation_gain_m)
    || typeof value.elevation_source !== 'string'
    || typeof value.source_url !== 'string'
    || typeof value.research_url !== 'string'
    || typeof value.is_virtual !== 'boolean') {
    throw new ApiError('The course catalog returned an invalid record.', 502);
  }
  return value as unknown as StarterCourseSummary;
}

function parseCourseDetail(value: unknown): StarterCourseDetail {
  const summary = parseCourseSummary(value);
  if (!isRecord(value)
    || !Number.isInteger(value.point_count)
    || !isFiniteNumber(value.elevation_min_m)
    || !isFiniteNumber(value.elevation_max_m)
    || typeof value.is_loop !== 'boolean'
    || !Array.isArray(value.points)
    || value.points.length < 2) {
    throw new ApiError('The course geometry response is incomplete.', 502);
  }
  const points = value.points;
  if (points.some(point => !isRecord(point)
    || !isFiniteNumber(point.lat)
    || !isFiniteNumber(point.lon)
    || !isFiniteNumber(point.distance_m)
    || !isFiniteNumber(point.elevation_m)
    || !isFiniteNumber(point.gradient_pct))) {
    throw new ApiError('The course geometry contains an invalid point.', 502);
  }
  if (value.point_count !== points.length) {
    throw new ApiError('The course geometry point count does not agree with its data.', 502);
  }
  if (points.some((point, index) => {
    const previous = index > 0 ? points[index - 1] : null;
    return isRecord(point)
      && isRecord(previous)
      && Number(point.distance_m) < Number(previous.distance_m);
  })) {
    throw new ApiError('The course geometry is not ordered by distance.', 502);
  }
  return { ...summary, ...value, points } as StarterCourseDetail;
}

function parseRider(value: unknown): ManualRiderPreview {
  if (!isRecord(value)
    || !isFiniteNumber(value.height_m)
    || !isFiniteNumber(value.weight_kg)
    || typeof value.bike_type !== 'string'
    || !isFiniteNumber(value.bike_mass_kg)
    || !isFiniteNumber(value.system_mass_kg)
    || typeof value.position !== 'string'
    || !isFiniteNumber(value.crr)
    || !isFiniteNumber(value.cda_m2)
    || !isFiniteNumber(value.critical_power_w)
    || !isFiniteNumber(value.w_prime_j)
    || !isFiniteNumber(value.watts_per_kg)
    || !['Road', 'TT', 'Gravel', 'MTB'].includes(value.bike_type as string)) {
    throw new ApiError('The rider response is invalid.', 502);
  }
  return value as unknown as ManualRiderPreview;
}

export async function getSession(): Promise<SessionResponse> {
  const payload = await request('/api/session');
  if (!isRecord(payload)
    || typeof payload.authenticated !== 'boolean'
    || !isRecord(payload.capabilities)
    || Object.values(payload.capabilities).some(value => typeof value !== 'boolean')) {
    throw new ApiError('The session response is invalid.', 502);
  }
  return payload as unknown as SessionResponse;
}

export async function getStarterCourses(): Promise<StarterCourseSummary[]> {
  const payload = await request('/api/courses/starter');
  if (!Array.isArray(payload)) {
    throw new ApiError('The course catalog is invalid.', 502);
  }
  return payload.map(parseCourseSummary);
}

export async function getStarterCourse(slug: string): Promise<StarterCourseDetail> {
  return parseCourseDetail(await request(`/api/courses/starter/${encodeURIComponent(slug)}`));
}

export async function previewManualRider(rider: ManualRiderInput): Promise<ManualRiderPreview> {
  return parseRider(await request('/api/riders/manual/preview', {
    method: 'POST',
    body: JSON.stringify(rider),
  }));
}

export async function previewSegmentation(
  slug: string,
  segmentation: SegmentationInput,
): Promise<SegmentationSummary> {
  const payload = await request(
    `/api/courses/starter/${encodeURIComponent(slug)}/segmentation/preview`,
    { method: 'POST', body: JSON.stringify(segmentation) },
  );
  if (!isRecord(payload)
    || typeof payload.method !== 'string'
    || !Array.isArray(payload.point_segment_ids)
    || !Array.isArray(payload.segments)
    || !Number.isInteger(payload.segment_count)
    || !Number.isInteger(payload.occurrence_count)) {
    throw new ApiError('The segmentation preview is invalid.', 502);
  }
  return payload as unknown as SegmentationSummary;
}

export async function submitOptimization(input: {
  course_slug: string;
  rider: ManualRiderInput;
  segmentation: SegmentationInput;
}): Promise<OptimizationJob> {
  return parseJob(await request('/api/plans/jobs', {
    method: 'POST',
    body: JSON.stringify(input),
  }));
}

export async function getOptimizationJob(jobId: string): Promise<OptimizationJob> {
  return parseJob(await request(`/api/plans/jobs/${encodeURIComponent(jobId)}`));
}

function parseJob(value: unknown): OptimizationJob {
  if (!isRecord(value)
    || typeof value.job_id !== 'string'
    || typeof value.input_fingerprint !== 'string'
    || typeof value.stage !== 'string'
    || !['queued', 'running', 'succeeded', 'failed'].includes(String(value.status))
    || typeof value.submitted_at !== 'string'
    || (value.result !== null && !isRecord(value.result))) {
    throw new ApiError('The optimization job response is invalid.', 502);
  }
  if (value.result !== null) {
    value = { ...value, result: parseResult(value.result) };
  }
  return value as unknown as OptimizationJob;
}

function parseResult(value: unknown): unknown {
  if (!isRecord(value)
    || typeof value.result_id !== 'string'
    || typeof value.input_fingerprint !== 'string'
    || !isRecord(value.course)
    || !isRecord(value.rider)
    || !isRecord(value.segmentation)
    || !isRecord(value.constant)
    || !isRecord(value.variable)
    || !['constant', 'variable'].includes(String(value.recommended_strategy))
    || typeof value.headline !== 'string'
    || typeof value.comparison !== 'string'
    || !Array.isArray(value.course_points)
    || !Array.isArray(value.moments)
    || !Array.isArray(value.recommended_points)
    || !Array.isArray(value.time_comparison_points)
    || value.course_points.length < 2
    || value.moments.length === 0
    || value.recommended_points.length < 2) {
    throw new ApiError('The optimization result is incomplete.', 502);
  }
  const resultPointsValid = value.recommended_points.every(point =>
    isRecord(point)
    && isFiniteNumber(point.distance_m)
    && isFiniteNumber(point.elevation_m)
    && isFiniteNumber(point.gradient_pct)
    && isFiniteNumber(point.power_w)
    && isFiniteNumber(point.speed_kmh)
    && isFiniteNumber(point.w_remaining_j)
    && isFiniteNumber(point.cumulative_time_s)
  );
  const momentsValid = value.moments.every(moment =>
    isRecord(moment)
    && Number.isInteger(moment.number)
    && typeof moment.label === 'string'
    && typeof moment.band === 'string'
    && isFiniteNumber(moment.start_m)
    && isFiniteNumber(moment.end_m)
    && isFiniteNumber(moment.power_w)
    && isFiniteNumber(moment.grade_pct)
    && typeof moment.advice === 'string'
  );
  if (!resultPointsValid || !momentsValid) {
    throw new ApiError('The optimization result contains invalid samples.', 502);
  }
  if (value.time_comparison_points.some(point =>
    !isRecord(point)
    || !isFiniteNumber(point.distance_m)
    || !isFiniteNumber(point.constant_cumulative_time_s)
    || !isFiniteNumber(point.variable_cumulative_time_s)
    || !isFiniteNumber(point.variable_ahead_s)
  )) {
    throw new ApiError('The time comparison contains invalid samples.', 502);
  }
  return value;
}
