# Oraya mobile

React Native app for Android and iOS, built with Expo. Independent mode is the default: the phone captures a still image, runs OCR on-device (ML Kit on Android and Apple Vision on iOS), and reads the result aloud. No laptop viewer or WebRTC connection is required.

## Requirements

- Node.js 22.13 or newer (Expo SDK 58)
- For local Android builds: Android SDK and JDK 21
- For local iOS builds: macOS with Xcode. On Windows, use an EAS cloud build for iOS.
- A physical device for camera testing; the Android emulator can build and open the UI but its virtual camera may not be useful for OCR.

## Install and run

```powershell
npm install
npx expo start
```

The native OCR module is not part of Expo Go. Create and install a development build instead:

```powershell
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21'
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
npx expo run:android
```

For an Android phone, enable Developer options and USB debugging, connect it over USB, approve the computer prompt, then run the command above. To install a release build, configure EAS Build and use an Android preview or production profile.

On macOS, use `npx expo run:ios` with a connected iPhone and Xcode signing configured. From Windows, configure EAS Build and run `npx eas-cli@latest build --platform ios` to create an iOS build in the cloud; installing it still requires Apple signing and a supported distribution method.

## Features in this mobile version

- Live rear camera preview and one-tap still capture
- Offline OCR on the phone
- English and French interface, with matching text-to-speech language
- Read aloud and stop controls
- Optional English/French push-to-talk commands. Voice commands are off by default; each recognition session is single-shot, accepts only final results, and has a 30-second hard limit. Audio is not stored.
- Screen-reader-first Home actions for reading text, checking one captured image for visible objects that may obstruct walking, describing the current scene, asking a question, retrieving memories, repeating the last answer, and stopping Oraya speech
- Optional direct pairing to the existing local Python server for Gemini image questions, MySQL-backed session memory, and literal or semantic memory retrieval. Pairing never requires a dashboard viewer.
- Optional Connected demonstration mode opens the existing browser phone page. The user starts the camera and separately enables **Allow live video** there before WebRTC sends anything to the laptop viewer. Returning to Independent mode does not require or restart streaming.

### Connect to local or hosted Oraya services

For local development, start the existing Python server on the laptop, keep the phone on the same trusted Wi-Fi, and enter its local HTTPS origin (for example `https://192.168.1.2:8443`) plus the room code in Oraya **Settings**. Install and trust the local Oraya CA; never bypass certificate warnings. This preserves the existing private-LAN workflow.

For Android local development builds, the Expo config plugin enables trust of
user-installed CA certificates only in debuggable builds, while retaining
system CA trust for release builds. Install only the Oraya public CA generated
for the laptop's current Wi-Fi IP, then enter the exact server origin and
private pairing code. A CA certificate must never be treated as the server key.
Use the current Wi-Fi address of your own Oraya server.

For a server that can run without your laptop, deploy the portable backend using [`../deploy/DEPLOYMENT.md`](../deploy/DEPLOYMENT.md). Enter its public HTTPS origin (for example `https://oraya.example.com`) and room code in **Settings**. The phone can connect from another Wi-Fi or mobile network; no same-LAN restriction applies behind the documented reverse proxy. The backend, MySQL data and uploaded saved images must remain on the deployed host/volumes. Credentials stay server-side. The pairing code is a shared bearer secret for this single private instance, not a multi-user account; do not distribute it publicly.

Independent mode works without a viewer or server for on-device OCR and speech. Gemini questions and saved-memory features need the configured Oraya backend; memory also needs the migrated MySQL schema. Saving is off until the user enables it. Gemini is off until separately configured and consented to. Camera images remain on the phone unless a server-backed operation is selected; memory saving stores the selected image and OCR result in the session. See the deployment guide for HTTPS, migration, storage, backup and cost details.

Native buttons and fields have explicit TalkBack/VoiceOver names and hints. Home, Memories, and Settings stay in the same tab order; asynchronous results announce status and restore focus. The camera preview is hidden from screen-reader traversal because the controls do not rely on pointing at its visual frame. If TalkBack or VoiceOver is active, answer text is read through screen-reader focus rather than starting a second overlapping speech stream.

### Voice commands

