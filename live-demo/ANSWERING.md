> Closeout update, 26 November 2026: generated historical answers are now implemented behind separate selected-text Gemini consent. See [HISTORY_ANSWERING.md](HISTORY_ANSWERING.md) and [CODING_HANDOFF.md](CODING_HANDOFF.md). Earlier statements that historical generation is unimplemented describe the previous stage. Final real MySQL cleanup and real text-only inference remain pending private reports.

> Current provider checkpoint — 26 November 2026: Google/Gemini is selected for normal server launches. See [GEMINI.md](GEMINI.md) for private setup, unpaid-tier consent and the one-shot smoke test. Hosted processing stays off by default; OpenAI is not a fallback. Earlier OpenAI/unconfigured statements below describe prior milestones. Real Gemini inference is pending the user’s private terminal result.

# Ask Oraya: current-view reading and authorized text-history recall

English/French language selection, supported questions, OCR evidence and pending bilingual tests: [LANGUAGES.md](LANGUAGES.md).

Ask Oraya has two deterministic flows: fresh current-view OCR and authorized
saved-text retrieval. It is not an LLM, scene interpretation, semantic search,
object recognition or advice. No model, download or external answering API is added.
The retrieval endpoints accept structured filters/observation references, never
the submitted question transcript. History answers require the existing memory
configuration; current-view OCR still works with memory off/unavailable.

A third provider-independent current-image path is now prepared, but no real
vision-language provider is available. See VISUAL_ANSWERING.md; it returns unavailable,
not a scene description. OCR/history remain the two working inference/retrieval flows.

## Saved-history requests and structured alternative

The additional complete English request forms are:

- "What was the last text you read?" — newest SAVED observation.
- "Read the previous capture." — second-newest SAVED observation.
- "Find earlier text containing library." — literal keyword search. This form
  accepts one Unicode word token or a quoted literal phrase, up to 200 characters; replace library. Keyword case and accents are preserved. See LANGUAGES.md.
- "What text did you read in the last five minutes?" — inclusive server receipt
  interval [server time at search start minus 5 minutes, server time at start].

Normalization is the same case/whitespace/one-final-punctuation rule used by
current-view requests. Compound requests, negations, extra instructions and near
matches are rejected. "What was on the door?" is unsupported: OCR does not prove
which object or location was in a capture. Unsupported requests do not fall back
to a camera capture. English and French predefined forms are supported; see LANGUAGES.md. This is not multilingual AI.

Last/previous sort by trusted server receipt UTC, then observation UUID (binary
lexical order); last is the greatest pair, previous the second greatest. Successful
empty OCR counts as an observation. These terms exclude temporary readings that
were not saved, expired/deleted data and other owners; previous does not mean the
last item selected in the UI or the previous question. Memory consent stays OFF
when recalling history and the camera may remain off.

The accessible Saved text selection control provides Last, Previous, Keyword and
time search, and Last five minutes. Enter an optional literal keyword (up to 200
characters) and inclusive From/To server receipt times in local time for search
mode, then activate Find saved text. Other modes ignore those search fields.
This is an explicit structured selection, not a fake submitted voice transcript.
It uses the same request slot, result area and speech controller as Ask Oraya.

Search/window results are chronological, ten per page. Choose a recalled capture
to fetch/revalidate it for display; Load more saved matches appends the next page.
No full-history speech is automatic. Pagination uses receipt-time/UUID keysets
and a fixed server-time upper anchor; the existing repository is bounded to 50
observations/session. Each page re-queries current authorized records, not a
materialized snapshot: deletes are respected; late commits earlier than the cursor
may require a fresh search. New captures do not move the time-window anchor.

Results show the immutable submitted question/selection, a past-capture label,
browser capture UTC (explicitly approximate/untrusted), trusted receipt UTC,
observation UUID reference and unchanged raw OCR. Errors/missing words remain as
recognized; text is not interpreted as HTML or executable instructions. A past
capture never describes the current environment. No-history, no-match, successful
empty OCR, unavailable/expired access, deleted evidence and DB failure have distinct
statuses; a failed DB call is never converted to an empty result.

The older Recent captures selector now revalidates before display too. Read stored
text aloud, Read answer aloud and Repeat revalidate the selected observation before
speech. Recalled speech introduces the browser capture time before unchanged text.
Stop speaking cancels a pending validation as well as playback. The shared voice,
chunking, no-overlap and listening-exclusion guards remain. Remote deletion after
speech starts cannot retract words already spoken or sent to a browser voice
provider; no continuous polling is added. Browser voices may require a network.

