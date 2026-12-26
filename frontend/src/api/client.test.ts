import { afterEach, describe, expect, it, vi } from 'vitest';
import { getStarterCourse, previewManualRider } from './client';

afterEach(() => vi.unstubAllGlobals());

describe('real frontend API boundary', () => {
  it('rejects non-finite and unordered course geometry', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({
        slug: 'test', name: 'Test', location: 'Here', description: 'Test',
        distance_m: 100, elevation_gain_m: 0, elevation_source: 'test',
        source_url: 'https://example.invalid', research_url: 'https://example.invalid',
        is_virtual: false, point_count: 2, elevation_min_m: 10,
        elevation_max_m: 20, is_loop: false,
        points: [
          { lat: 0, lon: 0, distance_m: 50, elevation_m: 10, gradient_pct: 0 },
          { lat: 0, lon: 1, distance_m: 40, elevation_m: 20, gradient_pct: 0 },
        ],
      }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        slug: 'test', name: 'Test', location: 'Here', description: 'Test',
        distance_m: 100, elevation_gain_m: 0, elevation_source: 'test',
        source_url: 'https://example.invalid', research_url: 'https://example.invalid',
        is_virtual: false, point_count: 2, elevation_min_m: 10,
        elevation_max_m: 20, is_loop: false,
        points: [
          { lat: 0, lon: 0, distance_m: 0, elevation_m: 10, gradient_pct: 0 },
          { lat: 0, lon: 1, distance_m: 40, elevation_m: null, gradient_pct: 0 },
        ],
      }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetch);

    await expect(getStarterCourse('test')).rejects.toThrow('not ordered by distance');
    await expect(getStarterCourse('test')).rejects.toThrow('invalid point');
  });

  it('keeps validation details actionable and never accepts a fake rider', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      detail: [{
        loc: ['body', 'w_prime_j'],
        msg: 'Input should be greater than 1000',
        type: 'greater_than',
      }],
    }), { status: 422, headers: { 'Content-Type': 'application/json' } })));
    await expect(previewManualRider({
      height_m: 1.78,
      weight_kg: 80,
      bike_type: 'Road',
      bike_mass_kg: 8.5,
      position: 'Hoods',
      crr: 0.004,
      critical_power_w: 250,
      w_prime_j: 500,
    })).rejects.toMatchObject({
      message: 'Input should be greater than 1000',
      status: 422,
    });
  });
});
