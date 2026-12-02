# Live-session memory: recovery and bounded retention

English/French language selection, supported questions, OCR evidence and pending bilingual tests: [LANGUAGES.md](LANGUAGES.md).

Implementation/offline verification updated 24 November 2026. No real database
connection, migration application or real-data cleanup was performed in this task.

## Consent and ownership

Remember this session is OFF after every reload, signaling rejoin and server
restart, including when history is recovered. Only new captures started after
confirmed enable are eligible. Turning it off cancels pending save tickets and
stops future storage; it keeps earlier observations. Normal OCR and supported Ask
Oraya continue with memory off/unavailable. Questions, microphone audio, voice
transcripts and answer wrappers are never saved. Manual captures remain the default. Explicit Automatic capture can now submit bounded selected frames for local OCR; its separate memory consent is still required to save them.

The server must be explicitly configured with --enable-live-memory. Its existing
getpass helper prompts locally for MySQL; no credential file/browser/environment
password is used. With the flag omitted, there is no database connection or cleanup.

The phone automatically requests recovery after its authorized signaling join.
The server issues a random 256-bit opaque credential in `__Host-OrayaMemory`:
Secure, HttpOnly, SameSite=Strict, Path=/, no Domain. JavaScript cannot read it.
Only its SHA-256 digest is stored as the unique owner_digest. OCR/text/images stay
server-side; browser storage contains no observations. No localStorage or IndexedDB
is used. This cookie is a bearer credential: use a trusted device/browser profile;
anyone using that profile can access its history while the credential is valid.

Every memory API still requires the room pairing code, current phone-role nonce,
private-network/Host/same-origin checks AND the authorized cookie binding. A room
link, session UUID or client nonce alone cannot recover someone else's data.
Client-supplied scope/path fields are rejected. Reads, filters, saves, cancellation
and deletion use parameterized SQL scoped by server-derived session and owner.
Room membership alone grants the viewer no memory access. Explicit phone approval can now delegate read-only dashboard history/images to one active viewer, without transferring the recovery credential. Images have no public file-serving endpoint; see DASHBOARD.md.
Replaced connection bindings are revoked; old generations and pending replies
cannot re-enable capture consent or resurrect cleared history.

## Reload, restart and cookie lifecycle

- Same browser profile and exact hostname/IP: reload/rejoin can recover the same
  session's previous history. Status announces its availability, with memory OFF.
  Use Recent captures or Clear session memory; nothing is read aloud automatically.
- Restart the server with the same database and managed directory: history and its
  original expiry remain recoverable with the cookie. Consent and pending image
  tickets are not persisted. A fresh enable is necessary.
- Cookie deletion, expiry, a different host/IP or another phone/profile: the server
  cannot prove ownership, so it grants no access to the old observations. A new
  credential/scope is issued, off by default. Old data remains subject to expiry
  cleanup; there is no shared-room list of sessions or session-ID recovery bypass.
- Invalid/unknown/expired credentials produce a concise expired/unavailable-history
  status. Ordinary API access fails closed. Rejoin to obtain a new empty scope.
- Clear removes observations/images but retains the current unexpired session
  metadata and credential, so future opted-in captures share that session boundary.
  The empty session metadata is removed by expiry cleanup.
- A server tracks at most 128 phone bindings per lifetime, including revoked ones;
  restart when that bound is reached. Persisted cookie recovery survives restart.
- Keep the same certified host/IP for recovery. Localhost on a laptop and its LAN
  IP on a phone have separate host cookies. Do not copy cookies into pairing links.

No certificate trust, pairing configuration, old still/video records or original
video manifests are modified. Migration 002 remains unchanged. Legacy 002 sessions
had no persistent cookie credential; they cannot be recovered by guessing IDs.
Migration 003 bounds their expiry from their original creation time.

## Retention and cleanup

Default fixed session lifetime: **24 hours**. Configure new sessions with
`--memory-retention-hours N`, where N is a whole number from 1 through 168.
The session begins when its credential is issued; saving/enabling/reloading does
not extend it. Every capture expires with that session, so late captures may be
retained for less than N hours. The interface explains this before enabling and
shows the actual UTC expiry from recovery. A changed server setting affects NEW
sessions only; existing session expiry stays fixed.