Cancel request, page departure, camera/session lifecycle, Clear or expired access
invalidate pending replies and speech. Edits in Your question cannot relabel the
submitted request. Finish/cancel listening before submission; recognition never
automatically submits. A new request follows cancellation rather than queueing
behind a pending request. Clearing memory invalidates recalled results while
preserving the existing temporary current-view OCR behavior.

Ownership/recovery remains limited to the one cookie-authorized live session.
Reload/restart can recover it under LIVE_MEMORY.md rules; this is not a cross-session
or shared-room index. Request bodies cannot supply an owner/session scope. All DB
reads use the existing parameterized repository and active-phone/cookie checks.
No new schema/migration is needed for this milestone.


## Complete current-view English request list

- What does this say?
- Read the text in front of me.
- What is written here?
- Read this text.
- Read the visible text.
- What does the text say?
- Read the text.
- Can you read this text?

The entire question must match after lowercasing, trimming outer whitespace,
collapsing whitespace and removing one optional final ?, . or !. The current-view intent matcher does not use keyword search. Compound requests, extra instructions, negations or changed meaning are
unsupported. Examples: "Is this safe?", "Which medicine should I take?", "Read the
text and tell me if it is safe", "What does this say about medicine?", "Read this
text and translate it", "What does this say? Is this safe?". Unsupported requests
never capture/encode an image or call OCR. Their response is exactly:

> I can currently read visible text. I cannot answer that question yet.

Blank questions and questions longer than 500 Unicode characters are rejected.
English and French recognition locales/intents are implemented. Physical bilingual accessibility remains unverified; see LANGUAGES.md.

## Explicit flow and evidence

Type/edit Your question, or finish optional voice recognition and review the
transcript. Activate **Ask Oraya** explicitly; a voice transcript never submits
itself. Finish/cancel listening first. A supported CURRENT-VIEW request needs a ready local
camera frame, but does not need the laptop viewer.

Ask Oraya takes a fresh snapshot at submission using the existing Read text
pipeline, rather than reusing prior OCR. Nonempty OCR produces **The captured text
reads:** followed by the returned text unchanged. A note says recognition can
contain mistakes/miss words. Empty OCR says **No readable text was detected in
this capture.** Network, worker and processing failures are errors, not empty
answers. No spelling/order correction or invented missing text occurs.

The captured result shows its immutable submitted question, request ID and
approximate UTC capture time from the phone clock. It is labeled as a snapshot,
not a continuously live answer. Editing the current question cannot relabel an
earlier answer. Pending and failed attempts retain their own question/ID/time
association only in transient memory. Everything renders through value/textContent;
full questions/answers are readable by screen readers, not automatic live regions.

## Shared work and playback

Ask Oraya and Read text share the same single OCR job, fresh capture, encoding,
request/response checks, server worker and limits. Repeated taps cannot queue work
or bypass a pending request in either direction. New submission clears the prior
answer and stops Oraya speech before capture; speech-cancellation failure blocks
another request. Unsupported/invalid/failed/cancelled requests cannot speak an old
answer. Editable questions survive recoverable errors.

**Cancel request** cancels an Ask capture. Camera Stop/restart and page departure
also clear the answer and invalidate stale callbacks. Newer requests cannot be
overwritten by late replies, even if transport ignores abort. Standalone Read text
clears a previous answer. An abandoned server job may finish under its existing
bound; a retry can report busy until it ends. No waiting queue is added.

**Read answer aloud** selects the current captured response, including the short
empty-result message. **Read aloud** selects raw OCR. The **Playback target** label
identifies which **Repeat** restarts. **Stop speaking** uses the same controller;
automatic playback remains off. Listening/processing/microphone shutdown blocks
all spoken playback, even if new OCR arrives. Browser voice/network/privacy limits
in SPEECH.md still apply. No physical audible playback is claimed.

## Privacy and preserved behavior

With Remember off, live images/OCR remain temporary. Questions and answer wrappers
are never persisted. Optional memory can store only captures/raw OCR/times as
documented in LIVE_MEMORY.md; there are no question/answer browser-storage records,
or printed in logs. The OCR endpoint receives no question text (the separate visual endpoint receives the reviewed visual question locally): only the existing
bounded JPEG/PNG and request ID are sent. Room/phone/Origin/Host protections,
dimension/time limits, cached CPU models, one worker, snapshot cleanup, diagnostic
URL revocation and exclusive port protection remain. Optional recognition and
synthesis may use browser providers as explained in their existing privacy notices.
No certificate/trust, firewall, package, Git or recorded-video changes are made.

## Verification

From E:\Oraya, use the existing bundled Playwright package as in SPEECH.md:

