export interface CoursePoint {
  lat: number;
  lon: number;
  distance_m: number;
  elevation_m: number;
  gradient_pct: number;
}

export interface StarterCourseSummary {
  slug: string;
  name: string;
  location: string;
  description: string;
  distance_m: number;
  elevation_gain_m: number;
  elevation_source: string;
  source_url: string;
  research_url: string;
  is_virtual: boolean;
}

export interface StarterCourseDetail extends StarterCourseSummary {
  point_count: number;
  elevation_min_m: number;
  elevation_max_m: number;
  is_loop: boolean;
  points: CoursePoint[];
}

export interface SessionResponse {
  authenticated: boolean;
  capabilities: {
    starter_courses: boolean;
    manual_rider: boolean;
    optimization: boolean;
    strava: boolean;
  };
}

export type BikeType = "Road" | "TT" | "Gravel" | "MTB";

export interface ManualRiderInput {
  height_m: number;
  weight_kg: number;
  bike_type: BikeType;
  bike_mass_kg: number;
  position: string;
  crr: number;
  critical_power_w: number;
  w_prime_j: number;
}

export interface ManualRiderPreview extends ManualRiderInput {
  system_mass_kg: number;
  cda_m2: number;
  watts_per_kg: number;
}

export type SegmentationMethod = "terrain" | "equal" | "clustering";

export interface SegmentationInput {
  method: SegmentationMethod;
  flat_threshold: number;
  steep_threshold: number;
  min_segment_distance_m: number;
  n_segments: number;
  max_clusters: number;
  gradient_weight: number;
  bearing_weight: number;
  smoothing_distance_m: number;
  gradient_clip: number;
}

export interface SegmentSummary {
  sequence: number;
  segment_id: number | null;
  occurrence: number | null;
  terrain: string;
  start_m: number;
  end_m: number;
  distance_m: number;
  gradient_pct: number;
  elevation_m: number | null;
}

export interface SegmentationSummary {
  method: SegmentationMethod;
  params: Record<string, number | string>;
  segment_count: number;
  occurrence_count: number;
  point_segment_ids: number[];
  segments: SegmentSummary[];
}

export interface SegmentVisual {
  number: number;
  color: string;
  label: string;
}

export interface StrategySummary {
  power_w: number | null;
  average_power_w: number;
  elapsed_seconds: number;
  total_work_j: number;
}

export interface ResultPoint {
  distance_m: number;
  elevation_m: number;
  gradient_pct: number;
  power_w: number;
  speed_kmh: number;
  w_remaining_j: number;
  cumulative_time_s: number;
}

export interface ResultMoment {
  number: number;
  label: string;
  band: string;
  start_m: number;
  end_m: number;
  power_w: number;
  grade_pct: number;
  advice: string;
  start_index: number;
  stop_index: number;
}

export interface TimeComparisonPoint {
  distance_m: number;
  constant_cumulative_time_s: number;
  variable_cumulative_time_s: number;
  variable_ahead_s: number;
}

export interface RacePlanResult {
  result_id: string;
  input_fingerprint: string;
  course: StarterCourseSummary;
  course_points: CoursePoint[];
  rider: ManualRiderPreview;
  segmentation: SegmentationSummary;
  recommended_strategy: "constant" | "variable";
  headline: string;
  comparison: string;
  constant: StrategySummary;
  variable: StrategySummary;
  moments: ResultMoment[];
  recommended_points: ResultPoint[];
  time_comparison_points: TimeComparisonPoint[];
}

export interface OptimizationJob {
  job_id: string;
  input_fingerprint: string;
  status: "queued" | "running" | "succeeded" | "failed";
  stage: string;
  submitted_at: string;
  started_at: string | null;
  completed_at: string | null;
  progress_available: false;
  result: RacePlanResult | null;
  error: string | null;
}

