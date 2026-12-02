'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const modes = require('../phoneModes');

test('phone core starts in independent mode and does not require a viewer', () => {
  const state = modes.initialPhoneMode();
  assert.equal(state.mode, 'independent');
  assert.equal(state.viewerConnected, false);
  assert.equal(state.videoAuthorized, false);
  assert.deepEqual(modes.coreFeaturesAvailable(), { camera: true, ocr: true, questions: true, speech: true, memory: true });
});

test('viewer disconnect preserves phone features and revokes video sharing state', () => {
  const state = modes.viewerChanged(modes.authorizeVideo(modes.selectPhoneMode(modes.initialPhoneMode(), 'connected')), false);
  assert.equal(state.viewerConnected, false);
  assert.equal(state.videoAuthorized, false);
  assert.equal(modes.coreFeaturesAvailable().ocr, true);
  assert.equal(modes.coreFeaturesAvailable().speech, true);
});

test('viewer reconnection never restarts video without a fresh user action', () => {
  const disconnected = modes.viewerChanged(modes.selectPhoneMode(modes.initialPhoneMode(), 'connected'), false);
  const reconnected = modes.viewerChanged(disconnected, true);
  assert.equal(reconnected.viewerConnected, true);
  assert.equal(reconnected.videoAuthorized, false);
});

test('switching modes requires connected mode before video authorization', () => {
  const independent = modes.initialPhoneMode();
  assert.throws(() => modes.authorizeVideo(independent), /connected mode/);
  const connected = modes.selectPhoneMode(independent, 'connected');
  const authorized = modes.authorizeVideo(connected);
  assert.equal(authorized.videoAuthorized, true);
  assert.equal(modes.selectPhoneMode(authorized, 'independent').videoAuthorized, false);
});
