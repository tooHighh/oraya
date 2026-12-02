/* Only the processed canvas is eligible for encoding or WebRTC transmission. */
(function (root) {
  'use strict';

  const assets = '/face-privacy-assets';
  const frameIntervalMs = 140;
  const maxFrameMs = 260;
  let detectorPromise;

  function prepare() {
    detectorPromise ??= import(assets + '/vision_bundle.mjs').then(async ({FaceDetector, FilesetResolver}) => {
      const files = await FilesetResolver.forVisionTasks(assets);
      return FaceDetector.createFromOptions(files, {
        baseOptions: {modelAssetPath: assets + '/blaze_face_short_range.tflite', delegate: 'CPU'},
        runningMode: 'IMAGE',
        minDetectionConfidence: 0.40,
      });
    }).catch(error => {
      detectorPromise = undefined;
      throw error;
    });
    return detectorPromise;
  }

  function scan(detector, canvas, tiles) {
    const boxes = detector.detect(canvas).detections.map(item => item.boundingBox);
    if (!tiles || Math.min(canvas.width, canvas.height) < 640) return boxes;
    const tile = document.createElement('canvas');
    tile.width = Math.ceil(canvas.width * 0.62);
    tile.height = Math.ceil(canvas.height * 0.62);
    const drawing = tile.getContext('2d');
    for (const x of [0, canvas.width - tile.width]) {
      for (const y of [0, canvas.height - tile.height]) {
        drawing.drawImage(canvas, x, y, tile.width, tile.height, 0, 0, tile.width, tile.height);
        for (const item of detector.detect(tile).detections) {
          const box = item.boundingBox;
          boxes.push({...box, originX: box.originX + x, originY: box.originY + y});
        }
      }
    }
    return boxes;
  }

  function mask(canvas, boxes) {
    if (!boxes.length) return 0;
    const context = canvas.getContext('2d');
    const mosaic = document.createElement('canvas');
    mosaic.width = mosaic.height = 3;
    const small = mosaic.getContext('2d');
    let count = 0;
    for (const box of boxes) {
      const {originX: x, originY: y, width, height} = box;
      if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0) throw Error('face_box_invalid');
      const left = Math.max(0, Math.floor(x - width * 0.38));
      const top = Math.max(0, Math.floor(y - height * 0.48));
      const right = Math.min(canvas.width, Math.ceil(x + width * 1.38));
      const bottom = Math.min(canvas.height, Math.ceil(y + height * 1.48));
      if (left >= right || top >= bottom) throw Error('face_box_outside_frame');
      small.drawImage(canvas, left, top, right - left, bottom - top, 0, 0, 3, 3);
      context.imageSmoothingEnabled = false;
      context.drawImage(mosaic, 0, 0, 3, 3, left, top, right - left, bottom - top);
      count++;
    }
    return count;
  }

  async function protect(canvas, tiles = true) {
    const detector = await prepare();
    if (!canvas.width || !canvas.height) throw Error('privacy_frame_unavailable');
    const start = performance.now();
    const masks = mask(canvas, scan(detector, canvas, tiles));
    return {masks, ms: performance.now() - start};
  }

  async function createStream(video, active, onError) {
    const detector = await prepare();
    if (!active() || !video.videoWidth || !video.videoHeight) return null;
    const staging = document.createElement('canvas');
    const output = document.createElement('canvas');
    const outputDrawing = output.getContext('2d');
    const scale = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight));
    staging.width = output.width = Math.max(1, Math.round(video.videoWidth * scale));
    staging.height = output.height = Math.max(1, Math.round(video.videoHeight * scale));
    const drawing = staging.getContext('2d');
    const stats = {processed: 0, dropped: 0, masks: 0, ms: 0};

    function paint() {
      const started = performance.now();
      if (video.readyState < 2 || video.paused || !active()) return false;
      drawing.drawImage(video, 0, 0, staging.width, staging.height);
      stats.masks = mask(staging, scan(detector, staging, false));
      stats.ms = performance.now() - started;
      if (stats.ms > maxFrameMs) {
        stats.dropped++;
        outputDrawing.clearRect(0, 0, output.width, output.height);
        return false;
      }
      outputDrawing.drawImage(staging, 0, 0);
      stats.processed++;
      return true;
    }

    // A slow first inference publishes a blank frame. Warm frames can still recover.
    paint();
    const stream = output.captureStream(0);
    const track = stream.getVideoTracks()[0];
    if (!track?.requestFrame) {
      for (const item of stream.getTracks()) item.stop();
      throw Error('protected_stream_unsupported');
    }
    let callback;
    let lastTime = video.currentTime;
    let misses = 0;
    function stop() {
      clearTimeout(callback);
      track.stop();
      staging.width = staging.height = output.width = output.height = 0;
    }
    function loop() {
      if (!active() || track.readyState !== 'live') { stop(); return; }
      try {
        if (video.currentTime !== lastTime) {
          lastTime = video.currentTime;
          misses = paint() ? 0 : misses + 1;
          if (misses >= 5) throw Error('privacy_processing_too_slow');
          track.requestFrame();
        }
        callback = setTimeout(loop, frameIntervalMs);
      } catch (error) {
        stop();
        onError(error);
      }
    }
    track.requestFrame();
    callback = setTimeout(loop, frameIntervalMs);
    return {stream, stop, stats};
  }

  root.OrayaFacePrivacy = Object.freeze({prepare, protect, createStream});
})(window);
