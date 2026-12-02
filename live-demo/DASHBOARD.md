# Integrated laptop dashboard

The existing /viewer page is now the dashboard. Live video and its fresh-frame
watchdog are preserved. This milestone adds read-only status, an authorized saved
observation timeline and optional transient phone-shared question/answer activity.
It does not add inference, recording, remote camera controls or another datastore.
Physical Samsung/TalkBack findings are unchanged and remain postponed where pending.

## Approval and authorization

A room/pairing link permits the existing signaling/video flow only. It does not
permit reading saved history, images, submitted questions or answers.

In the phone's **More options → Laptop dashboard sharing**, compare the displayed
connection code with the laptop. Two permissions start OFF:

- Allow this viewer to read saved history: saved OCR text and owned images.
- Share questions and answers with this viewer: only explicitly submitted activity,
  not typed drafts, interim voice transcripts or microphone audio.

Activity approval includes the current submitted question/result and subsequent explicit Ask activity; editing an unsent draft does not share it.

These permissions do not enable memory, change retention, start a camera or enable
OpenAI. They are bound server-side to the active phone-role nonce, specific viewer-role
nonce, an independent public viewer-reference UUID, and (for history) the server-derived
memory Scope/session/owner. The short connection code is only a comparison aid, not a
credential. A viewer reload/rejoin creates a new reference and needs new phone approval.

History approval requires the owning phone's existing protected recovery cookie at the
phone-only approval endpoint. The viewer never receives that credential, its digest,
the phone client nonce or a client-selectable session scope/path. Viewer requests use
their own active role nonce and current grant revision; server-side checks derive the
approved owner's scope. Images have the same checks as metadata. The old /api/memory/*
endpoints still reject viewer-role callers, even an approved viewer. Dashboard routes
provide no save, delete, memory-enable or arbitrary file-serving operation.

Both permissions are revoked on phone withdrawal, viewer/phone leave or expired
signaling leases. A phone recovery operation also releases dashboard approval. Stalled
or failed receiver connections clear protected browser content and release dashboard
permission; restarting video does not grant it again. Camera Stop alone is not a history
session end: past authorized history can be viewed with the camera off.

Protected reads validate the active pair, revision, authorized owner, unexpired session
and history-clear epoch before work and again before returning. Database/image work
runs outside room locks, so a slow query does not block signaling or revocation. Late
results after a known revocation/clear cannot restore the viewer DOM. Revocation is not
remote erasure of bytes someone already received, copied or saved outside Oraya.

The existing signaling poll (about 400 ms) carries the latest bounded dashboard state;
there is no extra dashboard polling connection or accumulating event queue. A delivered
revocation immediately clears protected text/images and revokes Blob URLs. A local
2-second lost-poll watchdog clears content and releases access; server-side room leases
remain 8 seconds. Network loss cannot be detected with zero latency. Page navigation
also aborts pending requests and clears temporary images. New grants cannot be replaced
by older dashboard snapshots.

## Status and question/answer semantics

Camera delivery/freshness comes from the existing real decoded-frame observation,
not from OCR/MySQL state. A stalled picture is covered by the existing ~3-second
watchdog. No frozen frame is presented as live. Phone camera readiness, manual OCR,
automatic selection/OCR, memory consent/last operation and receipt timestamps are
shown separately. Memory enabled does not assert database health, and video received
does not assert OCR success. A failed actual history request is shown honestly.

The phone coalesces state, publishing at most once per 1.1 seconds and a heartbeat
about every four seconds. The server independently enforces at least 0.75 seconds
between updates, increasing sequence IDs, exact fields, enums and size/time bounds.
Last reported state older than eight seconds is unavailable, not current progress.
Brief transitions may be coalesced; there is no invented percentage or event archive.
Question and answer bytes are omitted unless separate activity approval is active.

Current shared activity is labelled:

- Verbatim recognized text: raw OCR from the explicitly submitted current-view request.
- Recalled saved evidence: past capture, with approximate browser capture time and
  trusted server receipt time when available. No match/history differs from empty OCR.
