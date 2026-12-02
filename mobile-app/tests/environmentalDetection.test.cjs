'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createEnvironmentalTracker, mapDetectionBoxToPreview, trackEnvironmentalDetections } = require('../environmentalTracking.cjs');
const { createEnvironmentalNotificationState, decideEnvironmentalNotifications, markEnvironmentalNotificationDelivered, cancelEnvironmentalNotifications, formatEnvironmentalNotification } = require('../environmentalNotifications.cjs');

const mobileRoot = path.resolve(process.cwd());
const app = fs.readFileSync(path.join(mobileRoot, 'App.tsx'), 'utf8');
const analyzer = fs.readFileSync(path.join(mobileRoot, 'node_modules/expo-camera/android/src/main/java/expo/modules/camera/analyzers/EnvironmentalObjectAnalyzer.kt'), 'utf8');
const cameraView = fs.readFileSync(path.join(mobileRoot, 'node_modules/expo-camera/android/src/main/java/expo/modules/camera/ExpoCameraView.kt'), 'utf8');
const nativeTest = fs.readFileSync(path.join(mobileRoot, 'node_modules/expo-camera/android/src/androidTest/java/expo/modules/camera/analyzers/OrayaObjectDetectorTest.kt'), 'utf8');
const proguardRules = fs.readFileSync(path.join(mobileRoot, 'android/app/proguard-rules.pro'), 'utf8');
const gradleProperties = fs.readFileSync(path.join(mobileRoot, 'android/gradle.properties'), 'utf8');

function detection(label, left, top, right, bottom, confidence = 0.8) {
  return { label, confidence, left, top, right, bottom, horizontalPosition: 'center', verticalPosition: 'middle' };
}

test('temporal tracking keeps identity for a moving same-class object and separates classes', () => {
  let tracker = createEnvironmentalTracker();
  const first = trackEnvironmentalDetections(tracker, [detection('chair', 0.2, 0.2, 0.5, 0.7)], 1000);
  tracker = first.state;
  assert.equal(first.detections[0].stableFrames, 1);

  const next = trackEnvironmentalDetections(tracker, [
    detection('chair', 0.22, 0.2, 0.52, 0.7),
    detection('person', 0.6, 0.1, 0.9, 0.9),
  ], 1350);
  assert.equal(next.detections[0].trackId, first.detections[0].trackId);
  assert.equal(next.detections[0].stableFrames, 2);
  assert.notEqual(next.detections[1].trackId, first.detections[0].trackId);
  assert.equal(next.detections[1].stableFrames, 1);
});

test('stale tracks expire and detections are never matched to a different class', () => {
  const old = trackEnvironmentalDetections(createEnvironmentalTracker(), [detection('chair', 0.1, 0.1, 0.8, 0.9)], 1000);
  const later = trackEnvironmentalDetections(old.state, [detection('table', 0.1, 0.1, 0.8, 0.9)], 3000);
  assert.notEqual(later.detections[0].trackId, old.detections[0].trackId);
  assert.equal(later.detections[0].stableFrames, 1);
});

test('debug boxes map upright frame coordinates to a center-cropped preview and clip to view', () => {
  const frame = { width: 480, height: 640 };
  const preview = { width: 360, height: 250 };
  const box = mapDetectionBoxToPreview(detection('person', 0.2, 0.1, 0.8, 0.9), frame, preview);
  assert.ok(box);
  assert.ok(box.left >= 0 && box.top >= 0);
  assert.ok(box.left + box.width <= 100.0001);
  assert.ok(box.top + box.height <= 100.0001);
  assert.equal(mapDetectionBoxToPreview(detection('car', 0, 0, 0.001, 0.001), frame, preview), null, 'fully cropped boxes are hidden');
  assert.equal(mapDetectionBoxToPreview(detection('car', 0, 0, 1, 1), { width: 0, height: 0 }, preview), null);
});

