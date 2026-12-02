> Current provider checkpoint — 26 November 2026: Google/Gemini is selected for normal server launches. See [GEMINI.md](GEMINI.md) for private setup, unpaid-tier consent and the one-shot smoke test. Hosted processing stays off by default; OpenAI is not a fallback. Earlier OpenAI/unconfigured statements below describe prior milestones. Real Gemini inference is pending the user’s private terminal result.

# Prepared visual answering — unavailable by default

English/French language selection, supported questions, OCR evidence and pending bilingual tests: [LANGUAGES.md](LANGUAGES.md).

This milestone implements the local provider-independent path, not real general
visual inference. Read text and authorized history recall remain operational.
See VISUAL_PROVIDER_DECISION.md for the inspected capabilities and hosted/local
choice. No provider-specific model/API adapter was configured or called.

## Phone behavior and routing

Review/edit Your question, then explicitly Ask Oraya. Existing exact text-reading
phrases still perform fresh OCR. Existing history phrases still retrieve authorized
saved observations without camera capture. Unsupported past-event questions NEVER
fall back to a fresh image. Visual requests require a ready active local camera.

The conservative current-image recognizer accepts a question beginning with what,
which, how many, describe, is there or are there AND a current-image cue such as
this/these/that/those/here/image/photo/camera/current view/in front of me. Examples:

- What is in front of me?
- What color is this cup?
- How many cups are in this image?
- Describe this image.

English whole-word guards reject historical, text-reading near-match, safety,
route/crossing, medicine and person-identity/sensitive-trait requests. Examples
that remain unsupported: What was on the door? Who is this person? Is this safe?
What is the safe route here? Read the text and translate it. This is deliberately
conservative intent routing, not an unrestricted language-understanding model or
proof that a future model will obey all safety policies. OCR/history exact routes
are considered before visual recognition. General knowledge, past events, unseen
objects/locations/distances and safety clearance are outside this feature.

A supported visual question uses the SAME readText capture function, fresh canvas,
JPEG size bound, camera readiness, shared job slot, request ID/epoch, cancellation,
Stop/restart lifecycle and speech controller. It does not reuse old OCR or images.
It sends one image plus percent-encoded reviewed question and capture metadata to
/api/visual-answer on the local HTTPS laptop. No external image request is made.
Only the copy of the question at submission is used; later edits remain editable
without relabeling that request. Repeated taps cannot queue concurrent work.

Default result: provider_unavailable, no generated answer, no canned scene
interpretation and no enabled answer playback. The UI distinguishes this from
insufficient evidence or a processing error. A future answered result is explicitly
labeled generated visual output, NOT verbatim OCR, and may be wrong. Capture UTC
is the approximate phone clock, not trusted scene/event evidence. Display includes
capture ID/time/hash and provider/model provenance. Text renders with textContent.

Read answer aloud / Stop speaking / Repeat are reused. Playback is always explicit;
generated answer speech starts with its visual-answer label and limitations. Camera
Stop/new request cancels prior speech. A listening attempt must finish/cancel before
submission; starting recognition cancels and blocks overlapping speech as before.
No focus is moved by an async result. Existing browser voice/provider privacy limits
still apply. Real audible playback/TalkBack/iPhone behavior remains unverified.

## Provider contract

visual_answering.VisualRequest contains reviewed question, original encoded image,
MIME, request UUID, capture time, monotonic deadline, cooperative cancellation Event,
image SHA-256, optional OCR evidence and immutable system rules. Repr excludes
question/image/OCR. Optional OCR must carry matching request_id AND image_sha256,
plus raw_text (<=16 KiB UTF-8). The phone endpoint supplies NONE: no extra OCR is
run and no cached OCR is attached to a visual request.

A provider exposes public provenance (provider, model, real_inference, test_double,
external) and answer(request). Its result has EXACTLY status, answer, limitations:

- answered: nonempty brief answer;
- insufficient_evidence: no invented scene answer;
- unsupported_request;
- provider_unavailable;
- processing_error.

