# On-demand Read text milestone

English/French language selection, supported questions, OCR evidence and pending bilingual tests: [LANGUAGES.md](LANGUAGES.md).

Run the same local server command from Oraya. If an older server is running,
stop it with Ctrl+C before starting this version; refresh the phone page afterward.

```powershell
Set-Location 'E:\Oraya'
& 'E:\Oraya\.venv\Scripts\python.exe' -B '.\live-demo\server.py' --cert-dir '.\live-demo\certs-192.168.1.2-20261123' --lan-ip '192.168.1.2' --room 'YOUR_ROOM_CODE'
```

Phone: **https://192.168.1.2:8443/phone?room=YOUR_ROOM_CODE**

Optional laptop viewer: **https://localhost:8443/viewer?room=YOUR_ROOM_CODE**

Use the current Wi-Fi IP and matching trusted certificate as explained in README.
The original CA/certificates are preserved. The new certificate folder for the
current Wi-Fi IP requires manual trust of its public CA on Windows and Android;
see MOVED_PROJECT.md. No trust store was changed automatically. The viewer can be closed while reading text.

## Physical-phone diagnosis: explicitly enabled snapshot diagnostics

Confirmed during troubleshooting: two separate Oraya processes were listening on
Windows port 8443. The old process returned neither request IDs nor permission to
display blob-image previews, even after a new process started successfully. The
obsolete listener was removed, leaving the newer server running. LocalServer now
uses exclusive Windows socket binding (no address/port reuse), with regression
tests proving a competing listener cannot bind. If launch reports an occupied
port, stop the existing server instead of starting a second copy. `/health` in
this version includes `read_text_protocol: 1`. An already-running server needs one
later restart to load the exclusive-binding change; this is separate from the
immediate removal of the obsolete process.

Restart the server with the command above, refresh the phone page, and append
`&diagnostics=1` to its complete pairing URL:

`https://192.168.1.2:8443/phone?room=YOUR_ROOM_CODE&diagnostics=1`

The normal URL keeps this panel hidden. This flag only enables a temporary browser
preview and technical summary; it does not change models or recognition settings.
After Read text, scroll to **Snapshot diagnostics (temporary)**. The preview URL
references the exact encoded Blob uploaded to OCR, not a second capture. No
diagnostic snapshot is saved to disk by the browser or added to server logs.
**Clear preview** removes the image and revokes its URL, retaining the summary.
Replacing the image revokes the old URL; Stop/restart clears both preview and
summary. Late replies cannot restore them. Close the page to discard browser state.

The summary shows request identifiers from client and server (checked for a match),
intrinsic video and captured dimensions, readiness, encoded size/type, HTTP status,
outcome, error code/message, server-decoded dimensions and inference time when
available. A capture blocked before a frame exists shows **not sent**. No camera
permission, room token, raw image bytes, or recognized text is included in this
summary. Recognized text remains in the ordinary results area. Technical details
are outside live announcement regions and do not move focus.

Capture trace: the video must be unpaused, have readyState >= 2, positive intrinsic
dimensions, and a live track from the active local stream. Canvas dimensions use
those intrinsic dimensions with an aspect-preserving cap of 1600 on the long side.
The frame is drawn at activation before asynchronous encoding. Browser-presented
video pixels are used directly, with no CSS mirroring, manual rotation or EXIF
transform added. JPEG quality is 0.9; the request now uses the actual encoded MIME
type (and accepts PNG if a browser falls back to it). The worker validates/decode
checks with Pillow before the unchanged OCREngine reads the same file with OpenCV.
Canvas-generated files do not need EXIF rotation. Physical Samsung orientation
must still be checked in the snapshot preview.

The capture review found no confirmed camera-capture defect explaining the error.
The former hardcoded JPEG request label could disagree with a browser's PNG
fallback; this is fixed and regression-tested, but is not established as the
Samsung cause. The competing-server problem described above was subsequently
confirmed and removed. User screenshots then confirmed physical Samsung OCR
returns text, with spelling and ordering mistakes in handwritten table headings.
Do not assume general accuracy or correct table reading order from that example.

Pending physical test: use a large, clearly printed **ROOM 204** sign in good
light. Start camera, hold still with the letters filling much of the picture, and
activate Read text. Check the exact user message and snapshot. Are letters upright,
large, sharp, and fully visible? Send a screenshot of that synthetic sign preview
and its diagnostic summary, including both request IDs, captured/decoded dimensions,
bytes/MIME, HTTP status, outcome, error fields, and OCR seconds. Include the exact
user-facing message and raw recognized text separately. Avoid screenshots of the
address bar/pairing URL. Try Clear preview, then another read followed by Stop and
Start; the old preview/summary must not reappear. TalkBack and physical-phone OCR
for this printed-sign/diagnostic acceptance case remain pending until it is performed.

