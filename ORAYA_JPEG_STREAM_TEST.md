# Oraya native JPEG streaming candidate

## Architecture

The native app uses a latest-frame HTTPS relay. Expo CameraX still owns the camera. Its analyzer supplies frames to the existing on-device face anonymizer, then the relay encodes the protected result as JPEG. The JPEG path skips peer creation, SDP, ICE and audio. Browser WebRTC and previous native WebRTC APKs remain supported.

The phone targets up to eight frames per second with an image envelope of 640×480 pixels and a 160 KiB JPEG limit. It keeps one processed frame in memory, overwriting it when a newer frame is available. The controller submits one HTTPS upload at a time. EOS, camera errors and privacy errors seal the publisher and cancel the upload. Actual rate depends on the device, face model and network.

The server authenticates the paired native publisher, requires an active, explicitly started share, validates the frame, enforces sequence ordering and rate limits, and exposes one newest frame only to the authorized viewer. It clears the frame on stop, replacement, viewer departure or expiry. The short frame age limit also clears idle frame bytes independently of new requests. There is no frame recording or memory-database write in the relay.

The existing viewer uses its room and viewer session to retrieve JPEGs over HTTPS. It marks the relay live after decoding two different frames. It shows frame age and approximate receive FPS, hides stale frames, and retries transient frame requests. The authorized dashboard and browser WebRTC controls continue using their existing code paths.

## Changed files

- Native control and shared image processing. [OrayaCameraShareModule.kt](<C:/Users/Marven/oyu/android/app/src/main/java/com/oraya/mobile/OrayaCameraShareModule.kt>) · [Expo Camera patch](<C:/Users/Marven/oyu/patches/expo-camera+58.0.14.patch>)
- Mobile controller and integration. [frameSharing.cjs](<C:/Users/Marven/oyu/frameSharing.cjs>) · [frameSharing.d.cts](<C:/Users/Marven/oyu/frameSharing.d.cts>) · [App.tsx](<C:/Users/Marven/oyu/App.tsx>) · [orayaClient.ts](<C:/Users/Marven/oyu/orayaClient.ts>) · [cameraSharing.d.cts](<C:/Users/Marven/oyu/cameraSharing.d.cts>) · [App label](<C:/Users/Marven/oyu/android/app/src/main/res/values/strings.xml>)
- Laptop relay and viewer. [server.py](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/live-demo/server.py>) · [app.js](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/live-demo/app.js>) · [viewer.html](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/live-demo/viewer.html>) · [style.css](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/live-demo/style.css>)
- Regression tests. [Mobile controller](<C:/Users/Marven/oyu/tests/frameSharing.test.cjs>) · [Relay unit tests](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/live-demo/test_frame_relay.py>) · [HTTPS viewer integration](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/live-demo/test_native_jpeg_viewer.cjs>). The Expo Camera patch includes the updated Android instrumentation test.

## Start the server and pair the existing viewer

The running laptop process needs to restart to register the new endpoint. Run this in PowerShell on the laptop. Enter the MySQL password and Gemini key only at the masked prompts. Keep using the existing pairing file and certificate.

```powershell
& 'C:\Users\Marven\OneDrive\Desktop\Oraya\Oraya\live-demo\run-gemini.ps1' `
  -ConfirmFreeTier -EnableLiveMemory -DbUser oraya_native `
  -LanIP 172.16.56.46 `
  -CertDir "$env:LOCALAPPDATA\Oraya\certs-172.16.56.46-new" `
  -RoomTokenFile "$env:LOCALAPPDATA\Oraya\connection\room-new.token"
```

After the restart, `https://localhost:8443/health` should return `native_frame_protocol: 1`. Open [the laptop pairing page](https://localhost:8443/pair) and click **Open laptop viewer**. The exact viewer format is `https://localhost:8443/viewer?room=<existing-private-pairing-code>`. Use the link from the pairing page so the private code never enters logs or chat.

Disconnect the previous native Oraya instance in Settings to release its paired phone slot. Copy the [JPEG Stream Test APK](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-jpeg-stream-test-arm64-v8a.apk>) over USB file transfer or Quick Share, open it in My Files, and install it alongside the old app. In its Settings, pair to `https://172.16.56.46:8443` with the existing pairing code. Use the existing trusted certificate. Both devices must be on the same reachable network.

APK SHA-256 `2AE624908E286B3E6810C90F759700FB9FB357EC83DA99FBE2081483B9FD6DF5`. Package ID `com.oraya.mobile.jpegstreamtest`.

## Galaxy A35 acceptance

1. Open the viewer and keep the phone foregrounded on **Read Text**. Tap **Start Camera Sharing**. Confirm that the viewer switches to Live only after it decodes changing images.
2. Keep sharing for five minutes. Move the phone periodically. Check that frame age stays low and the picture updates.
3. Use OCR and “Hey, describe surroundings” during sharing. Confirm the image resumes updating after still captures and the voice answer plays. Enable Environmental Awareness and verify YOLOE on the same feed.
4. Save a memory while sharing and check the saved observation after stopping. Use a consenting subject to verify masking in the viewer. Check that failure to run face protection never produces a raw frame.
5. Stop sharing and confirm the viewer clears. Start again. Repeat once with the publisher started before opening the viewer.

Developer view on the phone reports capture events, processed and transmitted FPS, drops, privacy processing latency, send errors and the reason for a stop. The viewer shows received FPS and last-frame age. The two sides can correlate the stream ID without exposing media or credentials.

## Rollback

Stop and disconnect JPEG Stream Test, then reopen the previous installed Oraya app and pair it with the same server. Existing APK files were preserved, and the server still accepts the prior WebRTC protocol. [Previous Stop Origin APK](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-stop-origin-test-arm64-v8a.apk>)

## Verification

- Mobile suite passed 124 tests. TypeScript, lint, patch application, the arm64-v8a release build and APK signature verification passed.
- The backend suite finished with 333 passes and eight skips. The test suite covers frame pacing, sequence, access, stop, replacement and in-memory expiry. The Edge HTTPS test exercises real viewer authentication, uploads, invalid and oversized requests, transient request recovery and viewer departure.
- Five Android emulator tests passed. The JPEG instrumentation decoded the actual native output from a face fixture. The decoded image error was 2.73 versus the masked reference and 10.02 versus the raw reference. Sealing the publisher stopped further JPEG delivery.
- The prior browser WebRTC test passed, including reconnection and explicit stop. The new APK matched all 13 checked wake and face model entries against the prior APK.
- No physical Galaxy A35 was attached. The real five-minute camera test and the OCR, voice, YOLOE, memory and masking checks on that phone are still pending.
- Both publisher/viewer start orders passed over HTTPS. During the 300-second publisher-first hold, the synthetic phone sent 2,316 frames and Edge received 2,310 JPEG responses, approximately 7.7 per second. The viewer decoded changing frames, sent receipt acknowledgments, recovered from a dropped request and cleared on Stop.
