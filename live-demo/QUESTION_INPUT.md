# Question input and transcript review

English/French language selection, supported questions, OCR evidence and pending bilingual tests: [LANGUAGES.md](LANGUAGES.md).

## What this milestone does

The phone page has an editable **Your question** text field. Typing is fully usable
without camera access, microphone permission, speech recognition, or an installed
voice. Ask Oraya explicitly handles predefined current-view reading requests through fresh
OCR and predefined saved-text history requests through authorized retrieval. No real general answering service is configured. The prepared local visual endpoint
receives the reviewed visual question and one fresh capture, then reports unavailable. See ANSWERING.md for supported phrases and limits. Enter in the text field inserts a newline. Questions are held
only in the page's DOM/memory; Oraya does not write them or audio to files, MySQL,
localStorage/sessionStorage, or logs. This is separate from OCR image handling.

Optional **Ask by voice** uses a feature-detected browser `SpeechRecognition` or
`webkitSpeechRecognition` API. The selected language is explicitly **en-US** or **fr-FR**.
This does not complete the assignment's multilingual requirement. No package,
model, voice, or language-pack installer/downloader was added or invoked.

## Controls and editing

- **Ask by voice** starts only after activation. Privacy information is displayed
  before the button and attached through its accessible description. The current
  question stays in the field while listening; no automatic submission occurs.
- **Stop listening** calls stop and waits briefly for final recognition. Successful
  final text becomes the question only if the user did not edit it during the
  attempt. Review/edit the final question, then explicitly Ask Oraya for a supported request.
- **Cancel listening** aborts/discards the attempt, clears interim/candidate text,
  and leaves the question, including any manual edits, untouched. Ask by voice is
  the retry action. It stays unavailable until microphone shutdown is confirmed.
- Interim recognition is shown only in **Listening draft (not committed)**. Final
  text is shown in **Final voice transcript for review** after recognition ends.
  Neither is a live region; updates use textContent, never HTML.
- If the question was edited during recognition (even edited and restored to its
  original value), it is never silently overwritten. Review the separate final
  transcript. **Use voice transcript** explicitly replaces the question; then edit
  it normally. This button does not submit or answer the question; Ask Oraya is separate.

A dedicated polite, atomic status region distinguishes idle, listening, processing,
completed, cancelled, empty, permission-denied, unsupported and error. It announces
short guidance, never the whole question/transcript. Native controls retain large
high-contrast targets, keyboard activation, visible focus and stable focus order.
aria-disabled and guarded handlers prevent unavailable actions without moving focus.

## Listening/playback/camera lifecycle

Spoken OCR playback is cancelled before recognition starts. If the browser cannot
cancel it, microphone startup is refused. Read aloud/Repeat stay blocked during
recognition, finalization and pending shutdown, including when a new OCR result
arrives. Speech never resumes automatically after recognition ends.

Only one recognition attempt is active. Each uses a new recognition object; old
result/start/end/error callbacks cannot modify a newer attempt. The full recognition
results list is rebuilt on each event so revised interim results do not duplicate
final text. Multiple final segment texts are joined in provider order with spaces.
No corrections, translation, question interpretation, or answer generation occurs.

Listening, including permission/service startup, is capped at **30 seconds**.
Stop or the cap allows up to **8 seconds** for finalization. Silence/no-match and
empty final results are distinct from permission/service/network/microphone errors;
all leave the existing question intact. Aborting waits at most **8 seconds** for
an end callback. If shutdown is unconfirmed, further voice/playback starts stay
blocked with a close-page instruction; typing still works. There is no queued or
automatic retry. Browser/native indicator shutdown must be checked physically.

Stopping or starting a camera session aborts an outstanding listening attempt.
Backgrounding or leaving the page also aborts recognition. End microphone work
with Stop/Cancel listening to leave the camera stream running. Camera capture
remains `audio:false`, with video tracks only; no microphone audio is requested
or transmitted through WebRTC. Completed question text is independent of camera
sessions and is retained for manual editing in the same page.

## Browser availability and privacy

Browser recognition may send microphone audio to its provider and may depend on
internet access, browser/device permissions and service availability. It is **not
guaranteed offline or supported across browsers**. A present API is not proof that
the recognition service works. The page neither installs on-device recognition
models nor calls recognition install/download APIs. Oraya's local-network server
and CSP do not guarantee local processing or control provider audio retention.
Use typing when that provider behavior is unacceptable. Device keyboards/input
methods have their own privacy behavior beyond this page.

The server now permits microphone use only for the same-origin phone page; the
viewer stays microphone-denied. Browser microphone permission is still required.
Permission, network and service errors show an explanation and keep typing usable.
There is no manual getUserMedia audio acquisition, MediaRecorder, audio upload,
backend audio/question endpoint, paid API, or storage of question contents.