test('Android camera frames invoke real MediaPipe inference and keep frames flowing latest-only', () => {
  assert.match(analyzer, /ObjectDetector\.createFromOptions/);
  assert.match(analyzer, /detector\.detect\(mpImage\)/);
  assert.match(analyzer, /setScoreThreshold\(MIN_SCORE\)/);
  assert.match(analyzer, /BitmapImageBuilder\(image\)\.build\(\)/);
  assert.match(cameraView, /ImageAnalysis\.STRATEGY_KEEP_ONLY_LATEST/);
  assert.match(cameraView, /analyzer\.setAnalyzer\(environmentalAnalysisExecutor!!, environmentalObjectAnalyzer!!\)/);
  assert.match(cameraView, /onEnvironmentalObjects\(event\)/);
  assert.match(analyzer, /EnvironmentalObjectRecord\(/);
  assert.match(analyzer, /horizontalPosition/);
  assert.match(analyzer, /verticalPosition/);
  assert.match(analyzer, /imageProxy\.close\(\)/);
});

test('native model instrumentation test checks real COCO labels, confidence, boxes, and measured latency', () => {
  assert.match(nativeTest, /ObjectDetector\.createFromOptions/);
  assert.match(nativeTest, /detector\.detect\(image\)/);
  assert.match(nativeTest, /contains\("bottle"\)/);
  assert.match(nativeTest, /contains\("dining table"\)/);
  assert.match(nativeTest, /Confidence must be normalized/);
  assert.match(nativeTest, /Bounding box must have positive width/);
  assert.match(nativeTest, /elapsedMs/);
});

test('Android release preserves MediaPipe proto fields required by model initialization', () => {
  assert.match(proguardRules, /-keep class com\.google\.mediapipe\.proto\.\*\* \{ \*; \}/);
  assert.match(gradleProperties, /android\.enableMinifyInReleaseBuilds=false/);
});

test('accessible environmental control is bilingual and clearly bounded to Android camera-frame descriptions', () => {
  assert.match(app, /environmentalStart: 'Start Environmental Awareness'/);
  assert.match(app, /environmentalStop: 'Stop Environmental Awareness'/);
  assert.match(app, /environmentalStart: 'Démarrer la détection de l’environnement'/);
  assert.match(app, /environmentalStop: 'Arrêter la détection de l’environnement'/);
  assert.match(app, /accessibilityRole="button" accessibilityLabel=\{environmentalAwarenessEnabled \? t\.environmentalStop : t\.environmentalStart\} accessibilityHint=\{t\.environmentalHint\}/);
  assert.match(app, /environmentalAwarenessEnabled=\{Platform\.OS === 'android' && environmentalAwarenessEnabled\}/);
  assert.match(app, /environmentalOn: 'Environmental Awareness is on\. Object recognition runs on this phone\.'/);
  assert.match(app, /no internet or laptop is needed/);
  assert.match(app, /does not measure distance or provide safe-navigation warnings/);
  assert.match(app, /environmentalAndroidOnly/);
  assert.match(app, /environmentalDebugEnabled && environmentalAwarenessEnabled && environmentalDetections\.map/);
  assert.match(app, /t\.environmentalDetected\}: \{environmentalDetections\.map/);
  // Speech diagnostics are intentionally debug-only and contain metadata, never transcripts.
  assert.match(app, /if \(!__DEV__\) return/);
  assert.match(app, /transcriptRedacted: true, audioSaved: false/);
});

test('object announcements retry after unrelated speech and start their cooldown only after delivery', () => {
  assert.match(app, /decideEnvironmentalNotifications\(environmentalNotificationState\.current, update\.detections/);
  assert.match(app, /environmentalAnnouncementPending\.current = true/);
  assert.match(app, /markEnvironmentalNotificationDelivered\(environmentalNotificationState\.current, plan\.notification/);
  assert.match(app, /if \(!announced\) return/);
  assert.match(app, /cancelEnvironmentalNotifications\(environmentalNotificationState\.current\)/);
});

test('accessible environmental cooldown settings and notification-decision debug details are present', () => {
  assert.match(app, /environmentalCooldownLabel: 'Environmental announcement cooldown'/);
  assert.match(app, /environmentalCooldownHint/);
  assert.match(app, /environmentalCooldownLabel: 'Délai entre les annonces d’objets'/);
  assert.match(app, /accessibilityRole="radio" accessibilityLabel=\{label\}/);
  assert.match(app, /Recent notification decisions/);
  assert.match(app, /environmentalSpeechStatus/);
  assert.match(app, /environmentalSuppressed/);
  assert.match(app, /environmentalLastAnnouncement\.current/);
});

test('notification decisions filter confidence and stability, then prioritize people over furniture', () => {
  let state = createEnvironmentalNotificationState();
  const input = [
    { ...detection('chair', 0.1, 0.1, 0.4, 0.5), trackId: 1, stableFrames: 3 },
    { ...detection('person', 0.5, 0.1, 0.9, 0.9), trackId: 2, stableFrames: 3 },
    { ...detection('car', 0.1, 0.1, 0.4, 0.5, 0.2), trackId: 3, stableFrames: 3 },
    { ...detection('bottle', 0.1, 0.1, 0.2, 0.3), trackId: 4, stableFrames: 1 },
  ];
  const plan = decideEnvironmentalNotifications(state, input, 1000);
  state = plan.state;
  assert.equal(plan.notification.items[0].label, 'person');
  assert.equal(plan.decisions.find((d) => d.trackId === 3).reason, 'low-confidence');
  assert.equal(plan.decisions.find((d) => d.trackId === 4).reason, 'unstable');
  assert.equal(plan.notification.items.length, 2);
});

test('delivered tracks are not repeated, cooldown suppresses new same-label tracks, and stale queued items expire', () => {
  let state = createEnvironmentalNotificationState();
  const chair = { ...detection('chair', 0.1, 0.1, 0.5, 0.7), trackId: 9, stableFrames: 2 };
  let plan = decideEnvironmentalNotifications(state, [chair], 1000, { cooldownMs: 5000 });
  state = markEnvironmentalNotificationDelivered(plan.state, plan.notification, 1000);
  plan = decideEnvironmentalNotifications(state, [chair], 1300, { cooldownMs: 5000 });
  assert.equal(plan.notification, null);
  assert.equal(plan.decisions[0].reason, 'already-announced-track');
  const newChair = { ...chair, trackId: 10 };
  plan = decideEnvironmentalNotifications(state, [newChair], 2000, { cooldownMs: 5000 });
  assert.equal(plan.decisions[0].reason, 'label-cooldown');
  state = createEnvironmentalNotificationState();
  plan = decideEnvironmentalNotifications(state, [newChair], 1000, { pendingTtlMs: 1000 });
  plan = decideEnvironmentalNotifications(plan.state, [], 2500, { pendingTtlMs: 1000 });
  assert.equal(plan.notification, null);
});

test('cancellation clears queued speech notifications', () => {
  const plan = decideEnvironmentalNotifications(createEnvironmentalNotificationState(), [
    { ...detection('person', 0.1, 0.1, 0.8, 0.9), trackId: 1, stableFrames: 2 },
  ], 1000);
  cancelEnvironmentalNotifications(plan.state);
  assert.equal(plan.state.pending.length, 0);
});

test('camera detections flow through tracking, priority decision, and bilingual spoken text formatting', () => {
  let tracks = createEnvironmentalTracker();
  const cameraEvent = [detection('chair', 0.1, 0.2, 0.4, 0.8)];
  tracks = trackEnvironmentalDetections(tracks, cameraEvent, 1000).state;
  const stableFrame = trackEnvironmentalDetections(tracks, cameraEvent, 1350);
  const plan = decideEnvironmentalNotifications(createEnvironmentalNotificationState(), stableFrame.detections, 1350);
  assert.ok(plan.notification, 'stable camera detections should enter the speech notification queue');
  const english = formatEnvironmentalNotification(plan.notification, {
    labels: { chair: 'chair' }, positions: { left: 'on the left', center: 'in the center', right: 'on the right' },
    framePosition: 'in the camera view', multiple: 'Multiple objects detected', possibleObstacle: 'Possible obstacle in the camera view', detected: 'Object detected',
  });
  const french = formatEnvironmentalNotification(plan.notification, {
    labels: { chair: 'chaise' }, positions: { left: 'à gauche', center: 'au centre', right: 'à droite' },
    framePosition: 'dans le champ de la caméra', multiple: 'Plusieurs objets détectés', possibleObstacle: 'Obstacle possible dans le champ de la caméra', detected: 'Objet détecté',
  });
  assert.equal(english, 'Possible obstacle in the camera view: chair in the center.');
  assert.equal(french, 'Obstacle possible dans le champ de la caméra: chaise au centre.');
  markEnvironmentalNotificationDelivered(plan.state, plan.notification, 1400);
  assert.equal(decideEnvironmentalNotifications(plan.state, stableFrame.detections, 1500).notification, null);
});