- Generated visual answer: explicit visual request only, with provider/model provenance.
  Server-owned bounded receipt metadata (request ID, question/answer hashes, status,
  capture time and provider flags) validates the phone's displayed result. It holds
  no image or question/answer transcript. Unattested final output is unavailable;
  a pending request stays processing. Test doubles are labelled as test doubles, and
  unavailable/error results are never labelled as successful real inference.

The activity display is transient, has no automatic speech and is not stored in MySQL,
files or browser storage. It never triggers a model/provider call. Hosted processing
remains disabled unless separately configured and explicitly consented through the
existing phone controls. This task performed no external request or real visual inference.
All OCR/question/answer rendering uses plain text, never innerHTML.

## Saved timeline and image bounds

The timeline opens automatically when the viewer can access history. It displays each
batch as it arrives and continues until it has the complete result. **Search saved frames**
uses the keyword and receipt-time filters. A keyword like `ROOM 204` matches saved OCR,
and `door` can match an object label or scene note. Leave the keyword empty to browse
all frames in the selected time range. **Search by meaning** ranks indexed observations
using a phrase in English or French, such as `Where can I leave a borrowed book?`.
Look at the top frames and open their images to verify relevance. From/To use the viewer's
local time and include both endpoints. Requests share a fixed server-time anchor and fetch
up to ten observations at a time within the session’s 300-observation bound. The timeline
displays stored OCR and preserves its original wording and accents.

Each entry shows approximate phone capture UTC, trusted receipt UTC, raw text or
successful-empty status, and manual/automatic/unknown provenance. When the
observation includes a saved scene description and detected objects, the timeline
shows those alongside the image controls. Automatic provenance
comes from existing engine_json; older live entries without that marker use the existing
manual capture provenance. Still-image and recorded-video tables are never queried here.

Images load only on explicit **Show thumbnail** or **Show full image** actions. Thumbnail
JPEGs are generated in memory at at most 240×240, preserving aspect ratio. No thumbnail
cache/files are created. Original image delivery is at most 2 MiB, verifies an owned UUID
path under managed live memory, matching stored reference/hash, allowed image format and
bounded decoded dimensions. A missing image does not silently become another image.
The viewer keeps at most four loaded image Blob URLs; replacing, paging, clearing,
revoking or leaving releases them. Full images are never prefetched.

On the stable Android app, **Save this** or **Save this observation** writes the
selected still photo through the existing memory API. With memory enabled, a
matching Gemini result from the same active native session is attached when the
photo is saved. The native app keeps its history credential in secure app
storage. **Open assignment streaming workflow** opens a separate browser session
with its own history credential and sharing controls. To view images saved by the
native app on the laptop, an authorized local operator can look up the observation
in `oraya.live_observations`, open its `image_reference` under project storage, and
compare the file SHA-256 with `image_sha256`. The local file contains the uploaded
snapshot bytes.

One dashboard DB/image operation is admitted at once, with no queue. Server minimum
spacing is one second for pages and 0.25 seconds for images. Client controls respect
those limits. The existing MySQL connection/timeouts and operation locks are reused;
page enrichment checks a 15-second budget between bounded reads. A single slow DB read
can use its existing socket timeout; client operations time out after 20 seconds.
JSON dashboard responses are capped at 200 KiB, questions at 500 characters/2000 UTF-8
bytes, shared answers at 16 KiB UTF-8. No change is made to automatic OCR's one-job slot,
manual priority, image limits, storage budgets, tickets or retention.

Saved observations changing produces a concise Refresh notice rather than repeated DB
polls. App-initiated clear invalidates the history epoch immediately; cached entries,
images and recalled activity are removed. Expiry is enforced on every request and status
snapshot. Out-of-band database edits require an explicit refresh. All retained images
continue to follow existing live-memory expiry/cleanup; the dashboard cannot delete them.

## Startup and prerequisites

No new package, database table, migration, model or certificate is required. Restart only
the verified Oraya server and reload BOTH pages to load the new Python routes and scripts.
Do not start another listener on port 8443. This task leaves the production server alone.

```powershell
Set-Location 'E:\Oraya'
Get-NetTCPConnection -LocalPort 8443 -State Listen -ErrorAction SilentlyContinue |
  Select-Object LocalAddress,LocalPort,OwningProcess
Get-NetIPConfiguration | Select-Object InterfaceAlias,IPv4Address
```