Enable voice commands in **Settings**. Oraya asks for microphone and speech
recognition permissions at that point. Return to **Home** and activate **Start
voice command** for every utterance. Oraya reports when microphone capture has
actually started; a session ends after a final result, at the 30-second hard
limit, or when **Cancel listening** is activated. Android recognition requests
allow up to two seconds of a possible pause before endpointing, and Oraya never
routes interim results. Android providers may ignore that hint. Use **Stop speaking**
to interrupt Oraya playback. Recognition explicitly requests `en-US` or `fr-FR`
based on app language; this setting is separate from text-to-speech voice
selection. The OS recognition service can use the network; availability,
supported languages, and accuracy depend on the phone and its configured provider.
Oraya keeps only the final transcript in memory long enough to route the command.

On Android, the request also supplies a 2-second *possible* silence hint so a
brief pause between words is less likely to end the utterance. Android providers
may ignore this hint. The 30-second session cap is a safety bound, not a target
recognition duration. In debug builds, `[OrayaSpeech]` Logcat entries record
start/capture/speech/end timing, partial-versus-final result counts, error
codes, alternative count, and transcript character count only. They do not
include recognized words or audio. Final results alone are routed; interim
results are diagnostic only. English requests use `en-US`; French requests use
`fr-FR`, independently of the selected TTS voice.

For a controlled Galaxy A35 check, install a build containing this source,
grant microphone and speech-recognition permissions, choose English, and make
10 attempts each for (1) “What is in front of me?”, (2) “Describe my
surroundings”, and (3) “Read this text”, with a natural pause in the middle of
each sentence on half the trials. Count a success only when the full intended
command is acted on. Repeat in French with equivalent commands. Record the
attempts, successes, room noise/distance, and app/provider version separately;
do not copy transcript text into diagnostic logs. Check `adb logcat -s
ReactNativeJS` for event order and elapsed times. This is a manual device
protocol, not a test already performed. Target accuracy remains unverified
until these trials are run on the Galaxy A35.
Debug diagnostics log event types, locale, timing, result lengths, and parser
action, but never transcript contents or audio. The bundled recognition module's
Android result logs are patched to redact transcripts. Optional local Android wake listening is
foreground-only and documented below; it is unavailable on iOS. Disable voice
commands in Settings to revoke in-app enablement; revoke OS permissions in
phone Settings to deny access.

English and French questions accept natural sentence phrasing and polite command
forms. Partial transcripts appear only as redacted debug counters; only a final
recognition result is passed to command parsing. If Android ends without a final
result, Oraya asks the user to retry rather than acting on an interim fragment.
On a debug build, inspect `adb logcat -s OrayaSpeech ReactNativeJS ExpoSpeechService`
for requested start, microphone capture start/end, speech start/end, partial/final
result, parser decision, error, and recognition end timing. Transcript content is
redacted by Oraya and by the patched recognition module's Android logs.

The supported command set is intentionally exact so a misheard phrase is not
silently sent to Gemini:

| English | Français | Action |
|---|---|---|
| What is in front of me? | Qu’est-ce qu’il y a devant moi ? | Capture and ask Gemini to describe the view |
| Check for obstacles. | Vérifie s’il y a des obstacles. | Capture one still and ask Gemini to identify only visible objects that may obstruct walking; speak the answer |
| Describe my surroundings. | Décris ce qui m’entoure. | Capture and describe the view |
| Read this text. | Lis ce texte. | Capture and run on-device OCR, then read the result |
| Repeat that. | Répète ça. | Repeat the last answer or OCR result |
| Stop speaking. | Arrête de parler. | Stop Oraya speech |
| Save this. | Enregistre ça. | Save the most recent OCR capture if session memory is connected and enabled |
| What did I see earlier? | Qu’est-ce que j’ai vu tout à l’heure ? | Speak the latest saved capture in the current memory session |
| Help. | Aide-moi. | Speak the available commands |
| Switch to French. | Passe en français. | Change app labels, announcements, and recognition locale |
| Switch to English. | Passe en anglais. | Change app labels, announcements, and recognition locale |

The existing **Check for visible obstacles** action remains an on-demand
single-photo Gemini analysis. It requires the configured Oraya backend, internet
access, and separate Gemini consent. Gemini can miss or misdescribe objects;
that action does not provide continuous alerts or distance measurement.

