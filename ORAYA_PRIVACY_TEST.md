# Oraya Privacy Test

## Install and rollback

The candidate has package ID `com.oraya.mobile.privacytest` and installs beside Voice Test and Unified Test. Transfer the new APK and `oraya-yoloe-26n-indoor-384.onnx` with Quick Share or USB. Open the APK in My Files. In Settings → Environmental Awareness, choose **Import YOLOE model** and enable **Show object boxes and confidence scores**. Open Read Text and turn Awareness on. Wait for a successful frame with **Model: YOLOE**. Settings can indicate the model file is installed before native inference has run.

To verify photo output, point the phone at a printed portrait or a consenting subject and select **Check face privacy**. Inspect the processed photo and reported mask count. Try portrait and landscape, a face near the edge, and a larger distance. Clear the test photo when finished. Test Describe Surroundings and Save This separately, then open the stored image from the authorized dashboard. The test photo does not create a memory. The ordinary camera preview is local and shows the camera feed before still processing.

The read-only rollback APK is `private-backups/android/oraya-unified-test-arm64-v8a-3B7E5A65.apk`. Its SHA-256 is `3B7E5A65BE4F1CBA40B9C267AFA9747C657FDB0D730C75ABA931CFD8DC166384`. The older application IDs stay available. Close the candidate and reopen Unified Test to roll back on the phone.

For browser changes, restart the laptop backend with the existing configured launcher and reload the paired `/phone` and `/viewer` pages. The native Android app takes and uploads explicit stills. The paired browser phone page supplies live WebRTC to the authorized viewer. The dashboard can show live frames and authorized stored thumbnails with time and text. The existing sample selector keeps a useful frame per interval. Automatic processing uses local OCR, and explicit hosted visual requests can attach scene and object metadata to authorized saved observations. Existing searchable images are served under the existing access controls. Uploaded images from older clients and existing records retain their original pixels.

## Naming and privacy changes

YOLOE enters the ordinary-name path at 0.30. From 0.30 through 0.49 the speech is tentative. From 0.50 it uses the detected name. Similar overlapping hypotheses are withheld as ambiguous when their scores are within 0.12, with stricter overlap for unrelated classes. Obstructions require a configured class in the lower central part of the image, a current score of at least 0.65 and two recent observations at or above 0.50. Look at the exact class, score and decision in the local developer view.

Android adds more large-still overlap coverage, wider mask padding, a processed-photo preview, and a check for native face-processing success before the photo is eligible for OCR, Gemini or storage. Browser processing uses the same-origin MediaPipe 0.10.21 runtime and its compatible BlazeFace short-range model. The WebRTC track comes from a separate canvas published only after local face processing. Manual browser snapshots and automatically selected JPEGs pass through the privacy processor before encoding. A privacy failure blocks publication. Multiple masks can cover the same face. Small, distant or obscured faces can be missed, so check representative examples before publishing the feed.

