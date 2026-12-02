# Automatic local OCR and optional session memory

Automatic capture / Capture automatique is OFF after every reload and camera restart.
Enable it only with a ready camera. It reuses the current camera, selects temporary
frames, and now sends eligible selections to the local laptop for OCR. This does NOT
enable Remember this session, OpenAI, answers or spoken playback. The viewer may be
closed. No additional camera or microphone is opened.

## Phone controls and results

The simpler phone view keeps the existing manual controls. Automatic capture has
an English/French explanation, sample/selection/OCR/empty/drop counts and an expandable
Latest automatic recognized text area. Its text is raw OCR, labelled as a past capture
with approximate phone UTC time. It never replaces the manual result, question answer
or speech source. It uses textContent; HTML-like text is not interpreted as markup.

Counts, per-frame text and selection status have aria-live=off. Only enabling,
disabling and actionable OCR/storage errors use the separate concise status region.
Those automatic announcements are suppressed during a manual request. There is no
per-capture announcement, automatic speech, focus movement or automatic hosted request.
Physical TalkBack behavior remains unverified.

Capture settings offers 1, 2 or 4 seconds while off, default 2. Settings and automatic
consent are not persisted. Component interval bounds remain 0.5–30 seconds. Turn
Automatic capture off to clear its latest image/text and stop new OCR. Camera Stop,
ended tracks, hiding the page and page navigation also stop and invalidate work.
Returning/restarting requires explicit enabling again.

## Data flow and bounded coordination

1. frame_selection.js measures the existing camera about every 500 ms. Within each
   interval it retains the sharpest sample; earlier ties win. No readability/similarity
   rejection threshold is added. Sharpness and dHash are measurements, not semantic
   novelty or proven readable text.
2. Its synchronous page-local oraya:selected-frame event is consumed by automatic_ocr.js.
   The immutable record includes runId, cameraSession, selectionIndex, interval bounds,
   elapsedSeconds, capturedAt, width/height, sharpness, brightness, dHash and a color JPEG
   Blob. A browser-only memoryContext snapshot follows the candidate and is never part
   of the upload metadata or persisted provenance. Existing measurementWidth/Height and captureTimeSource remain available locally.
3. A separate authenticated /api/automatic/control opt-in acknowledges a server generation.
   Eligible events POST the Blob to /api/automatic/read-text with a distinct observation/
   request UUID, captured time, generation and bounded selection metadata. The server
   checks the active phone, room, origin, private Host, UUIDs, times, finite measurements,
   interval bounds, increasing selection index, dimensions and request rate.
4. The existing OCRService keeps one .venv-ocr child and one cached CPU OCREngine loaded.
   No inference is repeated to save a result. The worker checks cached model hashes;
   missing/mismatched caches fail rather than download. No automatic visual-provider path
   exists. Raw text/images/questions/pairing values are not added to application logs.
5. Only if existing memory consent was enabled for that capture can the existing memory
   context stage its image/result. Eligibility is attached immediately before sampling/drawing,
   not at later selection/upload: pre-consent candidates and candidates from an earlier
   consent version remain temporary even if Remember is enabled before publication. A separate save acknowledges the existing transaction.
   The UI says saved only after that acknowledgment. Otherwise OCR stays temporary.

There is one automatic upload/OCR/save job, no automatic work queue. Selections arriving
while busy, under cooldown, during manual work or after invalidation are dropped, never
replayed. The browser allows at least 3 seconds between submissions; the server enforces
at least 2 seconds and at most 20 automatic starts per rolling minute per authenticated
phone lease. Toggling automatic capture does not reset that server budget. Server state
is capped at 128 clients and only one phone is authorized by the room at a time.

With default two-second selection, fast jobs commonly admit alternate selections (about
four seconds apart), but scheduling, cold initialization, inference and saving can make
it slower. This is NOT a two-second OCR completion promise. No missed-work catch-up occurs.

Read text and every supported Ask Oraya action pause selection and invalidate pending
automatic display/save. A manual snapshot is still taken at the user's activation time.
If native OCR is already active it is allowed to finish; the browser drains that job
before sending manual OCR. The server independently permits one manual waiter and blocks
all new automatic inference while that waiter exists. It never creates concurrent model
inference to bypass the wait. History lookup does not need an engine. Current manual
requests keep their normal separate statuses/results; automatic errors do not disable them.

## Image, memory and time bounds

- JPEG quality 0.9, maximum 1600 pixels per side, no upscaling, maximum encoded 2 MiB.
  The worker retains its shared 4096-side / 4-million-decoded-pixel hard guard; automatic
  decoded dimensions must also match validated selection dimensions (at most 1600 each).
