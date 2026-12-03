import assert from 'node:assert/strict';
import { test } from 'node:test';
import { extractBearer, isInternalPath, isUuid } from '../src/security.js';

test('internal paths are blocked, including obfuscated variants', () => {
  for (const p of [
    '/api/mobility/internal/plans/x/alternatives/0',
    '/api/mobility/internal',
    '/api/mobility//internal/plans',
    '/api/mobility/Internal/plans',
    '/api/mobility/%69nternal/plans',
    '/api/mobility/%2569nternal/plans',
    '/api/mobility/x/../internal/plans',
    '/api/mobility/./internal',
    '/internal/plans',
  ]) {
    assert.equal(isInternalPath(p), true, p);
  }
});

test('public paths are allowed', () => {
  for (const p of ['/api/mobility/bike-stations', '/api/mobility/internals-doc', '/api/users/me', '/api/mobility/routes/plans']) {
    assert.equal(isInternalPath(p), false, p);
  }
});

test('bearer extraction', () => {
  assert.equal(extractBearer('Bearer aaa.bbb.ccc'), 'aaa.bbb.ccc');
  assert.equal(extractBearer('bearer aaa.bbb.ccc'), null);
  assert.equal(extractBearer('Basic dXNlcg=='), null);
  assert.equal(extractBearer(undefined), null);
});

test('uuid check', () => {
  assert.ok(isUuid('1c4f0a52-3d0e-4a8b-9a59-1b9a3c1c2d3e'));
  assert.ok(!isUuid('42'));
});