export const DEFAULT_SEGMENTATION: SegmentationInput = {
  method: "terrain",
  flat_threshold: 2,
  steep_threshold: 6,
  min_segment_distance_m: 200,
  n_segments: 8,
  max_clusters: 4,
  gradient_weight: 0.8,
  bearing_weight: 0.2,
  smoothing_distance_m: 150,
  gradient_clip: 12,
};

export const BIKE_OPTIONS: {
  label: string;
  value: BikeType;
  mass: number;
  crr: number;
  positions: string[];
}[] = [
  { label: "Road", value: "Road", mass: 8.5, crr: 0.004, positions: ["Hoods", "Drops", "Aero"] },
  { label: "TT / Tri", value: "TT", mass: 9.5, crr: 0.003, positions: ["Aero"] },
  { label: "Gravel", value: "Gravel", mass: 10.5, crr: 0.008, positions: ["Hoods", "Drops"] },
  { label: "MTB", value: "MTB", mass: 12.5, crr: 0.012, positions: ["Flat"] },
];

export const DEFAULT_RIDER: ManualRiderPreview = {
  height_m: 1.78,
  weight_kg: 80,
  bike_type: "Road",
  bike_mass_kg: 8.5,
  position: "Hoods",
  crr: 0.004,
  critical_power_w: 250,
  w_prime_j: 20000,
  system_mass_kg: 88.5,
  cda_m2: 0.356,
  watts_per_kg: 3.125,
};

export type RiderType = "time_trialist" | "sprinter" | "all_rounder";

export type PowerProfileSource = "direct" | "rider_type" | "best_efforts";

export interface PowerProfileInput {
  source: PowerProfileSource;
  critical_power_w?: number | null;
  w_prime_j?: number | null;
  rider_type?: RiderType | null;
  best_efforts?: Record<number, number> | null;
}

export interface PowerDurationPoint {
  duration_s: number;
  power_w: number;
}

export interface PowerProfilePreview {
  source: PowerProfileSource;
  critical_power_w: number;
  w_prime_j: number;
  efforts: PowerDurationPoint[];
  curve: PowerDurationPoint[];
}

export const RIDER_TYPE_OPTIONS: { value: RiderType; label: string }[] = [
  { value: "time_trialist", label: "Time trialist" },
  { value: "all_rounder", label: "All-rounder" },
  { value: "sprinter", label: "Sprinter" },
];

export const POWER_SOURCE_OPTIONS: { value: PowerProfileSource; label: string }[] = [
  { value: "direct", label: "Direct CP / W′" },
  { value: "rider_type", label: "Rider Type" },
  { value: "best_efforts", label: "Best efforts" },
];

export const BEST_EFFORT_FIELDS: {
  duration_s: number;
  label: string;
  default_power_w: number;
}[] = [
  { duration_s: 30, label: "30 sec", default_power_w: 800 },
  { duration_s: 60, label: "1 min", default_power_w: 500 },
  { duration_s: 120, label: "2 min", default_power_w: 400 },
  { duration_s: 300, label: "5 min", default_power_w: 320 },
  { duration_s: 1200, label: "20 min", default_power_w: 270 },
];

export function powerSourceLabel(source: PowerProfileSource): string {
  return POWER_SOURCE_OPTIONS.find((option) => option.value === source)?.label
    ?? source;
}

export interface PowerDurationGeometry {
  path: string;
  cpY: number;
  markers: { x: number; y: number }[];
}