- Quality uses an aspect-preserving copy at most 640 wide and 960 high; grayscale is
  rounded BT.601. Sharpness is Float64 population variance of the four-neighbour
  reflect-101 Laplacian; brightness is mean 0–255. dHash uses gray-copy 9×8 pixels,
  right-neighbour comparison, row-major 64 bits encoded as 16 hex characters.
- Only a current interval candidate, latest selection and at most one in-flight job image
  are retained. One latest OCR string is capped at 16 KiB UTF-8. There is no image history
  queue. Bounded canvas/scratch/encoder copies remain transient; this is not a measured
  OS/browser memory or battery ceiling.
- Selection metadata header is bounded at 4096 encoded characters. Existing 8-second
  upload bound and 30-second server OCR request deadline apply. Browser control timeout
  is 10 seconds; automatic OCR timeout 35 seconds; existing memory calls 15 seconds.
  Manual OCR normally has 35 seconds; if draining automatic work it has a separate
  bounded 35-second wait before its 35-second own request budget. Direct server manual
  calls share the 30-second server deadline with any server-side wait.
- Browser capturedAt is explicitly untrusted phone-clock UTC. Monotonic elapsed seconds
  group samples relative to enabling, not a wall-clock video timestamp. Trusted server
  receipt/save times remain separate. Selection measurements are browser-reported,
  structurally validated evidence, not independently recomputed server quality scores.

Recorded-video selection uses decoded video time, OpenCV interpolation, width exactly
640, original decoded-resolution frames and final partial intervals. Live selection
uses Canvas interpolation, no measurement upscaling, gray-copy dHash, bounded JPEGs and
drops partial intervals on stop/pause. Measurements need not be numerically identical.

## Optional memory, provenance and failure handling

Memory is a separate explicit consent, OFF by default. Existing authorized session/cookie,
owner checks, generations, tickets, guarded commit, compensation and retention are reused.
Automatic source provenance is server-assigned in the existing engine_json:

- capture_source = automatic
- capture_time_source = browser_clock_untrusted
- selection_measurements_source = browser_unverified
- selection = validated run_id, selection_index, elapsed/interval seconds, dimensions,
  sharpness, brightness and dHash, alongside the existing model/worker provenance.

No schema change is needed: additive migrations 002 and 003 already provide engine_json.
No released migration was edited. Older still/video records are untouched. Repeated
imagery at different times has distinct observation UUIDs; no hash deduplication merges
historical events. Empty OCR is saved as empty, never as a worker error. Failed OCR does
not stage an observation.

Storage allows 300 observations per session, 2 MiB per image, 16 KiB of recognized text,
128 KiB of provenance, and 512 MiB of managed images. Global and per-session file
limits including cleanup files are 1,800 and 310. One staging ticket expires after 60 seconds. Default retention
is fixed 24 hours (server option 1–168 hours), not extended by reload.

Native Android streaming samples up to 12 face-redacted JPEGs in each 12-second
window. The local worker ranks sharpness and exposure, skips near-duplicates,
and runs OCR and object detection on at most five candidates to retain up to
three useful, distinct frames. At the storage cap, each successful new save
can replace the oldest automatically archived native frame. Manually saved
captures are protected.

A storage-full/unavailable/failed save reports Text read, but not saved, retains temporary
OCR and latches automatic saving off for that memory consent version. Later automatic
OCR continues without a memory header; it does not retry storage every interval. The
server independently latches failures for the authorized session plus consent generation.
Fix storage and explicitly turn Remember off/on (or recover a new authorized session)
to retry future captures. Turning Automatic capture off/on alone does not reset this
storage latch. Manual OCR/storage retains its existing behavior.

An OCR/control failure pauses automatic OCR until explicit off/on. Rate/busy responses
drop that selection and set a bounded cooldown, without retrying the same image. Clear
or consent withdrawal invalidates staged/pending automatic saves. An additional capture
lifecycle guard is checked when staging and through commit, so acknowledged stop/restart
cannot be followed by a late automatic commit. Clear/save retain the existing serialized
transaction/file cleanup behavior. A commit completed before a stop/withdrawal is
acknowledged is an earlier observation, not retroactively deleted; use Clear for deletion.

Native OCR is not forcibly interrupted by Stop. Its result becomes stale, no UI/speech
source is restored, no new save is acknowledged, and the worker removes its temporary
upload on success/failure. A pending old job blocks new automatic work until it settles;
there is no second engine/queue. Browser images/results are released on stop; stale
callbacks release their Blob references. Ticket expiry handles abandoned client responses.
Abrupt OS/browser crashes are outside ordinary temporary-file cleanup guarantees.

## Automated verification (2026-11-25)

Run suites sequentially; do not enable live MySQL or OpenAI:

```powershell
Set-Location 'E:\Oraya'
$env:ORAYA_OPENAI_ENABLED='0'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s live-demo -p 'test_*.py' -q
node '.\live-demo\test_frame_selection.cjs'
node '.\live-demo\test_automatic_ocr.cjs'
$env:ORAYA_PLAYWRIGHT_PACKAGE='C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
node '.\live-demo\test_automatic_browser.cjs'
node '.\live-demo\test_automatic_ocr_browser.cjs'
```