Reference: [Web Speech API specification](https://webaudio.github.io/web-speech-api/)
for stop/abort and cumulative result semantics;
[Mozilla browser documentation](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition)
for limited browser availability and server-based recognition behavior.

## Existing server and later launch

The existing server on port 8443 was left running throughout this task. Tests used
isolated local ports. No certificate trust or firewall settings changed.

**Before a later physical voice test**, restart the existing server once using the
current command/certificate configuration in SPEECH.md or MOVED_PROJECT.md, then
refresh the phone page. This is required to load the changed phone microphone
Permissions-Policy; the previously running process still has microphone disabled.
Do not run a second server on 8443. Typed input/camera/OCR/playback do not need
microphone permission. Keep the existing paired links and do not bypass HTTPS
warnings. The existing local CA trust steps remain manual if not already completed.

## Automated verification

```powershell
Set-Location 'E:\Oraya'
$env:ORAYA_PLAYWRIGHT_PACKAGE = 'C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
node 'E:\Oraya\live-demo\test_question_browser.cjs'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s live-demo -p 'test_*.py'
node 'E:\Oraya\live-demo\test_speech_browser.cjs'
node 'E:\Oraya\live-demo\test_read_text_browser.cjs'
node 'E:\Oraya\live-demo\test_browser.cjs'
```

Question tests use real local HTTPS and rendered phone UI. **Recognition, microphone
service, OCR responses and spoken playback are controlled doubles**. Camera tracks
are synthetic native canvas tracks. The installed Edge reports both recognition
constructors, but its native recognition is never started. No actual microphone,
recognition accuracy, audio playback, Samsung, Safari or screen-reader success is
claimed. A virtual browser clock checks time bounds without actual recording.

Covered: unsupported typed fallback, permission/service/silence/network/microphone
failures, interim/final replacement, Stop vs Cancel, repeated taps, stale callbacks,
manual edits and edit-then-restore, explicit transcript replacement, HTML-like text,
labels/Enter/Space/focus, speech/listening guards, OCR arriving while listening,
camera Stop/restart/background/page exit, timeout and unconfirmed shutdown, no
browser-storage writes, no backend question/audio requests, and video-only camera
constraints. Evidence contains checks/capability flags, not question transcripts.
The synthetic layout screenshot uses a blank question field.

The existing real-OCR regression separately uses real CPU RapidOCR with synthetic
camera images. Streaming tests exercise real WebRTC frame delivery with synthetic
tracks. Speech tests use synthesis doubles. HTTPS tests verify phone-only mic
policy, and existing port/snapshot/worker cleanup protection remains covered.

## Later Samsung check — PENDING

1. After the deliberate server restart/page refresh, type and edit a question
   without microphone permission. Confirm no automatic submission; Ask Oraya is explicit and text-reading-only.
2. Read the privacy text, then Ask by voice. Allow microphone access and speak a
   short English question. Use Stop listening and review/edit the final transcript.
3. Start again, speak, then Cancel. Confirm the previous question stays unchanged.
4. Type an edit while listening; final speech must not overwrite it. Review the
   candidate and explicitly Use voice transcript if wanted. Try permission denial
   or a service/network failure; typing must remain available.
5. Start OCR Read aloud, then Ask by voice: playback must stop. Stop/Cancel listening
   must leave the camera working. Stop/restart the camera or leave the page during
   dictation; confirm microphone indicator shutdown and no stale transcript.

## TalkBack check — separately PENDING

Navigate by listening: Your question, Ask by voice, Stop listening, Cancel listening,
Use voice transcript and unavailable states should have clear names. Check focus
order, keyboard/editing support, concise distinct statuses, no focus jump or full
interim-transcript announcements, and interference from TalkBack audio being
captured by recognition. This task does not detect or mute TalkBack automatically.
Record actual device/browser/TalkBack versions and any permission-dialog problems.

## iPhone/Safari/VoiceOver check — separately PENDING

With the existing trusted local HTTPS setup, check typed editing first. If browser
recognition is exposed, repeat the English start/Stop/Cancel/edit/privacy flow;
otherwise confirm the unsupported explanation and typed fallback. Test VoiceOver
labels/focus/status behavior, microphone shutdown on camera Stop/page exit, camera
stream preservation, network/service errors and playback coordination. Record
actual iOS/Safari/VoiceOver versions; do not infer compatibility from desktop mocks.

## Captured responses

[ANSWERING.md](ANSWERING.md) documents Ask Oraya, supported phrases, fresh capture,
evidence, cancellation, answer playback and pending physical checks. Voice results
still never submit automatically.


Saved-history requests still require explicit transcript review and Ask Oraya.
See ANSWERING.md for the exact four forms and definitions of last/previous.
Saved text selection plus keyword/inclusive-time controls are a typed/structured
alternative requiring neither microphone nor camera. No question transcript is
stored or sent to MySQL; only structured retrieval filters/references reach the
local server. History lookup never enables Remember consent or produces AI/scene
answers. Finish or cancel listening before requesting a result.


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