```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s live-demo -p 'test_*.py'
$env:ORAYA_PLAYWRIGHT_PACKAGE = 'C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
node 'E:\Oraya\live-demo\test_answer_browser.cjs'
node 'E:\Oraya\live-demo\test_read_text_browser.cjs'
node 'E:\Oraya\live-demo\test_question_browser.cjs'
node 'E:\Oraya\live-demo\test_speech_browser.cjs'
node 'E:\Oraya\live-demo\test_browser.cjs'
```

The focused answer suite uses real local HTTPS/UI and synthetic native camera
tracks, with **mocked OCR, recognition and synthesis**. It covers exact intents and
near-matches, length/blank validation, camera readiness, changed fresh upload bytes,
all result outcomes, explicit voice review/Ask, shared-job coordination, immutable
question/ID/time, edits, Cancel/newer/Stop/restart/page-exit stale guards, HTML-like
OCR safety, playback targets/cancellation and no question storage; OCR/history payloads exclude question transcripts.

The real-OCR suite additionally changes a synthetic camera sign to **ROOM 204**,
activates Ask Oraya and compares the real CPU RapidOCR text with the answer exactly.
It checks request/time identity and frozen question after editing. No native
speech/recognition or physical Samsung camera is used. Evidence contains synthetic
checks; no real user questions/answers are persisted. Existing suites cover real
WebRTC decoding with synthetic tracks and speech/recognition doubles. Run browser
suites one at a time on this laptop; concurrent runs can time out under load.

## Existing server, restart and launch

The live server was not terminated for testing; test servers use isolated ports.
Ask Oraya reuses existing routes, so a phone refresh loads its frontend changes.
For optional voice input, a restart is still needed if the running server predates
the phone-only microphone policy introduced by the prior milestone. The answer
logic itself adds no new backend/restart requirement. Do not start a second copy.

Existing complete paired links are in SPEECH.md. For a later manual launch after
stopping the existing process, this reuses the documented pairing value without
printing it in this guide:

```powershell
Set-Location 'E:\Oraya'
$orayaPairing = [regex]::Match((Get-Content '.\live-demo\SPEECH.md' -Raw), "--room '([^']+)'").Groups[1].Value
if (-not $orayaPairing) { throw 'Existing pairing configuration not found.' }
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --lan-ip '192.168.1.2' --cert-dir 'E:\Oraya\live-demo\certs-192.168.1.2-20261123' --room $orayaPairing
```

Check the current Wi-Fi IP and certificate coverage when the network changes.
Trust remains a manual step. A foreground server stops with Ctrl+C.

## Later Samsung acceptance — PENDING

1. Refresh the trusted phone page. Start camera; point at a clear ROOM 204 sign.
   Type/review What does this say?, then Ask Oraya. Check raw text, submitted
   question, capture ID/time and no automatic speech. Try another sign.
2. Read answer aloud, Stop speaking and Repeat. Check the selected target. Read
   aloud must still select the OCR result; no queued/overlapping speech should occur.
3. Try a blank surface and an unsupported safety/medicine question. The former is
   an empty capture; the latter is scope-limited without capture, never advice.
4. Edit during a pending request: the result must keep its submitted question.
   Cancel/retry and Stop/restart: no stale answer/speech may return.
5. If voice input works, finish recognition and review, then explicitly Ask. No
   interim/final transcript may auto-submit.

TalkBack labels/focus/status/full-answer navigation and speech interference remain
pending. iPhone/Safari/VoiceOver, actual microphone/recognition and audible playback
also remain pending; desktop mocks do not prove physical accessibility.

## Earlier current-view milestone verification (historical)

38 Python tests passed. The focused answer suite and existing question, speech,
real-OCR and streaming browser suites passed. The real-OCR Ask check returned
ROOM 204 and displayed the endpoint text unchanged. Initial concurrent browser
runs timed out in the OCR, speech and streaming suites; isolated reruns passed
without relaxing timeouts. The real-OCR harness's expected preview-revocation
count was updated from two to three to include the new Ask snapshot. A final
focused check also verifies the correct Read answer aloud guidance for empty OCR.

The original live listener remained PID 6912. A verified HTTPS request confirmed
it serves the new Ask UI but still has the pre-question microphone-disabled policy;
a later deliberate restart is needed for optional voice input, not for typed Ask.
No test servers remained listening at handoff. Physical Samsung microphone/audio,
TalkBack, iPhone/Safari/VoiceOver and accessibility acceptance remain pending.

## Optional live-session memory