The selection-only browser regression explicitly stubs the new OCR consumer, isolating
its old no-network measurement contract. The separate integration browser test uses
real HTTPS, synthetic Canvas camera tracks, the real persistent cached CPU worker and
actual memory routes with a SQL double/temporary managed files. Later transport/error/
stale-response cases are explicitly mocked, as is speech. It prohibits external HTTP,
checks no automatic provider/speech calls, memory-off non-persistence, real ROOM 204 OCR,
blank OCR, authorized automatic provenance, storage-failure latch/recovery, manual priority,
Stop/restart/hide and temporary upload cleanup. Database doubles are NOT proof of live
MySQL syntax, locks, migrations, privileges or crash recovery. Synthetic local OCR is
NOT physical Samsung camera or TalkBack verification.

See test-output/automatic-ocr-browser-results.json, automatic-browser-results.json and
automatic-quality-fixtures.png. Final counts and regression outcomes are recorded below.

## Later startup and live-MySQL verification (not performed here)

Preserve the existing CA/certificates. Restart only the verified Oraya server to load
Python/static changes, then reload the phone page. Do not launch a competing 8443 server.
First inspect current Wi-Fi and listeners; no previously reported IP/PID is assumed:

```powershell
Set-Location 'E:\Oraya'
Get-NetIPConfiguration | Select-Object InterfaceAlias,IPv4Address
Get-NetTCPConnection -LocalPort 8443 -State Listen -ErrorAction SilentlyContinue |
  Select-Object LocalAddress,LocalPort,OwningProcess
```

For any listener, inspect that PID with Get-Process before taking action. Ctrl+C in its
verified Oraya terminal is the normal stop. Choose the actual Wi-Fi IPv4 and an EXISTING
certificate directory covering it (the following existing directory is an example, not
an assumption that its IP is still current):

```powershell
$orayaLanIp = Read-Host 'Current laptop Wi-Fi IPv4 address'
$orayaCertDir = 'E:\Oraya\live-demo\certs-172.16.56.248-20261125-002323'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -c "import ssl,sys; c=ssl._ssl._test_decode_cert(sys.argv[1]); print(c['subjectAltName']); print('Expires:', c['notAfter']); assert ('IP Address',sys.argv[2]) in c['subjectAltName']; assert ssl.cert_time_to_seconds(c['notBefore'])<=__import__('time').time()<ssl.cert_time_to_seconds(c['notAfter'])" "$orayaCertDir\server.pem" $orayaLanIp
# Continue ONLY if the public certificate check succeeds; no trust changes here.
$env:ORAYA_OPENAI_ENABLED='0'
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --lan-ip $orayaLanIp --cert-dir $orayaCertDir
```

This database-free launch is sufficient for automatic temporary OCR. Open
https://localhost:8443/pair on the laptop for the private paired phone/viewer links.
Do not share pairing tokens in reports. Start camera, wait for a picture, then explicitly
enable Automatic capture. No microphone/external-provider configuration is needed.
Stop camera clears automatic work; Ctrl+C gracefully closes server and worker.

For the later separately authorized live-memory test, follow LIVE_MEMORY.md prerequisites,
backup/grants and getpass handling. If not already applied, apply existing migrations once
using the installed MySQL client (these commands are instructions, not executed here):

```powershell
$orayaMySql = (Get-Command mysql.exe -ErrorAction Stop).Source
& $orayaMySql --host=127.0.0.1 --port=3306 --user=root --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/002_live_memory.sql"
& $orayaMySql --host=127.0.0.1 --port=3306 --user=root --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/003_live_memory_retention.sql"
# Stop the verified old Oraya server before this alternative launch.
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --lan-ip $orayaLanIp --cert-dir $orayaCertDir --enable-live-memory --memory-retention-hours 24 --db-host 127.0.0.1 --db-port 3306 --db-user oraya_app --db-name oraya
```

Do not reapply already-applied released migrations blindly. Only this optional launch
connects/prompts for MySQL. On the phone first leave Remember off and verify temporary
OCR/history unchanged; then enable Remember and obtain distinct saved automatic captures.
Use Recent captures and literal keyword/time filters. Verify source/time/status under the
actual authorized session UUID, for example interactively in MySQL:

```sql
SELECT observation_identity, browser_capture_at_utc, server_received_at_utc,
       ocr_status, JSON_UNQUOTE(JSON_EXTRACT(engine_json, '$.capture_source')) AS capture_source
FROM live_observations
WHERE session_identity = 'REPLACE_WITH_DISPLAYED_SESSION_UUID'
ORDER BY server_received_at_utc, observation_identity;
```