### Continuous on-device environmental awareness (Android)

Home also provides **Start Environmental Awareness** and **Stop Environmental
Awareness**. After the user starts it and grants camera permission, Android
CameraX continuously supplies low-resolution frames to a bundled local object
detector. The detector is Google's EfficientDet Lite0 float16 COCO model, run
with MediaPipe Tasks Vision 1.0.0. The approximately 7.25 MB model is packaged
inside the Android app, so object inference works without Gemini, MySQL, internet,
the laptop backend, or a viewer. It recognizes the model's supported COCO
categories, including people, chairs, tables, cars, bicycles, and common bags.

The analyzer processes the latest available frame at a bounded rate, returns
labels, confidence values, normalized bounding boxes, and positions relative to
the camera image (left/center/right and upper/middle/lower), and tracks matching
objects across frames. Oraya speaks newly stable high-confidence detections in
English or French. Notifications are confidence-filtered (default 0.48), require
two stable frames, and are deduplicated by tracked object. A priority queue favors
people and vehicles over furniture and bags, groups nearby queued detections, and
expires undelivered entries after six seconds. The accessible Settings page lets
the user set a 5, 10, or 20 second same-category cooldown. Environmental speech
waits while Oraya is speaking or listening, then retries queued detections; Stop
speaking cancels the queue, and Repeat replays the last environmental announcement
when there is no newer answer. No announcement says that a route is clear or
safe. Centered furniture/vehicle detections may be described as a possible object
in the camera view, without claiming distance or collision risk.

Settings includes a developer-only debug switch for drawing boxes and confidence
scores over the preview. The debug panel shows recent notification decisions,
suppression reasons, pending/speaking status, and inference latency. The camera
remains active only while Environmental Awareness is on and the Home screen is in the foreground.
On iOS the control announces that continuous local object detection is currently
Android-only.

These detections describe image contents. The model does not estimate distance,
determine whether a route is safe, detect every obstacle, or provide a validated
navigation warning. It can miss objects or report false detections. Do not use it
while walking or to decide whether a path is clear; test it in a stationary,
controlled setting.

#### Android build and real model test

Install dependencies (the `postinstall` step applies the Expo Camera native
patch), generate the Android project, and build the custom application:

```powershell
Set-Location C:\Users\Marven\OneDrive\Desktop\Oraya\Oraya\mobile-app
npm ci
npx expo prebuild --platform android
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21'
$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
Set-Location android
.\gradlew.bat :app:assembleDebug --no-daemon --console=plain
```

For a standalone local test build with the JavaScript bundled (no Metro server
needed), use `:app:assembleRelease`; this generated project signs it with the
debug keystore, so it is for local testing only, not distribution:

```powershell
.\gradlew.bat :app:assembleRelease --no-daemon --console=plain
adb install -r .\app\build\outputs\apk\release\app-release.apk
```

To run the Android instrumentation tests, connect a USB-debugging-enabled phone
or boot an Android emulator, verify it with `adb devices`, then run:

```powershell
.\gradlew.bat :expo-camera:connectedDebugAndroidTest --no-daemon --console=plain
```

The instrumentation suite runs the bundled model against an included image and
passes a JPEG-backed CameraX `ImageProxy` through Oraya's production analyzer.
It checks real COCO labels, confidence values, boxes, frame closure, and measured
latency. This verifies offline model inference and the analyzer path; the fixture
does not exercise a physical camera sensor. A physical Samsung camera, live
TalkBack announcements, heat/battery behavior, and walking-scene performance
still require controlled device testing.

Release APKs currently disable R8 minification because MediaPipe uses both
generated protobuf reflection and stack inspection at startup; optimizing the
runtime caused detector initialization failures on a Samsung. A rebuilt APK
was installed, and device logs confirm the bundled model and TensorFlow Lite
initialize. Live detection labels and spoken notifications still need physical
verification. The opt-in developer view is available in this build's Settings
and shows detections, confidence, inference latency, and notification/speech
decisions.