While memory is configured, a background task runs every 60 seconds, considering
at most FOUR expired sessions per pass and at most 60 owned image files per
session. It locks and rechecks expiry before deletion. Active/unexpired sessions
are never eviction targets. If the server is off or MySQL unavailable, cleanup
cannot run; it retries when the configured server is running again. This is a
prototype retention policy, not a guaranteed wall-clock erasure deadline.

Database observation references are committed as deleted BEFORE files are removed.
Only canonical UUID JPEG/PNG files inside that exact managed session directory
are touched. Path resolution rejects links/escapes. Unexpected files, oversized
cleanup sets or partial failures are left for safe retry/local inspection; the
session metadata is retained until file cleanup succeeds. A cleanup failure is
reported on subsequent recovery. Session-row deletion occurs only after confirmed
observation/file cleanup. Save, Clear and expiry cleanup serialize with the store
lock and SQL session row locks; expiry is checked again immediately before save
commit. No recursive deletion or arbitrary user-provided path is accepted.

Run ONE configured server per database/managed root. The existing port-8443
exclusive-bind protection remains. Sharing this root with servers on other ports
or external writers is unsupported. Cleanup respects active data but cannot
reconcile administrator/manual file changes automatically.

Other limits remain: 50 observations/session; 2 MiB/image; 16 KiB UTF-8 raw text;
128 KiB engine provenance; 4096 pixels/side and 4 million decoded pixels;
512 MiB/500 total images and 60 files/session including uncertain/orphan files.
One transient staged image per phone expires after 60 seconds. History returns at
most 50 entries, keyword length at most 200 characters. Existing upload/OCR limits
remain. MySQL connection/read-write/lock waits remain 10/5/3 seconds; browser memory
requests time out at 15 seconds. No timeouts/security checks were loosened.

## Save, history and deletion

The existing OCR engine runs once. Its successful raw text/status, dimensions,
provenance and original encoded capture are staged with a consent generation.
A second save request rechecks that generation/cancellation before commit. Idempotent
retries of the same observation do not insert a duplicate; changed payloads conflict.
Repeated imagery at distinct observation IDs/times remains separate. Successful
empty OCR is stored as empty; processing errors are not relabeled empty or saved.

Browser capture UTC is untrusted/approximate; server receipt/save UTC is separate.
History sorts by server receipt time then observation UUID. Keyword uses literal
parameterized LOCATE (%/_ are literal), subject to MySQL's case/accent-insensitive
utf8mb4 collation. From/To filter trusted receipt times inclusively. This is not
semantic search or corrected text. Select a past capture to view unchanged plain
text, explicitly labeled past/not current view. Read stored text aloud is optional
and uses existing playback/listening guards; full text stays navigable to TalkBack.
Async operations keep focus stable; only concise statuses are announced.

Save errors say "Text read, but not saved" or unconfirmed, without making OCR fail.
Pre-commit rollback removes the new image when rollback is confirmed. Uncertain
commit/rollback keeps the image for reconciliation rather than delete a potentially
committed reference. Exact-ticket retry/history checks can confirm the outcome.
No image bytes, OCR, questions, cookie credentials or pairing tokens are logged.
Operator-controlled MySQL audit/general logs require separate local privacy review.

Clear session memory opens an inline confirmation. Keep saved captures cancels it.
Delete saved captures first turns memory off and revokes pending tickets. Only the
authorized session's observations/images are deleted; still images, video runs and
other live sessions are untouched. Failed deletion is reported and can be retried.
Current displayed OCR/answer remains temporary and may still be spoken; selected
recalled history is cleared and its speech cancelled. Clear is storage deletion,
not erasure of an already displayed temporary OCR result. Camera Stop/restart keeps
its normal OCR, speech and temporary diagnostic cleanup behavior.

## Later MySQL setup — NOT EXECUTED

Inspect the schema first locally. Apply 002 only if it was never applied, then 003
once. DDL commits implicitly: inspect a partial failure before retrying, rather
than blindly reapplying. 003 adds expiry/index and backfills old metadata; it does
not delete observations or files. Starting a configured server AFTER 003 activates
the bounded cleanup task, which can remove already expired legacy live data.
Review this retention effect before that later launch.

