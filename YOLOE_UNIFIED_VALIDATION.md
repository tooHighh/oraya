# Oraya Unified Test

## Source and installation

The candidate starts from Voice Test commit `5511e830fab511a7b4220c662bfd217294169def` with the exact nine-file diff used for its APK. The binary source diff SHA-256 is `B0272A6121628366DF45C50E93D6B32F0AE9A48FDD1765C5C35AB0C27D8826F1`. The previous packaged Hermes bundle matches the previous build output byte for byte.

Transfer the candidate APK and separate ONNX file with Quick Share or USB. Open the APK in My Files. In Oraya Unified Test, go to **Settings → Environmental Awareness → Import YOLOE model**, select the ONNX file, and start Awareness. The developer object-box view shows the active model and inference time. Without a local model, Settings identifies the built-in COCO fallback. An imported model that fails to initialize produces a detector error.

For rollback, close or disconnect Unified Test and reopen Voice Test. The source APK and its read-only rollback copy both have SHA-256 `93FE9C4BF31FA6D368ED6578D834D6522877DCBE360E15B7ED66D0E424435E21`.

## YOLOE model and measurements

The official YOLOE-26n text-prompt checkpoint was exported with 15 indoor prompts and a 384 × 384 input. ONNX Runtime uses the matching Java/JNI bridge with the native engine already supplied by sherpa. The model file must pass an exact SHA-256 and byte-count check before installation. The app reads boxes and scores. All inference stays on the phone after model import.