Check empty OCR, full-storage messages, withdrawal/clear during slow OCR and isolation
using the existing manual verification guide. Do not claim these live outcomes from doubles.

Physical Samsung throughput, battery/heat/memory, network recovery, TalkBack announcements,
iPhone/VoiceOver and live MySQL remain PENDING. Repeated-tap UX and imperfect voice
transcription remain OPEN; physical UX/TalkBack testing is postponed. No accuracy percentage
or physical performance claim follows from synthetic signs. No general AI answers added.


## Final results and files changed

All checks below were run sequentially, without real MySQL or external inference:

- 164 Python tests passed, including 19 automatic authorization/validation/rate/priority/
  consent/clear/commit/cleanup/failure tests. SQL and OCR in those unit tests are doubles.
- 14 existing selection component checks and 11 new automatic OCR coordinator tests passed (including sampling-time consent).
- 12 browser suites have passing final reports: selection-only automatic capture, the new
  real automatic OCR flow, simple speech, manual real OCR/WebRTC, question input, current
  answers, memory, memory recovery, history, bilingual UI, visual boundary and mocked
  OpenAI adapter. Browser speech/recognition/providers remain explicitly mocked.
- The real automatic integration reused one worker across 8 returned real OCR samples.
  ROOM 204 was recovered and blank frames were successful empty OCR. First HTTP result,
  including cached-worker startup, was 9.650 s; the next was 1.796 s. Real inference
  durations ranged 1.162–1.795 s. A later deliberately delayed/mocked stale response
  is labelled realOCR=false and excluded. These are synthetic laptop checks, not Samsung
  throughput, an accuracy percentage or an interval-completion guarantee.
- Real memory route/transaction/file behavior was exercised only with an offline SQL double
  and temporary files. Memory-off created no observations; failed saving did not fail OCR;
  automatic saving stayed paused until explicit consent renewal. No live MySQL claim.
- Initial regressions exposed a timing-sensitive existing mocked-provider timeout test:
  Windows TLS context creation sometimes consumed its old 50 ms deadline before the socket
  step. Its fixture now prepares the same verified TLS context before a 200 ms socket
  deadline. Production provider code is unchanged. The full 164-test rerun passed.
  Two initial browser startup attempts failed before app readiness and passed on rerun;
  the new harness records safe resource/page errors and waits for defined client state.
  Its final report has no page/resource errors. No physical cause is inferred.

Created in E:/Oraya/live-demo:

- automatic_ocr.js — one-job browser consumer, no backlog, manual priority, separate results.
- automatic_live.py — per-phone permission/generation, metadata/rate guards and inference lane.
- test_automatic_live.py — offline endpoint, SQL-double and race/limit/cleanup tests.
- test_automatic_ocr.cjs — deterministic browser-coordinator doubles.
- test_automatic_ocr_server.py — loopback-only real cached OCR / SQL-double harness.
- test_automatic_ocr_browser.cjs — synthetic camera → real local OCR → optional fake-DB save.

Updated in E:/Oraya/live-demo:

- server.py — static route, authenticated automatic controls/upload, manual priority,
  guarded staging/provenance and quiet expected disconnect/error handling.
- live_memory.py — optional private capture lifecycle guard during stage/commit; no schema edit.
- app.js, phone.html, translations.js, style.css — automatic integration, EN/FR consent/status,
  separate plain-text result, save identity guard, lifecycle cleanup.
- test_automatic_browser.cjs — explicitly stub the new consumer in selection-only checks.
- test_openai_visual.py — stabilize the existing mocked socket-deadline fixture as above.
- AUTOMATIC_CAPTURE.md, LIVE_MEMORY.md, READ_TEXT.md, README.md, SIMPLE_PHONE.md — current
  behavior, bounds, verification and later startup/migration instructions.

Generated synthetic evidence lives under live-demo/test-output: automatic-ocr-browser-results.json,
automatic-browser-results.json, automatic-quality-fixtures.png and the relevant existing regression
reports. These are test artifacts, not retained physical camera captures.

No production listener was started/stopped by this milestone. Test servers used isolated
loopback ports and were closed. Existing certificates/trust, OCR settings/models, released
migrations, image/video data and PHYSICAL_TEST_RESULTS.md were not changed. Physical Samsung
performance/battery, TalkBack, live MySQL and iPhone checks remain pending. Repeated-tap UX and
imperfect voice transcription remain unresolved and physical UX/TalkBack tests are postponed.


## Dashboard status integration

The existing viewer can now show the automatic state and bounded completion/empty/drop counts from actual phone state, alongside approximate capture and result receipt timestamps. This does not add frame uploads or inference: automatic work still uses its one-job/drop/manual-priority rules. Automatic raw text is not sent through general dashboard status; saved observations require separate memory consent and per-viewer history approval. See DASHBOARD.md.
