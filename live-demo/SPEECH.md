# Explicit spoken playback

English/French language selection, supported questions, OCR evidence and pending bilingual tests: [LANGUAGES.md](LANGUAGES.md).

## Launch and use

Stop any older Oraya server with Ctrl+C, then use the existing configuration:

```powershell
Set-Location 'E:\Oraya'
& 'E:\Oraya\.venv\Scripts\python.exe' -B '.\live-demo\server.py' --cert-dir '.\live-demo\certs-192.168.1.2-20261123' --lan-ip '192.168.1.2' --room 'YOUR_ROOM_CODE'
```

Phone (same Wi-Fi, existing trusted certificate):
`https://192.168.1.2:8443/phone?room=YOUR_ROOM_CODE`

Optional viewer:
`https://localhost:8443/viewer?room=YOUR_ROOM_CODE`

Refresh the phone after restarting; the new `/speech.js` route needs this server
version. Only one listener may bind the port. Ctrl+C stops the server. If the
Wi-Fi IP changes, follow README's certificate/IP instructions before using a new
URL. Append `&diagnostics=1` to the phone URL only when a temporary capture
preview is useful. No diagnostic mode is needed for speech.

1. Start camera and activate **Read text**. OCR success never starts speech.
2. Activate **Read aloud** to start the raw OCR result. **Read answer aloud** selects
   the captured question response instead.
3. **Stop speaking** cancels playback. It does not stop the camera.
4. **Repeat** restarts the same result from its beginning, including during
   playback. Read aloud after stopping/completion also starts from the beginning.

Repeat becomes available after a playback attempt. Read aloud is unavailable
while speaking; Stop speaking is available only while a playback job is active.
Buttons keep native keyboard behavior, visible focus, large targets and stable
focus order with `aria-disabled`; guarded handlers prevent unavailable actions.
The raw result stays readable/revisitable in the existing text block.

## State and safety

- Speech has its own concise polite live region, independent of camera/OCR status.
  States are idle, speaking (including waiting for the browser to start), stopped,
  completed and error. The full result is never repeated in a live announcement.
- Playback requires a deliberate button activation. No automatic-speech preference
  is enabled or saved; there is no screen-reader detection or focus movement.
- A new OCR request immediately cancels speech and clears/invalidate the previous
  playback result before the snapshot request begins. Empty/error OCR cannot speak
  the previous result. A new successful result does not auto-play.
- Camera Stop cancels speech and disables playback for the stopped session, while
  retaining completed OCR text for manual screen-reader navigation. Camera Start
  clears that result as before. Backgrounding an active camera stops it and speech;
  leaving the page also cancels speech even if the camera is already off.
- Cancellation invalidates callbacks first. Late start/end/error callbacks from
  stopped utterances, prior chunks, old results or old camera sessions are ignored.
- Only one utterance is submitted at a time. Repeat cancels before starting a new
  job, so rapid taps cannot queue readings. Long text is split near whitespace at
  up to 200 Unicode code points, without breaking surrogate pairs. Concatenating
  chunks exactly reproduces the original text, including whitespace, punctuation,
  line breaks, emoji and HTML-like characters. Nothing is corrected, translated,
  reordered, or interpreted as HTML. Browser pronunciation/prosody may vary.
- Each chunk has a bounded start/completion watchdog. A missing callback cancels
  playback and reports a failure; it never silently marks unfinished text complete.
  Retry starts at the beginning. A browser cancellation failure disables further
  playback and tells the user to close the page, preventing an overlapping retry.

## Voices, networks and privacy

The page uses `speechSynthesis` and `SpeechSynthesisUtterance`. It asks for no
microphone permission for playback, makes no voice recording, installs/downloads no voice,
and does not require a named installed voice or use a generative AI service.
Oraya selects an exposed voice matching the selected English/French language (see LANGUAGES.md). Availability, quality,
language pronunciation, latency and long-text behavior depend on that device.

Voice lists can arrive asynchronously; controls become available on
`voiceschanged`, without starting speech. If no voices are available or the API
is unsupported, the page explains this and retains the raw result for the screen
reader. Check device/browser speech settings or try the page again later.
Playback/network/permission errors have short retry or fallback messages.

**Browser-provided voices are not guaranteed offline.** Depending on the voice,
the browser or operating system may send the recognized text to an external
speech provider. The page cannot guarantee provider routing or retention, and
the page's local-server/network policy does not control OS voice-service traffic.
Do not activate Read aloud for sensitive text unless that provider behavior is
acceptable. You can use screen-reader navigation instead; its voice settings
also depend on the device. Playback adds no speech recordings, text logs or speech endpoint. Optional
Remember this session can persist camera images/raw OCR separately; see LIVE_MEMORY.md.