Automated diagnostics coverage adds exact preview/upload byte comparison,
client/server correlation, decoded dimensions, before-frame rejection, PNG MIME
fallback, empty/error outcomes, mismatched-ID rejection, and object-URL cleanup
after Clear/replacement/Stop/restart. Camera frames are synthetic; OCR and HTTPS
are real. Error/delay/mismatched responses are controlled doubles. Test screenshots
in `test-output` contain only generated signs.

## Reading text

Start camera, point at printed text, and activate **Read text** once the local
preview has a decoded frame. The action uses the existing stream; it never opens
another camera or requests a microphone. It draws one still synchronously at
activation, preserving aspect ratio and reducing only images whose long side
exceeds 1600 pixels. Upload is JPEG at quality 0.9. There is no periodic OCR.

Camera/connection status and OCR status are independent polite live regions.
The OCR region announces reading, a short success message, an error, or exactly:
**“I couldn’t read any text in this image.”** Empty OCR is a successful result,
not a camera/server failure. On success, raw text appears in returned order under
**Last recognized text**, using plain text and preserved line breaks. No output
is corrected, translated, or interpreted as HTML.

The success announcement tells the user to swipe forward to the result. The text
itself is an ordinary, focusable text block, not another live region. This avoids
two automatic readings of the same text and lets TalkBack read it again through
normal navigation. Nothing moves focus programmatically.

Read text becomes unavailable while a request is pending; an additional handler
guard also ignores repeated taps. Stop stays usable. Stop aborts the client request
and invalidates its camera-session token. Even if a response arrives despite the
abort, it cannot update text or announce a result after Stop/restart. Completed
text can be revisited after stopping; a new camera session clears that previous
result. A pending read is cancelled when the camera stops or the page backgrounds.

## Local two-environment bridge

- `.venv` runs HTTPS/signaling and imports only the standard library for the bridge.
- On the first read, it starts `.venv-ocr\Scripts\python.exe` with `ocr_worker.py`.
- The worker reuses the unchanged `OCREngine` from the project root and its exact
  verified CPU configuration. One engine remains loaded across successful reads.
- Communication uses private child-process pipes, not an exposed worker port.
  Only filenames/control messages and responses use those pipes.
- Cached model presence/checksums are checked before engine creation; a missing or
  invalid cache fails clearly rather than downloading anything during this action.
- One job is allowed, with **no work queue**. Concurrent requests receive HTTP 429
  and an actionable busy message. A request abandoned by Stop may still finish on
  the worker; a new tap can receive busy until that bounded job ends.
- Uploads are limited to **2 MiB**, JPEG/PNG, and an **8-second total body-read
  deadline**. The worker checks header dimensions before decoding: **4096 maximum
  per side and 4,000,000 pixels total**; animated images are rejected.
- The server's processing deadline is **30 seconds**, including upload and cold
  initialization. On worker timeout it terminates the child, then removes its
  temporary directory. The client has a 35-second abort timeout.
- Snapshot files live only in a private OS temporary directory. They are removed
  after success, empty OCR, invalid images, inference failure, timeout, and normal
  server shutdown. Child stdin EOF also triggers cleanup if the parent exits.
  As with ordinary temporary files, an abrupt OS crash is outside normal cleanup.
- Ctrl+C closes the server and terminates its worker, including during inference.
  A failed/timed-out worker is recreated only on a later explicit Read text action.
- The endpoint retains room-token, Host, same-origin, private-network, and active
  phone-session checks. Viewer clients cannot call it. Responses are no-store.
- Recognized text is never printed in server logs. Library worker logging is
  isolated from protocol output and discarded. No user images or results are
  written into `data`, MySQL, or a persistent history by this feature.

The underlying OCR models, thresholds, recorded-video scripts, and MySQL tooling
are unchanged. Scores remain model scores, not correctness probabilities.

## Automated checks

```powershell
Set-Location 'E:\Oraya'
& '.\.venv\Scripts\python.exe' -B -m unittest discover -s live-demo -p 'test_*.py' -v
$env:ORAYA_PLAYWRIGHT_PACKAGE = 'C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
node '.\live-demo\test_browser.cjs'
node '.\live-demo\test_read_text_browser.cjs'
```

The new browser test generates a known printed-sign canvas in memory, captures it
through the actual phone Read text action, posts it to the real local HTTPS
endpoint, and uses the real CPU RapidOCR engine. It also changes the sign between
reads and checks the same worker ID is reused. Blank-image OCR is tested with the
real engine. It opens the viewer later and checks decoded WebRTC frames continue
during real OCR. No physical camera or user images are used.

