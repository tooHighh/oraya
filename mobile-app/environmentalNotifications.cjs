'use strict';

const PRIORITY = { person: 100, car: 95, truck: 95, bus: 95, motorcycle: 90, bicycle: 85, chair: 70, couch: 70, bed: 65, toilet: 65, 'dining table': 60, backpack: 55, handbag: 55, suitcase: 55 };
const OBSTACLES = new Set(['chair', 'couch', 'bed', 'toilet', 'dining table', 'car', 'truck', 'bus', 'motorcycle', 'bicycle', 'suitcase']);

function createEnvironmentalNotificationState() { return { pending: [], notifiedTrackIds: new Set(), lastByLabel: new Map(), decisions: [] }; }

function decideEnvironmentalNotifications(state, detections, now, options = {}) {
  const next = state || createEnvironmentalNotificationState();
  const cooldownMs = options.cooldownMs ?? 9000;
  const confidence = options.minimumConfidence ?? 0.48;
  const stableFrames = options.stableFrames ?? 2;
  const ttlMs = options.pendingTtlMs ?? 6000;
  const expired = next.pending.filter((item) => now - item.createdAt > ttlMs);
  next.pending = next.pending.filter((item) => now - item.createdAt <= ttlMs);
  const queuedIds = new Set(next.pending.map((item) => item.trackId));
  const decisions = expired.map((item) => ({ trackId: item.trackId, label: item.label, reason: 'stale-notification-expired', confidence: item.confidence, priority: item.priority }));
  for (const detection of detections || []) {
    const key = detection.label.toLowerCase();
    let reason = 'eligible';
    if (detection.confidence < confidence) reason = 'low-confidence';
    else if (detection.stableFrames < stableFrames) reason = 'unstable';
    else if (next.notifiedTrackIds.has(detection.trackId)) reason = 'already-announced-track';
    else if (now - (next.lastByLabel.get(key) || -Infinity) < cooldownMs) reason = 'label-cooldown';
    else if (queuedIds.has(detection.trackId)) reason = 'already-queued';
    else {
      next.pending.push({ trackId: detection.trackId, label: key, confidence: detection.confidence, horizontalPosition: detection.horizontalPosition, priority: PRIORITY[key] || 40, createdAt: now });
      queuedIds.add(detection.trackId);
    }
    decisions.push({ trackId: detection.trackId, label: key, reason, confidence: detection.confidence, priority: PRIORITY[key] || 40 });
  }
  next.pending.sort((a, b) => b.priority - a.priority || b.confidence - a.confidence || a.createdAt - b.createdAt);
  next.decisions = [...decisions, ...next.decisions].slice(0, 30);
  const batch = next.pending.slice(0, 3);
  return { state: next, decisions, notification: batch.length ? { items: batch, priority: batch[0].priority, createdAt: batch[0].createdAt } : null };
}

function markEnvironmentalNotificationDelivered(state, notification, now) {
  const ids = new Set(notification.items.map((item) => item.trackId));
  ids.forEach((id) => state.notifiedTrackIds.add(id));
  notification.items.forEach((item) => state.lastByLabel.set(item.label, now));
  state.pending = state.pending.filter((item) => !ids.has(item.trackId));
  return state;
}

function cancelEnvironmentalNotifications(state) { state.pending = []; return state; }

function formatEnvironmentalNotification(notification, options) {
  const descriptions = notification.items.map((item) => `${options.labels[item.label] || item.label} ${options.positions[item.horizontalPosition] || options.framePosition}`);
  const heading = notification.items.length > 1 ? options.multiple : notification.items.some((item) => OBSTACLES.has(item.label)) ? options.possibleObstacle : options.detected;
  return `${heading}: ${descriptions.join('; ')}.`;
}

module.exports = { OBSTACLES, createEnvironmentalNotificationState, decideEnvironmentalNotifications, markEnvironmentalNotificationDelivered, cancelEnvironmentalNotifications, formatEnvironmentalNotification };
