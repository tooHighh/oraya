import type { EnvironmentalObjectDetection } from 'expo-camera';

export type TrackedEnvironmentalDetection = EnvironmentalObjectDetection & {
  trackId: number;
  stableFrames: number;
  firstSeenAt: number;
  lastSeenAt: number;
};

export type EnvironmentalTracker = {
  nextId: number;
  tracks: TrackedEnvironmentalDetection[];
};

export function createEnvironmentalTracker(): EnvironmentalTracker;
export function intersectionOverUnion(a: EnvironmentalObjectDetection, b: EnvironmentalObjectDetection): number;
export function trackEnvironmentalDetections(
  state: EnvironmentalTracker,
  detections: EnvironmentalObjectDetection[],
  now?: number,
  options?: { minimumIou?: number; expiryMs?: number },
): { state: EnvironmentalTracker; detections: TrackedEnvironmentalDetection[] };
export function mapDetectionBoxToPreview(
  detection: EnvironmentalObjectDetection,
  frame: { width: number; height: number },
  preview: { width: number; height: number },
): { left: number; top: number; width: number; height: number } | null;
