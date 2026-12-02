# Oraya Stream Trace Test

## Current finding

The laptop holds a running HTTPS server. No Galaxy A35 was attached through ADB, and the workspace contains earlier emulator and synthetic-viewer logs only. There is no correlated recording of the reported A35 failure. The first failing component is still unknown. This candidate adds diagnostics and keeps the existing stop, retry, media privacy, and camera ownership behavior.

The viewer's connection-state handler calls `hidePicture(..., true)` on `DISCONNECTED`, `FAILED`, or `CLOSED`. That detaches `video.srcObject`. A recovered peer using the same track may therefore have a blank player even without peer disposal. The diagnostics distinguish `viewer_detached_track` from an actual peer close and from a server stop. This viewer path has not been identified as the first event in the A35 incident.

## Shutdown and ownership audit

| Owner | Paths that can end or interrupt video |
| --- | --- |
| Android app | Stop button, Disconnect services, AppState backgrounding, component effect teardown, permission loss, switching away from Read Text, and camera mount errors. Ordinary rerenders keep the same sharing controller. Leaving Read Text is currently an explicit lifecycle stop. |
| Android sharing controller | A failed offer or answer, expired or inactive share, viewer departure, failed candidate delivery, expired signaling recovery window, first-frame/ICE timeout, sustained viewer frame stall, and native redaction or background events. One peer can be replaced during an outage. |
| Android media bridge | A new peer request can seal and dispose the previous publisher. Host pause, destroy and module invalidation also close it. Cancellation during initialization disposes the unused publisher. |
| Native camera and publisher | CameraX preview pause and cleanup unbind the camera. Recreating the camera use cases also unbinds and rebinds them. Camera-frame and privacy-processing exceptions or repeated privacy deadlines can seal the publisher. Its disposal ends the track and destroys the RTC resources. |
| Python signaling | Explicit camera stop, the 12-second sharing lease, viewer departure or 8-second viewer lease expiry, phone session departure or expiry, native phone recovery, and replacement of a share. Signaling uses HTTPS polling. |
| Viewer | A replacement offer, server camera stop, peer departure, signaling failure, and page hide close the peer. The connection callback and a remote track ending can detach the player. The frame watchdog reports missing decoded frames. |

## Collect the real A35 trace

1. Restart the laptop backend with its existing Run Gemini launcher parameters, pairing file and certificate. Reload the private viewer link and open **Stream diagnostics**. The restart activates the server trace. The previous live backend was left in place during testing.
2. Copy the APK to the Galaxy A35 using USB file transfer or Quick Share. Open it in My Files and install **Oraya Stream Trace Test** alongside the previous APK. If Android asks, temporarily allow My Files to install unknown apps. Disconnect the prior Oraya app if it still holds the phone slot. Pair the new app with the existing server. Enable **Show object boxes and confidence scores (developer view)** in Settings and return to **Read Text**.
3. Start sharing. Keep the phone stationary and foregrounded for two minutes, then try same-screen OCR and Awareness actions. If changing tabs, record the action because leaving Read Text currently stops sharing by design.
4. If video ends or freezes, capture the Android trace and the viewer trace before tapping Start again. Include the server terminal's `oraya_stream_trace` rows for the same `stream`, particularly any final row that never reached the viewer after a lease release. When available, Android Logcat's `OrayaStreamTrace` tag includes native cleanup even after React teardown.
5. Preserve the last good decoded-frame row and the next connection, signaling, camera, privacy or cleanup rows from each side. The `stream` ID groups one Start action. `peer` distinguishes replacement negotiations within it. Timestamps are epoch milliseconds. Use the offer/answer pairs to account for phone and laptop clock skew when ordering nearby events.

The traces contain only generated diagnostic IDs, timestamps, event names, triggering functions, fixed reason codes and available connection/ICE/signaling/track states. The Android and viewer panels are bounded in memory. Server terminal output contains a sanitized matching trace even if the viewer's authorization ends. Pairing links, authentication IDs, SDP, ICE addressing, images and speech are outside the trace.

## Files and rollback

The mobile worktree is `C:\Users\Marven\oyu` on branch `oraya-stream-trace-test`. This work adds instrumentation in `App.tsx`, `cameraSharing.cjs`, `cameraSharing.d.cts`, `android/app/src/main/java/com/oraya/mobile/OrayaCameraShareModule.kt`, `patches/expo-camera+58.0.14.patch`, and the app label in `android/app/src/main/res/values/strings.xml`. Mobile tests use `tests/cameraSharing.test.cjs`.

Laptop instrumentation is in `live-demo/server.py`, `live-demo/app.js`, `live-demo/viewer.html`, and `live-demo/style.css`. Laptop tests use `live-demo/test_native_session.py` and `live-demo/test_native_stream_viewer.cjs`.

The prior Stream Recovery Test APK has a read-only backup under `private-backups\android`. To roll back the phone, stop sharing, disconnect the trace app in Settings, and reopen Stream Recovery Test.

## Build and verification

- The signed arm64-v8a candidate is [Oraya Stream Trace Test](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-stream-trace-test-arm64-v8a.apk>). Package ID is `com.oraya.mobile.streamtracetest`. The APK was built December 1, 2026 at 17:42:54 Beirut time. SHA-256 is `07D041401D50E472AF69E5CFEBE51C76FF2E567BD8108E655B5CDE3F778AB908`.
- The candidate matches all 13 checked wake-model, wake-library and face-model entries byte for byte against the preserved Stream Recovery Test APK. The rollback APK SHA-256 is `7C0AB284164D60B1D00839245784514D5B68282FC5862D51DF8678FA12BCB0C1`.
- The mobile suite passed 119 tests. TypeScript, ESLint, the Android release build and release APK signature verification passed. The backend ran 339 tests, with 331 passing and eight skipped.
- Four Android emulator instrumentation tests passed. The native WebRTC loopback decoded face-masked video after 7.041 seconds and compared the received pixels with masked and raw reference frames. It ran on x86_64 with test inputs.
- Two Microsoft Edge WebRTC loopback runs exercised the real HTTPS signaling and viewer code with a synthetic publisher. Both connection orders drew changing frames, correlated the stream IDs and cleared the viewer on explicit stop. The publisher-first hold decoded 1,267 frames in 125 seconds. The track list contained video only.
- The existing app deliberately stops sharing on leaving Read Text. Foreground navigation away from that tab, real network loss and a redacted two-minute stream need confirmation on the A35. CameraX, network and privacy behavior on that phone remain unmeasured by these browser tests.
