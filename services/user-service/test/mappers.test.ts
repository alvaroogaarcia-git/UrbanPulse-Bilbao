import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PERIOD_INTERVAL, to2dLineString, toStats, toTrip } from '../src/mappers.js';
import { RegisterBody, TripCreateBody } from '../src/schemas/index.js';

test('toStats converts pg strings and rounds', () => {
  const s = toStats('month', { trips: '3', distance_m: '12345', co2_g: '1481', avg_exposure: '0.8123' }, [
    { mode: 'cycling', trips: '2', distance_m: '10000' },
  ]);
  assert.deepEqual(s, {
    period: 'month',
    trips: 3,
    distanceKm: 12.35,
    co2SavedKg: 1.481,
    avgExposureIndex: 0.812,
    byMode: { cycling: { trips: 2, distanceKm: 10 } },
  });
});

test('toTrip maps numeric exposure and dates', () => {
  const t = toTrip({
    id: 'a', saved_route_id: null, source_plan_id: 'p', alt_index: 0, mode: 'walking',
    distance_m: 1200, exposure_index: '1.25', co2_saved_g: 144, travelled_at: new Date('2026-12-03T09:00:00Z'),
  });
  assert.equal(t.exposureIndex, 1.25);
  assert.equal(t.travelledAt, '2026-12-03T09:00:00.000Z');
});

test('to2dLineString drops elevation', () => {
  assert.deepEqual(to2dLineString({ type: 'LineString', coordinates: [[1, 2, 30], [3, 4, 31]] }).coordinates, [[1, 2], [3, 4]]);
});

test('period intervals', () => {
  assert.equal(PERIOD_INTERVAL.week, '7 days');
  assert.equal(PERIOD_INTERVAL.all, null);
});

test('register requires privacy consent and normalises email', () => {
  assert.throws(() => RegisterBody.parse({ email: 'a@b.es', password: '12345678', displayName: 'A' }));
  const ok = RegisterBody.parse({ email: ' Ana@Example.ES ', password: '12345678', displayName: 'Ana', acceptPrivacyPolicy: true });
  assert.equal(ok.email, 'ana@example.es');
  assert.equal(ok.consentHistory, false);
});

test('trip body accepts plan or saved route, not both', () => {
  assert.ok(TripCreateBody.safeParse({ planId: '1c4f0a52-3d0e-4a8b-9a59-1b9a3c1c2d3e', altIndex: 1 }).success);
  assert.ok(TripCreateBody.safeParse({ savedRouteId: '1c4f0a52-3d0e-4a8b-9a59-1b9a3c1c2d3e' }).success);
  assert.ok(!TripCreateBody.safeParse({ planId: '1c4f0a52-3d0e-4a8b-9a59-1b9a3c1c2d3e', altIndex: 1, savedRouteId: '1c4f0a52-3d0e-4a8b-9a59-1b9a3c1c2d3e' }).success);
});