Camera acquisition and foreground visibility are simulated; test-browser TLS
trust is bypassed only in its isolated context. Controlled response doubles test
UI errors, plain-text rendering, repeated taps, and delayed responses that ignore
abort after Stop/restart. Python worker doubles test crashes, busy rejection,
timeouts, and shutdown. These doubles do not prove actual recognition. The real
recognition results/timings and which checks used doubles are saved in
`test-output/read-text-browser-results.json`. Only synthetic test evidence is
saved; production Read text requests have no persistent output.

## Later Samsung printed-sign test — PENDING

1. Start the updated server, refresh the phone page in Chrome, enable TalkBack,
   and activate Start camera. The viewer may remain closed.
2. Point at a clear printed sign such as **LIBRARY / OPEN TODAY** in good light.
   Find **Read text** by listening and activate it once. Hear the reading status,
   then success or the distinct empty/error message. Swipe forward to **Last
   recognized text** and read the raw result; navigate away and back to reread it.
3. Try another sign, then a blank surface. Check that only activating Read text
   sends an image, and that blank text differs from an error.
4. Tap Read text twice quickly. While it is reading, activate Stop, then Start.
   Confirm no old result is announced for the new camera session. Read again.
5. Open the laptop viewer and confirm streaming still works during a read.

User screenshots confirmed successful physical Samsung capture/OCR after removal
of the competing server. Actual TalkBack focus/announcements, measured physical
latency, the full printed-sign acceptance case and iPhone Safari/VoiceOver remain
unverified until a person performs those checks.

## Explicit spoken playback

The new **Read aloud**, **Stop speaking**, and **Repeat** controls use browser
speech synthesis, with automatic playback off. See [SPEECH.md](SPEECH.md) for use,
cancellation rules, voice/network privacy limits, automated speech-double evidence,
and separate pending physical acceptance checklists. This does not change OCR
models, thresholds, text, reading order, snapshot handling, or persistence.

## Question review milestone

Questions can now be typed or dictated through optional browser recognition and
reviewed/edited. Ask Oraya now handles predefined reading requests through a fresh
capture; no general AI answers are generated. OCR results and question
text remain separate. See [QUESTION_INPUT.md](QUESTION_INPUT.md). A new OCR result
does not unlock Read aloud while dictation is active; camera Stop also aborts any
question dictation. Existing OCR snapshot limits and cleanup are unchanged.

## Ask Oraya shares this pipeline

[ANSWERING.md](ANSWERING.md) describes explicit question-to-fresh-capture reading.
It shares Read text request gating, upload limits, worker and cleanup, never
reusing a previous OCR result or sending question text to a new backend.

## Optional live-session memory

[LIVE_MEMORY.md](LIVE_MEMORY.md) documents the
new explicit Remember this session opt-in. Only new camera images, raw OCR and
times/provenance can be saved to separate live MySQL tables. Question/audio data
and answer wrappers remain temporary. History and clear are authorized-session
only. Live MySQL migration/testing is pending; no database was connected during
implementation. With memory off or unavailable, normal OCR still works.


## Prepared general visual-answer interface

See [VISUAL_ANSWERING.md](VISUAL_ANSWERING.md) and
[VISUAL_PROVIDER_DECISION.md](VISUAL_PROVIDER_DECISION.md). Certain explicitly
current-image questions now use a fresh capture and the local /api/visual-answer
endpoint. No real VLM is configured: it honestly returns provider unavailable.
Existing OCR/history routes remain separate. Visual questions/images reach only
the laptop; nothing is sent externally. Questions/visual answers are transient,
not saved by text memory. A future hosted adapter needs separate explicit privacy,
credentials and cost setup; none was configured or called. Test-double answers are
not evidence of real visual quality. Server restart/page reload is required.


## Optional OpenAI adapter follow-up (offline only)

[OPENAI_VISUAL.md](OPENAI_VISUAL.md) documents the implemented, disabled-by-default
OpenAI Responses adapter. This does NOT select hosted processing for the final
project. Actual use requires explicit server environment configuration and separate
Allow OpenAI visual answers phone consent, off after reload/rejoin/restart. Memory
consent is unrelated. No credential was requested/provisioned, no live API call or
smoke test was made, and no data was sent externally in implementation/testing.
Model choice, limits, returned usage, retention caveats, withdrawal, exact launch
and the later single-non-sensitive-image procedure are in that guide. Prior text
about no implemented hosted adapter describes the earlier milestone; the new
adapter exists now but remains disabled/unverified against the live service.


## Optional automatic local OCR

Manual Read text and Ask remain explicit and separate. Automatic capture is a new OFF-by-default consumer of the existing selected-frame event and persistent local worker. It has no queue and drops selections while busy. Manual requests pause selection and invalidate automatic UI/save; if inference is active it finishes before manual OCR, never concurrently. Only separate existing Remember consent permits storage. Automatic results do not replace manual text/answers or start speech. See AUTOMATIC_CAPTURE.md for bounds, consent, error recovery and actual automated versus pending physical verification.