/** Geometry for the power-duration chart: log duration axis, linear power. */
export function powerDurationGeometry(
  curve: PowerDurationPoint[],
  efforts: PowerDurationPoint[],
  criticalPowerW: number,
  width: number,
  height: number,
  padding = 10,
): PowerDurationGeometry {
  const all = [...curve, ...efforts];
  if (all.length === 0) return { path: "", cpY: height - padding, markers: [] };
  const durations = all.map((point) => Math.max(point.duration_s, 1));
  const minLog = Math.log10(Math.min(...durations));
  const maxLog = Math.log10(Math.max(...durations));
  const logRange = maxLog - minLog || 1;
  const powers = all.map((point) => point.power_w);
  const maxPower = Math.max(...powers, criticalPowerW) * 1.05;
  const minPower = Math.max(
    0,
    Math.min(...powers, criticalPowerW) - (maxPower * 0.05),
  );
  const powerRange = maxPower - minPower || 1;
  const x = (durationS: number) => padding
    + ((Math.log10(Math.max(durationS, 1)) - minLog) / logRange)
      * (width - padding * 2);
  const y = (powerW: number) => padding
    + (1 - (powerW - minPower) / powerRange) * (height - padding * 2);
  const path = curve
    .map((point, index) => (
      `${index === 0 ? "M" : "L"}${x(point.duration_s).toFixed(2)},${y(point.power_w).toFixed(2)}`
    ))
    .join(" ");
  return {
    path,
    cpY: y(criticalPowerW),
    markers: efforts.map((point) => ({ x: x(point.duration_s), y: y(point.power_w) })),
  };
}

export function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

export function nearestPointIndex(
  points: CoursePoint[],
  progress: number,
): number {
  if (points.length === 0) return -1;
  const start = points[0].distance_m;
  const end = points[points.length - 1].distance_m;
  const target = start + clamp(progress, 0, 1) * (end - start);

  let low = 0;
  let high = points.length - 1;
  while (low < high) {
    const middle = Math.floor((low + high) / 2);
    if (points[middle].distance_m < target) low = middle + 1;
    else high = middle;
  }
  if (low === 0) return 0;
  return Math.abs(points[low - 1].distance_m - target)
    <= Math.abs(points[low].distance_m - target)
    ? low - 1
    : low;
}

export function nearestGeographicPoint(
  points: CoursePoint[],
  lat: number,
  lon: number,
): number {
  let nearest = 0;
  let best = Number.POSITIVE_INFINITY;
  points.forEach((point, index) => {
    const latRadians = lat * Math.PI / 180;
    const pointLatRadians = point.lat * Math.PI / 180;
    const latDelta = pointLatRadians - latRadians;
    const lonDelta = (point.lon - lon) * Math.PI / 180;
    const haversine = Math.sin(latDelta / 2) ** 2
      + Math.cos(latRadians) * Math.cos(pointLatRadians)
        * Math.sin(lonDelta / 2) ** 2;
    const boundedHaversine = Math.min(1, Math.max(0, haversine));
    const distance = 2 * Math.atan2(
      Math.sqrt(boundedHaversine),
      Math.sqrt(1 - boundedHaversine),
    );
    if (distance < best) {
      best = distance;
      nearest = index;
    }
  });
  return nearest;
}