`npm run test:environmental` runs the tracking, notification priority, filtering,
cooldown, stale-queue, cancellation, bilingual announcement formatting/settings,
end-to-end JavaScript decision flow, and source-wiring tests.
These are automated logic/source checks; they do not play audio through Expo
Speech. The Android instrumentation test exercises actual model inference and
the production analyzer with a JPEG-backed CameraX frame fixture. Physical
camera-to-TalkBack audible delivery remains unverified.

For recognition to accept French commands, choose French in the app before
starting push-to-talk. Exact parser tests verify both languages; they do not
measure the phone provider's transcription accuracy. Gemini questions and memory
retrieval require the existing laptop backend and the relevant separate
consents. Unknown commands receive spoken clarification and are not forwarded
to Gemini.

`expo-speech-recognition` includes a native module and config plugin. Rebuild
and reinstall the custom development client after installing this dependency;
Expo Go does not contain this module. Use `npx expo run:android` on a configured
Android machine, or build/install the iOS app with Xcode on macOS or an EAS iOS
build. The iOS microphone and speech-recognition permission prompts and Android
recognition-service availability must be checked on device.

Voice command automated tests:

```powershell
npm run test:voice
```

They exercise bilingual command routing, unknown-command handling, valid state
transitions, and source guards for explicit bounded push-to-talk. They are
synthetic tests; they do not call a real microphone, OS recognizer, TTS engine,
camera, Gemini, or MySQL.

### Document camera guidance and automatic capture

Home includes **Start automatic document capture**, separate from **Describe
surroundings** and **Check for visible obstacles**. The obstacle action captures
one still after a deliberate tap and sends it to Gemini only when the configured
server and separate Gemini consent are available. It is not an automatic or
continuous alarm. Document capture is opt-in each time, takes bounded still-photo samples while
active, and uses local image checks plus the existing on-device OCR result.
Quality analysis downscales each sample to at most 320 × 480 before calculating
mean/dark-pixel brightness, clipped highlights, Laplacian sharpness, and a
perceptual hash. OCR text bounds provide approximate text size, edge proximity,
and frame-relative movement. The full-resolution candidate is retained for the
existing OCR/read/memory path. Rejected sample files and reduced analysis images
are deleted on a best-effort basis.

Automatic capture requires the image checks and OCR text geometry to pass the
heuristic quality threshold on three consecutive stable samples. A run stops
after six samples, or earlier after capture or cancellation. A 4.5-second
cooldown limits restarts; repeated identical guidance is throttled. Sampling
stops when the user cancels, leaves Home, or backgrounds the app. No Gemini,
server, live video, or laptop viewer is used for guidance. The separate general
scene-description action remains user initiated and does not receive document
placement advice.

These checks are **heuristics, not calibrated camera measurements**. The phone
OCR API supplies text blocks and image-space boxes but no confidence score. The
implementation can estimate dark images, clipped/washed-out samples, blur,
small OCR boxes, text close to the image edge, and changing text position. A
white document can be naturally bright, so a bright sample with readable OCR is
not rejected solely for its background. A box near the edge is a warning that
text may be cut off; content entirely outside the image cannot be detected.
Relative text movement cannot distinguish phone motion from a moving document.
No left/right instruction is given because OCR boxes alone do not establish
reliable user-relative direction. The guidance is for capturing documents; it
is not navigation, obstacle detection, or a validated safety feature. The
existing browser/laptop RapidOCR automatic-capture pipeline is unchanged.

Run synthetic quality and capture-state regression tests:

```powershell
npm run test:camera-quality
```

They test phone-side grayscale/sharpness metric parity with the existing browser
frame pipeline, pixel-metric classification, OCR-box geometry,
stable-sample gating, movement rejection, cancellation/bounds source guards,
and thresholds. Automatic capture requires all five quality checks (score
threshold 0.9) plus three stable samples. They do
not exercise the native image decoder, real camera, on-device OCR, speech, or
physical performance.

#### Physical camera-guidance test checklist

On a Samsung/Android device and an iPhone/iOS device, record each as PASS / FAIL
/ NOT TESTED, the exact phrase heard, sample count, whether capture happened,
and any help needed:

1. With camera permission denied, activate automatic capture and verify the
   accessible camera permission prompt. Grant permission, start a new run, then
   cancel it during sampling. Confirm camera activity stops and a later run can
   be started.