- [Official YOLOE-26n checkpoint](https://github.com/ultralytics/assets/releases/download/v8.4.0/yoloe-26n-seg.pt) SHA-256 `1741C1F8DA3CEA47E2C01829C334A50DC0B9BBD05E685B90A3CE84FAE32C8C1B`.
- MobileCLIP2 encoder SHA-256 `35D7F213E4D75F38514E4656AD3CB91158BD33E3805D8AC349F23B186F66982F`.
- ONNX export SHA-256 `E952CDDC6725154EC89C8E961B2C546C7D3161CB1A466A2922BD608ACD0CF69C`.
- The [export recipe](<C:/Users/Marven/oyu/export_yoloe.py>) used Ultralytics 8.4.224, CPU PyTorch 2.15, opset 17, and CLIP commit `7ffa84b3bfa40c42ecc1c77147a855e69cb2dd40`.

Ultralytics identifies its models and code as AGPL-3.0. Its licensing guidance applies to larger integrations. The evaluation APK and model are separate local artifacts. Review the upstream terms and corresponding-source obligations before publishing any combined build or service. [YOLOE documentation](https://docs.ultralytics.com/models/yoloe) · [Ultralytics licensing](https://www.ultralytics.com/license)

On 70 annotated Open Images photos, the local export achieved 32 matching target boxes at score 0.30 and box IoU 0.50. Median latency was 23.67 ms and p90 was 28.96 ms on the laptop, adding about 93 MiB of process RAM. It found 4/6 chairs, 1/6 tables, 3/6 sofas, 5/6 people, 4/6 bottles, 2/6 doors, and 3/6 TVs. Among the added classes it found 4/4 beds, 2/4 backpacks, 3/4 desks, 1/4 monitors, and no matches for stairs, cabinets, or windows at that threshold. The fixture had no trash-bin annotations. No door/TV swaps occurred among these 12 target photos. Some tables, sofas, and monitors had a conflicting top label. These are still-image results without the app's temporal speech filters. The [benchmark script](<C:/Users/Marven/oyu/yoloe_lab.py>) used the annotated images in the project's ignored test-data directory.

Default YOLOE speech gates are 0.30 for a usable candidate, a repeated mean of 0.38 for ordinary names, and 0.55 for strong detections. Near-tied overlapping look-alikes remain uncertain. Potential obstruction requires a strong label from the obstruction list and a central lower-frame position. One pending current observation is allowed. A new strong obstruction can supersede ordinary Awareness speech, and unchanged observations stay suppressed.

## Native still privacy

The older Awareness implementation made one whole-image face pass and treated missing EXIF orientation as upright. Those are two concrete coverage gaps. The cause of the prior physical misses was not reproduced.

The bundled MediaPipe BlazeFace full-range detector scans the upright capture before its first file write. Large stills receive overlapping tile checks. The detector boxes are mapped back to full resolution, padded, and masked with coarse 3 × 3 pixelation. The capture applies EXIF rotation and flips. An exception blocks the still before the cache or upload path. Local OCR, Gemini, and Save This continue using the resulting image URI. Small, occluded, and poorly lit faces can be missed. The preceding ML Kit experiment timed out on the emulator portrait, so the candidate uses the bundled MediaPipe detector. The separate browser WebRTC feed and canvas snapshots remain outside this native protection. [MediaPipe BlazeFace full-range weights and license](https://huggingface.co/litert-community/MediaPipe-FaceDetector-BlazeFace-Full-Range)

Test privately with a consenting person or printed portrait. Try upright and rotated captures, including faces near the edge. Inspect the saved JPEG and authorized thumbnail. Verify Read Text with a nearby text sample, Describe Surroundings with existing Gemini consent, Save This, memory retrieval, wake, Repeat, Stop Speaking, and language switching.

## A35 distance protocol

Google lists ARCore Depth support for the A35 5G. Integrating its SharedCamera session with the existing CameraX capture path still needs physical verification. The [offline depth evaluator](<C:/Users/Marven/oyu/depth_lab.py>) reads the indoor metric Depth Anything V2 Small model and can align same-frame YOLOE boxes. It rejects unstable patches, ambiguous matches and readings beyond 4 m. The phone candidate keeps distances disabled. [ARCore supported devices](https://developers.google.com/ar/devices?hl=en) · [SharedCamera API](https://developers.google.com/ar/reference/java/com/google/ar/core/SharedCamera)

Measure stationary visible target surfaces at 0.5, 1, 2, 3 and 4 m. Record two calibration clips and five separate verification clips per distance, plus five farther checks. Use the rear 1× camera and centered targets. The evaluator accepts a CSV with `sample,video,seconds,x,y,w,h,actual_m,split,label`. The box uses center-square normalized coordinates and the label is a lowercase YOLOE prompt. Pass the metric checkpoint with `--model`, the CSV with `--manifest`, and the YOLOE export with `--detector` and `--yoloe`. Review errors and invalid coverage before enabling any meter output. Measure capture-to-speech latency, battery and temperature on the phone in matched stationary runs.

## Build and automated verification

The signed arm64-v8a APK is [Oraya Unified Test](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-unified-test-arm64-v8a.apk>). Its package ID is `com.oraya.mobile.voiceyoloetest`. It was built on 2026-12-01 at 11:53:45 Beirut time. APK SHA-256: `3B7E5A65BE4F1CBA40B9C267AFA9747C657FDB0D730C75ABA931CFD8DC166384`.

- Mobile regression suite: 105 passed. TypeScript, Expo lint, Android release lint and APK signature verification passed.
- Offline depth evaluator: 6 regression tests passed. Backend test suite: 329 passed, 8 skipped.
- Android x86_64 emulator: 3 tests passed. The imported YOLOE export identified a door. A real portrait produced a padded mask that changed pixels in the encoded JPEG. A synthetic mask check verified the padded area changed while outside pixels stayed intact.
- APK contents: all 11 wake assets and native sherpa/ONNX Runtime libraries match the Voice Test APK byte for byte. The arm64 JNI bridge references `OrtGetApiBase@VERS_1.27.1`.
- Direct work on the A35 remains pending, including wake accuracy, voice routing and interruption, native stills through OCR and Gemini, stored thumbnail pixels, object and obstruction labels, latency, battery, and temperature. There are no measured A35 distance errors. Live MySQL and Gemini services were not requalified by these automated tests.

## Files changed from Voice Test

- App entry point and speech filtering: `App.tsx`, `environmentalNotifications.cjs`, `environmentalNotifications.d.cts`, `environmentalTracking.cjs`, `environmentalTracking.d.cts`.
- Android model import and candidate label: `android/app/src/main/java/com/oraya/mobile/MainApplication.kt`, `android/app/src/main/java/com/oraya/mobile/OrayaModelFiles.kt`, `android/app/src/main/res/values/strings.xml`.
- Camera, privacy, and native inference: `patches/expo-camera+58.0.14.patch` and `android/gradle/oraya-ort-bridge.gradle`. The dependency patch includes the instrumented camera tests.
- Assets: `assets/environmental/oraya-yoloe-profile.json`, `assets/environmental/blaze_face_full_range.tflite`, `assets/environmental/BLAZEFACE-LICENSE.txt`.
- Tests and lab tools: `.gitignore`, `tests/cameraQuality.test.cjs`, `tests/environmentalDetection.test.cjs`, `tests/handsFreeAuto.test.cjs`, `tests/test_depth_lab.py`, `depth_lab.py`, `export_yoloe.py`, `object_detector_lab.py`, `yoloe_lab.py`.
- `android/app/src/main/assets/oraya-kws-en/MODEL_INFO.md` and `tokens.txt` use the exact line endings from the prior packaged Voice Test. Their substantive content was preserved.
