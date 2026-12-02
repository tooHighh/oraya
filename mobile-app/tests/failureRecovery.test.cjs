'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { recoveryMessage, shouldRetryAutomatically } = require('../failureRecovery.cjs');

test('failure injection maps internet, server, quota, timeout and database faults to recovery guidance', () => {
  assert.match(recoveryMessage({ code: 'network_unavailable' }), /Wi-Fi or Internet/);
  assert.match(recoveryMessage({ code: 'backend_unavailable', status: 503 }), /temporarily unavailable/);
  assert.match(recoveryMessage({ code: 'provider_quota', status: 429 }), /quota reached/);
  assert.match(recoveryMessage({ code: 'provider_timeout', status: 504 }), /timed out/);
  assert.match(recoveryMessage({ code: 'database' }), /database is unavailable/);
});

test('permission, semantic, cancellation and expired-session failures give distinct English/French recovery', () => {
  assert.match(recoveryMessage({ code: 'semantic_unavailable' }), /text search/);
  assert.match(recoveryMessage({ code: 'session_expired' }, 'fr'), /Reconnectez-vous/);
  assert.match(recoveryMessage({ name: 'AbortError' }, 'fr'), /relancez-la/);
  const app = fs.readFileSync(path.resolve(process.cwd(), 'App.tsx'), 'utf8');
  assert.match(app, /microphoneDenied: 'Microphone permission was denied/);
  assert.match(app, /Accès au microphone refusé/);
  assert.match(app, /voiceUnavailable/);
  assert.match(app, /t\.empty/);
});

test('non-idempotent camera, save, and paid-provider requests are never automatically replayed', () => {
  assert.equal(shouldRetryAutomatically({ code: 'provider_timeout' }), false);
  assert.equal(shouldRetryAutomatically({ code: 'network_unavailable' }), false);
  assert.equal(shouldRetryAutomatically({ code: 'database' }), false);
  const app = fs.readFileSync(path.resolve(process.cwd(), 'App.tsx'), 'utf8');
  assert.match(app, /operationInFlight\.current/);
  assert.match(app, /voiceStartInFlight\.current/);
  assert.match(app, /api\.current\.cancelPending\(\)/);
  assert.match(app, /Request interrupted in the background/);
  assert.match(app, /newRequestId\(\)/);
  assert.match(app, /maxWidth: 1600, maxHeight: 1600/);
});