[LIVE_MEMORY.md](LIVE_MEMORY.md) documents the
new explicit Remember this session opt-in. Only new camera images, raw OCR and
times/provenance can be saved to separate live MySQL tables. Question/audio data
and answer wrappers remain temporary. History and clear are authorized-session
only. Live MySQL migration/testing is pending; no database was connected during
implementation. With memory off or unavailable, normal OCR still works.

## Later live-MySQL acceptance — NOT EXECUTED

1. Follow LIVE_MEMORY.md to inspect/apply 002 and 003 once if not already applied,
   verify grants and review retention cleanup effects. There is no fourth migration.
   Use its exact loopback launch command for laptop-only checks; password is prompted
   locally. Restart the verified Oraya server so new retrieval routes are loaded,
   then reload the phone page. Never start a competing server on 8443.
2. Through the same authorized phone/profile, enable Remember and save printed
   LIBRARY OPEN, ROOM 204, and a blank capture. Verify each stored text/time with
   Recent captures and the existing read-only verification SQL. Turn Remember off.
3. Stop the camera. Ask the four documented history forms. Last should reference
   the newest (empty) observation; previous the second-newest. Search library
   should return only literal matches. Select a result; compare raw text and UUID
   to Recent captures/SQL. OCR counts and file counts must not increase.
4. Use structured search with exact receipt From=To boundaries. Build more than ten
   disposable saved observations if testing pagination; load additional matches,
   check chronological receipt/UUID ordering, no duplicates and a fixed anchor.
5. Use Read answer aloud/Stop speaking/Repeat; verify the capture-time introduction,
   raw words and past-not-live labeling. With a pending request, edit the question,
   cancel/retry and clear this DISPOSABLE session through the confirmation UI. No
   old result/speech may reappear. Revalidate/delete errors must not say no matches.
6. Reload/restart: recovered scope still has consent off. Another browser/profile
   without its credential must not see those observations. DB unavailability must
   report an error while current-view OCR remains usable. Use only disposable data
   for deletion/expiry tests; existing still/video records must remain untouched.

Actual MySQL syntax, collation, locking/constraints, privileges, network failures,
retention and cross-device cookies remain unverified by database doubles.

## Later physical acceptance — PENDING

After a certificate covers the then-current Wi-Fi IP and is trusted manually:
Samsung/TalkBack: save two clearly printed signs, disable memory and stop camera;
review/submit last and previous questions, select/search a saved result and hear
its time before its text. Confirm no auto-speech, stable keyboard/TalkBack focus,
concise statuses, readable full evidence, Stop/Repeat, cancellation and no microphone
restart. Ask "What does this say?" with camera off: it must request a camera rather
than reuse history. Ask "What was on the door?": it must remain unsupported.

Separately pending iPhone/Safari/VoiceOver: same camera-off retrieval, cookie/reload,
selection, focus, time announcements and user-initiated speech checks. No physical
microphone, audible playback, accessibility or phone compatibility success is claimed.

## Exact later launch and read-only checks

No NEW migration is needed. Existing memory migrations 002 then 003 must already
be applied before configuring live memory; LIVE_MEMORY.md contains their exact
manual commands and required table grants. They were not applied in this task.
The following launch is intentionally laptop/loopback-only using the preserved
certificate. Physical-phone LAN certificate coverage/trust is a separate pending
step; do not use an old paired IP or bypass certificate warnings.

```powershell
Set-Location 'E:\Oraya'
$orayaPairing = [regex]::Match((Get-Content '.\live-demo\SPEECH.md' -Raw), "--room '([^']+)'").Groups[1].Value
if (-not $orayaPairing) { throw 'Existing pairing configuration not found.' }
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --host '127.0.0.1' --lan-ip '127.0.0.1' --cert-dir 'E:\Oraya\live-demo\certs-192.168.1.2-20261123' --room $orayaPairing --enable-live-memory --memory-retention-hours 24 --db-host '127.0.0.1' --db-port 3306 --db-user 'oraya_app' --db-name 'oraya'
```

Enter the MySQL password only at the local prompt. Use the printed paired /phone
URL on the laptop for the later database test, not /viewer for question entry.
Ctrl+C stops this verified server and its worker/maintenance task. Starting a
configured server activates existing expired-memory cleanup: review retention
implications in LIVE_MEMORY.md first. The server must restart for the new API
routes; reload pages for the updated UI/speech code. No production server was
restarted during implementation.

For independent manual evidence ordering, use the nonsecret memory session UUID
shown in the UI in these read-only queries (password prompted by mysql.exe):

```powershell
$mysqlClient = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe'
& $mysqlClient --host=127.0.0.1 --port=3306 --user=oraya_app --password --database=oraya --default-character-set=utf8mb4
```

