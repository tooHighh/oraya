'use strict';

// Lightweight, deterministic phone-side quality checks. Thresholds are
// conservative heuristics and still require physical-device tuning.
const LIMITS = Object.freeze({ darkMean: 48, darkFraction: 0.66, brightMean: 247, clippedFraction: 0.82, sharpness: 36, edgeMargin: 0.025, minimumLineRatio: 0.012, minimumLinePixels: 18, minimumTextCharacters: 12, stableHashBits: 14, movementRatio: 0.075, captureConfidence: 0.9 });
// Mirrors the browser frame selector's grayscale, four-neighbour Laplacian
// variance, and dHash measurements. Kept inside the Metro root so Expo can
// bundle the phone without widening its file watch scope.
function grayscale(rgba) {
  const gray = new Float64Array(rgba.length / 4);
  for (let i = 0; i < gray.length; i += 1) gray[i] = Math.round(0.299 * rgba[i * 4] + 0.587 * rgba[i * 4 + 1] + 0.114 * rgba[i * 4 + 2]);
  return gray;
}

function quality(gray, width, height) {
  let sum = 0, squares = 0, brightness = 0;
  const reflect = (index, size) => size === 1 ? 0 : index < 0 ? 1 : index >= size ? size - 2 : index;
  for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
    const center = gray[y * width + x]; brightness += center;
    const laplacian = gray[y * width + reflect(x - 1, width)] + gray[y * width + reflect(x + 1, width)] + gray[reflect(y - 1, height) * width + x] + gray[reflect(y + 1, height) * width + x] - 4 * center;
    sum += laplacian; squares += laplacian * laplacian;
  }
  const mean = sum / gray.length;
  return { brightness: brightness / gray.length, sharpness: Math.max(0, squares / gray.length - mean * mean) };
}

function dhash(gray9x8) {
  let bits = 0n;
  for (let y = 0; y < 8; y += 1) for (let x = 0; x < 8; x += 1) bits = (bits << 1n) | BigInt(gray9x8[y * 9 + x] > gray9x8[y * 9 + x + 1]);
  return bits.toString(16).padStart(16, '0');
}

function measurePixels(rgba, width, height) {
  if (!rgba || !Number.isInteger(width) || !Number.isInteger(height) || width < 3 || height < 3 || rgba.length !== width * height * 4) throw new Error('invalid_pixels');
  const gray = grayscale(rgba);
  let darkPixels = 0, clippedPixels = 0;
  for (let i = 0; i < gray.length; i += 1) {
    const value = gray[i];
    if (value <= 24) darkPixels += 1;
    if (value >= 250) clippedPixels += 1;
  }
  const hashSample = new Float64Array(72);
  for (let sampleY = 0; sampleY < 8; sampleY += 1) {
    const sourceY = Math.min(height - 1, Math.floor((sampleY + 0.5) * height / 8));
    for (let sampleX = 0; sampleX < 9; sampleX += 1) {
      const sourceX = Math.min(width - 1, Math.floor(sampleX * (width - 1) / 8));
      hashSample[sampleY * 9 + sampleX] = gray[sourceY * width + sourceX];
    }
  }
  const sharedQuality = quality(gray, width, height);
  return { brightness: sharedQuality.brightness, darkFraction: darkPixels / gray.length, clippedFraction: clippedPixels / gray.length, sharpness: sharedQuality.sharpness, hash: dhash(hashSample) };
}

function normalizeText(value) { return String(value || '').normalize('NFC').toLocaleLowerCase().replace(/\s+/g, ' ').trim(); }

function summarizeBounds(blocks, imageWidth, imageHeight) {
  if (!Array.isArray(blocks) || !blocks.length || imageWidth <= 0 || imageHeight <= 0) return null;
  const valid = blocks.map((block) => ({ box: block?.boundingBox, text: block?.text })).filter(({ box }) => box && [box.x, box.y, box.width, box.height].every(Number.isFinite) && box.width > 0 && box.height > 0);
  if (!valid.length) return null;
  const left = Math.min(...valid.map(({ box }) => box.x));
  const top = Math.min(...valid.map(({ box }) => box.y));
  const right = Math.max(...valid.map(({ box }) => box.x + box.width));
  const bottom = Math.max(...valid.map(({ box }) => box.y + box.height));
  const heights = valid.map(({ box, text }) => box.height / Math.max(1, String(text || '').split(/\r?\n/u).length)).sort((a, b) => a - b);
  return { left, top, right, bottom, centerX: (left + right) / (2 * imageWidth), centerY: (top + bottom) / (2 * imageHeight), medianLineHeight: heights[Math.floor(heights.length / 2)], nearEdge: left / imageWidth <= LIMITS.edgeMargin || top / imageHeight <= LIMITS.edgeMargin || (imageWidth - right) / imageWidth <= LIMITS.edgeMargin || (imageHeight - bottom) / imageHeight <= LIMITS.edgeMargin };
}

