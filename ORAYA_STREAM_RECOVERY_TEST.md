# Oraya Stream Recovery Test

## Disconnect diagnosis

The laptop listener passed its TLS and pairing check. The prior controller treated WebRTC `DISCONNECTED` as an immediate failure. Replaying that state on each of two consecutive peers closed both peers before they could recover. A single failed Android signaling poll also closed sharing. These behaviors were reproduced locally. The Galaxy A35 disconnect has no captured trace, so its exact failing stage is still unknown.

The candidate waits up to six seconds for a disconnected peer or a stalled viewer to recover. A sustained outage allows one replacement peer. True WebRTC `FAILED` can trigger that replacement immediately. A successful decoded-frame acknowledgement restores live status. A soft HTTPS polling failure is retried within seven seconds, below the server's 12-second native share lease in the normal polling path. Session expiry, viewer departure, app backgrounding, explicit Stop, and redaction failure still end the share.

In Settings, enable **Show object boxes and confidence scores (developer view)**. On Read Text the camera share panel shows the last 24 timestamped stages and stop reasons. It distinguishes an accepted offer, an applied answer, connected peer state, sender RTP stats showing a frame sent, and the viewer's decoded-frame acknowledgement. The display excludes identifiers, SDP, ICE addresses, media, and credentials.

## Light detection

The existing CameraX analyzer samples 144 points from the luma plane at up to one sample every 350 ms. It divides the samples into a 3 × 3 grid. A region counts as dark when at least 12 of its 16 points have luma at or below 48 on the 0–255 scale. The scene qualifies as dark at median luma 44 or below with at least seven dark regions. Recovery requires median luma 62 or above with at most four dark regions. Both transitions require three fresh samples spanning at least 650 ms. Time gaps, stale frames and older samples cannot form a transition.

Darkness suppresses object announcements. The app can say the low-light message once per dark period with a 15-second minimum between warnings. Busy speech or OCR takes precedence. The warning disappears and object announcements resume after confirmed brighter frames. All light analysis runs locally. Tests cover synthetic dark, partly dark, stale and recovered scenes. These initial settings still need validation under A35 auto-exposure and representative room lighting.

## Source and delivery

The mobile root is `C:\Users\Marven\oyu`, branch `oraya-stream-recovery-light-test`. The parent APK is Camera Share Test with SHA-256 `3E7F4005EE508AF9582A43FBC44E5498F6B3B1D96B21F397CC81F5986F12FFEE`. A read-only rollback copy is in `private-backups\android`. This candidate uses package ID `com.oraya.mobile.streamrecoverytest`. It uses the existing laptop server and viewer code.

- App and signaling: `App.tsx`, `cameraSharing.cjs`, `cameraSharing.d.cts`, `orayaClient.ts`, and `android/app/src/main/res/values/strings.xml`.
- Low light: `cameraLight.cjs`, `cameraLight.d.cts`, and `patches/expo-camera+58.0.14.patch`. The patch updates the shared analyzer, native event definitions, native WebRTC sender stats, and the Expo event bridge.
- Tests: `tests/cameraLight.test.cjs`, `tests/cameraSharing.test.cjs`, and `tests/environmentalDetection.test.cjs`.

## A35 acceptance and rollback

Install the new APK from My Files and disconnect any earlier app that holds the room's phone slot. Pair in Settings at `https://172.16.56.46:8443` using the existing private room code. Open the laptop's private viewer link, then tap **Start camera sharing** on the app's Read Text screen.

Keep the phone stationary and confirm changing frames for at least two minutes. While sharing, try **Read Text**, **Hey → Describe Surroundings**, and Environmental Awareness. Import YOLOE into the new app package if needed. Point at a dark room, then turn on the light. Test a small dark object in a lit room. Expect one warning in the sustained dark scene and normal announcements after recovery. Verify face masking in the received stream separately. Test Stop, backgrounding and a brief Wi-Fi disruption. Save the displayed timestamps and stop reason if sharing ends early.

To roll back, stop sharing and disconnect the recovery app in Settings. Open the older Camera Share Test app or install its preserved APK.

## Build and automated verification

[Signed arm64-v8a candidate](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-stream-recovery-light-test-arm64-v8a.apk>). Built December 1, 2026 at 17:16:34 Beirut time. SHA-256 `7C0AB284164D60B1D00839245784514D5B68282FC5862D51DF8678FA12BCB0C1`. The APK signature and 12 base wake, runtime, and face-model entries verified.

119 mobile tests passed. TypeScript, Expo lint, Android release lint and the release build passed. The backend suite passed 331 tests with 8 skipped. The local viewer decoded changing frames through the native signaling contract with a synthetic sender and cleared the video on Stop. The regression suite uses test providers for OCR and Gemini. The laptop server and viewer need no restart for this mobile-only update.

All four Android emulator tests passed. The native WebRTC pair decoded the face-processed portrait in approximately 6.3 seconds and stopped receiving new frames after Stop. The publisher lowered resolution during privacy-processing overruns. The sustained two-minute stream, physical camera coexistence, and light thresholds still require Galaxy A35 validation.
