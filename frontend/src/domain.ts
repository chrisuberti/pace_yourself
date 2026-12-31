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
  capabilities: Record<string, boolean>;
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
    const latDelta = point.lat - lat;
    const lonDelta = point.lon - lon;
    const distance = latDelta * latDelta + lonDelta * lonDelta;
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
): string {
  if (points.length === 0) return "";
  const minElevation = Math.min(...points.map((point) => point.elevation_m));
  const maxElevation = Math.max(...points.map((point) => point.elevation_m));
  const range = maxElevation - minElevation || 1;
  const distanceStart = points[0].distance_m;
  const distanceRange = points[points.length - 1].distance_m - distanceStart || 1;
  const drawableHeight = height - top - bottom;

  return points.map((point, index) => {
    const x = ((point.distance_m - distanceStart) / distanceRange) * width;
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

export function compactCourseName(name: string): string {
  return name
    .replace(" Loop CCW", "")
    .replace(" Full Loop", "")
    .replace(" to Cookie Cabin", "")
    .replace(" Official", "");
}
