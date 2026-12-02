# Oraya phone stop origin

## What the production trace proves

For stream `f5c7e89c-b4fd-49bb-80ac-760ab0e8c7fd`, the viewer reported WebRTC and ICE connected at `1796140673768`. The signaling server received an authenticated `camera-stopped` for the current share about 90 ms later, at `1796140673858`. The viewer processed the server stop at `1796140673895`. These timestamps establish the stop-message path. The trace supplied for this incident has no Android event identifying which callback entered the stop function, and it does not establish whether the viewer decoded a frame.

The only sender in the native phone controller is [createCameraSharing.stop](<C:/Users/Marven/oyu/cameraSharing.cjs:68>). It clears the current share, tears down the local publisher and queues [`camera-stopped`](<C:/Users/Marven/oyu/cameraSharing.cjs:88>). [Room.native_signal](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/live-demo/server.py:234>) requires the matching active share ID before accepting the message and then records `phone_camera_stopped`. The native bridge does not directly send HTTPS stop messages.

## All calling paths

| Caller | Trigger |
| --- | --- |
| [AppState subscription](<C:/Users/Marven/oyu/App.tsx:244>) | React Native reports a non-active state. |
| [Subscription cleanup](<C:/Users/Marven/oyu/App.tsx:245>) | Unmount or effect teardown. The dependency is the controller constructed once with `useState` at line 231. |
| [Camera availability effect](<C:/Users/Marven/oyu/App.tsx:248>) | Read Text tab or permission changes. |
| [Stop Sharing button](<C:/Users/Marven/oyu/App.tsx:366>) | User taps the active sharing control. |
| [Navigation](<C:/Users/Marven/oyu/App.tsx:781>) | User leaves Read Text. |
| [Disconnect services](<C:/Users/Marven/oyu/App.tsx:858>) | User disconnects the laptop service. |
| [Camera mount error](<C:/Users/Marven/oyu/App.tsx:1959>) | Expo Camera reports a known ownership conflict or another capture/mount error. |
| [sendCandidate](<C:/Users/Marven/oyu/cameraSharing.cjs:93>) | Sending local ICE fails for the current peer. |
| [offer](<C:/Users/Marven/oyu/cameraSharing.cjs:98>) | Native offer setup, validation, or signaling fails. |
| [reconnect](<C:/Users/Marven/oyu/cameraSharing.cjs:120>) | ICE failure, negotiation timeout or frame stall after the controller has already used its replacement attempt. A first replacement closes only the peer. |
| [handle](<C:/Users/Marven/oyu/cameraSharing.cjs:129>) | The server reports viewer departure or the current peer cannot apply the answer. |
| [poll](<C:/Users/Marven/oyu/cameraSharing.cjs:166>) | Session loss, exhausted signaling retries, inactive share, or a failure applying queued signaling events. |
| [start](<C:/Users/Marven/oyu/cameraSharing.cjs:204>) | Start request fails or lacks the expected viewer-status field. |
| [native](<C:/Users/Marven/oyu/cameraSharing.cjs:226>) | The current peer emits a capture/redaction failure or a native lifecycle close. |

## Lifecycle and camera ownership