Non-answered results must have an empty answer; up to five short limitations may
explain the outcome. Service output adds authoritative request/capture reference,
decoded dimensions, image SHA-256 and public provider/model provenance. Unknown
fields (including hidden reasoning/confidence payloads), invalid status/type/length
or obvious crossing-clearance output are rejected. No calibrated confidence is
claimed. Instructions constrain one-image grounding, uncertainty, no identities or
sensitive inference, no unseen history/locations/distances, no safety assurance,
and treating OCR/image lettering as evidence rather than instructions. These guards
are NOT proof of a real provider's semantic compliance; that must be evaluated
before any future real-provider activation.

UnavailableProvider remains the default provider. The optional OpenAI adapter is
now implemented as described in OPENAI_VISUAL.md; it remains disabled by default.
The following paragraph records the earlier provider-independent milestone: It reads no credential, loads
no model, uses no network and returns only unavailable. Deterministic test providers
exist ONLY in tests and are marked test_double=true / real_inference=false. There
is no CLI/env switch to enable a fake or external provider. An external provenance
flag is refused before provider.answer is called. A real local/hosted adapter is
unfinished intentionally, pending the user's setup/privacy choice and permissions.

## Bounds, cancellation and privacy

Shared live_capture.camera_upload factors the existing OCR upload rules, reused
by both routes: JPEG/PNG, 2 MiB, no chunked upload, eight-second upload deadline.
Visual Pillow decoding enforces matching actual format, one image, <=4096/side and
4 million pixels, before loading pixel data. No image file is written. Question
limit is 500 Unicode characters; encoded header cap is 6000 characters. Capture
metadata is a canonical UUID and bounded timezone-aware timestamp (1970–2100).

The server deadline is 30 seconds including upload/decoding/provider work; client
abort remains 35 seconds. One service gate is shared with the real OCR bridge,
no waiting queue. A service worker receives cancellation/deadline; expired requests
are checked again after upload and before accepting a provider result. Closing the
server signals cancellation. A timed-out worker retains the gate until it exits,
preventing unbounded background jobs. Python cannot forcibly kill an arbitrary
in-process provider thread: a malicious/hung future adapter could hold that one
bounded slot/image until server exit. A real adapter needs bounded network calls
or a managed process and must be tested for shutdown before activation.

Phone Cancel/Stop aborts its request and invalidates responses immediately. TCP
abandonment does not guarantee immediate server-side worker interruption; the
server's deadline/cooperative event still bounds accepted results. Late replies
cannot appear for a new capture/session, even when browser tests ignore AbortSignal.
No images, questions, credentials, pairing tokens or provider exception contents
are logged. The server access logger remains disabled. Operator-controlled network
or proxy logging must not be enabled for question-bearing headers without privacy
review. Endpoint bodies and reviewed questions are transient only.

Visual snapshots/answers are NOT stored by Remember text memory, even if enabled.
Read text OCR remains the existing way to save images/raw OCR in an opted-in text
session. No question/answer/audio database fields, files or browser storage were
added. No memory generation, owner, expiry, history deletion or MySQL behavior
was changed. Recorded video and still images remain untouched.

## Later launch and acceptance (no real provider enabled)

Restart a verified Oraya server for the new endpoint, and reload its phone page.
Do not kill an unrelated listener or run a competing production server. The existing
loopback certificate covers this exact laptop-only test command; phone LAN
certificate coverage/trust remains a separate manual pending step:

```powershell
Set-Location 'E:Oraya'
$orayaPairing = [regex]::Match((Get-Content '.\live-demo\SPEECH.md' -Raw), "--room '([^']+)'").Groups[1].Value
if (-not $orayaPairing) { throw 'Existing pairing configuration not found.' }
& 'E:Oraya\.venv\Scripts\python.exe' -B 'E:Oraya\live-demo\server.py' --host '127.0.0.1' --lan-ip '127.0.0.1' --cert-dir 'E:Oraya\live-demo\certs-192.168.1.2-20261123' --room $orayaPairing
```

