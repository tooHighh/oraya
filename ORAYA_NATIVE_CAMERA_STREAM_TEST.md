# Oraya Camera Share Test

## Source and rollback

The mobile worktree is `C:\Users\Marven\oyu` on branch `oraya-native-camera-stream-test`. This is the Voice Test and Unified Test source lineage at `5511e830fab511a7b4220c662bfd217294169def` plus its local build diff and the later Privacy Directions changes. Before editing, the published Privacy Directions APK and the worktree's last built APK both matched SHA-256 `3310E0FA90E52B4C8E7C488F5EAB6791856A2C2768B666AD3B9135714A740981`. The read-only APK backup and source checkpoint are in the project's `private-backups\android` directory.

The candidate package ID is `com.oraya.mobile.streamtest`. For rollback, stop sharing, disconnect Camera Share Test in Settings to free the phone slot, and reopen the previous app.

## Camera, privacy and signaling

One rear CameraX use-case group supplies Preview, ImageCapture and ImageAnalysis. WebRTC subscribes to ImageAnalysis. The same camera group serves local OCR, Gemini stills, memory captures and YOLOE. Starting or stopping sharing does not open a second camera. Navigation away from Read Text or backgrounding seals the native publisher. Returning requires a new Start tap.

Each frame sent to the encoder is processed by the on-device BlazeFace detector and padded pixelation. No raw video file is written. One frame at a time enters the privacy worker. The privacy worker warms the detector before accepting camera input. It drops frames that exceed 245 ms, reduces resolution after recurring deadline misses, and stops if the lowest resolution still misses five consecutive deadlines or a privacy exception occurs. The target is up to 640 × 480 or 480 × 640 in portrait, up to 12 FPS, and a 900 kbps bitrate cap. Difficult or missed faces can remain visible.

The pinned dependency is `io.github.webrtc-sdk:android:150.7871.09`. The published AAR SHA-256 is `A8698A45ACC3E796B0A37B1ABC89F662527C52093F473320428E55C0CA67C905`. The library declares BSD-3-Clause and the APK carries the upstream WebRTC notice. The peer uses a single send-only video transceiver. [Maven Central](https://central.sonatype.com/artifact/io.github.webrtc-sdk/android/150.7871.09)

The native app reuses the existing paired phone ID and the authenticated HTTPS `/api/signal` and `/api/events` routes. An explicit native Start opens a temporary sharing session. The existing SDP and trickle ICE exchange establishes direct LAN video. The server accepts one media section of type video in a native offer. The viewer labels the publisher as native Android or browser phone and uses decoded frames for live and freshness status.

One renegotiation is permitted for the same viewer. Viewer departure, Stop, backgrounding, or expiration of the 12-second native sharing lease ends sharing. The native memory session persists independently. **Share saved history with this viewer** is a separate approval under the existing dashboard permission mechanism. Approval from that control expires with the native share.

## Galaxy A35 installation and physical verification

1. Restart the laptop backend with the existing `live-demo\run-gemini.ps1` settings and room token. Open its printed private viewer link at `https://localhost:8443/viewer`. The running server was left in place during isolated testing.
2. Transfer the APK using Quick Share or USB and open it in **My Files**. Disconnect the other Oraya app in Settings or close a browser `/phone` page if it holds the single phone slot.
3. In **Oraya Camera Share Test → Settings**, enter `https://172.16.56.46:8443` and the existing private pairing code. Tap **Connect to Oraya services**. The phone and laptop should share the same Wi-Fi, and the phone needs to trust the existing Oraya CA.
4. Open **Read Text**, grant camera permission, and tap **Start camera sharing**. Check for changing video and the **Native Oraya Android** label on the laptop. Inspect the received face pixels using a printed portrait or consenting subject. Check portrait and landscape orientation.
5. While streaming, try **Read Text**, **Hey → Describe Surroundings**, and **Environmental Awareness**. Import the existing YOLOE ONNX in this new package if you use YOLOE. Check that the timeline remains locked until you separately approve the viewer reference.
6. Test **Stop camera sharing**, backgrounding, and replacing the viewer independently. Verify the laptop image clears and that backgrounding or a viewer change requires a new Start tap. Run OCR after stopping the stream.
7. Compare a stopwatch shown to the camera with the viewer's rendition of the same clock to measure glass-to-glass delay. Use the viewer's playback counters over ten seconds for FPS and frame drops. The native developer view reports submitted frames, processor skips, and privacy processing time. Compare phone CPU, memory, battery, temperature, wake performance and camera behavior with sharing off and on.

## Files changed

- Mobile app: `App.tsx`, `orayaClient.ts`, `cameraSharing.cjs`, `cameraSharing.d.cts`, `android/app/src/main/java/com/oraya/mobile/MainApplication.kt`, `android/app/src/main/java/com/oraya/mobile/OrayaCameraShareModule.kt`, `android/app/src/main/res/values/strings.xml`, and `android/app/src/main/assets/licenses/WebRTC-LICENSE.txt`.
- Native dependency patch: `patches/expo-camera+58.0.14.patch` includes the WebRTC dependency, shared analyzer, face-processing entry point, `OrayaRtcPublisher.kt`, and Android loopback tests.
- Mobile tests: `tests/cameraSharing.test.cjs` and `tests/environmentalDetection.test.cjs`.
- Laptop: `live-demo/server.py`, `live-demo/dashboard_access.py`, `live-demo/app.js`, `live-demo/viewer.html`, `live-demo/translations.js`, and `live-demo/service-worker.js`.
- Laptop tests: `live-demo/test_native_session.py` and `live-demo/test_native_stream_viewer.cjs`.

## Verified build and tests

[Oraya Camera Share Test arm64-v8a APK](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-native-camera-stream-test-arm64-v8a.apk>). Built December 1, 2026 at 13:39:36 Beirut time. SHA-256 `3E7F4005EE508AF9582A43FBC44E5498F6B3B1D96B21F397CC81F5986F12FFEE`. The APK signature verified and all 11 packaged wake assets and libraries matched the base. The packaged face weights also matched.

- All 113 mobile tests passed. TypeScript, Expo lint, Android release lint and the arm64 build passed.
- Backend HTTPS and unit tests passed 331 with 8 skipped. Isolated tests covered native sharing authorization, SDP and ICE exchange, viewer replacement, lease expiration, the separate history grant, and OCR and Gemini endpoints during a share using test providers.
- The existing browser-to-browser WebRTC regression passed. The browser test using the native HTTPS contract decoded changing video on the real viewer with one video track and cleared it on Stop. The synthetic sender to browser first-frame check took approximately 2.0 seconds including signaling.
- All 4 Android emulator tests passed. The two native WebRTC peers decoded the processed portrait, saw one video media section, and stopped accepting new frames after Stop. Initial privacy overruns automatically reduced the resolution. The first protected decoded frame arrived after about 3.8 seconds in the two-core emulator loopback.
- Physical Galaxy A35 camera delivery, foreground behavior, real face coverage, OCR, Gemini, YOLOE coexistence, frame rate, latency, CPU, battery and temperature remain pending.