export function routePath(
  points: CoursePoint[],
  width: number,
  height: number,
  padding = 8,
): string {
  if (points.length === 0) return "";
  const latitudes = points.map((point) => point.lat);
  const longitudes = points.map((point) => point.lon);
  const minLat = Math.min(...latitudes);
  const maxLat = Math.max(...latitudes);
  const minLon = Math.min(...longitudes);
  const maxLon = Math.max(...longitudes);
  const lonRange = maxLon - minLon || 1;
  const latRange = maxLat - minLat || 1;
  const drawableWidth = width - padding * 2;
  const drawableHeight = height - padding * 2;

  return points.map((point, index) => {
    const x = padding + ((point.lon - minLon) / lonRange) * drawableWidth;
    const y = padding + (1 - (point.lat - minLat) / latRange) * drawableHeight;
    return `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
  }).join(" ");
}

export function elevationPath(
  points: CoursePoint[],
  width: number,
  height: number,
  top = 8,
  bottom = 10,
  left = 0,
  right = 0,
): string {
  if (points.length === 0) return "";
  const minElevation = Math.min(...points.map((point) => point.elevation_m));
  const maxElevation = Math.max(...points.map((point) => point.elevation_m));
  const range = maxElevation - minElevation || 1;
  const distanceStart = points[0].distance_m;
  const distanceRange = points[points.length - 1].distance_m - distanceStart || 1;
  const drawableHeight = height - top - bottom;

  return points.map((point, index) => {
    const x = left
      + ((point.distance_m - distanceStart) / distanceRange)
        * (width - left - right);
    const y = top
      + (1 - (point.elevation_m - minElevation) / range) * drawableHeight;
    return `${index === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
  }).join(" ");
}

export function formatDistance(metres: number): string {
  return metres >= 1000
    ? `${(metres / 1000).toFixed(1)} km`
    : `${Math.round(metres)} m`;
}

export function formatKilometres(metres: number): string {
  return `${(metres / 1000).toFixed(1)} km`;
}

export function formatElevation(metres: number): string {
  return `${Math.round(metres)} m`;
}

export function formatElapsedTime(seconds: number): string {
  const rounded = Math.round(seconds);
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const remainder = rounded % 60;
  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`
    : `${minutes}:${String(remainder).padStart(2, "0")}`;
}

export function compactCourseName(name: string): string {
  return name
    .replace(" Loop CCW", "")
    .replace(" Full Loop", "")
    .replace(" to Cookie Cabin", "")
    .replace(" Official", "");
}

export function categoryForGrade(grade: number): {
  id: string;
  label: string;
  color: string;
} {
  if (grade > 6) return { id: "steep-climb", label: "Steep climb", color: "#d62728" };
  if (grade > 2) return { id: "climb", label: "Climb", color: "#ff7f0e" };
  if (grade >= -2) return { id: "rolling", label: "Rolling / flat", color: "#95a5a6" };
  if (grade >= -6) return { id: "descent", label: "Descent", color: "#1f77b4" };
  return { id: "steep-descent", label: "Steep descent", color: "#17becf" };
}

export function intervalEndIndex(
  points: readonly Pick<ResultPoint, "distance_m">[],
  distanceM: number,
  fromIndex = 1,
): number {
  const lastIndex = points.length - 1;
  let index = Math.min(fromIndex, lastIndex);
  while (index < lastIndex && points[index].distance_m < distanceM) {
    index += 1;
  }
  return index;
}

const BAND_VISUALS: Record<string, SegmentVisual> = {
  steep_descent: { number: 1, color: "#17becf", label: "Steep descent" },
  descent: { number: 2, color: "#1f77b4", label: "Descent" },
  flat: { number: 3, color: "#95a5a6", label: "Flat" },
  climb: { number: 4, color: "#ff7f0e", label: "Climb" },
  steep_climb: { number: 5, color: "#d62728", label: "Steep climb" },
};

const SEGMENT_PALETTE = [
  "#1f77b4",
  "#ff7f0e",
  "#2ca02c",
  "#d62728",
  "#9467bd",
  "#8c564b",
  "#e377c2",
  "#7f7f7f",
];

export function segmentVisual(
  summary: SegmentationSummary,
  segment: SegmentSummary,
): SegmentVisual {
  if (summary.method === "terrain") {
    return BAND_VISUALS[segment.terrain] ?? {
      number: (segment.segment_id ?? segment.sequence) + (segment.segment_id === null ? 0 : 1),
      color: "#95a5a6",
      label: segment.terrain.replaceAll("_", " "),
    };
  }
  const number = summary.method === "clustering" && segment.segment_id !== null
    ? segment.segment_id + 1
    : segment.sequence;
  return {
    number,
    color: SEGMENT_PALETTE[(number - 1) % SEGMENT_PALETTE.length],
    label: summary.method === "clustering"
      ? `Terrain group ${number}`
      : `Section ${number}`,
  };
}

export function segmentAtPoint(
  summary: SegmentationSummary,
  pointSegmentId: number,
): SegmentSummary | undefined {
  if (summary.method === "equal") {
    return summary.segments.find((segment) => segment.sequence === pointSegmentId);
  }
  return summary.segments.find((segment) => segment.segment_id === pointSegmentId);
}

export function segmentForPointIndex(
  summary: SegmentationSummary,
  pointIndex: number,
  distanceM: number,
): SegmentSummary | undefined {
  const pointSegmentId = summary.point_segment_ids[pointIndex];
  if (pointSegmentId === undefined) return undefined;
  if (summary.method === "equal") return segmentAtPoint(summary, pointSegmentId);
  return summary.segments.find((segment) => (
    segment.segment_id === pointSegmentId
    && segment.start_m <= distanceM
    && distanceM <= segment.end_m
  ));
}

export interface CategoryTarget {
  id: string;
  label: string;
  color: string;
  power_w: number;
  duration_s: number;
  distance_m: number;
  occurrences: number;
}

export function intervalWeightedPower(
  points: ResultPoint[],
  startM: number,
  endM: number,
): number | null {
  let weightedPower = 0;
  let coveredDuration = 0;
  let firstPower: number | null = null;
  for (let index = 1; index < points.length; index += 1) {
    const point = points[index];
    const previous = points[index - 1];
    const intervalStart = previous.distance_m;
    const intervalEnd = point.distance_m;
    const intervalDistance = intervalEnd - intervalStart;
    if (intervalDistance <= 0) continue;
    const overlapStart = Math.max(intervalStart, startM);
    const overlapEnd = Math.min(intervalEnd, endM);
    if (overlapEnd <= overlapStart) continue;
    const intervalDuration = Math.max(
      0,
      point.cumulative_time_s - previous.cumulative_time_s,
    );
    const overlapDuration = intervalDuration
      * (overlapEnd - overlapStart)
      / intervalDistance;
    if (firstPower === null) firstPower = point.power_w;
    weightedPower += point.power_w * overlapDuration;
    coveredDuration += overlapDuration;
  }
  if (coveredDuration > 0) return weightedPower / coveredDuration;
  return firstPower;
}

export function groupedCategoryTargets(
  result: Pick<RacePlanResult, "recommended_points">,
): CategoryTarget[] {
  const grouped = new Map<string, {
    label: string;
    color: string;
    weightedPower: number;
    duration_s: number;
    distance_m: number;
    occurrences: number;
    fallbackPower: number;
    fallbackCount: number;
  }>();
  const points = result.recommended_points;
  let previousCategoryId: string | undefined;
  for (let index = 1; index < points.length; index += 1) {
    const point = points[index];
    const previous = points[index - 1];
    const distance = point.distance_m - previous.distance_m;
    if (distance <= 0) continue;
    const duration = Math.max(0, point.cumulative_time_s - previous.cumulative_time_s);
    const category = categoryForGrade(point.gradient_pct);
    const entry = grouped.get(category.id) ?? {
      ...category,
      weightedPower: 0,
      duration_s: 0,
      distance_m: 0,
      occurrences: 0,
      fallbackPower: 0,
      fallbackCount: 0,
    };
    entry.weightedPower += point.power_w * duration;
    entry.duration_s += duration;
    entry.distance_m += distance;
    entry.fallbackPower += point.power_w;
    entry.fallbackCount += 1;
    if (previousCategoryId !== category.id) {
      entry.occurrences += 1;
    }
    previousCategoryId = category.id;
    grouped.set(category.id, entry);
  }
  return [...grouped.entries()]
    .map(([id, entry]) => ({
      id,
      label: entry.label,
      color: entry.color,
      power_w: Math.round(
        (
          entry.duration_s > 0
            ? entry.weightedPower / entry.duration_s
            : entry.fallbackPower / Math.max(entry.fallbackCount, 1)
        ) / 5,
      ) * 5,
      duration_s: entry.duration_s,
      distance_m: entry.distance_m,
      occurrences: entry.occurrences,
    }))
    .sort((left, right) => right.power_w - left.power_w);
}