```powershell
Set-Location 'E:\Oraya'
$mysqlClient = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe'
# Inspect first; each command prompts locally for its password.
& $mysqlClient --host=127.0.0.1 --port=3306 --user=root --password --database=oraya --execute="SHOW TABLES LIKE 'live_%'"
# ONLY if 002 is not already applied:
& $mysqlClient --host=127.0.0.1 --port=3306 --user=root --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/002_live_memory.sql"
# Upgrade once after 002:
& $mysqlClient --host=127.0.0.1 --port=3306 --user=root --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/003_live_memory_retention.sql"
& $mysqlClient --host=127.0.0.1 --port=3306 --user=oraya_app --password --database=oraya --execute="SELECT CURRENT_USER(); SHOW GRANTS"
```

An administrator must grant privileges on these new tables if absent. Use the
ACTUAL account/host from CURRENT_USER, not an assumed account. Example only:

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON oraya.live_sessions TO 'oraya_app'@'localhost';
GRANT SELECT, INSERT, DELETE ON oraya.live_observations TO 'oraya_app'@'localhost';
```

DELETE on live_sessions is newly required for expiry cleanup. No privileges are
changed by this implementation. The later operator should preserve/review existing
live observations before opting into cleanup. Leave an existing server running
until ready, then stop only the verified Oraya server in its own terminal.

## Exact later launch

Final network check: Wi-Fi is **172.16.56.248**. The existing certificate covers
192.168.1.2, localhost and 127.0.0.1, not the current Wi-Fi IP. No certificate or
trust changes were made. No live/test listener remained at final inspection.
The command below is an exact LOOPBACK-ONLY launch for later laptop/database checks;
it cannot be opened from a physical phone. Local browser CA trust must already be
set up as described in MOVED_PROJECT.md. Do not bypass certificate warnings.
The following reads the existing pairing configuration without printing it:

```powershell
Set-Location 'E:\Oraya'
ipconfig
$orayaPairing = [regex]::Match((Get-Content '.\live-demo\SPEECH.md' -Raw), "--room '([^']+)'").Groups[1].Value
if (-not $orayaPairing) { throw 'Existing pairing configuration not found.' }
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --host '127.0.0.1' --lan-ip '127.0.0.1' --cert-dir 'E:\Oraya\live-demo\certs-192.168.1.2-20261123' --room $orayaPairing --enable-live-memory --memory-retention-hours 24 --db-host '127.0.0.1' --db-port 3306 --db-user 'oraya_app' --db-name 'oraya'
```

Use the paired URLs printed only in your interactive terminal. Ctrl+C stops that
server and its OCR worker/cleanup task. Omit --enable-live-memory for database-free
OCR; no cleanup/password prompt occurs. Do not launch a competing production server.
The worker still uses E:\Oraya\.venv-ocr\Scripts\python.exe and cached CPU models.

### Later phone-network setup (not performed)

Before physical tests, a certificate must cover the then-current Wi-Fi IP. If it
remains 172.16.56.248, the existing setup script can be run later in PowerShell 7.5+
with a NEW output directory, preserving all existing certificates:

```powershell
& 'E:\Oraya\live-demo\setup-https.ps1' -LanIP '172.16.56.248' -OutputDirectory 'E:\Oraya\live-demo\certs-172.16.56.248-20261124'
```

Review the public CA fingerprint; install ONLY its oraya-local-ca.crt as an Android
CA certificate and, if needed, review/import it into Windows CurrentUser Root.
Never transfer server-key.pem. Trust setup remains a manual physical step. Then,
after stopping only the verified loopback Oraya process, launch using the same
$orayaPairing from the prior block:

```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --lan-ip '172.16.56.248' --cert-dir 'E:\Oraya\live-demo\certs-172.16.56.248-20261124' --room $orayaPairing --enable-live-memory --memory-retention-hours 24 --db-host '127.0.0.1' --db-port 3306 --db-user 'oraya_app' --db-name 'oraya'
```

Use printed paired URLs, not an old IP. A hostname/IP change also changes the
cookie host: history saved through the laptop's localhost phone page is not the
physical phone's history. This security boundary is intentional. Recheck the IP
if setup happens later; these certificate commands have not been executed.

## Later live verification

1. With memory OFF, read a printed ROOM 204 sign; expect no row/image. Enable and
   wait for confirmation, capture it twice plus a blank surface: expect 3 distinct
   observations (one empty). Turn off; a further OCR must not increase counts.
2. Recent captures: select/read a past entry, filter ROOM and inclusive receipt
   times. Check labels distinguish past text and browser/server clocks. Use the
   displayed nonsecret session UUID in migrations/verify_live_memory.sql, then run:

```powershell
& $mysqlClient --host=127.0.0.1 --port=3306 --user=oraya_app --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/verify_live_memory.sql"
```

3. Reload: same history/scope and fixed expiry, Remember OFF. Restart the verified
   server with the same settings: recover the same history, still OFF. A different
   browser/profile without the credential must see no other phone's history. Do
   not copy/export the cookie. Cookie deletion intentionally loses recovery.
4. While consent remains off, cancel Clear confirmation (no deletion), then confirm
   it (only current session rows/files removed). Current OCR stays temporary. Retry
   safely after a reported failure; verify other live/still/video counts unchanged.
5. For idempotency, with Remember enabled take a fresh capture, then within its
   60-second ticket lifetime use DevTools on that same authorized phone page:

```javascript
await liveMemory.load();
const observation = liveMemory.entries.at(-1).observation_identity;
await liveMemory.request('save', {observation, generation: liveMemory.generation});
```

Expect retry:true, no new OCR, unchanged counts. After ticket expiry use history,
not a new identity intended to bypass idempotency.
6. Retention: use NEW disposable live test sessions with --memory-retention-hours 1;
   wait for fixed expiry plus cleanup cycles (up to 4 sessions/minute). Inspect the
   read-only expiry/backlog queries. Do not manually expire/delete existing real
   sessions to shorten this check. Unexpired unrelated data must remain unchanged.

## Automated verification and physical checks

SQL/transaction tests are OFFLINE doubles using temporary directories, not proof
of MySQL syntax, constraints, locking, durability, collation or privileges. Browser
recovery tests use a real HTTPS endpoint and real Secure/HttpOnly cookies with
SQL/OCR doubles. Other UI tests mock speech/recognition/persistence explicitly.
The separate real-OCR browser suite uses synthetic camera frames and the real cached
CPU engine; streaming tests use actual WebRTC decoding with synthetic camera tracks.
No actual microphone, audible phone playback or physical screen reader was verified.

Run suites sequentially. See the recorded results in test-output/*-results.json.
The original 23 video-database cases pass unchanged, plus 5 new relocation tests.
Saved six-frame dry-run passes; original results/provenance bytes remain untouched.

```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\live-demo' -p 'test_*.py'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\tests' -p test_video_database_offline.py
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\tests' -p test_video_relocation.py
$env:ORAYA_PLAYWRIGHT_PACKAGE = 'C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
foreach ($suite in @('test_memory_browser.cjs','test_memory_recovery_browser.cjs','test_answer_browser.cjs','test_read_text_browser.cjs','test_question_browser.cjs','test_speech_browser.cjs','test_browser.cjs')) {
    node (Join-Path 'E:\Oraya\live-demo' $suite)
    if ($LASTEXITCODE -ne 0) { throw "Browser suite failed: $suite" }
}
```

Pending Samsung/TalkBack: discover consent/retention help by listening; enable/read
ROOM 204, reload with history recovered but consent off, select/read past text,
filter, cancel/confirm Clear, and check focus/status/speech interference. Separately
pending iPhone/Safari/VoiceOver: same controls, cookie/reload behavior, camera,
playback and focus checks. Live MySQL migrations/privileges/restart recovery,
retention and transaction/partial-failure behavior remain pending.

## Final offline outcome — 24 November 2026

- Live-demo Python: 86/86 passed cleanly.
- Original video-database tests: 23/23 passed, with unchanged assertions/fixtures.
- New relocation tests: 5/5 passed. Video pipeline tests: 17/17 in .venv-ocr.
- Seven browser suites passed sequentially: memory, cookie recovery, answering,
  real OCR, question input, speech playback and WebRTC streaming. Memory suites
  were rerun after final binding/expiry hardening. Cookies/HTTPS were real; storage
  was a SQL double. Real OCR used cached CPU models and synthetic camera signs.
- Six-frame dry-run passed without a database connection; results file SHA remained
  bbd60776098156a0b4b476e324e162f23c4f0280fec6600bc8e4a9a643df8a49.
- No production data/live_memory folder was created. Only temporary test data was
  cleaned. No production server was started/stopped; final port checks found none.

During verification, the broad video-suite command initially used .venv for the
pipeline test and failed its RapidOCR import. Running that suite in its intended
.venv-ocr environment passed; no installation occurred. An existing endpoint
cleanup test exposed a Windows socket-close/serving-thread race; the fixture now
shuts down/joins before close, retaining its worker-cleanup assertion. A failed-
enable browser check now clicks then asserts the eventual off/error state, rather
than demanding a transient checked state that the error handler immediately resets.
No security checks or timeouts were relaxed to obtain these results.

## Changed files for this milestone

- Relocation: video_run_validation.py, process_video.py, tests/test_video_relocation.py,
  tests/test_video_pipeline.py (strengthened relative-source assertions), VIDEO_DATABASE.md.
- Memory implementation: live-demo/live_memory.py, live-demo/server.py,
  live-demo/app.js, live-demo/phone.html.
- Schema/manual checks: migrations/003_live_memory_retention.sql (new),
  migrations/verify_live_memory.sql. Released 002 is unchanged.
- Offline/browser tests: live-demo/test_live_memory.py,
  live-demo/test_memory_recovery.py (new), live-demo/test_memory_browser.cjs,
  live-demo/test_memory_recovery_browser.cjs (new),
  live-demo/test_memory_recovery_server.py (new isolated harness),
  live-demo/test_read_text.py (test shutdown order only).
- Guides: live-demo/LIVE_MEMORY.md, live-demo/MOVED_PROJECT.md, live-demo/README.md.
- Synthetic test-output JSON/screenshots refreshed by the existing/new harnesses.
  No saved real video run, original image, credential, certificate or environment
  was modified. tests/test_video_database_offline.py remains unchanged.


## Ask Oraya history integration

ANSWERING.md documents deterministic last/previous, literal keyword and five-minute
recall plus structured controls, ten-entry keyset pages and evidence revalidation.
The new /api/memory/retrieve and /api/memory/observation routes use the same room,
active-phone, protected-cookie, owner and expiry checks. No schema migration was
added. Recall neither captures an image nor enables consent. Recovered history is
limited to the same cookie-authorized session, never a room-wide session list.
Clearing/expiry invalidates pending recalled answers; current temporary OCR remains
subject to its existing lifecycle. Server restart/reload is required to use these
new routes. Existing migrations/grants/startup commands above remain applicable.


## Automatic selected-frame memory

Automatic capture now reuses the same OCR result, protected cookie/session ownership, consent generations, staging ticket, guarded transaction and cleanup. It does not imply memory consent. Automatic provenance is stored in existing engine_json (capture_source=automatic plus validated selection measurements); migrations 002/003 are unchanged and no additional migration is required. Each time remains a separate observation. Known automatic save failures pause automatic saving until explicit Remember off/on or authorized session recovery, while temporary OCR and manual flows remain usable. Capture lifecycle guards prevent late commits after acknowledged automatic stop; memory withdrawal/clear still uses existing serialization. See AUTOMATIC_CAPTURE.md for exact limits, sequential tests and later live commands. Real MySQL/phone performance remain pending.

Automatic consent timing: a private memory-generation/version snapshot is taken before each camera sample is drawn. A candidate sampled before consent (or before consent renewal/session clearing) cannot become eligible merely because it is selected later. Current consent is checked again for upload/stage/save. This is covered by focused coordinator tests and the real-OCR/offline-memory browser flow.

## Optional derived semantic index (26 November 2026)

Saved OCR can optionally be indexed locally after commit when a real embedding backend and additive migration 004 are configured. This derives observation vectors and chunk offsets; it does not save query text/vectors, questions, audio or new images. Memory consent and existing retention/ownership still apply. Failed indexing does not invalidate a saved OCR result. Clear/expiry cascade derived vectors; coverage distinguishes partial indexing. A real cached CPU embedding backend is now installed/evaluated; literal search is unaffected. Real MySQL semantic integration remains pending. See [SEMANTIC_RETRIEVAL.md](SEMANTIC_RETRIEVAL.md) for limits, retry/authorization behavior and later setup. Migration 004 has NOT been applied.
