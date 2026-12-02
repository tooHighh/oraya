# Android/iOS browser PWA checkpoint — 28 November 2026

- [x] Add paired-link dynamic manifest, phone-app icons (180/192/512), Chrome install prompt and iOS Safari Add to Home Screen guidance.
- [x] Add explicit static-only offline shell cache; API paths, POSTs and dynamic credential-bearing manifest are never cached by the service worker.
- [x] Keep typed questions available without speech recognition; expose installation/connection/offline status, safe-area and narrow-screen layout support.
- [x] Local HTTPS Edge PWA browser test passed for manifest gate/no-store, icon responses, static cache contents, offline shell, missing-recognition fallback and viewport fit.
- [ ] Physical Android Chrome/Samsung and iPhone Safari installation, camera/mic permission, CA trust, TalkBack/VoiceOver and background/restart checks remain NOT TESTED. Follow `PHYSICAL_TEST_PLAN.md`.
- [ ] Browser OCR/history still depend on the laptop backend; Gemini needs internet. Installed start URL preserves the pairing token in device shortcut metadata, outside SW cache. If server token changes, replace/update shortcut.
# Reliability and failure recovery checkpoint — 28 November 2026

- [x] Bounded mobile request/camera/OCR deadlines, request abort on backgrounding, speech and voice cleanup, background camera unmount, one-shot image resizing and existing duplicate-operation guard.
- [x] Local OCR/camera remain independent of backend/Gemini; semantic failure advises literal text search; database failures retain local OCR; quota/timeouts/session expiry and permission failures have bilingual recovery feedback.
- [x] Added injected failure/recovery tests (3/3), voice (5/5), accessibility (4/4), phone modes (4/4), camera quality (5/5); TypeScript and lint passed (lint warns Node 20.17 is below Expo SDK 58's >=22.13 requirement).
- [x] Python suite passed 311 tests, 8 skipped.
- [ ] Physical loss of internet, backend/database disconnect and recovery, Gemini quota/deadline, native camera/microphone denial, background/lock/restart, and TalkBack/VoiceOver announcements remain NOT TESTED.
- [ ] Automatic retry is deliberately disabled for image captures, memory writes and Gemini requests; users retry explicitly to avoid duplicates and unexpected quota use.
# Evidence-grounded visual assistant checkpoint — 28 November 2026

- [x] Preserve OCR historical retrieval and evidence-grounded answers while indexing explicitly saved scene descriptions and object/location/evidence facts.
- [x] Add same-capture OCR context for consented current Gemini image questions; keep current camera and historical answers separated.
- [x] Add bilingual historical-question routing, timestamps/source evidence, bounded semantic indexing and query handling.
- [x] Add additive migration 005, pre-migration OCR-only compatibility fallback, owner/session checks, idempotent duplicate-save behavior, conflicting overwrite rejection, current retention and clear-session deletion.
- [x] Add tests for EN/FR visual retrieval, historical visual evidence, missing evidence, consented same-capture OCR, duplicate/unauthorized/memory-off behavior, and migration review.
- [x] Full Python suite: 311 passed, 8 skipped. Browser intent suite 3/3 passed; selected browser endpoint/history/semantic/visual suites passed. Mobile camera/accessibility/voice/phone modes passed 5/5, 4/4, 5/5, 4/4. TypeScript and lint passed with installed Node 20.17 warning against SDK 58's >=22.13 requirement.
- [ ] Apply and verify additive migration 005 on authorized MySQL after backup. Not run here; database records were untouched.
- [ ] Real Gemini inference, real MySQL integration, physical iOS/Android, retention timing, and device privacy UX remain unverified. Synthetic images, fixed vectors, provider doubles and local schema fakes do not constitute those tests.
- [ ] Per-observation deletion is not implemented; existing deletion is whole-session clear and 24-hour retention.

See the latest `CODING_HANDOFF.md` section for implementation details and manual migration steps.
# Mobile accessibility checkpoint — 28 November 2026

## Native intelligent document camera guidance — 28 November 2026

- [x] Reused local native OCR text boxes and existing browser grayscale,
  Laplacian sharpness, and dHash algorithms for lightweight phone checks.
- [x] Added conservative lighting, blur, text-size, frame-edge and relative
  movement guidance; avoided unreliable directional instructions.
- [x] Added opt-in automatic capture requiring five quality checks and three
  stable samples, with 6-sample bound, 4.5-second cooldown, throttled guidance,
  cancel, navigation and background handling.
- [x] Added synthetic regression tests for local metrics, OCR box assessment,
  movement and capture gating. Camera-quality tests passed 5/5; TypeScript and
  lint passed; accessibility tests passed 4/4; voice tests 5/5; phone-mode tests
  4/4; Expo Doctor 18/18; Android bundle export passed (645 modules, 1.8 MB).
- [ ] Install Node >=22.13 before using SDK 58 development tooling; current
  environment is Node 20.17, which emitted the unsupported-version warning.
- [ ] Samsung and iPhone camera/OCR/threshold/battery checks, plus TalkBack and
  VoiceOver end-to-end guidance, remain NOT TESTED. Follow
  `mobile-app/README.md#physical-camera-guidance-test-checklist`.

## Native voice interaction — 28 November 2026

- [x] Added optional, off-by-default voice-command enablement and native
  microphone/speech-recognition permission config.
- [x] Added single-shot, explicitly started push-to-talk with 15-second cap,
  cancel, idle/listening/processing/speaking/cancelled/error states, TTS/mic
  coordination, duplicate-session guard, and interruption suppression.
- [x] Routed exact bilingual commands through existing OCR, Gemini, TTS and
  consented memory workflows. Unclear input is clarified and not sent to Gemini.
- [x] Synthetic EN/FR router and state tests passed 5/5. TypeScript passed;
  accessibility source tests passed 4/4; phone-mode tests passed 4/4. Voice
  parser tests do not emulate native recognition, microphone, TTS or physical UX.
- [ ] Physical Android TalkBack and iOS VoiceOver voice checks remain NOT
  TESTED. Follow `mobile-app/README.md#push-to-talk-voice-checks-android-talkback-and-ios-voiceover`
  and record exact transcripts, permission outcomes and audio coordination.
- [ ] Install/rebuild native development client before on-device checks; Expo Go
  cannot load `expo-speech-recognition`.

- [x] Simplified the native home screen around direct accessible actions for
  text reading, surroundings description, image questions, memory retrieval,
  answer repeat and speech stop, retaining existing APIs/features.
- [x] Added roles/names/hints for buttons and fields, stable tabs, bilingual
  announcements, asynchronous focus restoration, screen-reader-aware answer
  output, a duplicate-action guard, and large/high-contrast targets.
- [x] Automated static accessibility audit passed 4/4; TypeScript and lint
  passed; Expo Doctor passed 18/18; existing phone mode tests passed 4/4.
- [ ] Physical TalkBack and VoiceOver checklist remains NOT TESTED. Run all
  steps in `mobile-app/README.md#physical-talkback-and-voiceover-checklist`;
  do not claim independent access until completed without sighted assistance.

# Phone first architecture update — 28 November 2026

- [x] Expo app operates independently by default: on-device capture/OCR,
  questions/answers with speech, and optional MySQL memory save/retrieval.
- [x] Laptop/browser viewer is optional. Browser camera does not stream until
  the phone user explicitly enables **Allow live video**.
- [x] Viewer disconnect revokes the stream authorization; a returning viewer
  needs a new explicit share action. Existing history/activity approvals remain
  independent.
- [x] Automated phone mode checks passed 4/4; local Python suite passed
  300 tests with 8 skipped; Expo typecheck/lint/doctor passed (18/18 doctor).
- [x] Affected WebRTC and dashboard browser reruns passed; synthetic browser
  behavior does not establish physical iPhone/Android, microphone, VoiceOver or
  TalkBack behavior.
- [x] Phone read-text, Gemini visual, historical-answer and semantic browser
  suites passed with the local OCR engine or explicitly identified provider,
  database and model doubles; no real Gemini or semantic inference was run.
- [ ] Native React Native binary does not implement WebRTC streaming itself;
  connected live viewing uses the existing browser phone page. Test this flow on
  both phone platforms.
- [ ] Real Gemini inference and live MySQL integration were not run; no cloud
  migration, schema migration or database cleanup occurred.

The older closeout records below remain applicable to their independent open
items (private SQL cleanup/race retest, historical Gemini, semantic timeout,
physical accessibility and project deliverables).

# Latest closeout checkpoint — 26 November 2026
This section supersedes older pending-migration/unimplemented-history notes below.
Full evidence/commands: [CODING_HANDOFF.md](CODING_HANDOFF.md),
[HISTORY_ANSWERING.md](HISTORY_ANSWERING.md), [LIVE_MYSQL_VERIFICATION.md](LIVE_MYSQL_VERIFICATION.md).

- [x] Fresh eight-table backup/restore verified; 002–004 already applied/shape verified.
- [x] Seven REAL isolated-MySQL checks passed in the user report, including real
  embeddings (3/3 eligible indexed, one empty skipped; init5.8s/query37ms).
- [x] Confirmed harness early-exception join defect fixed; separate SQL blocker/observer,
  finite synchronization and unconditional release/join prepared. Pure failure-path
  tests passed; process/SQL/inventory-guarded prior-run recovery added to SAME tool.
- [ ] Retained run's SQL activity/cleanup and final preservation of20original records:
  PENDING private root command. Do NOT treat failed overall report as completed.
- [ ] Actual fixed race, test-only expiry, SQL failure/OCR recovery and cleanup:
  PENDING real isolated MySQL retest. No migration reapplication/broad retention.
- [x] Historical generation implemented: reviewed question, owned/time-filtered
  real local meaning search, evidence review/selection, separate stored-text Google
  consent, bounded text-only Gemini, citations/revalidation/cancellation, bilingual
  UI, existing speech and approved transient dashboard. No history images/dump.
- [x] 15 new offline history contract cases,2localHTTPS cases,2mocked smoke guards
  and2pure shutdown guards passed; affected provider/history/memory regressions passed.
- [x] Browser camera, real cached automatic OCR, dashboard, bilingual, deterministic
  history, Gemini visual and new historical-answer checks passed with the explicit
  synthetic/mocked boundaries recorded in CODING_HANDOFF.md.
- [ ] One intermittent semantic readiness timeout remains unexplained. Diagnostic
  rerun passed without a product fix; incident preserved in test-output.
- [ ] Real historical Gemini (at most two text-only synthetic requests), production
  application grants and browser-to-real-MySQL integration require private action.
- [ ] Physical Samsung/TalkBack/iPhone/bilingual/microphone tests remain pending.
  Prior sighted playback observations preserved; repeated-tap UX/transcription OPEN.
- [ ] No assignment brief found; structured object records/storage/retrieval are
  NOT implemented. On-demand Gemini descriptions are not stored object information.
- [ ] Final ground-truth evaluation, report/slides, requirement reconciliation and
  Git work remain. No100%completion or physical-independent-use claim is made.

No original report/backup, real user records, physical results, certificates, models,
environments or Git were changed. No Gemini request or authenticated production SQL
operation was made by Codex. Relevant-worker process check/backup --plan passed;
old SQL artifacts remain intentionally retained pending private verification.

---

# Oraya completion checklist

Checkpoint: 26 November 2026. One agent. This current inventory supersedes earlier
unavailable-model/provider notes; physical observations remain in the unchanged
PHYSICAL_TEST_RESULTS.md and real Gemini smoke evidence remains in GEMINI.md.

| Milestone | Completed / verified | Remaining |
| --- | --- | --- |
| Camera / manual OCR / playback | Implemented. User confirmed Samsung capture/OCR, audible playback, immediate Stop plus five seconds silent, Repeat from beginning and no overlapping voices. | Repeated-tap UX and imperfect voice transcription OPEN. TalkBack/aiming/physical independence are not inferred from sighted use. |
| Automatic selection → local OCR | Implemented; real cached OCR tested with synthetic camera. Optional saving tested with SQL doubles. | Physical battery/performance, accessibility and live persistence. |
| Memory / literal-time recall | Implemented; offline ownership, retention, cleanup and playback checks. | Real MySQL/migrations/privileges/retention tests. |
| Dashboard | Implemented; isolated integration passed. Earlier intermittent fixture/reconnect failures documented in DASHBOARD.md. | Physical two-device reliability and real-DB verification. |
| REAL local semantic retrieval | Installed and operational. Frozen bilingual evaluation: top-1 and top-3 each 11/12. Eight real-model SQL-double integration tests, two network-policy tests, 27 semantic regressions and the semantic browser suite passed. | Cash-payment cross-language query failed; unrelated queries still yield irrelevant neighbors. Migration 004/live MySQL and physical performance pending. |
| Gemini visual answers | Selected adapter/consent implemented. User's ONE real synthetic-image smoke test succeeded: 2.89 s; 1206 input, 41 output, 1247 total tokens; correct red circle left / blue square right. | Broader accuracy, French real answers and physical Samsung/TalkBack/iPhone. No further external inference in this milestone. |
| EN/FR question/speech controls | Existing answer speech plus native push-to-talk command routing implemented; synthetic voice routes 5/5. | Real microphone accuracy, French physical transcription, TalkBack/VoiceOver and recovery checks. |

## Latest local-semantic checkpoint

- [x] Reviewed official model/ORT/dependency documentation and Windows wheel metadata.
- [x] Preserved .venv/.venv-ocr; created .venv-embed on existing Python 3.14.4 x64.
- [x] Pinned all 23 packages in requirements-embed.lock.txt; pip check/native CPU load passed.
- [x] Downloaded Apache-2.0 publisher model at revision
  e8f8c211226b894fcb81acc59f3b34ba3efd5f42, AVX2 quantized ONNX, 127,540,690 total bytes.
- [x] Verified actual graph/pooling/tokenizer. Corrected proposed padding ID from
  config default 0 to the tokenizer's actual ID 1; kept 384 dimensions/L2/128 tokens.
- [x] Reused one CPU model; fresh cache inference worked with Python socket/DNS denied.
- [x] Evaluated frozen 12-observation/16-query public corpus; no post-result tuning.
  12 scored queries: 11/12 top-1 and top-3; four ambiguous/unrelated cases reported
  separately. These are fixture hit rates, not general accuracy.
- [x] Corrected a Windows venv-launcher memory measurement: actual worker ~417 MiB
  working set / ~497 MiB peak / ~531 MiB private. Initialization 9.36 s in final run;
  warm prepare+embed+rank median 16 ms over this tiny corpus. Low free RAM matters.
- [x] Real embeddings + temporary SQL double verified owner/time filtering,
  coverage/idempotency, clear/expiry races, version separation and manual priority.
- [ ] Live MySQL migration 004/privileges/FK/locking/retention verification.
- [ ] Real noisy phone-OCR retrieval, larger corpus and physical performance/accessibility.

[SEMANTIC_RETRIEVAL.md](SEMANTIC_RETRIEVAL.md) contains exact versions/setup commands,
actual ranked results, report paths, limitations and later DB steps. No Gemini config,
production data, certificate, Git or system settings changed. No external inference
request was made; only explicitly authorized package/model downloads occurred.
No passing unrelated suite was repeated. The evaluation was rerun once solely to
correct launcher-versus-inference-process memory reporting; fixtures/ranks unchanged.

## Next gate

Perform the separately authorized disposable live-MySQL verification before claiming
end-to-end saved-history semantic retrieval on the real database. Keep current
certificate/Gemini setup. Physical UX/TalkBack remains postponed; fix only observed
reproducible defects. Do not add another provider or generic historical reasoning.

## Live MySQL checkpoint — private execution required
Prepared schema/backup/isolated-restore preflight; MySQL80 is running and client tools
are 8.0.44. Actual authenticated server/schema state, backup/recovery and application
privileges remain UNKNOWN. No credential was read and no DB connection made by Codex.
Nine pure safety/file/metadata checks passed; these are NOT live MySQL verification.

Next: run the private terminal command in LIVE_MYSQL_VERIFICATION.md and return ONLY
preflight_report.json (never the SQL dump/password). It cannot apply migrations or
start retention cleanup. Migration 003's legacy metadata backfill is marked for
review if existing sessions would be changed. Restore is attempted only in a fresh
owned sandbox under explicit --restore-check; unsafe/unsupported cases remain unverified.

All actual consent/save/recovery/search/index/isolation/race/expiry tests, scoped
cleanup and unrelated-record comparisons remain PENDING until secure local execution.
Backup location/verification level and applied/already-present migrations will be
recorded from that real report, not assumed. Historical answer generation remains
implemented in code by the visual-assistant checkpoint above; migration 005 and live DB verification remain pending.

## Actual MySQL backup checkpoint — restore mismatch blocks migration
User report confirms SERVER 8.0.44 and no live tables: 002/003/004 pending in order.
Existing records: frames=3, video observations=13, video runs=2, video sources=2.
Backup retained at private-backups/mysql/20261126T141502_892542Z_baa73b55/oraya.sql
(67,230 bytes, SHA-256 c524777759621ccebc394c88a01d314236ed94d1ebaa49d60404fc35c0f5d1cd).
File/table/INSERT/completion checks passed; source unchanged and sandbox cleaned.
Restore comparison FAILED/UNVERIFIED; cause not yet known. No migration or live
memory/semantic DB test has run; application privileges remain unchecked.

Added strict hashed mismatch diagnostics and existing-backup verification mode;
15 pure safeguard tests passed, no DB doubles. Next is one private-prompt diagnostic
restore of that existing dump; see LIVE_MYSQL_VERIFICATION.md. Do not weaken the
comparison or mark recovery passed before reviewing real restored differences.


## Confirmed restore comparison fix — 26 November 2026
REAL second restore: all 20 rows/counts/content fingerprints match, no column
value differences; source unchanged and sandbox cleaned. Only frames SHOW CREATE
spelling differed. Exact restored hash reproduced by adding redundant CHARACTER
SET utf8mb4 to three known columns; the existing COLLATE clause implies that charset.
Fixed that narrow canonicalization; actual schema changes still fail. Original
backup/reports/data preserved. 24 pure safeguard/plan checks passed, not live SQL tests.

Next private command in LIVE_MYSQL_VERIFICATION.md rechecks the corrected restore,
then applies only pending hash-reviewed 002-004 IF all backup/source gates pass.
No migrations applied yet. DDL progress is inventoried; partial schemas/backfill
against existing sessions stop. Existing four-table records are rechecked afterward.
Application grants, live memory/OCR/semantic tests and cleanup verification remain
pending; no global grants, server/retention, Gemini, Git or certificate changes.


## Live MySQL report reconciliation — 26 November 2026
This checkpoint supersedes the earlier pending-migration statements above.
Reviewed the attached earlier report and the later managed reports locally:
- 20261126T143429_403578Z_80be41d0/preflight_report.json reports
  backup_restore_and_schema_verified: restore verified, restore sandbox cleaned,
  migrations 002/003/004 applied in seven inventoried statements, actual schema
  verified, and source_record_preservation=unchanged.
- The original four tables still contain 20 records: frames 3, video observations
  13, processing runs 2, source videos 2. All original count/content/logical-DDL
  fingerprints match the later 20261126T143858_925667Z_fb5b49d0 report.
- That later report is blocked because an eight-table post-migration database
  cannot equal the old four-table backup baseline. Each added live table has zero
  rows. No restore was attempted in that repeat. This is a diagnosed stale baseline,
  not evidence of original-record loss. Do NOT reapply migrations or weaken the
  complete baseline comparison.
- Existing verified backup remains private-backups/mysql/
  20261126T141502_892542Z_baa73b55/oraya.sql (67,230 bytes; SHA-256
  c524777759621ccebc394c88a01d314236ed94d1ebaa49d60404fc35c0f5d1cd).

Next secure checkpoint: create and restore-check a NEW post-migration backup,
using the existing private-prompt helper WITHOUT --apply-reviewed-migrations and
WITHOUT --verify-existing-backup. Preserve all previous backups/reports. See
LIVE_MYSQL_VERIFICATION.md for the exact command. Fresh authenticated state and
application privileges cannot be checked here without private local entry.

Actual consent/save/idempotence/recovery/literal/time/real-semantic/database-failure/
dashboard-isolation/clear/expiry/race tests remain NOT RUN against live MySQL.
No integration records/files were created in this review, so none required cleanup;
only the already reported restore sandbox cleanup is verified. No new SQL connection,
migration, retention operation, server process or worker was started in this review.
Cached real embedding inference was verified in its earlier model milestone, not
against MySQL. Historical answer generation is implemented; saved-evidence
retrieval/playback is not a generated history-grounded answer. Its final integration
test first requires implementation plus separate explicit evidence-sharing consent;
no hosted inference is authorized by this database milestone.


## Fresh backup passed; real application phase awaits private launch
26 November 2026: reviewed the new post-migration report at
private-backups/mysql/20261126T145847_509383Z_ee23c7c4/preflight_report.json.
- PASS (reported real MySQL): all eight restored tables match; sandbox cleaned;
  source unchanged. Backup 73,409 bytes, SHA-256
  2297c608bb09a97c1567b2cdaabb22d7fcdd3cb9e0050b4f21016eff404d7361.
- Migrations 002–004 already applied/verified; no reapplication authorized/needed.
- Existing prepare_live_mysql.py extended with the real application phase in
  live_mysql_application.py; command and isolation/cleanup details are in
  LIVE_MYSQL_VERIFICATION.md. No separate competing server/harness was launched.
- PASS (offline, NOT MySQL): 22 pure gate/file/metadata tests; actual saved-report
  and backup-integrity --plan check. No database doubles used in these checks.
- PASS (real cached local OCR, NOT database/phone): synthetic ROOM 204, blank,
  and two-line lift notice returned expected text exactly; inference 1.962/1.586/
  1.078 seconds. Worker snapshots cleaned by existing OCRService finally/close.
- PENDING private MySQL launch: consent/saves/empty/repeats/idempotency, recovery,
  literal/inclusive-time search, real semantic indexing/retry/coverage/ranking,
  model namespace separation, owner/dashboard isolation, clear/expiry/save-clear
  race, real SQL failure compensation and manual OCR independence.
- No test SQL records or managed image files created yet; DB test cleanup and
  post-test source preservation have NOT been marked passed. The prior report
  verified the original 20 records; a new comparison gates and closes live tests.
- PENDING separately: production application account permissions, HTTP/browser
  integration, physical Samsung/TalkBack and iPhone. The prepared phase tests
  actual components/MySQL with controlled signaling leases, not a physical browser.
- Historical answer generation and visual evidence support are implemented in code (see checkpoints at the start of this file); migration 005 and live MySQL verification remain pending. No destructive production DB change was made.


## Active closeout checkpoint — 26 November 2026
User's live_application_report 20261126T151433_9465794e confirms seven REAL checks
passed (including real local embeddings, literal/time search, owner isolation and
dashboard component authorization). Overall cleanup/preservation UNVERIFIED.
Retained database: oraya_live_test_254ba69b1c824012a70d2e344e944a1b; retain the
original report/inventory and managed files until authenticated SQL state is checked.
Read-only process inspection found no Python workers at this checkpoint; SQL
activity cannot be inferred from that observation. No process has been terminated.
Confirmed harness defect: failure to observe the wait bypassed thread joins, since
those joins were outside finally. Separate blocker/observer SQL connections and
unconditional rollback/joins are now implemented; real race result remains pending.
--recover-test-report extends the SAME private entry point to inspect sessions/locks,
validate inventoried rows/files, clean only stopped owned artifacts, compare the
source baseline, then run fresh isolated tests. No migrations are reapplied.
Historical generation implementation is in progress with separate selected-text
consent and shared Gemini budget. Do not treat this checkpoint as a test pass;
focused provider tests passed (27 mocked/offline), further lifecycle/browser checks
remain in progress. No real history Gemini requests have been sent.
# Portable hosted deployment preparation — 28 November 2026

## Final verification closeout — 28 November 2026

See the repository [final verification report](../docs/FINAL_VERIFICATION.md) for
the complete feature-status matrix, commands, outcomes, measurement procedure,
limitations and prioritized actions. The app is **not accepted as independently
usable by a blind person yet**: TalkBack/VoiceOver and blind-participant testing
remain pending, the isolated provider browser fixtures still fail, live-MySQL
cleanup/source preservation remains unresolved, and hosted deployment is not
runtime-tested. No navigation-safety claim is made.

- Fixed legacy browser routing so compound visual questions are rejected before
  a camera capture; its isolated answer browser regression passes.
- Final local suite counts: Python 317 passed / 8 skipped; root Python 45 passed
  with the OCR environment; real cached embedding model 8 passed using a SQL
  double; mobile unit suites 21 passed; browser after routing fix 15/17 suites
  passed with 2 mocked provider fixture failures.
- Added root README, architecture/user/limitations/demo/report/protocol/handoff
  docs and Git ignore rules. The root folder is not a Git worktree; `mobile-app`
  contains a nested Git repository. Nothing was staged or committed.
- `live-demo/test_gemini_browser.cjs` and `test_openai_browser.cjs` remain failed
  against local mock transports. They are not real API failures or integrations.
- Existing limited Samsung Stop/Repeat observations remain owner-reported only;
  they do not establish screen-reader accessibility or independent task success.

- [x] Add a proxy-only backend mode while preserving the existing local TLS mode.
- [x] Add Caddy HTTPS, private backend/MySQL networks, persisted database/image/certificate volumes, database/backend health checks and container secret mounts.
- [x] Keep Gemini credentials server-side; support file-mounted secrets for room, database and Gemini keys.
- [x] Package/checksum RapidOCR models and use configured OCR/embedding worker environments without model downloads.
- [x] Add a fresh-empty-schema-only runner for additive migrations 002–005; it refuses non-empty/partial schemas.
- [x] Document operations, HTTPS/DNS/firewall steps, persistence/backups, single-instance authentication scope, requirements, resources, costs, optional dashboard/WebRTC limits, and future on-device opportunities.
- [x] Full Python suite passed 317 tests (8 skipped); focused proxy/server/OCR tests passed 43/43. Local real CPU OCR and semantic inference used packaged model paths; Compose YAML parsed.
- [ ] Docker image/Compose runtime test, hosted database migration, public DNS/TLS, remote-network phone operation, real Gemini, Android/iOS deployment and physical accessibility testing remain NOT TESTED. No Docker/Podman runtime is installed on this device. Follow `../deploy/DEPLOYMENT.md`.
- [ ] Do not use the bearer-token deployment for multiple users; implement identity and tenant authorization before shared-service onboarding. TURN is not included for cross-network WebRTC.

# One-photo obstacle check checkpoint — 29 November 2026

- [x] Add accessible English/French Home action and explicit, one-shot progress announcement.
- [x] Route English/French obstacle-check push-to-talk commands to the existing camera/Gemini/TTS flow.
- [x] Keep the existing Gemini consent, timeout, duplicate-request guard, and current provider boundary; no continuous frame forwarding was added.
- [x] Add mobile accessibility and command-routing tests; add English/French backend visual-question support regression coverage.
- [x] All five mobile suites passed 23/23; TypeScript and Expo lint passed; Python visual-routing tests passed 2/2; Metro rebundled the updated phone app.
- [ ] Real Gemini response, Samsung spoken output and TalkBack label/focus must be physically tested; not verified by automated tests.
- [ ] Local object detector, automatic scanning/warnings, distance sensing and validated navigation remain incomplete.

See `CODING_HANDOFF.md` for exact phone setup and test boundaries.

# Samsung local backend connection checkpoint — 29 November 2026

- [x] Refresh the local TLS certificate for laptop Wi-Fi IP `192.168.1.102`; keep private key material outside the repo/OneDrive.
- [x] Verify the local Python backend health endpoint over TLS; verify the phone reaches the server TCP port on the same Wi-Fi.
- [x] Add Expo-generated Android debug-only trust for user-installed local CA certificates; release trust remains system-only and cleartext HTTP remains disabled.
- [x] Rebuild/install Android debug app; Gradle build succeeded and Oraya reopened on the Samsung.
- [ ] Install the public CA manually in Samsung Settings; enter the address and pairing code from the private `%LOCALAPPDATA%\Oraya\connection\phone-connection-20261129-140914.txt`; tap Connect.
- [ ] Gemini is disabled and MySQL is disabled in this backend launch. Obstacle Gemini answers and saved memory are not ready until each is separately configured/consented.

Current exact instructions: `TODAY_SAMSUNG_START.md`.


# Optional “Hey Oraya” hands-free — 29 November 2026

- [x] Implement opt-in Android local keyword spotting with bundled sherpa-onnx English Zipformer/GigaSpeech 3.3M model, AudioRecord capture, confirmation tone, visible enable/stop control, 5/15/30 minute timeout, local-only wake audio, and one-shot command recognition using the selected English/French locale.
- [x] Return to local wake listening after answer/recovery speech; pause environmental speech while commands are captured, processed, or spoken; do not reopen after disable, permission denial, background/lock, timeout, or interruption. Push-to-talk and screen-reader Stop remain manual fallbacks.
- [x] Model CPU inference test on four synthetic SAPI clips: two “Hey Oraya” detections and two non-wake phrases suppressed. This is actual model inference, but synthetic audio, not a phone microphone evaluation.
- [x] Automated Node tests: hands-free **8/8**, voice routing **5/5**, accessibility **7/7**, phone modes **4/4**, recovery **3/3**, camera quality **5/5**, environmental detection **13/13** (**45/45 total**); TypeScript and Expo lint passed.
- [x] Native release APK built for `arm64-v8a` and installed with `adb install -r` on Samsung A23 (`SM-A235F`, Android 13). Activity start and React Native `Running "main"` were observed. Test APK is debug-signed, about 103.5 MB; it is for local testing.
- [ ] **NOT PHYSICALLY VERIFIED:** Wake phrase via the Samsung mic, confirmation tone, command transcript, camera/backend/Gemini answer, spoken answer, automatic rearm, second consecutive question, French command, stop/repeat, TalkBack, environmental-awareness speech coordination, microphone revocation, or lock/background recovery. The phone was locked/dozing during final installation verification and was not unlocked to bypass its owner's lock.
- [ ] Do not report hands-free workflow as working/accepted until the complete physical `Hey Oraya → question → spoken answer → automatic wake listening → second question` cycle is completed and recorded. Wake recognition is English-only. Command recognition uses OS speech service and may require internet. iOS and lock-screen/background wake are unsupported; no microphone foreground service is included.
- [ ] Execute all nine physical items under “Physical hands-free checklist” in `../mobile-app/README.md`; separately test the Gemini and MySQL dependencies needed for visual answers and saved memories.

Build, install, local inference test, model checksums, supported workflow and platform limits are documented in `../mobile-app/README.md` and `../mobile-app/android/app/src/main/assets/oraya-kws-en/MODEL_INFO.md`. The arm64 test build command is `Set-Location 'C:\Users\Marven\OneDrive\Desktop\Oraya\Oraya\mobile-app\android'; .\gradlew.bat :app:assembleRelease -PreactNativeArchitectures=arm64-v8a`.


## Wake-word reliability diagnostic update — 29 November 2026

- [x] Added Android Logcat diagnostics for active state, permission result, sample rate/PCM/channel/frame/buffer metadata, aggregate timing, detection and errors; no raw audio or transcript is logged.
- [x] Added source regression checks and `../mobile-app/WAKE_WORD_DEVICE_TRIAL.md` for 20 actual-user utterances and unrelated-speech/noise false-activation measurements.
- [x] Rebuilt and installed arm64 release APK on Samsung A23. 49/49 mobile tests and TypeScript passed; Expo lint has one hook-dependency warning.
- [ ] No human utterance trial was possible during this build session. First-attempt recall and false activation rate remain **NOT MEASURED**. Do not claim reliability is fixed or alter the threshold until the documented trial is performed.


## Voice-first Home interaction — 29 November 2026

- [x] Move a large accessible explicit push-to-talk action to the top of Home, with spoken status, Repeat and Stop immediately available.
- [x] The push-to-talk flow requests permission from an explicit tap and starts one bounded session; its microphone is closed outside that session. Optional Android foreground-only wake listening was added later; see the hands-free section below.
- [x] Add English/French deterministic start/stop Environmental Awareness, recall and natural question routing while retaining existing local OCR, Gemini, memory, and manual controls.
- [x] Add synthetic parser/source regressions. Six mobile suites passed, 36/36; TypeScript check passed.
- [ ] Physical Android microphone/recognizer/TTS and TalkBack, iPhone microphone/recognizer/TTS and VoiceOver, network-independent command behavior, screen-reader overlap, and independent Stream-Remember-Ask-Answer workflow remain NOT TESTED by this change.
- [ ] Android awareness physically has model-load evidence only; actual Samsung object detections, notifications, and speech still require a new attached-device run.
- [x] Expo Android bundle export and local release APK build passed; lint clean. APK build is not equivalent to physical voice/accessibility verification.

## Automatic foreground hands-free mode — 30 November 2026

- [x] Android app launch starts local wake detection automatically after microphone permission; the Android OS prompt is requested on first use.
- [x] Local wake listening remains active while navigating Oraya tabs, with a header Pause/Resume control in English and French.
- [x] Default duration is until the user pauses; optional timed shutdown remains in Settings. Push-to-talk remains available as fallback; iOS wake detection remains unsupported.
- [x] Screen/background transition stops detector; return resumes automatically only if the user did not explicitly pause. No locked/background listening is claimed.
- [x] Native mic handoff awaits `AudioRecord` worker release. TTS, screen-reader announcements, errors, camera guidance and environmental announcements pause detector first. Recoverable errors retry with bounded backoff.
- [x] `node --test tests/*.test.cjs`: 69/69; `npx tsc --noEmit`: pass; `npm run lint`: zero errors and zero warnings; `:app:compileDebugKotlin`: pass.
- [ ] APK rebuild/install intentionally not done. Physical Samsung startup consent, wake → question → spoken answer → automatic rearm, TalkBack, pause, and background recovery remain NOT TESTED.

## Reliable voice state machine — 30 November 2026

- [x] Explicit lifecycle states: initializing, wake waiting, wake detected, command listening, command processing, response speaking, and recoverable error (plus paused/error terminal states).
- [x] Single microphone lease prevents wake detection and speech recognition from opening simultaneously. Wake detector release is awaited before command recognition; recognizer release is confirmed by its terminal `end` event before processing/speech starts.
- [x] Final transcripts only are processed; duplicate finals are ignored. Timeout, errors, cancellation, pause/background and late callbacks are guarded against duplicate sessions.
- [x] Android API 29+ `AudioRecordingCallback` detects OS-silenced wake capture, reports an error without audio data, releases the recorder, and enters bounded retry/recovery.
- [x] Environmental Awareness speech defers during wake handoff, command capture, processing and response speech.
- [x] Automated tests: complete wake → command → process → speak → wake cycle, exclusive ownership, stale events, cancellation, interruption, permission/foreground gates, Environmental Awareness defer and recovery. Full suite: **75/75 passed**; TypeScript and Expo lint passed; Android `:app:compileDebugKotlin` passed.
- [ ] No APK was assembled or installed. No physical Samsung, TalkBack, or VoiceOver verification was performed. Verify full question/answer/rearm, rapid commands, TTS interruption, actual OS mic-silencing/permission revocation, and Environmental Awareness coexistence on-device before treating the lifecycle as physically validated.
- [ ] Device wake listening remains foreground-only. Screen-locked/background listening remains unsupported.



## Accessible voice feedback and diagnostics — 30 November 2026

- [x] Existing automatic foreground wake startup remains enabled after microphone permission; explicit push-to-talk and accessible pause/resume remain available.
- [x] On wake: wait for local detector release, play confirmation tone, speak a brief ready prompt in the selected English/French voice (or use TalkBack/VoiceOver announcement), and only then open command recognition. Interrupting the prompt prevents recognition from starting.
- [x] Wake-ready status is announced on explicit monitoring start/resume only. Automatic rearm does not repeatedly announce “waiting for wake word.”
- [x] Empty or unclear commands ask the user to repeat; recognition/provider/permission errors provide spoken recovery guidance. English and French text-to-speech and recognition locale selection remain separate and explicit.
- [x] Added optional Voice Diagnostics inside Settings: state/owner, current locale, wake and recognition events, recognition errors, and aggregate wake-microphone RMS/peak. Diagnostics are off by default. Transcript text requires a separate test-session opt-in and is held in memory only; disabling diagnostics clears the displayed data. No audio is saved.
- [x] Automated full suite: **80/80 passed**; TypeScript passed; Expo lint passed with no warnings; Android `:app:compileDebugKotlin` passed.
- [ ] APK rebuild/install intentionally not performed. Physical TalkBack/VoiceOver behavior, wake prompt audibility, mic levels, complete second-question cycle and Samsung permission/recovery behavior remain unverified.

## Final verification — Android release APK (30 November 2026)

- Final automated checks: mobile Node tests **80/80 passed**, TypeScript **passed**, Expo lint **passed (0 warnings)**.
- Native release build: `:app:assembleRelease -PreactNativeArchitectures=arm64-v8a` — **BUILD SUCCESSFUL**.
- APK: `mobile-app/android/app/build/outputs/apk/release/app-release.apk` (`com.oraya.mobile`, version 1.0.1 / versionCode 2, arm64-v8a). SHA-256: `E8369C941AA11815A034B88B00C35AAA3AA0E94F6F9DD6E612F9CC7CC2885DDE`.
- Signing: local debug keystore; matches the prior project APK certificate (`fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c`). It updates in place only if the phone's existing app has that certificate. No Galaxy A35 was connected, so its installed signature and physical operation remain unverified.
- Synthetic wake inference is not physical validation. No 90% wake or recognition target, false activation rate, full-cycle behavior, TalkBack success, Gemini/MySQL integration, or safety claim is asserted.
- Transfer/install without USB or ADB, plus the requested A35 Tests A–E, are documented in `mobile-app/A35_FINAL_TEST_CHECKLIST.md`. Use Quick Share or Drive. If Android reports a signature mismatch, stop rather than uninstalling and risking saved app data.
- Remaining physical work: execute and record all checklist trials on the unlocked, foreground Galaxy A35. Gemini requires configured internet/backend/API access; memory requires backend/MySQL. Screen-locked/background wake is unsupported. Oraya is not a validated navigation/obstacle-avoidance safety system.