2. Test a well-lit, stable, centered printed page. Confirm Oraya announces text
   detection, waits for three stable readable samples, announces successful
   capture, and reads the captured text once. Repeat with rapid taps and confirm
   only one run is active.
3. Test a dim room, backlit page, bright reflections, a deliberately blurred
   image, small distant print, text at each image edge, and a moving phone. Check
   the matching guidance against the physical condition and note false
   positives/negatives. A plain white page should not be rejected when readable.
4. Move the document as well as the phone between samples. Record whether
   movement advice fires; it is only a frame-relative estimate and must not be
   described as a confirmed phone-motion sensor.
5. Confirm a run does not capture with poor/uncertain quality, ends within six
   samples, observes the cooldown, deletes temporary sample files, and can be
   cancelled/backgrounded without continued sampling. Check battery, heat, and
   camera shutter behavior during repeated still captures.
6. With TalkBack and VoiceOver enabled separately, complete start, each quality
   correction, cancellation, success, and retry without looking at the screen.
   Verify speech is not repetitive, overlapping, or cut off by the screen reader.
7. Verify **Describe surroundings** still takes one user-authorized image and
   does not announce document-only text alignment guidance. Confirm no camera
   guidance claims to identify hazards or provide a safe route.

No physical results are claimed until this checklist has been run on the actual
devices.

Run the native mode regression tests with:

```powershell
npm run test:phone-modes
```

Run the static accessibility audit with:

```powershell
npm run test:accessibility
```

The accessibility audit checks that native buttons and fields declare roles/names, core labels exist in English and French, focus/announcement safeguards are present, and touch targets meet the app's minimum sizing. It is a source-level check, not a TalkBack or VoiceOver simulation. The mode tests do not emulate a physical camera, Gemini inference, MySQL, Expo native modules, or WebRTC media transport. Physical Android/iPhone camera, certificate trust, accessibility, voice input, and live WebRTC checks remain manual.

## Physical TalkBack and VoiceOver checklist

Record device model, OS version, app build, language, screen-reader version,
and whether any sighted assistance was needed. Do not mark a workflow passed
unless it was completed without looking at the display.

### Android TalkBack

1. Enable **Settings → Accessibility → TalkBack**, launch Oraya, and swipe
   through the initial screen. Confirm the order is app title, language switch,
   Home/Memories/Settings tabs, camera instructions/permission action, then
   Read text, Describe surroundings, question field/actions, answer controls,
   and memory shortcut. Double-tap each control to activate it.
2. Deny camera permission, then allow it from the in-app action. Repeat with
   permission denied permanently; use **Open phone camera settings**, return to
   Oraya, and confirm focus and the permission status are announced.
3. Read a printed page. Verify progress, completion, recognized text, Read text
   aloud, Repeat last answer, and Stop speaking are reachable and understandable.
   Rapidly double-activate Read text and Ask; confirm only one request runs.
4. Ask a typed image question, first with Gemini permission off, then after
   enabling it in Settings. Verify the blocked reason, progress, answer, focus,
   and repeat/stop controls. Try Describe surroundings with permission enabled.
5. Open Memories, run literal and meaning searches, navigate result cards, and
   return Home. Verify result announcements and focus do not jump unpredictably.
6. Change English/French from every tab. Confirm button names, permission copy,
   progress/errors, app speech, and memory actions use the selected language.
7. With TalkBack on, verify Oraya speech does not overlap the screen reader.
   Increase Android font/display size, use high contrast, and confirm every
   control remains visible, labeled, and at least 48 dp tall.

### iOS VoiceOver

1. Enable **Settings → Accessibility → VoiceOver**, launch Oraya, and use
   swipe-right/swipe-left plus double-tap. Verify the same logical order and
   that Home, Memories, Settings, and language selection remain consistently
   reachable from each screen.
2. Test camera permission denial and allowance. If access was previously denied,
   open the in-app camera settings action, return to Oraya, and verify focus.
3. Complete Read text, Describe surroundings, Ask a question, Repeat last answer,
   Stop speaking, and memory retrieval without sighted help. Check progress,
   result/error announcements, keyboard entry, and result focus.