- `CONNECTED` updates the current peer state and clears its ICE timer. It does not call stop. The sharing effect depends on the stable controller. [React ownership](<C:/Users/Marven/oyu/App.tsx:231>) · [Peer state handler](<C:/Users/Marven/oyu/cameraSharing.cjs:255>)
- The camera view is mounted while permission is granted, the app is active, and Read Text is selected. YOLOE and WebRTC receive frames from the same Expo CameraX pipeline. Creating or changing camera use cases can unbind and rebind the shared camera. The trace distinguishes rebind from pause and cleanup. [Camera view](<C:/Users/Marven/oyu/App.tsx:1941>) · [CameraX ownership](<C:/Users/Marven/oyu/node_modules/expo-camera/android/src/main/java/expo/modules/camera/ExpoCameraView.kt:598>) · [Frame fan-out](<C:/Users/Marven/oyu/node_modules/expo-camera/android/src/main/java/expo/modules/camera/ExpoCameraView.kt:629>)
- Native start checks the negotiated peer ID and foreground status before adopting the publisher. A cancelled initializer disposes its own publisher. The controller rejects stale native events and the server rejects stop messages for a different share ID. [Native startup](<C:/Users/Marven/oyu/android/app/src/main/java/com/oraya/mobile/OrayaCameraShareModule.kt:69>) · [Controller event guard](<C:/Users/Marven/oyu/cameraSharing.cjs:241>)
- `closeLocked` seals and disposes the native publisher. Native host pause, host destroy and bridge invalidation can emit a close event to the controller. Redaction warm-up, frame conversion, processing and repeated privacy deadlines can seal delivery through a separate fail-closed callback. Both paths now retain their specific native trigger. [Lifecycle close](<C:/Users/Marven/oyu/android/app/src/main/java/com/oraya/mobile/OrayaCameraShareModule.kt:116>) · [Native privacy stop](<C:/Users/Marven/oyu/node_modules/expo-camera/android/src/main/java/expo/modules/camera/tasks/OrayaRtcPublisher.kt:309>)

## Candidate and changes

Each `camera-stopped` emitted by the controller now has one preceding `phone_stop_initiated` row. The row contains the stream and peer IDs, timestamp, reason, underlying detail, origin, trigger, and last observed connection, ICE and camera states. Empty states indicate that the corresponding callback has yet to report a value. The row appears in the existing phone developer view. Native camera conversion and redaction errors share the fail-closed path and carry separate reasons. There is no signaling protocol change.

- Controller and types. [cameraSharing.cjs](<C:/Users/Marven/oyu/cameraSharing.cjs:68>) · [cameraSharing.d.cts](<C:/Users/Marven/oyu/cameraSharing.d.cts>)
- Camera mount classification and native callback attribution. [App.tsx](<C:/Users/Marven/oyu/App.tsx:1959>) · [Native bridge](<C:/Users/Marven/oyu/android/app/src/main/java/com/oraya/mobile/OrayaCameraShareModule.kt:135>) · [Expo Camera patch](<C:/Users/Marven/oyu/patches/expo-camera+58.0.14.patch:1194>)
- App label and regression tests. [strings.xml](<C:/Users/Marven/oyu/android/app/src/main/res/values/strings.xml:2>) · [cameraSharing.test.cjs](<C:/Users/Marven/oyu/tests/cameraSharing.test.cjs>)

## A35 test and rollback

Install the [Oraya Stop Origin Test APK](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-stop-origin-test-arm64-v8a.apk>) through My Files. SHA-256 `F6CBA8F51007E134491718BEEF449D7C25F4EE1DD822D085FF7E51BA90A76E26`. The app installs separately. Disconnect the previous phone app to release its paired slot, pair the test app, and enable **Show object boxes and confidence scores (developer view)**. If sharing stops, copy the `phone_stop_initiated` row from Read Text before pressing Start again, together with the matching server stop row. The phone diagnostic works with the existing laptop server.

For acceptance, verify changing frames for two minutes, manually stop, repeat start and stop three times, then repeat with YOLOE Awareness and check that faces remain masked in the viewer. To roll back, stop sharing, disconnect Stop Origin Test, and reopen the previous installed app. [Preserved Stream Trace Test APK](<C:/Users/Marven/OneDrive/Desktop/Oraya/Oraya/output/oraya-stream-trace-test-arm64-v8a.apk>)


## Verification

- 121 mobile tests passed. TypeScript, ESLint, patch application, the arm64-v8a release build, and APK signature verification passed.
- Backend suite had 331 passes and eight skips.
- Four Android emulator instrumentation tests passed. Native WebRTC decoded a protected video frame after 4.390 seconds and compared the decoded image against masked and raw reference frames.
- No physical A35 was attached. The two-minute test, three manual restarts and shared-camera YOLOE and redaction checks remain unverified on that device.