Identify any listener before acting; Ctrl+C in its verified Oraya terminal is the normal
stop. Use the current Wi-Fi IPv4 and the existing matching certificate directory, not an
old IP or PID. The following uses explicit input without changing certificates or trust:

```powershell
$orayaLanIp = Read-Host 'Current laptop Wi-Fi IPv4'
$orayaCertDir = Read-Host 'Existing Oraya certificate directory covering that IP'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -c "import ssl,sys,time; c=ssl._ssl._test_decode_cert(sys.argv[1]); print(c['subjectAltName']); print(c['notAfter']); assert ('IP Address',sys.argv[2]) in c['subjectAltName']; assert ssl.cert_time_to_seconds(c['notBefore'])<=time.time()<ssl.cert_time_to_seconds(c['notAfter'])" "$orayaCertDir\server.pem" $orayaLanIp
# Continue only when public certificate verification succeeds.
$env:ORAYA_OPENAI_ENABLED='0'
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --lan-ip $orayaLanIp --cert-dir $orayaCertDir
```

Open https://localhost:8443/pair locally for the private paired viewer/phone links.
Do not include pairing tokens in reports. Video, phone-reported status and approved
current question activity do not require MySQL. Local OCR still needs the existing
cached .venv-ocr worker. History is honestly unavailable with the launch above.

For later separately authorized live-history testing, migrations 002 and 003 and the
existing database account/grants are prerequisites; see LIVE_MEMORY.md for exact migration
and manual verification commands. No migration was changed/applied in this task. Use the
existing optional server launch only after those prerequisites are verified:

```powershell
# Alternative to the database-free launch, not a second server. Prompts locally.
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --lan-ip $orayaLanIp --cert-dir $orayaCertDir --enable-live-memory --db-host 127.0.0.1 --db-port 3306 --db-user oraya_app --db-name oraya
```

Memory capture consent is still off until separately enabled. Dashboard history approval
can expose earlier saved history without enabling new storage. The viewer must not receive
the phone cookie or database credentials. Stop the phone camera, then Ctrl+C in the verified
server terminal after testing. Do not alter trust/firewall settings for this milestone.

## Later two-device acceptance (pending)

1. Open viewer and phone on the trusted local connection. Start the camera and point
   at two stationary printed signs; confirm changing live video and correct stale/off
   cover on Stop. Do not test navigation or crossing safety.
2. Confirm history and question content are locked. Compare the viewer connection code,
   then approve only question sharing. Submit What does this say? and review the raw
   result/type/time on the viewer. Typed drafts must not appear. No dashboard speech.
3. Only after real MySQL prerequisites pass, approve history. Refresh/filter/page saved
   manual and automatic captures, including empty OCR. Explicitly load thumbnail/full
   images. A room link without approval must fail to fetch both metadata and images.
4. Withdraw each permission; confirm relevant content disappears. Reload viewer and
   confirm new approval is required. Stop/restart camera and simulate lost connectivity;
   no stale video or revoked protected response may reappear.
5. Check English/French labels, keyboard focus and a narrow window. Later use Samsung/
   TalkBack and iPhone/VoiceOver separately; do not infer independent accessibility from
   developer clicks. Live MySQL, real hosted inference and physical performance remain
   pending. Prior repeated-tap UX and imperfect voice transcription remain unresolved.

## Automated verification and changed files

Focused tests use actual isolated HTTPS/WebRTC with synthetic Canvas camera frames.
Database persistence/seed/clear use an offline SQL double and temporary managed files;
OCR, speech and visual-provider responses in the dashboard suite are explicit doubles.
They prove neither real MySQL behavior nor physical microphone/audio/accessibility or
real visual inference. Existing real cached-OCR regressions are separate checks.

```powershell
Set-Location 'E:\Oraya'
$env:ORAYA_OPENAI_ENABLED='0'
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\test_dashboard.py' -q
$env:ORAYA_PLAYWRIGHT_PACKAGE='C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
node 'E:\Oraya\live-demo\test_dashboard_browser.cjs'
```