TalkBack/VoiceOver and browser speech may talk at the same time. Automatic speech
stays off; choose Read aloud explicitly and use Stop speaking as needed. No claim
is made that device screen-reader coordination has been physically verified.

## Automated verification

```powershell
Set-Location 'E:\Oraya'
& '.\.venv\Scripts\python.exe' -B -m unittest discover -s live-demo -p 'test_*.py' -v
$env:ORAYA_PLAYWRIGHT_PACKAGE = 'C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
node '.\live-demo\test_speech_browser.cjs'
node '.\live-demo\test_read_text_browser.cjs'
node '.\live-demo\test_browser.cjs'
```

The new speech browser suite uses real local HTTPS, rendered phone controls,
native keyboard actions and synthetic canvas camera tracks. **Speech synthesis
and OCR responses are controlled doubles in that suite. No audible output is
verified.** It tests all playback states, action availability, rapid taps, Repeat,
stale callbacks, new requests/results, camera Stop/restart, page exit, unavailable
voices/API, asynchronous voice discovery, playback errors, cancellation failure,
and complete long-text delivery (8,838 UTF-16 units in 44 chunks). It checks
punctuation/HTML-like text and emoji remain unchanged and exposed as plain text.

The existing OCR browser suite separately uses the real local CPU RapidOCR engine
and endpoint; camera acquisition is synthetic. The streaming suite verifies real
WebRTC frames/decoding with synthetic tracks. Python checks include exclusive
Windows port binding, request protection and snapshot/worker cleanup. None of
these establishes actual audible mobile playback or TalkBack/VoiceOver usability.
Results and synthetic UI screenshots are saved in `test-output`.

## Five-minute Samsung/TalkBack acceptance — PENDING

1. With TalkBack on, refresh the phone page, Start camera and read a clearly
   printed **ROOM 204** sign. Verify no browser speech starts automatically.
2. By listening, find **Read aloud** and activate it. Confirm you hear the current
   raw result, with no unexpected focus jump; navigate back to the text and reread
   it using TalkBack. Note any interference between TalkBack and browser speech.
3. Activate **Stop speaking**, then **Repeat**. It should stop promptly and restart
   at the beginning. Rapid Read aloud/Repeat taps must not build a speech queue.
4. Use a longer printed passage. While speaking, activate Read text on a different
   sign. Old speech/result must clear; new text must wait for Read aloud. Then
   start speech and Stop camera: speech must stop. Restart camera and confirm no
   old speech or result returns. Check Stop speaking leaves the camera running.
5. Leave the page during playback; confirm silence/camera release. Return and
   verify no automatic playback. If useful, open the viewer and confirm it still
   receives video during speech. Record browser/Android/TalkBack versions and
   failures, including whether the chosen device voice requires connectivity.

## iPhone/Safari/VoiceOver acceptance — separately PENDING

- Use the existing local HTTPS setup and manually trusted CA as documented in
  README. Open Safari on the same Wi-Fi and enable VoiceOver.
- Repeat the five-minute flow above, including user-gesture start, voice
  availability, reading a longer passage across chunk boundaries, Stop/Repeat,
  focus retention and avoiding duplicated full-text announcements.
- Test camera Stop/restart, new OCR while speaking, page switching/lock and
  restoration; no stale speech/result may resume. Check Safari speech permission
  failures and any network-dependent voice behavior with device settings.
- Record iOS/Safari/VoiceOver versions. This task does not claim physical iPhone,
  Safari audio, VoiceOver, or Samsung/TalkBack playback success.

## Coordination with optional question dictation

Ask by voice first cancels Oraya spoken playback. Read aloud/Repeat remain
unavailable while recognition is listening, processing or waiting for confirmed
shutdown; new OCR results cannot bypass that guard. Playback does not resume
on its own. Stop listening ends only dictation, leaving the live camera running.
The optional question feature, its English/French/browser-provider privacy limits,
and pending tests are documented in [QUESTION_INPUT.md](QUESTION_INPUT.md).

## Captured answer playback

Read answer aloud selects the current captured response, including an empty-result
message. Read aloud selects OCR; Playback target identifies what Repeat restarts.
Both share Stop speaking and never auto-play. See [ANSWERING.md](ANSWERING.md).

## Optional live-session memory

[LIVE_MEMORY.md](LIVE_MEMORY.md) documents the
new explicit Remember this session opt-in. Only new camera images, raw OCR and
times/provenance can be saved to separate live MySQL tables. Question/audio data
and answer wrappers remain temporary. History and clear are authorized-session
only. Live MySQL migration/testing is pending; no database was connected during
implementation. With memory off or unavailable, normal OCR still works.
