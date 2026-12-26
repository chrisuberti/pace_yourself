import { describe, expect, it } from 'vitest';
import {
  deriveCourseInsights, DEFAULT_RIDER, resultInsights, formatElapsedTime,
  type RacePlanResult, type StarterCourseDetail,
} from './domain';

function course(points: StarterCourseDetail['points']): StarterCourseDetail {
  return {
    slug: 'test',
    name: 'Test course',
    location: 'Synthetic fixture',
    description: 'Unit-test geometry',
    distance_m: 1200,
    elevation_gain_m: 80,
    elevation_source: 'test',
    source_url: 'https://example.invalid',
    research_url: 'https://example.invalid',
    is_virtual: false,
    point_count: points.length,
    elevation_min_m: Math.min(...points.map(point => point.elevation_m)),
    elevation_max_m: Math.max(...points.map(point => point.elevation_m)),
    is_loop: false,
    points,
  };
}

describe('real course context', () => {
  it('uses actual grade/elevation points and does not claim target power', () => {
    const detail = course([
      { lat: 0, lon: 0, distance_m: 0, elevation_m: 10, gradient_pct: 0 },
      { lat: 0, lon: 1, distance_m: 500, elevation_m: 35, gradient_pct: 9 },
      { lat: 0, lon: 2, distance_m: 1200, elevation_m: 28, gradient_pct: -5 },
    ]);
    const insights = deriveCourseInsights(detail);
    expect(insights.map(insight => insight.pointIndex)).toEqual([1, 1, 2]);
    expect(insights[0].metric).toBe('9.0% grade');
    expect(insights[1].metric).toBe('35 m elevation');
    expect(insights[2].explanation).not.toMatch(/target|watt/i);
    expect(JSON.stringify(insights)).not.toContain('target_power');
  });

  it('returns no fabricated insights for an empty real response', () => {
    expect(deriveCourseInsights(course([]))).toEqual([]);
  });

  it('keeps the real manual rider in authoritative Python units', () => {
    expect(DEFAULT_RIDER.w_prime_j).toBe(20000);
    expect(DEFAULT_RIDER.system_mass_kg).toBe(DEFAULT_RIDER.weight_kg + DEFAULT_RIDER.bike_mass_kg);
    expect(DEFAULT_RIDER.watts_per_kg).toBe(DEFAULT_RIDER.critical_power_w / DEFAULT_RIDER.weight_kg);
  });

  it('maps a real pacing moment back to actual course geometry', () => {
    const detail = course([
      { lat: 0, lon: 0, distance_m: 0, elevation_m: 10, gradient_pct: 0 },
      { lat: 0, lon: 1, distance_m: 500, elevation_m: 30, gradient_pct: 4 },
      { lat: 0, lon: 2, distance_m: 1000, elevation_m: 15, gradient_pct: -3 },
    ]);
    const result = {
      course: {
        slug: detail.slug,
        name: detail.name,
        location: detail.location,
        description: detail.description,
        distance_m: detail.distance_m,
        elevation_gain_m: detail.elevation_gain_m,
        elevation_source: detail.elevation_source,
        source_url: detail.source_url,
        research_url: detail.research_url,
        is_virtual: detail.is_virtual,
      },
      course_points: detail.points,
      rider: DEFAULT_RIDER,
      moments: [{
        number: 1,
        label: 'Climb at 0.5-1.0 km',
        band: 'climb',
        start_m: 490,
        end_m: 990,
        power_w: 310,
        grade_pct: 4,
        advice: 'Use 310 W here.',
        start_index: 1,
        stop_index: 3,
      }],
      recommended_points: [
        { distance_m: 0, elevation_m: 10, gradient_pct: 0, power_w: 250, speed_kmh: 30, w_remaining_j: 20000, cumulative_time_s: 0 },
        { distance_m: 500, elevation_m: 30, gradient_pct: 4, power_w: 310, speed_kmh: 12, w_remaining_j: 19000, cumulative_time_s: 150 },
        { distance_m: 1000, elevation_m: 15, gradient_pct: -3, power_w: 310, speed_kmh: 28, w_remaining_j: 18500, cumulative_time_s: 220 },
      ],
    } as RacePlanResult;
    const insights = resultInsights(detail, result);
    expect(insights[0].pointIndex).toBe(1);
    expect(insights[0].endPointIndex).toBe(2);
    expect(insights[0].label).toBe('310 W');
    expect(insights[0].intervals).toHaveLength(1);
    expect(insights[0].metric).toContain('0.5 km');
  });

  it('groups every contiguous occurrence at the same target power', () => {
    const detail = course([
      { lat: 0, lon: 0, distance_m: 0, elevation_m: 10, gradient_pct: 0 },
      { lat: 0, lon: 1, distance_m: 300, elevation_m: 20, gradient_pct: 3 },
      { lat: 0, lon: 2, distance_m: 600, elevation_m: 10, gradient_pct: -3 },
      { lat: 0, lon: 3, distance_m: 900, elevation_m: 25, gradient_pct: 4 },
      { lat: 0, lon: 4, distance_m: 1200, elevation_m: 20, gradient_pct: -1 },
    ]);
    const result = {
      course_points: detail.points,
      rider: DEFAULT_RIDER,
      moments: [],
      recommended_points: [
        { distance_m: 0, elevation_m: 10, gradient_pct: 0, power_w: 310, speed_kmh: 12, w_remaining_j: 20000, cumulative_time_s: 0 },
        { distance_m: 300, elevation_m: 20, gradient_pct: 3, power_w: 310, speed_kmh: 12, w_remaining_j: 19000, cumulative_time_s: 90 },
        { distance_m: 600, elevation_m: 10, gradient_pct: -3, power_w: 210, speed_kmh: 35, w_remaining_j: 19200, cumulative_time_s: 130 },
        { distance_m: 900, elevation_m: 25, gradient_pct: 4, power_w: 310, speed_kmh: 10, w_remaining_j: 18000, cumulative_time_s: 190 },
        { distance_m: 1200, elevation_m: 20, gradient_pct: -1, power_w: 310, speed_kmh: 20, w_remaining_j: 17500, cumulative_time_s: 240 },
      ],
    } as unknown as RacePlanResult;
    const insights = resultInsights(detail, result);
    expect(insights.map(insight => insight.label)).toEqual(['310 W', '210 W']);
    expect(insights[0].intervals).toHaveLength(2);
    expect(insights[0].intervals?.map(interval => [interval.startM, interval.endM])).toEqual([
      [0, 300],
      [900, 1200],
    ]);
    expect(insights[0].metric).toBe('2 sections · 0.6 km');
  });

  it('formats modeled elapsed time across minute and hour boundaries', () => {
    expect(formatElapsedTime(599.6)).toBe('10:00');
    expect(formatElapsedTime(3661)).toBe('1:01:01');
  });
});
