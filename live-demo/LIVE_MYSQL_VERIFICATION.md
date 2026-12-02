# Live MySQL memory/semantic verification — private preflight

> Latest checkpoint: all 20 restored records matched. A narrowly proven frames
> SHOW CREATE charset-spelling false positive was fixed. An explicit, backup-gated
> migration phase is now prepared but NOT executed. Use the latest command below;
> commands without --apply-reviewed-migrations remain preflight-only.

Checkpoint: 26 November 2026. Current stage is PREPARATION ONLY; the actual schema,
backup, restore and live integration outcomes are unknown until private local execution.
No password was read by Codex; no real database connection, migration or data test
was performed in this checkpoint. No existing environment/server was changed.

## Local prerequisites actually checked
- MySQL80 service is running. Installed mysql.exe / mysqldump.exe are 8.0.44 Win64.
  The authenticated SERVER version is still unknown; do not infer it from client versions.
- .venv has mysql-connector-python 26.10.0; pure Connector supports cmd_query_iter.
- Migrations 002–004 and the memory/semantic authorization/retention code were read.
- Nine pure identifier/metadata/file-integrity tests passed. No database doubles
  were used. These tests do NOT prove a real backup, restore, SQL privilege or live behavior.
- The backup directory is E:/Oraya/private-backups/mysql/<UTC timestamp>_<UUID>/,
  outside live-demo and the server's explicit static allowlist. Never share/serve it.

## Exact next local action
Avoid imports/captures/schema changes while the backup runs. Leave unrelated server
processes untouched. Do not start the normal --enable-live-memory server for this
preflight: it starts broad retention maintenance, which is deliberately NOT used here.

In your own VS Code PowerShell terminal:
```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\prepare_live_mysql.py' --user root --restore-check
```
Use your actual MySQL administrator username instead of root if different. The helper
asks privately for the MYSQL password (NOT your Gemini API key). mysqldump then asks
privately for the same MySQL password a second time. Never put either password in
chat, arguments, .env, temporary option files or screenshots. No password is sent
through an environment variable. Native dump options use a minimal child environment
and a deliberately absent MYSQL_TEST_LOGIN_FILE; personal option/login files are not
used. Configuration is process-local; no login path or system setting is modified.

Share ONLY preflight_report.json from the printed directory. Do not upload/paste
oraya.sql: it contains private application records. Never send a password or an
unredacted terminal containing one. The JSON has schema/constraints, row counts and
cryptographic fingerprints, never row values/OCR/image bytes/cookie credentials.

## What the helper does
1. Authenticates only after a real local private getpass prompt. No noninteractive
   fallback, credential discovery, blank-password attempt or automatic retry.
2. Reads actual table/column/charset/index/check/FK metadata, engine/server version
   and migration file hashes. Determines pending/present/partial indicators; PRESENT
   means inspect the actual shape, not an assumed migration-ledger guarantee.
3. Takes consistent read-only row-count/content fingerprints (no raw values printed).
   Refuses a single-transaction backup claim if non-InnoDB base tables are present.
4. Runs mysqldump with --result-file (avoids Windows PowerShell UTF-16 redirection),
   --single-transaction, --quick, routines/events/triggers, hex blobs, utf8mb4,
   GTID-purged off and no-tablespaces. No schema or data changes on source. The
   unpredictable fresh backup path is checked before use; existing backups are preserved.
5. Checks dump exit success, nonempty UTF-8 file, completion marker, expected base
   table definitions, INSERT coverage for nonempty tables, SHA-256 and source stability.
   A partial dump remains unverified and is never overwritten/deleted automatically.
6. If --restore-check is supplied, attempts a NEW oraya_restore_verify_<random UUID>
   database. Only table-only InnoDB databases without programmable objects, views or
   cross-database FKs are restored automatically. Database-selection directives,
   external tablespace/directory options and oversized (>64 MiB) inputs stop this
   bounded restore. Permission or SQL failure is recorded; no grants are added.