```sql
SET @history_session='PASTE_DISPLAYED_MEMORY_SESSION_UUID';
SELECT observation_identity,browser_capture_at_utc,server_received_at_utc,ocr_status,
       CHAR_LENGTH(raw_ocr_text) AS text_characters
FROM live_observations WHERE session_identity=@history_session
ORDER BY server_received_at_utc DESC,observation_identity DESC LIMIT 2;
SELECT COUNT(*) AS literal_library_matches FROM live_observations
WHERE session_identity=@history_session AND LOCATE('library',raw_ocr_text)>0;
```

These administrator/operator verification queries are not browser authorization.
Do not expose credentials/cookies/pairing links in screenshots or logs.

## Changed files and verification for saved-history recall

Implementation: live-demo/app.js, phone.html, style.css, speech.js, server.py and
live_memory.py. New tests: live-demo/test_history_recall.py and
live-demo/test_history_browser.cjs. Updated regression harnesses:
live-demo/test_memory_browser.cjs and test_memory_recovery_browser.cjs.
Guides: live-demo/ANSWERING.md, QUESTION_INPUT.md, LIVE_MEMORY.md and README.md.
Synthetic JSON/screenshots under live-demo/test-output are refreshed by tests.
Existing migrations, environment contents and saved still/video data are unchanged.

Final Python evidence: 101 live-demo tests, 23 original video-database tests,
5 relocation tests and 17 video-pipeline tests passed. The saved six-frame importer
dry-run passed without MySQL; original results SHA remains
bbd60776098156a0b4b476e324e162f23c4f0280fec6600bc8e4a9a643df8a49.
The new 15 offline retrieval tests cover tie ordering, boundaries, keyset pagination
(including a fixed five-minute window across pages), empty/no-match/history states,
owner isolation, cookie-required endpoints, failures and clear/expiry races.

Eight browser suites passed in sequence: history recall, memory controls, recovery,
current-view answering, real OCR, question input, speech and streaming. Focused
history/recovery/speech checks were rerun after final lifecycle changes. The history
suite also checks native Enter submission, large input/select targets, visible Tab
focus, no auto-speech and zero camera/OCR requests during history recall.

History UI tests use controlled persistence/OCR/speech/recognition doubles and a
real local HTTPS browser. The recovery bridge additionally exercises the real
retrieval/observation endpoints with actual Secure/HttpOnly cookies and SQL doubles.
The independent existing OCR regression uses the real cached CPU RapidOCR engine
with synthetic camera signs; streaming verifies actual WebRTC frame decoding with
synthetic tracks. No mocked persistence proves live MySQL; no mocked speech proves
audible phone playback or screen-reader behavior. No timeout or security check was
relaxed. Window pagination was corrected and regression-tested during review.

No real DB connection, migration application, real-data deletion, package/model
installation/download, Git or certificate/trust operation occurred. Only isolated
test servers were started/stopped; an existing production server was not terminated.

Focused reruns (run sequentially):

```powershell
Set-Location 'E:\Oraya'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\live-demo' -p 'test_*.py'
$env:ORAYA_PLAYWRIGHT_PACKAGE='C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
foreach ($suite in @('test_history_browser.cjs','test_memory_browser.cjs','test_memory_recovery_browser.cjs','test_answer_browser.cjs','test_read_text_browser.cjs','test_question_browser.cjs','test_speech_browser.cjs','test_browser.cjs')) {
    node (Join-Path 'E:\Oraya\live-demo' $suite)
    if ($LASTEXITCODE -ne 0) { throw "Browser suite failed: $suite" }
}
```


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


## Optional dashboard activity sharing

Reviewed question/current answer activity can be shared transiently after a separate, per-viewer phone approval. Typed drafts, interim transcripts and microphone audio are not shared. OCR text is verbatim, recalled evidence is labelled past, and generated visual results carry server-attested provenance; mocks/unavailable results are not real inference. This adds no question persistence, provider calls or automatic speech. See DASHBOARD.md. Existing consent for hosted processing and memory remains independent.

## Separate meaning-search integration (26 November 2026)

The statements above describe the existing deterministic Ask Oraya routing and literal recall. A separate explicit Search by meaning / Rechercher par sens control now reuses evidence cards, stored-text playback and selection revalidation; it does not generate an answer or change literal question routing. REAL local embeddings are now installed and evaluated on fixed bilingual fixtures; real MySQL semantic retrieval remains pending. No keyword/synonym fallback masquerades as embeddings. Query text/vectors are temporary and not persisted. See [SEMANTIC_RETRIEVAL.md](SEMANTIC_RETRIEVAL.md) for authorized-before-ranking filters, coverage and deferred setup.