New files: dashboard_access.py, dashboard.js, test_dashboard.py,
test_dashboard_server.py, test_dashboard_browser.cjs and this DASHBOARD.md.
Updated: server.py (peer callbacks/routes/status/read guards), live_memory.py
(owned read-only asset/provenance), app.js (transient activity/status adapter),
automatic_ocr.js (actual result receipt timestamp), viewer.html, phone.html,
i18n.js, translations.js and style.css. Related guides updated: README.md, LIVE_MEMORY.md, ANSWERING.md, AUTOMATIC_CAPTURE.md and LANGUAGES.md. Physical result
records, released migrations, model settings, existing image/video data and certificates
are unchanged. Synthetic reports/screenshots are under live-demo/test-output.

Final test results are recorded below.


## Final verification results — 25 November 2026

- 185 live-demo Python tests passed, including 21 focused dashboard cases: default denial,
  exact viewer/owner approval, cookie-free viewer delegation, revocation/reconnect, cross-phone
  isolation, parameterized filters/pagination, empty OCR, retained provenance, owned thumbnail/
  full images, invalid references/checksums, expiry/clear/in-flight revocation, unavailable DB,
  rate/concurrency limits, payload bounds, transient activity and visual receipt provenance.
  Database calls in these checks use offline doubles; none proves live MySQL behavior.
- 25 component checks passed: 14 frame-selection and 11 automatic OCR coordination checks.
- The complete dashboard browser suite passed using actual local TLS and decoded WebRTC
  frames, independent phone/viewer browser contexts, synthetic Canvas camera input and
  temporary fixture images. OCR, SQL, speech and visual inference were explicit doubles.
  It verified separate grants, absent viewer recovery cookie, literal ENTRÉE/time filters,
  10+2 pagination, empty/manual/automatic entries, image cleanup, non-shared drafts, safe
  HTML-like questions/answers, labelled mock visual results, automatic/manual status,
  delayed-response revocation, reconnect, DB failure, stalled-video cover, clear/expiry,
  French layout, keyboard activation and stable language focus. No dashboard speech occurred.
- Six existing browser regressions passed sequentially: real cached manual OCR/WebRTC,
  real cached automatic OCR, history, memory recovery, bilingual UI and simple-mode speech.
  The real OCR checks reuse cached CPU models; their persistence and speech remain mocked.
  This does not verify a physical Samsung camera/audio/TalkBack session or real hosted inference.
- The focused French 360px layout check passed with document width exactly 360px and no
  overflowing elements. Both laptop and narrow screenshots were inspected. A confirmed
  old video-container minimum-height constraint causing 400px width was fixed for the viewer.
  New sharing checkboxes retain their intended pending value, and translated dynamic history
  status no longer incorrectly claims approved history is locked. Image/page controls use
  accessible unavailable states and keep focus while respecting request cooldowns.

Evidence: test-output/dashboard-browser-results.json, dashboard-en-laptop.png,
dashboard-fr-narrow.png and the six relevant existing regression reports. These contain
synthetic test data only. The fixture import no longer duplicates cases during discovery,
and the new accented-text fixtures are explicitly UTF-8 on Windows.

No known automated dashboard failure remains. Deliberate limits: history refresh is explicit
when new saves arrive, thumbnails/full images load only on request, at most four images stay
loaded, and only the latest transient question/answer is shared. It is not an activity archive.
Real MySQL migrations/privileges/collation/image ownership/retention behavior, physical Samsung
performance and TalkBack, iPhone/VoiceOver and real hosted inference remain unverified. Existing
repeated-tap UX and imperfect transcription findings remain open. No production server was
restarted, certificate/trust altered, package installed, external API called, Git used or
real data deleted. Restart only the verified server and reload both pages before later use.

## Explicit semantic history mode (26 November 2026)

Alongside literal keyword/time refresh, Search by meaning is a separate read-only action under the same exact viewer/phone history approval. It never grants indexing or owner credentials. Permission loss, expiry and stale responses still clear protected evidence. Results show original OCR, a matching chunk, ranking score and index coverage; no generated answer or automatic speech is added. REAL local embedding inference is now installed/evaluated, with live MySQL integration still pending. It is not replaced by keyword search. This optional mode needs migration 004 after 002/003 and the deferred model setup in [SEMANTIC_RETRIEVAL.md](SEMANTIC_RETRIEVAL.md); existing dashboard/video/literal history remain independent of it. All persistence verification remains offline doubles.