function assessDocument({ metrics, text, blocks, imageWidth, imageHeight }) {
  if (!metrics || !Number.isFinite(metrics.brightness) || !Number.isFinite(metrics.sharpness)) return { issue: 'unavailable', score: 0, captureReady: false, bounds: null };
  const bounds = summarizeBounds(blocks, imageWidth, imageHeight);
  const normalizedText = normalizeText(text);
  const lowLight = metrics.brightness <= LIMITS.darkMean || metrics.darkFraction >= LIMITS.darkFraction;
  const washedOut = metrics.brightness >= LIMITS.brightMean && metrics.clippedFraction >= LIMITS.clippedFraction && normalizedText.length < LIMITS.minimumTextCharacters;
  let issue = null;
  if (lowLight) issue = 'lowLight';
  else if (washedOut) issue = 'washedOut';
  else if (metrics.sharpness < LIMITS.sharpness) issue = 'blur';
  else if (!normalizedText || !bounds) issue = 'noText';
  else if (bounds.medianLineHeight < Math.max(LIMITS.minimumLinePixels, imageHeight * LIMITS.minimumLineRatio)) issue = 'smallText';
  else if (bounds.nearEdge) issue = 'edgeText';

  let score = 0;
  if (!lowLight && !washedOut) score += 0.2;
  if (metrics.sharpness >= LIMITS.sharpness) score += 0.2;
  if (normalizedText.length >= LIMITS.minimumTextCharacters && bounds) score += 0.2;
  if (bounds && !bounds.nearEdge) score += 0.2;
  if (bounds && bounds.medianLineHeight >= Math.max(LIMITS.minimumLinePixels, imageHeight * LIMITS.minimumLineRatio)) score += 0.2;
  return { issue: issue || 'textDetected', score, captureReady: !issue && score >= LIMITS.captureConfidence, bounds, normalizedText, hash: metrics.hash };
}

function hammingDistance(first, second) {
  if (!/^[0-9a-f]{16}$/iu.test(first || '') || !/^[0-9a-f]{16}$/iu.test(second || '')) return 64;
  let value = BigInt(`0x${first}`) ^ BigInt(`0x${second}`), bits = 0;
  while (value) { bits += Number(value & 1n); value >>= 1n; }
  return bits;
}

function compareDocumentFrames(previous, current) {
  if (!previous || !current || !previous.normalizedText || previous.normalizedText !== current.normalizedText || !previous.bounds || !current.bounds) return { stable: false, moving: false };
  const movement = Math.max(Math.abs(previous.bounds.centerX - current.bounds.centerX), Math.abs(previous.bounds.centerY - current.bounds.centerY));
  const moving = movement >= LIMITS.movementRatio;
  const imageDistance = hammingDistance(previous.hash, current.hash);
  return { stable: !moving && imageDistance <= LIMITS.stableHashBits, moving, movement, imageDistance };
}

function automaticCaptureState(previousAssessment, currentAssessment, stableSamples) {
  if (!currentAssessment?.captureReady) return { capture: false, stableSamples: 0, issue: currentAssessment?.issue || 'unavailable' };
  if (!previousAssessment) return { capture: false, stableSamples: 1, issue: 'textDetected' };
  const comparison = compareDocumentFrames(previousAssessment, currentAssessment);
  const count = comparison.stable ? stableSamples + 1 : 1;
  return { capture: count >= 3, stableSamples: count, issue: comparison.moving ? 'moving' : comparison.stable ? 'textDetected' : 'holdSteady', comparison };
}

module.exports = { LIMITS, measurePixels, normalizeText, summarizeBounds, assessDocument, hammingDistance, compareDocumentFrames, automaticCaptureState };
