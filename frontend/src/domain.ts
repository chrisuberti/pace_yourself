export type BikeType = 'Road' | 'TT' | 'Gravel' | 'MTB';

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

export interface CoursePoint {
  lat: number;
  lon: number;
  distance_m: number;
  elevation_m: number;
  gradient_pct: number;
}

export interface StarterCourseDetail extends StarterCourseSummary {
  point_count: number;
  elevation_min_m: number;
  elevation_max_m: number;
  is_loop: boolean;
  points: CoursePoint[];
}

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

export type SegmentationMethod = 'terrain' | 'equal' | 'clustering';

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

export interface StrategySummary {
  power_w: number | null;
  average_power_w: number;
  elapsed_seconds: number;
  total_work_j: number;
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

export interface ResultPoint {
  distance_m: number;
  elevation_m: number;
  gradient_pct: number;
  power_w: number;
  speed_kmh: number;
  w_remaining_j: number;
  cumulative_time_s: number;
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
  recommended_strategy: 'constant' | 'variable';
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
  status: 'queued' | 'running' | 'succeeded' | 'failed';
  stage: string;
  submitted_at: string;
  started_at: string | null;
  completed_at: string | null;
  progress_available: false;
  result: RacePlanResult | null;
  error: string | null;
}

export const DEFAULT_SEGMENTATION: SegmentationInput = {
  method: 'terrain',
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

export interface SessionCapabilities {
  starter_courses: boolean;
  manual_rider: boolean;
  optimization: boolean;
  strava: boolean;
}

export interface SessionResponse {
  authenticated: boolean;
  capabilities: SessionCapabilities;
}

export const BIKE_OPTIONS: {
  label: string;
  value: BikeType;
  mass: number;
  crr: number;
  positions: string[];
}[] = [
  { label: 'Road', value: 'Road', mass: 8.5, crr: 0.004, positions: ['Hoods', 'Drops', 'Aero'] },
  { label: 'TT / Tri', value: 'TT', mass: 9.5, crr: 0.003, positions: ['Aero'] },
  { label: 'Gravel', value: 'Gravel', mass: 10.5, crr: 0.008, positions: ['Hoods', 'Drops'] },
  { label: 'MTB', value: 'MTB', mass: 12.5, crr: 0.012, positions: ['Flat'] },
];

export const DEFAULT_RIDER: ManualRiderPreview = {
  height_m: 1.78,
  weight_kg: 80,
  bike_type: 'Road',
  bike_mass_kg: 8.5,
  position: 'Hoods',
  crr: 0.004,
  critical_power_w: 250,
  w_prime_j: 20000,
  system_mass_kg: 88.5,
  cda_m2: 0.356,
  watts_per_kg: 3.125,
};

export function formatElapsedTime(seconds: number): string {
  const rounded = Math.round(seconds);
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const remainder = rounded % 60;
  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
    : `${minutes}:${String(remainder).padStart(2, '0')}`;
}

export function isSegmentationEqual(
  left: SegmentationInput,
  right: SegmentationInput,
): boolean {
  return (Object.keys(left) as (keyof SegmentationInput)[])
    .every(key => left[key] === right[key]);
}

export interface CourseInsight {
  id: string;
  number: number;
  pointIndex: number;
  endPointIndex?: number;
  intervals?: { startIndex: number; endIndex: number; startM: number; endM: number }[];
  label: string;
  action: string;
  explanation: string;
  metric: string;
  color: string;
}

export function deriveCourseInsights(course: StarterCourseDetail): CourseInsight[] {
  if (course.points.length === 0) return [];
  let steepIndex = 0;
  let highIndex = 0;
  let descentIndex = 0;
  course.points.forEach((point, index) => {
    if (point.gradient_pct > course.points[steepIndex].gradient_pct) steepIndex = index;
    if (point.elevation_m > course.points[highIndex].elevation_m) highIndex = index;
    if (point.gradient_pct < course.points[descentIndex].gradient_pct) descentIndex = index;
  });
  const points = course.points;
  return [
    {
      id: 'steep',
      number: 1,
      pointIndex: steepIndex,
      label: 'The steepest rise',
      action: 'Know where the road asks most.',
      explanation: 'This is course context only. Target power is available after optimization.',
      metric: `${points[steepIndex].gradient_pct.toFixed(1)}% grade`,
      color: '#b95d3b',
    },
    {
      id: 'high',
      number: 2,
      pointIndex: highIndex,
      label: 'The high point',
      action: 'Recognize the crest.',
      explanation: `The course reaches ${points[highIndex].elevation_m.toFixed(0)} m here, ${(points[highIndex].distance_m / 1000).toFixed(1)} km into the route.`,
      metric: `${points[highIndex].elevation_m.toFixed(0)} m elevation`,
      color: '#5e7d52',
    },
    {
      id: 'descent',
      number: 3,
      pointIndex: descentIndex,
      label: 'The strongest descent',
      action: 'See where speed may come back.',
      explanation: 'A negative grade is visible here. This is course context, not a pacing recommendation.',
      metric: `${points[descentIndex].gradient_pct.toFixed(1)}% grade`,
      color: '#477c8d',
    },
  ].map((insight, index) => ({ ...insight, number: index + 1 })) as CourseInsight[];
}

export function courseFromResult(result: RacePlanResult): StarterCourseDetail {
  const points = result.course_points;
  if (points.length === 0) {
    throw new Error('The result has no course geometry.');
  }
  const first = points[0];
  const last = points.at(-1)!;
  return {
    ...result.course,
    point_count: points.length,
    elevation_min_m: Math.min(...points.map(point => point.elevation_m)),
    elevation_max_m: Math.max(...points.map(point => point.elevation_m)),
    is_loop: Math.hypot(first.lat - last.lat, first.lon - last.lon) < 0.001,
    points,
  };
}

export function resultInsights(
  course: StarterCourseDetail,
  result: RacePlanResult,
): CourseInsight[] {
  const runs: { powerW: number; startIndex: number; endIndex: number; startM: number; endM: number }[] = [];
  const points = result.recommended_points;
  let startIndex = 0;
  let target = Math.round(points[0].power_w);
  for (let index = 1; index <= points.length; index += 1) {
    const current = index < points.length ? Math.round(points[index].power_w) : Number.NaN;
    if (current !== target) {
      const endIndex = Math.max(startIndex, index - 1);
      runs.push({
        powerW: target,
        startIndex,
        endIndex,
        startM: points[startIndex].distance_m,
        endM: points[endIndex].distance_m,
      });
      startIndex = index;
      target = current;
    }
  }
  const levels = new Map<number, typeof runs>();
  for (const run of runs) {
    const entries = levels.get(run.powerW) ?? [];
    entries.push(run);
    levels.set(run.powerW, entries);
  }
  return [...levels.entries()]
    .sort(([left], [right]) => right - left)
    .map(([powerW, matchingRuns], index) => {
      const first = matchingRuns[0];
      const intervals = matchingRuns.map(run => ({
        startIndex: nearestPointIndex(course.points, run.startM),
        endIndex: nearestPointIndex(course.points, run.endM),
        startM: run.startM,
        endM: run.endM,
      }));
      const pointGrades = matchingRuns.flatMap(run =>
        result.recommended_points
          .slice(run.startIndex, run.endIndex + 1)
          .map(point => point.gradient_pct)
      );
      const gradePct = pointGrades.reduce((sum, value) => sum + value, 0)
        / Math.max(pointGrades.length, 1);
      const totalKm = matchingRuns.reduce(
        (sum, run) => sum + Math.max(0, run.endM - run.startM),
        0,
      ) / 1000;
      const delta = powerW - result.rider.critical_power_w;
      const band = gradePct > 2 ? 'climb' : gradePct < -2 ? 'descent' : 'flat';
      const countLabel = matchingRuns.length === 1 ? '1 section' : `${matchingRuns.length} sections`;
      return {
        id: `effort-${powerW}`,
        number: index + 1,
        pointIndex: intervals[0].startIndex,
        endPointIndex: intervals[0].endIndex,
        intervals,
        label: `${powerW} W`,
        action: delta >= 0.5 ? `${powerW} W on the course.` : `${powerW} W recovery rhythm.`,
        explanation: `${countLabel} at this target: ${totalKm.toFixed(1)} km total. ${delta >= 0.5
          ? `${Math.abs(delta).toFixed(0)} W above CP.`
          : `${Math.abs(delta).toFixed(0)} W below CP.`}`,
        metric: `${countLabel} · ${totalKm.toFixed(1)} km`,
        color: momentColor(band),
        powerW,
        startM: first.startM,
        endM: matchingRuns.at(-1)!.endM,
      } as CourseInsight & { powerW: number; startM: number; endM: number };
    });
}

export function nearestPointIndex(points: CoursePoint[], distanceM: number): number {
  let bestIndex = 0;
  let bestDistance = Number.POSITIVE_INFINITY;
  points.forEach((point, index) => {
    const delta = Math.abs(point.distance_m - distanceM);
    if (delta < bestDistance) {
      bestDistance = delta;
      bestIndex = index;
    }
  });
  return bestIndex;
}

export function momentColor(band: string): string {
  if (band === 'steep_climb') return '#a94331';
  if (band === 'climb') return '#d37a39';
  if (band === 'steep_descent') return '#315f91';
  if (band === 'descent') return '#477c8d';
  return '#5e7d52';
}
