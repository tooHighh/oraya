'use strict';

function createEnvironmentalTracker() {
  return { nextId: 1, tracks: [] };
}

function intersectionOverUnion(a, b) {
  const width = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
  const height = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  const intersection = width * height;
  const areaA = Math.max(0, a.right - a.left) * Math.max(0, a.bottom - a.top);
  const areaB = Math.max(0, b.right - b.left) * Math.max(0, b.bottom - b.top);
  const union = areaA + areaB - intersection;
  return union > 0 ? intersection / union : 0;
}

/** Greedy same-class IoU tracking across analyzer results; expires stale tracks. */
function trackEnvironmentalDetections(state, detections, now = Date.now(), options = {}) {
  const minimumIou = options.minimumIou ?? 0.25;
  const expiryMs = options.expiryMs ?? 1300;
  const priorTracks = (state?.tracks || []).filter((track) => now - track.lastSeenAt <= expiryMs);
  const used = new Set();
  const nextTracks = [];
  let nextId = state?.nextId || 1;
  const tracked = (detections || []).map((detection) => {
    let bestIndex = -1;
    let bestIou = minimumIou;
    priorTracks.forEach((track, index) => {
      if (used.has(index) || track.label !== detection.label) return;
      const iou = intersectionOverUnion(track, detection);
      if (iou >= bestIou) { bestIndex = index; bestIou = iou; }
    });
    const prior = bestIndex >= 0 ? priorTracks[bestIndex] : null;
    if (bestIndex >= 0) used.add(bestIndex);
    const track = {
      ...detection,
      trackId: prior?.trackId ?? nextId++,
      stableFrames: prior ? prior.stableFrames + 1 : 1,
      firstSeenAt: prior?.firstSeenAt ?? now,
      lastSeenAt: now,
    };
    nextTracks.push(track);
    return track;
  });
  return {
    state: { nextId, tracks: nextTracks },
    detections: tracked,
  };
}

/** Maps upright-frame boxes to a center-cropped preview, returning percentages. */
function mapDetectionBoxToPreview(detection, frame, preview) {
  if (!frame?.width || !frame?.height || !preview?.width || !preview?.height) return null;
  const scale = Math.max(preview.width / frame.width, preview.height / frame.height);
  const renderedWidth = frame.width * scale;
  const renderedHeight = frame.height * scale;
  const cropX = Math.max(0, (renderedWidth - preview.width) / 2);
  const cropY = Math.max(0, (renderedHeight - preview.height) / 2);
  const left = Math.max(0, detection.left * renderedWidth - cropX);
  const top = Math.max(0, detection.top * renderedHeight - cropY);
  const right = Math.min(preview.width, detection.right * renderedWidth - cropX);
  const bottom = Math.min(preview.height, detection.bottom * renderedHeight - cropY);
  if (right <= left || bottom <= top) return null;
  return {
    left: (left / preview.width) * 100,
    top: (top / preview.height) * 100,
    width: ((right - left) / preview.width) * 100,
    height: ((bottom - top) / preview.height) * 100,
  };
}

module.exports = { createEnvironmentalTracker, intersectionOverUnion, mapDetectionBoxToPreview, trackEnvironmentalDetections };