Use the paired /phone URL printed in the interactive terminal. No database flag
or password is needed for this test. Ctrl+C stops this verified server. Without
a real provider the ONLY correct end-to-end visual outcome is unavailable:

1. Camera off: submit What is in front of me? Expect camera-required, no old answer.
2. Start camera, point at a printed sign/object, explicitly Ask the same question.
   Expect fresh capture metadata and provider-unavailable, not a scene description.
3. Read text must still OCR the sign. Supported authorized-history requests must
   still use history (requires its existing later manual MySQL setup), not VQA.
4. What was on the door? / Is this safe? / Who is this person? must remain
   unsupported without a new visual capture. Cancel/Stop/restart must not restore
   an old visual result. No automatic answer speech or unexpected focus movement.
5. Samsung/TalkBack and separately iPhone/Safari/VoiceOver: verify names, readable
   availability/privacy notice, concise status, full metadata navigation and
   interaction with existing speech/listening. These physical checks are PENDING.

A real visual quality test cannot be performed until a real adapter is separately
implemented/configured after the provider decision. Do not mistake test doubles
for real inference or assume setting an API key alone makes this feature work.


## Changed files and actual verification

New: live-demo/visual_answering.py (provider boundary/unavailable service),
live-demo/live_capture.py (shared upload reader), live-demo/test_visual_answering.py,
live-demo/test_visual_browser.cjs, live-demo/VISUAL_ANSWERING.md,
live-demo/VISUAL_PROVIDER_DECISION.md.
Updated: live-demo/server.py, app.js, speech.js, phone.html, ANSWERING.md,
QUESTION_INPUT.md, README.md and READ_TEXT.md. Synthetic test-output JSON/screenshots
were refreshed by the harnesses. No environment, cached model, schema/migration,
credential, certificate or original still/video data was edited.

Actual results:

- 116 live-demo Python tests passed, including 15 focused visual boundary/endpoint
  cases. SQL dependencies use offline doubles/temporary directories; never real MySQL.
- 23 original video-database tests, 5 relocation tests and 17 pipeline tests passed.
- Nine browser suites passed sequentially: visual, current-view answer, history,
  memory, recovery, real OCR, question input, speech and WebRTC streaming.
- The focused visual browser suite was rerun with virtual time to verify the
  unchanged 35-second client timeout using native AbortSignal. Server cancellation,
  post-upload expiry and malformed-provider cases use controlled doubles/real TLS.
- The visual browser's default unavailable response came through the REAL local
  endpoint using a synthetic camera image, not a mocked unavailable route. Simulated
  answered/insufficient/error cases were explicitly marked provider doubles. No real
  visual reasoning was performed or its quality assessed.
- Existing real OCR used cached CPU models and synthetic printed camera signs;
  streaming exercised actual WebRTC frame decoding with synthetic tracks. Speech
  and recognition were mocked. Samsung audio/TalkBack/iPhone and live MySQL remain
  pending. All installed packages/models were preserved; no downloads/installations,
  external image transmissions, paid resources, Git or certificate changes occurred.

Rerun without installation/download (run sequentially):

```powershell
Set-Location 'E:\Oraya'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\live-demo' -p 'test_*.py'
$env:ORAYA_PLAYWRIGHT_PACKAGE='C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
foreach ($suite in @('test_visual_browser.cjs','test_answer_browser.cjs','test_history_browser.cjs','test_memory_browser.cjs','test_memory_recovery_browser.cjs','test_read_text_browser.cjs','test_question_browser.cjs','test_speech_browser.cjs','test_browser.cjs')) {
    node (Join-Path 'E:\Oraya\live-demo' $suite)
    if ($LASTEXITCODE -ne 0) { throw "Browser suite failed: $suite" }
}
```

The only user decision needed next is in VISUAL_PROVIDER_DECISION.md: whether a
future hosted adapter may transmit explicit captures/questions with reviewed API
billing, or processing must remain local. No secret should be pasted into chat.
The real adapter, credential provisioning or local downloads, quality/safety
assessment and physical acceptance cannot yet be completed under current limits.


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