4. Toggle French/English and verify every accessible name, hint, system camera
   permission prompt, answer voice, and status message. Record any system prompt
   that remains in another language.
5. Enable larger text and Increase Contrast. Confirm controls do not clip or
   depend on color/icon cues. Confirm VoiceOver and Oraya speech do not overlap.

### Push-to-talk voice checks (Android TalkBack and iOS VoiceOver)

Push-to-talk interaction has not been physically verified. On each real device, mark
every check PASS / FAIL / NOT TESTED and record the exact spoken/recognized
phrase and whether screen-reader audio overlapped:

1. On a fresh Android install, review the microphone permission explanation and
   OS prompt. Granting permission starts local foreground wake listening
   automatically; verify the microphone indicator appears only after consent.
   iOS uses push-to-talk because this app has no iOS wake-word detector.
2. Deny permission once; verify that no microphone session starts, that Oraya
   gives accessible recovery guidance, and that push-to-talk and phone Settings
   recovery remain available.
3. Wait for “Listening,” then say each English command from the table above
   individually, including **Start environmental awareness** and **Stop
   environmental awareness**.
   Verify one action per tap, processing/completion/error status, and no action
   when an unknown phrase is spoken.
4. Select French in the app. Repeat every French command from the table above,
   including French descriptions and language switching. Check that recognition
   locale and Oraya's spoken response use French.
5. Test **Cancel listening**, 15-second silence timeout, unsupported locale or
   unavailable recognition service, and microphone denial/revocation. Confirm
   state changes to cancelled/error, feedback is spoken, and a later session can
   start again.
6. Start Oraya speech, activate **Stop speaking** during playback, then press
   push-to-talk while playback is running. Verify speech stops before the mic
   opens and Oraya's answer is not transcribed as a new command.
7. Rapidly activate Start twice. Confirm only one recognizer session, no
   duplicate camera/Gemini/memory request, and no microphone capture after the
   one command completes. Verify the OS microphone indicator turns off.
8. With memory off, say **Save this** and confirm the capture is not saved and
   the consent steps are explained. Then enable session memory explicitly and
   test saving and recalling a capture. Disconnect the laptop and confirm local
   **Read this text**, **Help**, **Repeat that**, and **Stop speaking** still work.
9. Activate the screen-reader Stop control during Oraya playback and while a
   command result is processing. Verify playback remains stopped and the later
   result is not unexpectedly spoken over the user's interruption.

For both platforms, record each item PASS / FAIL / NOT TESTED, exact wording
heard, focus order, duplicate announcements, repeated-activation count, and
whether the person completed it independently. This checklist is pending until
performed on physical devices; automated checks do not establish accessibility.

The existing browser demo and laptop viewer remain in `../live-demo/` and retain their current WebRTC transport. Connected demonstration mode reuses that established browser phone page instead of adding an unverified native WebRTC package to this Expo SDK. The native screen itself currently does not send a live WebRTC stream; it continues to perform phone-side scan, speech, backend Q&A, and memory functions without an active viewer.

## Failure recovery and offline boundaries — 28 November 2026

The native client times out backend calls after 12 seconds and image uploads after 30 seconds, exposes cancellation for pending calls, and gives concise bilingual recovery messages. Camera capture is bounded to 10 seconds and local OCR to 20 seconds. The phone stops camera preview, speech, voice recognition, and pending requests when backgrounded; returning requires a deliberate retry. Camera uploads are resized to at most 1600 pixels per side at JPEG quality 0.78. Duplicate in-flight actions remain blocked. There are no automatic retries: capture, memory writes and Gemini requests are not replayed implicitly. Aborting a phone request cannot recall data already sent to Gemini; a request already transmitted can continue until the server-side provider timeout and may consume quota. A stale session after a backend restart is cleared on authorization failure; reconnect in Settings.

On-device camera capture and OCR continue without Wi-Fi, the laptop backend, MySQL or Gemini, provided camera permission and the local OCR module are available. Saved-memory retrieval/storage requires the backend and MySQL. Meaning retrieval additionally requires the local semantic model. Current-image Gemini answers require the laptop backend, internet access, configured Gemini, available quota and explicit consent. Voice recognition requires an available OS speech service and microphone permission; network access may be required by that OS service, so offline voice recognition is not guaranteed. Speech output depends on a usable installed system voice. Permission denial recovery directs users to phone Settings. OCR with no text remains an explicit empty result and suggests a steadier/closer scan.

