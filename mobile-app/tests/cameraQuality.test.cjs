'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const frameSelection = require('../../live-demo/frame_selection.js');
const { measurePixels, assessDocument, compareDocumentFrames, automaticCaptureState } = require('../cameraQuality.cjs');

function pixels(width, height, sample) {
  const rgba = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
    const index = (y * width + x) * 4;
    const value = sample(x, y);
    rgba[index] = rgba[index + 1] = rgba[index + 2] = value;
    rgba[index + 3] = 255;
  }
  return rgba;
}

const sharpTextLike = measurePixels(pixels(64, 64, (x, y) => ((x % 8 === 0 || y % 8 === 0) ? 25 : 220)), 64, 64);
const good = (overrides = {}) => ({ issue: 'textDetected', score: 1, captureReady: true, normalizedText: 'a sufficiently readable document line', hash: '0000000000000000', bounds: { centerX: 0.5, centerY: 0.5 }, ...overrides });

test('local pixel checks detect insufficient light, clipped highlights, and low sharpness', () => {
  const dark = measurePixels(pixels(32, 32, () => 12), 32, 32);
  const blown = measurePixels(pixels(32, 32, () => 255), 32, 32);
  const flat = measurePixels(pixels(32, 32, () => 120), 32, 32);
  assert.ok(dark.brightness < 48);
  assert.equal(blown.clippedFraction, 1);
  assert.equal(flat.sharpness, 0);
  assert.ok(sharpTextLike.sharpness > 36);
  const source = pixels(32, 32, (x, y) => ((x + y) % 2 ? 30 : 220));
  const gray = frameSelection.grayscale(source);
  const reference = frameSelection.quality(gray, 32, 32);
  const phone = measurePixels(source, 32, 32);
  assert.equal(phone.brightness, reference.brightness);
  assert.equal(phone.sharpness, reference.sharpness);
});

test('document assessment distinguishes lighting, blur, absent text, tiny text, and frame-edge text', () => {
  const imageWidth = 1000, imageHeight = 1400;
  const block = { text: 'Readable document content', boundingBox: { x: 100, y: 120, width: 800, height: 70 } };
  const base = { metrics: sharpTextLike, text: block.text, blocks: [block], imageWidth, imageHeight };
  assert.equal(assessDocument({ ...base, metrics: { ...sharpTextLike, brightness: 24, darkFraction: 0.8 } }).issue, 'lowLight');
  assert.equal(assessDocument({ ...base, metrics: { ...sharpTextLike, sharpness: 2 } }).issue, 'blur');
  assert.equal(assessDocument({ ...base, text: '', blocks: [] }).issue, 'noText');
  assert.equal(assessDocument({ ...base, blocks: [{ ...block, boundingBox: { ...block.boundingBox, height: 10 } }] }).issue, 'smallText');
  assert.equal(assessDocument({ ...base, blocks: [{ ...block, boundingBox: { ...block.boundingBox, x: 4 } }] }).issue, 'edgeText');
  assert.equal(assessDocument(base).captureReady, true);
  const readableWhitePage = assessDocument({ ...base, metrics: { ...sharpTextLike, brightness: 251, clippedFraction: 0.9 } });
  assert.equal(readableWhitePage.captureReady, true, 'bright paper with successfully detected text should not be rejected as glare');
});

test('large frame-relative text movement prevents stability and prompts steadiness', () => {
  const previous = good();
  const moved = good({ bounds: { centerX: 0.62, centerY: 0.5 } });
  const comparison = compareDocumentFrames(previous, moved);
  assert.equal(comparison.moving, true);
  const state = automaticCaptureState(previous, moved, 1);
  assert.equal(state.capture, false);
  assert.equal(state.issue, 'moving');
});

test('automatic capture requires three stable quality-approved OCR samples and resets on a failure', () => {
  const sample = good();
  assert.equal(automaticCaptureState(null, sample, 0).capture, false);
  assert.equal(automaticCaptureState(sample, sample, 1).capture, false);
  assert.equal(automaticCaptureState(sample, sample, 2).capture, true);
  const poor = good({ captureReady: false, issue: 'blur' });
  assert.deepEqual(automaticCaptureState(sample, poor, 2), { capture: false, stableSamples: 0, issue: 'blur' });
});

test('mobile automatic capture is bounded, cooldown protected, local-only, and cancellable', () => {
  const app = fs.readFileSync(path.resolve(process.cwd(), 'App.tsx'), 'utf8');
  assert.match(app, /AUTO_SAMPLE_LIMIT\s*=\s*6/);
  assert.match(app, /AUTO_CAPTURE_COOLDOWN_MS\s*=\s*4500/);
  assert.match(app, /cancelAutomaticDocumentCapture/);
  assert.match(app, /automaticDocumentCapture\.current\s*=\s*false/);
  assert.match(app, /automaticCaptureState\(previousAssessment, assessment, stableSamples\)/);
  assert.match(app, /recognizeText\(photo\.uri\)/);
  assert.doesNotMatch(app.slice(app.indexOf('const startAutomaticDocumentCapture'), app.indexOf('const startConnectedDemo')), /visual-answer|Gemini/);
});