7. Restores only into that new sandbox using the authenticated pure connector,
   compares every base-table row count/content fingerprint and logical DDL, and
   drops only this invocation's new sandbox if its object inventory is exactly owned.
   Unexpected objects/cleanup failure are retained and reported with the sandbox name.
   Source fingerprints are checked again. Allocation counters are not the logical
   row/DDL fingerprint; record values are compared. Source changes stop progression.

A backup hash/completion marker alone is NOT a recovery test. If restore is skipped,
denied or mismatched, recovery is explicitly UNVERIFIED. The helper retains the dump
and report. Without --apply-reviewed-migrations, it never applies 002/003/004. It never grants privileges or launches model/application
servers or runs memory cleanup. Database backup covers DB records only; referenced
media files are separate and not copied by this helper.

The restore clone contains copied real references. NEVER start application/retention
cleanup against that clone: it could reference original managed images. The helper
only compares SQL records and deletes its own clone DATABASE; it never touches media.
Application integration must use a separate CLEAN database/managed root or exact
inventoried test sessions, not a restored production data copy.

## Reviewed migrations and next schema checkpoint
- 002 creates only live_sessions/live_observations and their indexes/checks/FK.
  Do not rerun if either table already exists. Partial state requires review.
- 003 adds/bounds expires_at_utc and its index. Its UPDATE changes legacy expiry
  metadata. If 003 is pending and existing sessions are present, preserve-existing-
  records policy requires a concrete review; the preflight marks this STOP rather
  than silently backfilling. It does not delete observations/files itself.
- 004 creates model registry/derived vectors only, with composite ownership links,
  dimension checks and ON DELETE CASCADE from observations. It does not overwrite
  still images/video records. Existing/partial tables require actual shape review.
- MySQL DDL implicitly commits. There is NO promised transactional undo for schema
  steps; review pending DDL against the verified backup/restore before application.
- No application grants have been checked/applied. Later grants must be table-scoped
  to the actual Oraya account and necessary SELECT/INSERT/UPDATE/DELETE operations;
  embedding registry needs SELECT/INSERT and vector rows SELECT/INSERT/DELETE.
  No global privileges, unrelated account changes or broad GRANT ALL are planned.