Browser library assets come from `@mediapipe/tasks-vision@0.10.21`. The web short-range model SHA-256 is `B4578F35940BF5A1A655214A1CCE5CAB13EBA73C1297CD78E1A04C2380B0152F`. The Android full-range model is separate. [MediaPipe Web face detector](https://developers.google.com/edge/mediapipe/solutions/vision/face_detector?tab=Web) · [Official web model](https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite)

## A35 metric distance calibration

Google lists ARCore Depth for the Galaxy A35 5G. The candidate camera path binds CameraX preview, analysis and still capture and has no verified ARCore shared session or synchronized depth stream. Starting a second independent camera session could contend for the camera. The selected evaluation method runs Depth Anything V2 Small with its pinned indoor metric Hypersim checkpoint on the laptop. YOLOE and depth use the same decoded RGB frame. The evaluator rejects ambiguous or stale associations, sparse or mixed patches, and unstable measurements across three distinct frames. It checks held-out clips and preserves out-of-range measurements for error analysis. Metric announcements are disabled. [ARCore device support](https://developers.google.com/ar/devices?hl=en) · [ARCore SharedCamera](https://developers.google.com/ar/reference/java/com/google/ar/core/SharedCamera)

From PowerShell, generate the capture template in a folder holding the clips. The existing project test dependencies provide OpenCV, NumPy and ONNX Runtime. The GUI annotation command requires an OpenCV build with HighGUI.

```powershell
$project = 'C:\Users\Marven\OneDrive\Desktop\Oraya\Oraya'
$env:PYTHONPATH = "$project\tmp\oraya-lab-metrics;$project\tmp\oraya-face-runtime;$project\tmp\oraya-yoloe-tools;$project\tmp\oraya-depth-runtime"
py -3.14 C:\Users\Marven\oyu\depth_lab.py --make-manifest .\a35-depth.csv --label chair
```

Record a separately started clip for each row using the A35 rear 1× camera. Keep the target centered and visible in the center square, and hold the camera still for at least three seconds. Measure from the camera to the object surface with a tape and enter the actual reading in `actual_m`. Use targets near 0.5, 1, 2, 3 and 4 m and five farther controls. Include different lighting and angles in the verification clips. Keep the measured in-range 4 m group at or below 4 m. Use `seconds` to choose a stable moment, then annotate and evaluate.

```powershell
py -3.14 C:\Users\Marven\oyu\depth_lab.py --annotate .\a35-depth.csv --output .\a35-depth-marked.csv
py -3.14 C:\Users\Marven\oyu\depth_lab.py --model "$project\tmp\depth_anything_v2_metric_hypersim_vits_518.onnx" --manifest .\a35-depth-marked.csv --detector "$project\output\oraya-yoloe-26n-indoor-384.onnx" --yoloe
```

The report includes raw and calibrated errors, p90, worst error, and invalid rate for each range band. It will leave phone distance output disabled. Use the developer view on the A35 to record inference time, rate-limited and stale frames, and analyzer-to-speech latency. Record face-processing time from **Check face privacy**. Log app memory and CPU, battery level, and device temperature before and after a five-minute matched run. The app counts frames skipped by its analyzer; the camera driver can drop additional frames.

## Files changed

Android source in `C:\Users\Marven\oyu` on branch `oraya-unified-privacy-test`

- `App.tsx`, `environmentalNotifications.cjs`, `environmentalNotifications.d.cts`, and `android/app/src/main/res/values/strings.xml`.
- `patches/expo-camera+58.0.14.patch` covers face mask processing, native still metadata, analyzer counters, camera event types, and the corresponding native code in the installed dependency.
- `depth_lab.py`, `tests/test_depth_lab.py`, and `tests/environmentalDetection.test.cjs`.

Laptop web demo under the project’s `live-demo` directory

- `face_privacy.js`, `face-privacy-assets/`, `app.js`, `frame_selection.js`, `phone.html`, `server.py`, `service-worker.js`, and `translations.js`.
- `test_face_privacy_browser.cjs`, `test_browser.cjs`, and `test_automatic_browser.cjs`.

## Build and validation results

- [Oraya Privacy Test arm64-v8a APK](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-privacy-test-arm64-v8a.apk>). SHA-256 `D82A21A42CBF2FC4A17116F343BC099C54A16733B578B8B25BB9D409E7C8D742`. Built December 1, 2026 at 12:41:52 Beirut time. The APK signature verified and all 11 wake assets and runtime libraries matched Unified Test.
- 107 mobile and 7 depth tests passed. Backend regressions passed 329 tests with 8 skipped. All 14 frame-selection component checks passed. TypeScript, Expo lint and Android release lint passed.
- All 3 Android x86_64 emulator instrumentation tests passed. The imported YOLOE export detected a door, a real portrait retained the native mask after JPEG compression, and the synthetic test confirmed that padding altered pixels while the outside remained intact.
- Chromium tests exercised real local WebRTC, camera lifecycle, useful-frame selection, dashboard access, and visual response handling with provider doubles. The portrait test verified altered decoded viewer pixels, the automatic JPEG, and the actual manual OCR upload bytes. Blocking model requests prevented a WebRTC offer and a manual photo upload. No live Gemini/MySQL A35 cycle was run.
- In the isolated Chromium portrait run, the last processed video frame took 8.1 ms, the still took 45.7 ms, and 9 video frames had zero processing deadline drops. This is a small laptop sample. Mean absolute change for sampled face-region red pixels was 43.6 on a 0–255 scale.
- The inherited YOLOE laptop benchmark measured 23.7 ms median and about 93 MiB of added process RSS. Ten repeated-image metric-depth benchmark frames took 771.6 ms median and 1121.0 ms p90 on the laptop. This is timing evidence and supplies no true distance error.
- On the Galaxy A35, the new APK, installed model selection, real face coverage, voice flows, actual Gemini/MySQL persistence, distance errors, CPU, memory, battery, and temperature still need physical verification.