Failure-injection unit tests cover network/server/database/quota/timeouts, semantic unavailability, cancellation, expired sessions, and recovery labels. They use injected error objects and do not simulate real radio loss, MySQL outages, provider quota, native permission dialogs or locked-device lifecycle; physical checks remain pending. See [failureRecovery.test.cjs](tests/failureRecovery.test.cjs).

## Voice-first Home update

The Home screen keeps a large accessible push-to-talk fallback. On Android, Oraya requests microphone/speech permission when it opens. After permission is granted, local “Hey Oraya” detection starts automatically and remains active in the foreground until the user pauses it. A compact accessible Pause/Resume control stays in the header across Home, Memories, and Settings. The default listening duration is “Until I pause it”; an optional time limit can be selected in Settings. On iOS, push-to-talk remains the voice path.

English and French local routing covers visual questions, surroundings, OCR reading, help, repeat, stop, save, memory recall, language switching, and start/stop Environmental Awareness. Basic commands are routed locally; natural visual questions go through the existing selected-image Gemini path, while recall uses the existing memory path. Environmental awareness continues with ongoing local camera frames until stopped or the Home camera is left; camera operation remains foreground-only. Use the visible camera/OCR, question, memory, Stop, Repeat and Settings controls as manual fallbacks.

Automated source/route checks cover English/French routes and push-to-talk safeguards. The hands-free model test separately runs actual local wake inference on synthetic speech, but does not exercise the phone microphone or provider. Operating-system permissions, TTS playback, TalkBack/VoiceOver, and successful Gemini/MySQL operations still need physical/integration testing. On Samsung, prior logs showed the bundled detector and TensorFlow Lite initialize after the R8 fix; detection labels and spoken notifications still need physical validation.

The updated standalone Android test APK was built successfully with `:app:assembleRelease`. Install it on the connected Samsung from PowerShell with:

```powershell
$adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
& $adb install -r 'C:\Users\Marven\OneDrive\Desktop\Oraya\Oraya\mobile-app\android\app\build\outputs\apk\release\app-release.apk'
```

This local-test APK uses the debug signing key and R8 minification remains disabled for MediaPipe compatibility. The arm64-only build targets current Samsung/Android phones; omit `-PreactNativeArchitectures=arm64-v8a` for a universal APK supporting other architectures. The latest hands-free build/install status is recorded in `ORAYA_SYNC.md` and `live-demo/COMPLETION_CHECKLIST.md`.

## Automatic foreground hands-free “Hey Oraya” (Android)

After permission has been granted, Android Oraya automatically opens the local wake detector on every normal app launch. On first use, the OS microphone prompt appears at launch. Keep Oraya visible in the foreground and the screen unlocked; say **“Hey Oraya”**, wait for the confirmation tone/status, then ask a complete question or command. When Oraya finishes speaking, it returns to local wake listening so another request needs no touch. The header shows the listening state and offers an accessible **Pause local wake listening** / **Resume local wake listening** control on every in-app screen. Listening stays on until paused by default; an optional time limit remains configurable. The large push-to-talk action remains available as a fallback.

The wake phrase is detected locally with the bundled English sherpa-onnx Zipformer/GigaSpeech 3.3M keyword spotting model. Wake audio is neither saved nor uploaded. Commands after the wake use Android's speech-recognition service in the selected English/French locale; that service may need internet access. The wake phrase itself is currently English-only. The model/runtime, model files, checksums, licensing reference, and limits are listed in `android/app/src/main/assets/oraya-kws-en/MODEL_INFO.md`.

Wake listening pauses when Oraya leaves the foreground or the screen locks and automatically resumes when Oraya returns, unless the user explicitly paused it. It never claims background or lock-screen listening. Recoverable microphone interruptions use three bounded restart attempts (0.5, 1.5, and 4 seconds); after those attempts, the user receives an error and can use the header Resume control or push-to-talk. The native stop operation waits for the detector thread to release `AudioRecord` before starting command recognition or Oraya speech. The detector runs locally and does not store or upload wake audio. During spoken answers and announcements, the detector is stopped so Oraya does not recognize its own voice. iOS has no wake-word implementation in this project. While Oraya is speaking, use the accessible **Stop** control to interrupt. Never rely on this app for safe navigation.