Official references reviewed:
[MySQL dump options](https://dev.mysql.com/doc/refman/8.0/en/mysqldump.html),
[implicit commits](https://dev.mysql.com/doc/refman/8.0/en/implicit-commit.html),
[environment/login-file controls](https://dev.mysql.com/doc/refman/8.0/en/environment-variables.html),
[Connector multi-statement iterator](https://dev.mysql.com/doc/connector-python/en/connector-python-api-mysqlconnection-cmd-query-iter.html).

## Subsequent LIVE integration inventory — all still pending
After actual schema/backup results are reviewed, apply only truly pending compatible
migrations. Use real MySQL, real cached OCR/embeddings, and a clean test-owned managed
root. Do not start MemoryManager.start_maintenance against existing production data.
Before writes, persist a UUID manifest of test scopes/owners/observation/model IDs and
owned files. Fingerprint all unrelated rows before and after; only test-owned changes
are permitted. Keep applied migrations, remove only inventoried test artifacts.

| Live check | Status |
| --- | --- |
| Consent off/no image or record saved | PENDING |
| Nonempty/empty OCR, identical imagery at different times, idempotent retry | PENDING |
| Reload/restart recovery, consent still off, old-binding rejection | PENDING |
| Literal keyword and inclusive from/to boundaries | PENDING |
| Real embedding index/coverage/ranking and unrelated-neighbor warning | PENDING |
| Version separation and failed-index retry | PENDING |
| Cross-owner and unauthorized viewer metadata/image isolation | PENDING |
| Scoped clear/expiry, vectors/files removal and save/clear races | PENDING |
| Storage/closed dedicated connection failures with manual OCR still working | PENDING |
| Exact test artifact cleanup and unrelated-record fingerprint comparison | PENDING |

Expiry may modify only the generated test session. Do not age real sessions or call
unscoped cleanup against them. Database failure tests must affect only a test-owned
connection/schema/path, never stop MySQL or break an existing user's account/storage.
No score threshold is added. Irrelevant nearest neighbors remain irrelevant, not
answers. Current history playback returns verbatim authorized OCR; generated answers
from retrieved history are NOT implemented. That future feature needs separately
selected evidence/consent and a separate end-to-end test, not the current-image
Gemini smoke test or this database milestone.

## Files/checkpoint and cleanup
New: prepare_live_mysql.py, test_mysql_preflight.py and this guide. Updated completion
checklist only; production runtime/migrations/credentials/certificates/Gemini unchanged.
Pure validation fixtures were temporary and cleaned up. No live test sessions/images,
restore database or actual backup was created by Codex. After you run the command,
the report inventories the retained backup/report and any sandbox cleanup issue.
No actual live migration/integration outcome may be marked passed from preparation.

## Actual backup checkpoint — source report supplied by user
The user ran the private helper against MySQL SERVER 8.0.44. Source schema contains
frames (3 rows), video_frame_observations (13), video_processing_runs (2) and
video_sources (2); all InnoDB. No live tables exist: 002 pending, 003 follows 002,
004 pending. Thus no legacy live-session backfill target currently exists. No
migration is authorized to proceed past the recovery gate yet.

Retained backup: E:/Oraya/private-backups/mysql/20261126T141502_892542Z_baa73b55/oraya.sql
67,230 bytes; SHA-256 c524777759621ccebc394c88a01d314236ed94d1ebaa49d60404fc35c0f5d1cd.
Exit/completion/table/INSERT/hash checks passed. The user's report says source
fingerprints stayed unchanged and the restore sandbox was cleaned. Recovery is
NOT verified: the original comparison returned a mismatch but did not retain which
component differed. Do not assume it was just formatting or data corruption.
Codex independently checked the saved file hash and that its four CREATE definitions
match the saved source DDL hashes; no rows or credentials were printed. That does
not prove restored row equality.

The helper now records per-table presence/count/content/DDL comparisons, restored
hashes/schema, and differing COLUMN fingerprints/Python types if needed. No record
values/OCR/passwords are included and no strict comparison was removed or relaxed.
Fifteen pure file/metadata tests passed, including mismatch diagnostics and rejecting
corrupt/out-of-root existing backups. No DB doubles or further DB connections were
used for that code check.

Use the EXISTING backup for one diagnostic restore, without another dump:
```powershell
$backup = 'E:\Oraya\private-backups\mysql\20261126T141502_892542Z_baa73b55\oraya.sql'
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\prepare_live_mysql.py' --user root --restore-check --verify-existing-backup $backup
```
It asks for the MySQL password once, validates the original backup/report hash and
current source baseline before restoring, and only creates/removes a fresh owned
sandbox. New diagnostics go into a NEW timestamped preflight_report.json; the
original report/dump are preserved. Share only the new JSON. If current source no
longer matches the saved baseline it stops for review/new-backup planning. No
migration, live test, retention cleanup or app privilege grant occurs in this step.


## Confirmed restore-comparison cause and next schema checkpoint
The second REAL report (private-backups/mysql/20261126T142145_251059Z_f4357ecd/)
verified all four row counts and content fingerprints: 3 frames + 13 video observations
+ 2 runs + 2 sources = 20 records. No column values differed; original source stayed
unchanged and the restore sandbox was cleaned. Three video-table DDL hashes matched.
Only the frames DDL text hash differed.

Confirmed cause: restored image_path/ocr_text/ocr_language definitions explicitly
include CHARACTER SET utf8mb4 before COLLATE utf8mb4_unicode_ci. The original
SHOW CREATE spells only that COLLATE clause. Starting from the backed-up source
DDL and inserting exactly those three clauses reproduces the reported restored
hash 40eddeaea29c1498ce7c5d8d184a46ca14a9e2b1ff0a4cf43d461e48892b9930 EXACTLY.
[MySQL documents that COLLATE without CHARACTER SET implies its associated charset](https://dev.mysql.com/doc/refman/8.0/en/charset-column.html).
This is a proven equivalent spelling, not permission to ignore schema changes.

logical_definition now normalizes ONLY that redundant clause on the three named
legacy frames columns, retaining their collation, types, nullability, defaults,
indexes and checks. Other tables/charsets/collations are not relaxed. Source rows,
backup bytes and original reports were not edited. Eighteen pure preflight tests
and six reviewed migration-plan/file tests passed; no DB doubles or SQL calls were
made during these regressions. Live verification of the corrected comparator is
still gated in the next command; no migrations have been applied by Codex.

Use one private prompt to recheck the restore and then apply already-authorized
pending DDL ONLY IF recovery/source checks succeed:
```powershell
$backup = 'E:\Oraya\private-backups\mysql\20261126T141502_892542Z_baa73b55\oraya.sql'
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\prepare_live_mysql.py' --user root --restore-check --verify-existing-backup $backup --apply-reviewed-migrations
```
The file is reused (no second dump), a fresh restore sandbox is checked/cleaned,
and the source baseline must still match. Then the reviewed migration files must
match the SHA-256 values captured in the original real backup report. Only pending
002, 003 and 004 execute, with each successfully committed statement inventoried.
Partial schemas or an existing-session backfill STOP. The 003 backfill must see an
empty table under a short table write lock; no existing-session records are updated.
No released SQL file is rewritten. DDL implicitly commits and a failure can leave
partial schema progress: inspect committed_steps, never blindly rerun or drop tables.

New live_mysql_migrations.py verifies actual new columns, engine/collations,
primary/unique/search indexes, enforced CHECK names, foreign-key mappings/cascades
and same-database references. It fingerprints the original four tables again to
confirm preservation. No grants, account changes, retention maintenance, server,
OCR/embedding inference, generated answers or application-test observations are
performed by this schema-only step. Application privileges/live tests stay pending.
A later test phase will use an isolated clean repository/managed files, never broad
cleanup of pre-existing records. Schema migrations remain applied after that test.

Share the new preflight_report.json only. A successful stage reports
backup_restore_and_schema_verified. Any failure reports migration_blocked with
statement progress; do not manually delete tables or rerun migrations to bypass it.
Files changed: prepare_live_mysql.py, test_mysql_preflight.py, this guide/checklist;
new live_mysql_migrations.py and test_live_mysql_migrations.py. Historical answer
generation remains unimplemented; existing historical evidence is verbatim OCR.


## Current action: post-migration baseline (26 November 2026)
The successful 14:34 report verified restore, schema and preservation and applied
002–004. The 14:38 repeat correctly refused to reuse the old four-table baseline
against the now eight-table source; its original-table fingerprints still match,
and all four new tables are empty. Do not run the migration command above again.

Run this in your own interactive VS Code PowerShell terminal:
```powershell
Set-Location 'E:\Oraya'
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\prepare_live_mysql.py' --host 127.0.0.1 --port 3306 --user root --database oraya --restore-check
```
Enter the MySQL password privately when prompted, then again at mysqldump's local
password prompt. Never paste it in chat. This creates a new timestamped private
backup of the current eight-table schema and checks restoration only in a fresh
owned sandbox. It does not apply migrations, run application tests, start a server,
or run retention cleanup. It compares source fingerprints before/after; if known
writers change records during the check, it stops rather than ignoring differences.
No prior backup or private key is overwritten.

Return only the resulting preflight_report.json or sanitized JSON report; never
send the .sql dump, password, environment dump or recovery/pairing credentials.
Expected success is backup_and_restore_verified with restore.verified=true,
restore.cleaned=true and source_unchanged_after_check=true. This is a backup
checkpoint, NOT proof of consent, storage, search, embedding or isolation behavior.
Those real-MySQL integration checks and test-artifact cleanup remain pending.


## Real application test phase — prepared 26 November 2026
The post-migration report at private-backups/mysql/
20261126T145847_509383Z_ee23c7c4/preflight_report.json PASSED:
backup_and_restore_verified, all eight tables/counts/content/logical DDL match,
restore sandbox cleaned, source unchanged. Backup: 73,409 bytes; SHA-256
2297c608bb09a97c1567b2cdaabb22d7fcdd3cb9e0050b4f21016eff404d7361.
Migrations 002–004 already exist; do not reapply them.

The existing prepare_live_mysql.py now has --live-tests and --plan modes. Its
live_mysql_application.py module is the application phase, not another launcher
or a substitute memory implementation. It reuses MySQLMemoryStore, MemoryManager,
SemanticService, DashboardAccess, OCRService and the cached embedding worker.
No database doubles are imported or used in that phase.

Run ONE command in your own interactive PowerShell terminal:
```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\prepare_live_mysql.py' --live-tests --user root --database oraya --preflight-report 'E:\Oraya\private-backups\mysql\20261126T145847_509383Z_ee23c7c4\preflight_report.json'
```
Enter the MySQL administrator password only at its masked prompt. The process keeps
it in RAM for its two local SQL connections; no password file/environment/CLI value
is created. Never share a password, recovery cookie, pairing token or SQL backup.
No additional backup/restore/migration flags may be combined with --live-tests.

Before writes it checks the managed backup hash, successful restore/cleanup,
actual live schema shape, and current full-source fingerprints against that report.
It creates a fresh UUID-named oraya_live_test_* schema, copying only the four
verified live table definitions; it does NOT execute migration files again.
All test record writes/faults/deletions occur in that schema. The source oraya
schema is read-only to this test flow. Existing servers are neither started nor
stopped; concurrent changes to the source cause a preservation failure.

Checks run sequentially and stop on the first failure:
1. Actual schema/source gate and an empty isolated real-MySQL repository.
2. Cached CPU OCR on public synthetic ROOM 204, blank, and lift-notice fixtures.
3. Consent off; enabled saves; successful empty OCR; repeated images at different
   times; same-ticket retry without an extra observation.
4. Rejoin/recreate the manager and SQL connection, recover the owner with consent OFF.
5. Literal keyword search, exact inclusive time boundary, and cross-owner denial.
6. Real cached embeddings: bounded batches, failed-index retry, complete coverage,
   French lift paraphrase, owner/time restriction and idempotent indexing.
   A changed model-metadata version must not reuse the real model's vectors.
   That metadata probe is not evaluation of a second trained model. Unrelated
   query neighbors are reported as irrelevant candidates, never answers.
7. Production DashboardAccess checks: no approval, wrong owner's credential,
   approved history/thumbnail, foreign image denial, revocation, reconnect.
8. A real InnoDB row lock blocks save; Clear invalidates it before lock release;
   stale work cannot commit and the other test owner's evidence survives.
9. Expire ONLY a newly created test owner; actual reads/index reads deny it;
   scoped clearing deletes its observations, vectors and image files.
10. A temporary INSERT-rejecting SQL trigger produces a real storage failure:
    row/file compensation, independent real manual OCR, then successful save retry.

Fault triggers exist only in the fresh test schema and are removed in finally
blocks. They do not stop MySQL or change accounts/grants. Root/administrator CREATE,
DROP and TRIGGER permissions and visibility of the test SQL lock wait are required.
Application-account least-privilege verification remains separate; these checks
use the privately supplied administrator, not the production application account.
Signaling lease time is controlled in-process to prevent model startup from
expiring test participants; MySQL transactions, UTC timestamps, retention checks,
files and model inference are real. No HTTP browser session, real phone or TalkBack
is exercised here. This does not verify web-layer headers/cookies end to end.

Every planned test session/observation/file and real model identity is inventoried
before its writes; generated vectors are inventoried after indexing. The report
also records remaining vectors before cleanup. A fresh run directory under
private-backups/mysql-live-tests contains the atomic live_application_report.json.
No images or OCR outside the public synthetic fixtures are printed in that report.
On completion/failure, only an invocation-created database with inventoried rows
and known schema objects may be dropped. Managed images must match both their
owned path and expected hash. If DB removal is not confirmed, remaining images
are retained with it and cleanup is explicitly unverified. No broad retention
maintenance or deletion of existing sessions runs. Full source fingerprints are
compared again; reports/backups remain as evidence.

Share only live_application_report.json. Expected success is status=passed,
cleanup.verified=true, test_database_removed=true, managed_files_removed=true,
source_unchanged=true. Otherwise return its sanitized failure/inventory; do not
manually delete or blindly rerun to hide a failure. All actual live application
results remain PENDING until this private command has run and its report is reviewed.

Preparation actually performed: --live-tests --plan accepted this real saved
backup/report without any SQL connection; 22 pure preflight/gate tests passed
(no database doubles). The actual cached RapidOCR engine returned ROOM 204 (1.962s),
blank empty OCR (1.586s), and exactly 'The lift is out of order.\nPlease use the stairs.'
(1.078s). These are inference times on synthetic fixtures, not phone/network timings
or live database results. No Gemini call, package/certificate/Git change occurred.


## Resolve the retained 15:14 application run — do not reapply migrations
Original report/inventory remain unchanged at
private-backups/mysql-live-tests/20261126T151433_9465794e/live_application_report.json.
Seven real checks passed. The race could not observe a lock wait; early exception
skipped joins outside finally, so cleanup retained artifacts. This is a confirmed
harness shutdown defect, not proof of an application save/clear defect. The original
lock-observation failure's exact SQL cause remains unverified pending authenticated
inspection; do not claim it fixed by a passing Python double.

The race now uses separate blocker/application/observer connections, an explicitly
locked test session row, observer data_lock_waits joined to both connection IDs,
worker-start and clear-state synchronization and finite deadlines. Every failure
rolls back/releases the blocker, joins owned threads and closes the observer inside
finally. Two pure real-thread/callback shutdown tests cover release/close failures.
They are not MySQL race proof. No arbitrary sleep or relaxed race assertion is used.

One private command inspects the old run, recovers only stopped inventoried artifacts,
then exercises fresh isolated real MySQL/cached-model checks (including historical
answer contract with mocked provider). No new backup or migration run is needed:
```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\prepare_live_mysql.py' --live-tests --user root --database oraya --preflight-report 'E:\Oraya\private-backups\mysql\20261126T145847_509383Z_ee23c7c4\preflight_report.json' --recover-test-report 'E:\Oraya\private-backups\mysql-live-tests\20261126T151433_9465794e\live_application_report.json'
```
Only a private local MySQL password prompt. The recovery precheck reports test-schema
session IDs/commands and transaction/lock counts, never SQL text or credentials.
Any remaining session/transaction/lock stops cleanup; no SQL session/process is killed.
Owned rows/models/vectors/schema objects and managed image path+hash must match the
original inventory. Unknown items are retained. The original report/backup is NEVER
rewritten. Recovery outcome is recorded in a NEW report, then fresh test data are used.
Current source fingerprints must match the post-migration baseline (including all
20 original records), and are rechecked after recovery and final cleanup.

Expected final status=passed, prior_run_cleanup.cleanup.verified=true,
cleanup.verified=true, source_unchanged=true, test_database_removed=true and
managed_files_removed=true. Real SQL race/expiry/failure recovery remain PENDING
until that report is returned. If safe shutdown fails, artifacts are retained with
an explicit failure; do not manually delete or rerun until one happens to pass.
History provider is explicitly mocked in this real-DB phase; no Gemini key/call.
The existing production application account and browser end-to-end MySQL remain
separate from these real component tests under privately supplied root credentials.

The recovery command also rechecks relevant local Python test/model worker IDs, excluding its own process ancestry. Other/ambiguous workers stop deletion without termination; command lines/environment are never included in reports. Process inspection failure blocks cleanup. See CODING_HANDOFF.md for actual pending results.
