import { describe, expect, it } from 'vitest';
import { COURSES, INITIAL_RIDER, createDemoPlan, demoCsv, formatTime, setupMatches } from './demo';

describe('honest local design fixtures', () => {
  it('keeps the displayed rider snapshot separate from an edited setup', () => {
    const rider = { ...INITIAL_RIDER };
    const plan = createDemoPlan(COURSES[0], rider);
    rider.cp = 320;
    expect(plan.rider.cp).toBe(280);
    expect(setupMatches(plan, COURSES[0], rider)).toBe(false);
    expect(plan.moments[0].power).toBe(345);
    expect(setupMatches(plan, COURSES[1], INITIAL_RIDER)).toBe(false);
  });

  it('updates illustrative targets only on explicit preview creation, not modeled times', () => {
    const rider = { ...INITIAL_RIDER, cp: 320 };
    const plan = createDemoPlan(COURSES[0], rider);
    expect(plan.moments[0].power).toBe(394);
    expect(plan.course.variableSeconds).toBe(COURSES[0].variableSeconds);
    expect(setupMatches(plan, COURSES[0], rider)).toBe(true);
  });

  it.each(COURSES)('keeps the %s section intervals on their own demo course', course => {
    const plan = createDemoPlan(course, INITIAL_RIDER);
    for (const [index, moment] of plan.moments.entries()) {
      expect(moment.start).toBeGreaterThanOrEqual(0);
      expect(moment.end).toBeGreaterThan(moment.start);
      expect(moment.end).toBeLessThanOrEqual(course.distance);
      if (index) expect(moment.start).toBeGreaterThan(plan.moments[index - 1].end);
    }
  });

  it('exports the displayed old plan with explicit demo and stale labels', () => {
    const plan = createDemoPlan(COURSES[0], INITIAL_RIDER);
    const csv = demoCsv(plan, true);
    const rows = csv.trimEnd().split('\n').map(line => line.split(','));
    expect(rows).toHaveLength(4);
    expect(rows[0]).toEqual([
      'data_kind', 'input_status', 'course', 'section', 'start_km',
      'end_km', 'target_power_w', 'critical_power_w',
    ]);
    expect(rows.slice(1).every(row => row[0] === 'synthetic_design_fixture' && row[1] === 'stale')).toBe(true);
    expect(rows[1].slice(2)).toEqual(['Ridgeway Loop', 'The ridge climb', '7.98', '10.50', '345', '280']);
    expect(csv.endsWith('\n')).toBe(true);
  });

  it('normalizes rounded minute and hour boundaries in the comparison', () => {
    expect(formatTime(3599.6)).toBe('1:00:00');
    expect(formatTime(59.6)).toBe('1:00');
    expect(formatTime(4122)).toBe('1:08:42');
  });
});