### Build, install, and run the hands-free Android version

From Windows PowerShell:

```powershell
Set-Location 'C:\Users\Marven\OneDrive\Desktop\Oraya\Oraya\mobile-app'
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21'
$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
Set-Location .\android
.\gradlew.bat :app:assembleRelease -PreactNativeArchitectures=arm64-v8a
Set-Location ..
$adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
& $adb devices
& $adb install -r .\android\app\build\outputs\apk\release\app-release.apk
& $adb shell am start -n com.oraya.mobile/.MainActivity
```

The release APK is locally debug-signed and intended for testing only. Accept the microphone permission on the phone; wake listening then starts automatically. If a prior denial prevents the prompt, use Android Settings → Apps → Oraya → Permissions → Microphone, allow it, then return to Oraya. To watch native logs without exposing unrelated logs, run `& $adb logcat -s OrayaWakeWord ReactNativeJS`.

### Wake model inference test

This Windows-only synthetic test uses the real bundled model on local CPU with temporary Windows SAPI audio. It needs Python 3.14 plus `numpy` and `sherpa-onnx==2.0.3`; it does not use the phone microphone and is not a physical or acoustic integration test.

```powershell
Set-Location 'C:\Users\Marven\OneDrive\Desktop\Oraya\Oraya\mobile-app'
py -3.14 -m pip install numpy sherpa-onnx==2.0.3
npm run test:voice-inference
```

### Physical hands-free checklist

On the Samsung, record PASS/FAIL/NOT TESTED and exact wording for each item. The synthetic model test does not count as physical verification:

1. Open Oraya with microphone permission already granted. Verify the local listening status appears without touching a microphone button. Say “Hey Oraya” in a quiet room; hear the tone and command-listening feedback.
2. Ask “What is in front of me?”; verify the camera/Gemini answer path and spoken uncertainty. Gemini requires its existing configured/consented backend; local wake detection does not.
3. Wait for the answer to finish; verify Oraya resumes wake listening without a tap. Ask a second question without touching the phone.
4. Select French and speak a French command after the English wake phrase; verify recognition locale and French answer. Test “Switch to English” and verify subsequent commands.
5. Use the accessible **Stop** action while Oraya speaks; test **Repeat** and push-to-talk fallback. Confirm Oraya speech does not retrigger the wake model.
6. Run camera environmental awareness during hands-free. Verify noncritical environmental announcements defer during command capture, processing and answer speech, then resume afterward.
7. Choose **Pause local wake listening** from the header. Confirm the mic indicator stops and saying “Hey Oraya” does nothing. Resume through the header control.
8. Background Oraya, lock and unlock the phone, revoke microphone permission, and simulate an incoming-call/microphone interruption. Confirm the detector pauses while out of foreground, returns after unlocking if the user did not pause it, and reports a bounded-recovery failure if needed. A user pause must never be undone by foregrounding.
9. Repeat in a typical noisy room with TalkBack enabled. Record false wake activations and missed phrases; do not infer reliability from a single pass.

Current verification categories: unit/source tests cover state and coordination; the Windows CPU inference script runs actual model inference on synthetic audio; Gradle build and APK install validate the Android package. The end-to-end physical microphone → wake → command recognition → camera/backend answer → spoken result → wake cycle, TalkBack interaction, battery use, and locked/background behavior have not been validated by this checklist until a person completes and records them.

For the Samsung Galaxy A35 first-utterance recall and false-activation trial, use `WAKE_WORD_DEVICE_TRIAL.md`. The user has reported 1/10 activations, but this was not a controlled or logged trial. Debug-build diagnostics are available through `adb logcat -s OrayaWakeWord:I OrayaWakeWord:W OrayaWakeWord:E`; they report microphone initialization, requested/configured PCM settings, aggregate level/clipping and timing counters, detections, and errors without logging audio samples, waveforms, or transcripts. No controlled A35 recall or false-activation rate has been measured, so the keyword threshold remains unchanged. This source update has not been rebuilt or installed.
