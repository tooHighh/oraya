
## Cross-platform browser/PWA compatibility — 28 November 2026

The existing browser phone page now supports an installable PWA on paired links. It serves a token-validated, `no-store` manifest whose installed start URL preserves the current pairing code, 180/192/512 px icons, Android Chrome install prompt, and iPhone Safari Add to Home Screen guidance. A static-only service worker caches the generic phone shell and allowlisted CSS/JS/icons; `/api/*`, POSTs, dynamic manifest/pairing URL and all private responses are bypassed. The installed shortcut metadata itself contains the pairing link; it is not in the service-worker cache. Device locking and private handling remain necessary.

Added offline status and explicit scope: cached UI may reopen offline, but this browser app's OCR and saved-history functions need the laptop server; Gemini needs internet; microphone recognition may use an online browser service. Missing browser speech recognition disables Ask by voice but preserves typed questions. Speech synthesis needs an installed browser/system voice. HTTPS with a trusted local CA is required for camera, microphone and service-worker APIs. Safari and Samsung physical compatibility, TalkBack/VoiceOver and actual installation remain untested.

Changed: `phone.html`, `app.js`, `style.css`, `translations.js`, `service-worker.js`, `server.py`, `icons/oraya-{180,192,512}.png`, `test_pwa_browser.cjs`, plus `README.md`, `PHYSICAL_TEST_PLAN.md`, and `PHYSICAL_TEST_RESULTS.md`. Local HTTPS Edge PWA test passed (offline shell, cache privacy allowlist, token validation, icons, missing recognition fallback and viewport fit). Python full suite, TypeScript and browser speech regression results are reported in the final verification. Run with `$env:ORAYA_PLAYWRIGHT_PACKAGE=(Resolve-Path '..\tmp\oraya-test-playwright\node_modules\playwright').Path; node test_pwa_browser.cjs` from `live-demo`. The test uses a synthetic token and ignores its test certificate; it is not an Android/iOS installation test.

For installed shortcuts, launch with a stable, private `--room` value. If the room token changes on restart, reopen the new pairing URL and update/reinstall the shortcut. See README and the cross-platform physical test procedure.
## Failure recovery and resource bounds — 28 November 2026

The Expo client has bounded request deadlines (12 seconds for JSON calls, 30 seconds for image endpoints), aborts all pending calls on background/inactive state, stops speech/voice, and unmounts the camera outside the active Home screen. Camera capture has a 10-second deadline; local OCR a 20-second deadline. One-shot uploads are resized to 1600 px maximum side/0.78 JPEG. Captures stay local and OCR remains usable if network, backend, MySQL or Gemini fails. No automatic retries are performed for captures, writes or Gemini requests; user-initiated retry avoids duplicate operations and unintended quota spend. Aborting the phone connection cannot recall a Gemini request already transmitted; the server-side provider deadline still applies and the request may consume quota. Repeated in-flight actions remain guarded. Unauthorized/stale phone sessions are invalidated and require Settings reconnect after server restart.

Added `mobile-app/failureRecovery.cjs` and `tests/failureRecovery.test.cjs`; localized feedback covers internet/server, Gemini quota/timeout, database, semantic fallback, cancellation and expired sessions. Microphone denial has direct Settings recovery. Python MySQL storage failures now identify `database_unavailable` while preserving local OCR. Existing sanitized server handling does not log prompts, OCR, images or credentials; no new content logging was added.

Verification: Python full suite passed 311 tests (8 skipped). Mobile recovery tests 3/3, voice 5/5, accessibility 4/4, phone modes 4/4, camera quality 5/5; TypeScript passed. Lint passed with the existing installed Node 20.17 warning (Expo SDK 58 asks for >=22.13). These are unit/source tests, not physical failure injection. Real offline/locked-phone behavior, native permission dialogs, real network loss, MySQL disconnect/recovery and Gemini quota/timeout behavior remain NOT TESTED.
## Evidence-grounded visual assistant — 28 November 2026

Extended the existing authorized one-shot Gemini visual question path with same-capture local OCR evidence and structured visual observations. The phone can explicitly save the selected image's scene description and bounded object/location/evidence facts into its already owner-scoped session observation, then retrieve them through the existing local semantic index. Historical generation receives only the selected saved OCR/visual evidence, timestamps and source identity; generated answers remain citation/evidence checked. English/French natural-history prompts route to saved-history search, while current-camera questions remain current-only. No image stream or user query is stored or continuously sent to Gemini.

Added backward-compatible migration `005_visual_observation_fields.sql` and OCR-only repository fallback when it has not been applied. Saving requires the existing session memory setting and owner authorization. Identical retries are idempotent; changing already saved visual facts conflicts. The existing 24-hour expiry and whole-session clear remove observations; migration 004's foreign key cascade removes derived semantic vectors. There is no per-observation deletion UI yet. Migration 005 is reviewed and checksummed but **not applied**; live MySQL behavior and real Gemini inference remain unverified.

Modified visual/memory/semantic/API code in `visual_memory.py`, `live_memory.py`, `server.py`, `visual_answering.py`, `openai_visual.py`, `gemini_visual.py`, `history_answering.py`, `semantic_repository.py`, `semantic_service.py`, `intents.js`, `history_answers.js`, mobile `App.tsx`, migration review code, associated Python/JS tests, and the docs listed here. Python `unittest discover -p 'test_*.py'` passed 311 tests (8 skipped). Browser intent suite passed 3/3; consented OCR endpoint, history evidence, semantic, visual browser suites passed as recorded in the run. Mobile camera/accessibility/voice/phone-mode suites passed 5/5, 4/4, 5/5 and 4/4; TypeScript/lint passed with the Node 20.17 vs Expo SDK 58 >=22.13 warning. Synthetic/fixed-vector and mocked-provider checks are not real model/inference tests. No physical device, live SQL, or real Gemini test was performed.

Manual database intervention: back up the database and review the additive SQL. From the repository root, an authorized operator can apply it with `mysql --host=<host> --port=3306 --user=<operator> --password --database=oraya --default-character-set=utf8mb4 < migrations/005_visual_observation_fields.sql` (enter the password only at the interactive prompt). Confirm the new nullable columns and check constraint before enabling visual memory in production. No destructive operation is included in this migration.
# Oraya coding and integration handoff

## Samsung local backend connection — 29 November 2026

The phone's prior “Not connected. On-device OCR and speech still work.” status
was expected: Expo/USB does not start or pair the separate Python backend. The
current laptop Wi-Fi address is `192.168.1.102`; the phone routes to it over
Wi-Fi. A new local-only TLS certificate was generated under
`%LOCALAPPDATA%\Oraya\certs-192.168.1.102-20261129`, copied to the phone's
Downloads folder, and checked against `/health` using the public CA. The local
server is now listening on port 8443. No viewer, MySQL, Gemini, tunnel, or
public firewall rule was enabled.

Added Expo config plugin `mobile-app/plugins/withAndroidDebugUserCa.js`. It
uses Android Network Security Config `debug-overrides` to trust user-installed
CAs in debug builds while keeping cleartext HTTP disabled and system CA trust
in release. Expo prebuild generated the manifest/resource, and `npx expo
run:android` completed successfully and reopened the app on the Samsung. The
phone has not yet had the public CA installed in Android Settings, and the app
has not yet been connected using the private pairing file. Manual steps are at
the top of `TODAY_SAMSUNG_START.md`. Gemini remains disabled for this server
launch; the obstacle-analysis action cannot return a Gemini answer until the
user separately completes private server configuration and grants app consent.

## One-photo obstacle check — 29 November 2026

Added a labeled Home action and English/French push-to-talk commands: “Check
for obstacles” / “Vérifie s’il y a des obstacles.” The action takes one still,
uses the existing Oraya HTTPS client and Gemini consent flow, asks for only
visible objects that may obstruct walking and their image position, then uses
the existing spoken answer path. Progress is announced accessibly in both
languages. It does not add frame streaming or a local detector. It cannot
estimate distance, cover unseen areas, continuously monitor, or tell a user
where it is clear to walk. The backend currently requires a configured Gemini
provider, internet and explicit consent.

Changed `mobile-app/App.tsx`, `mobile-app/app.json`, `mobile-app/voiceInteraction.cjs`,
`mobile-app/tests/accessibility.test.cjs`,
`mobile-app/tests/voiceInteraction.test.cjs`, `live-demo/test_visual_answering.py`,
`mobile-app/README.md`, `docs/USER_GUIDE.md`,
`docs/ASSIGNMENT_REQUIREMENTS.md`, `docs/KNOWN_LIMITATIONS.md`,
`docs/FINAL_VERIFICATION.md`, `PHYSICAL_TEST_PLAN.md`,
`PHYSICAL_TEST_RESULTS.md`, and this handoff/checklist. All five mobile suites
passed **23/23**; TypeScript and Expo lint passed. Two Python visual-routing
regression tests passed. Expo Metro rebundled the updated phone app. This is automated route/UI
coverage, not a real Gemini inference or physical TalkBack/TTS test. The phone
screen test is still required, using a stationary controlled scene only.

To try it, connect Oraya to the configured backend in Settings, enable the
separate Gemini permission, return Home, and activate **Check for visible
obstacles** (or enable push-to-talk and say **Check for obstacles**). Wait for
the spoken one-photo result. Do not use it while moving or treat silence/no
objects reported as evidence that a path is clear.

## Portable hosted deployment preparation — 28 November 2026

Added an opt-in container deployment preserving the stdlib Python service,
MySQL live-memory schema, RapidOCR worker, local ONNX semantic worker, Gemini,
browser phone page and optional WebRTC dashboard. Caddy terminates HTTPS;
backend and MySQL are not published on host ports, MySQL is on an internal
network, and DB/image/Caddy data volumes persist. Room, DB and Gemini values are
mounted secrets copied to a private in-memory path before the server drops to
UID 10001. Remote browser POSTs require the allowed Host, HTTPS proxy marker,
same-origin check and existing unguessable room bearer token. The existing local
certificate-based CLI remains the default when `--proxy-mode` is omitted.

Added `deploy/`, pinned deployment dependency files, `.dockerignore`, OCR model
artifacts plus `models/ocr/SHA256SUMS`, and proxy-mode/secret-file configuration
in `server.py`, `live_ocr.py`, `ocr_worker.py`, `ocr_engine.py`, and
`gemini_visual.py`. The existing Expo client already accepts any HTTPS hostname
and keeps its pairing token in SecureStore; its Settings copy now describes a
hosted Oraya service as well as local development. See
`deploy/DEPLOYMENT.md` for migration, startup, HTTPS, cost, capacity, privacy,
backup and manual hosted release steps.

Verification on 28 November 2026: the full Python suite passed 317 tests (8
skipped), including local proxy-mode security tests and existing server/OCR
tests (43/43 focused). Real local CPU RapidOCR inference using the
packaged model directory read synthetic `ORAYA TEST 123`; the worker reported
three verified OCR models. Real local semantic ONNX inference using the packaged
model directory returned a normalized 384-dimensional vector. Compose YAML
parsed successfully. This is local Python inference and loopback request testing,
not a container image/runtime, hosted DNS/TLS, live MySQL migration, real Gemini,
remote-network, or physical phone test. Docker/Podman/Nerdctl are unavailable on
this device, so actual image build/start remains pending. No public service,
account, credentials, or database copy was created.

Manual completion: install Docker Engine/Compose on an authorized Linux host,
configure DNS and firewall, create deployment secrets there, review image digests,
initialize a new empty schema with only additive migrations 002–005, start Caddy
and verify a public trusted certificate, enter the HTTPS URL/token in the app,
then verify OCR, consented Gemini, opt-in memory and off-network reconnection.
Multi-user authentication, public TURN/WebRTC relay, device tests, backups and
restore drill still require separate work. This deployment uses a private
single-instance bearer-token model and is not a multi-tenant service.
## Native document camera guidance — 28 November 2026

Added opt-in, bounded automatic document capture to the React Native phone
screen. It reuses the existing on-device OCR blocks and mirrors the browser
frame pipeline's grayscale, Laplacian sharpness, and dHash algorithms, with an
automated sharpness/brightness parity test; a
downsampled local image is decoded for lightweight brightness/clipping checks.
Document assessment checks lighting, blur, recognized text, OCR box size and
frame edges. It gives no left/right direction. Three stable, quality-approved
samples (all five checks, score threshold 0.9) are required; a run is limited to
six samples and a 4.5 second cooldown. Guidance repeats are throttled; cancel,
screen navigation and backgrounding stop sampling. Qualifying captures pass
through the existing scan/OCR/memory flow. General scene description remains a
separate one-shot image/Gemini action. Laptop RapidOCR/WebRTC behavior is
unchanged.

Modified: `mobile-app/App.tsx`, `mobile-app/cameraQuality.cjs`,
`mobile-app/tests/cameraQuality.test.cjs`, `mobile-app/package.json`,
`mobile-app/package-lock.json`, `mobile-app/README.md`, and the camera sections
of this handoff, `COMPLETION_CHECKLIST.md`, and `PHYSICAL_TEST_RESULTS.md`.
`test:camera-quality` passed 5/5; TypeScript and lint passed (lint notes the
installed Node 20.17 is below Expo SDK 58's requested >=22.13); accessibility
tests passed 4/4, voice tests 5/5, phone-mode tests 4/4, Expo Doctor passed
18/18, and Android bundle export succeeded (645 modules, 1.8 MB). Automated
pixel/OCR-box/automatic-capture tests are synthetic. Physical camera,
real phone OCR, TalkBack, VoiceOver, brightness/glare thresholds, battery/heat,
and capture timing remain NOT TESTED. Do not describe the feature as navigation
or obstacle avoidance. Follow `mobile-app/README.md#physical-camera-guidance-test-checklist`.

## Phone first architecture checkpoint — 28 November 2026

### Bilingual native push-to-talk — 28 November 2026

Installed `expo-speech-recognition` 58.0.1 using `npx expo install` (Expo SDK
58 compatible) and added its iOS permission strings/config plugin. The phone
voice toggle is off by default. After a user enables it and grants OS
permissions, each explicit Home push-to-talk action starts one
non-continuous recognition session capped at 15 seconds. It does not save audio
or claim wake-word/background use. A final recognized utterance is routed by
exact English/French command phrases to the existing on-device OCR, Gemini,
TTS, or consented current-session memory code. Unknown phrases are clarified
and never forwarded to Gemini. Stop cancels listening and stops speech; repeat
uses the last answer or OCR result; stop while processing suppresses later
spoken output. Recognition locale follows the selected app language.

Modified: `mobile-app/App.tsx`, `mobile-app/app.json`,
`mobile-app/package.json`, `mobile-app/voiceInteraction.cjs`,
`mobile-app/tests/voiceInteraction.test.cjs`, `mobile-app/README.md`, and this
handoff plus the completion/physical test records. Synthetic voice tests passed
5/5 (English and French routes, unknown phrase, state transitions, explicit
bounded push-to-talk); TypeScript passed; lint passed with no lint warnings;
accessibility source audit passed 4/4; phone mode tests passed 4/4; Expo Doctor
passed 18/18; resolved Expo config contains iOS microphone/speech strings and
Android RECORD_AUDIO; Android JavaScript bundle export passed (618 modules).
Node 20.17 emits the project SDK 58 requirement warning: Node >=22.13 is
required. Recognition errors/silence now use spoken feedback when the screen
reader is off; this output path is source-reviewed but has not been heard on a
physical device.

These are source/parser tests, not real microphone or speech-provider tests.
Physical TalkBack, VoiceOver, permission dialogs, French transcription,
recognition failure handling, TTS/microphone audio routing, privacy indicators,
and the 15-second device timeout remain **NOT TESTED**. Build and install a
custom native development client after adding the recognition module; Expo Go
does not contain it. Follow the push-to-talk checklist in
`mobile-app/README.md#push-to-talk-voice-checks-android-talkback-and-ios-voiceover`.

### Blind and low vision mobile interface — 28 November 2026

Updated the existing Expo screen rather than creating a second feature path.
Home now presents direct actions for Read text, Describe surroundings, Ask a
question, Retrieve memories, Repeat the last answer, and Stop speaking. Home,
Memories and Settings are persistent labeled tabs; language selection is
available from every tab. Camera/OCR, existing Gemini and memory APIs, and Expo
speech remain the underlying functionality.

All Pressables now expose an explicit role and accessible name; text fields have
names and usage hints. TalkBack/VoiceOver receive processing and error
announcements, result focus after OCR/search/answer, focus return after camera
permission and after returning from system settings or the connected browser.
The live camera preview is removed from screen-reader traversal because the
actions do not need visual framing. Camera access has an in-app explanation,
clear system permission text, and a phone Settings recovery action after a
permanent denial. Button double activation is guarded synchronously. English
and French labels/status messages are supplied. Screen-reader mode routes answer
reading through screen-reader focus instead of also starting app speech.

Modified for this checkpoint: `mobile-app/App.tsx`, `mobile-app/app.json`,
`mobile-app/package.json`, `mobile-app/tests/accessibility.test.cjs`, and
`mobile-app/README.md`. Automated checks run: `npx tsc --noEmit` passed;
`npm run lint` passed with no lint errors (Expo prints a Node 20.17 versus 22.13+
engine warning); `npx expo-doctor` passed 18/18; `npm run test:accessibility`
passed 4/4 source-level checks; and `npm run test:phone-modes` passed 4/4.

Physical accessibility is **NOT TESTED**: no TalkBack, VoiceOver, blind or low
vision user, native camera permission dialog, keyboard, dynamic type, or spoken
announcement behavior was exercised on a device. The exact TalkBack and
VoiceOver scripts and PASS/FAIL recording fields are in
`mobile-app/README.md#physical-talkback-and-voiceover-checklist`. Do not treat
static JSX checks as proof of independent operation. In particular, confirm
focus order, localization of OS permission strings, TTS/screen-reader overlap,
gesture activation, and completion without looking at the screen on both OSes.

The Expo React Native application is the independent default experience. The
existing local Python service, MySQL records, OCR, Gemini adapter, semantic
retrieval and browser WebRTC implementation remain in place. Phone use does not
require a laptop viewer. Native local OCR and speech remain available offline;
Gemini and saved/recalled memories use the configured local backend. Saving and
Gemini calls are explicit actions. The laptop browser remains optional.

In the existing browser camera path, camera capture does not start WebRTC. The
phone user must connect a viewer and separately enable **Allow live video**.
Viewer disconnection stops sharing and a reconnect requires fresh consent.
Dashboard history and activity retain their separate approvals. This existing
browser-based WebRTC transport remains the connected-mode implementation; the
React Native client opens the established phone page for live streaming rather
than implementing native WebRTC in the Expo binary.

Files changed for this checkpoint: `mobile-app/App.tsx`,
`mobile-app/orayaClient.ts`, `mobile-app/phoneModes.js`, its type declaration,
mode tests, Expo configuration/dependencies and README; `live-demo/server.py`,
`app.js`, `phone.html`, `translations.js`, browser regression tests and README;
portable Python test runner support in test files. No database schema, records,
cloud hosting, or production credentials were changed. Existing user changes in
the mobile app were retained.

Verification on 28 November: mobile TypeScript, Expo lint and Expo Doctor each
passed; phone mode tests passed 4/4. The live-demo Python suite passed 300 tests
with 8 skipped. Browser evidence: WebRTC uses synthetic Canvas camera tracks and
real isolated HTTPS/RTC signaling; OCR uses cached local RapidOCR only in the
OCR browser suite; Gemini/provider, SQL and speech are doubles in their browser
suites. No real Gemini request, live MySQL operation, or physical-device run was
performed. The dashboard/browser end-to-end suite passed after its fixture was
corrected to explicitly reauthorize video on viewer return and stall the real
synthetic sender track; this confirms the consent/reconnect contract rather
than changing production recovery behavior. The general WebRTC browser suite
also passed phone-first and viewer-first, frame decode/change, Stop/restart,
stall, viewer disconnect/rejoin and permission simulation scenarios.

Additional focused reruns: phone read-text browser passed with real local CPU
RapidOCR and synthetic camera; Gemini visual browser passed with a mocked Gemini
HTTP provider; historical-answer browser passed with mocked SQL/provider/speech;
semantic browser passed with the fixed-vector model double (the test does not
exercise real semantic inference). An initial concurrent semantic browser
launch failed to start its local fixture server; its isolated rerun passed.

Manual work still required: run the Expo app on physical iPhone and Android,
confirm the configured backend URL is reachable over trusted HTTPS/Wi-Fi, and
exercise camera/microphone permissions, secure token handling, local OCR/TTS,
saved/recalled memories, and optional live sharing with a real laptop viewer.
The current Expo native app streams only via the established browser phone page;
it does not implement native WebRTC video inside the binary.

Exact manual run: install Node.js 22.13+ and the Android SDK/JDK 21, then from
`mobile-app` run `npm install` and `npx expo run:android` with the phone USB
connected and USB debugging authorized. On macOS, run `npx expo run:ios` with
Xcode signing configured; from Windows, use the documented EAS iOS build flow
in `mobile-app/README.md`. Start the Python HTTPS server using its existing
`live-demo/README.md` instructions. Install/trust the Oraya public CA on the
phone, enter that local HTTPS origin and the complete phone pairing code in
Settings, then tap Connect. Never bypass certificate validation. Verify Read,
Ask Oraya, speech output, and memory retrieval with the browser viewer closed.
For connected demonstration, select Connected, open the phone page, start its
camera, then separately enable **Allow live video**. Close and reopen the viewer:
the stream checkbox must be off until the phone user enables it again, while
phone reading remains usable. Native Expo currently supports speech output but
includes native single-shot push-to-talk speech recognition; real microphone
permission/accuracy and TalkBack/VoiceOver testing remain pending.

26 November 2026. Based on actual repository code and documented project scope;
no assignment brief was found (the project PDF found is the printed test sheet).
This is NOT a 100% completion or physical-accessibility claim.

## Completion checkpoint
- Implemented: current camera/OCR, automatic selection/local OCR, opt-in memory,
  retention, literal/time recall, real local semantic retrieval, dashboard sharing,
  EN/FR controls, browser speech/question input, Gemini current-image adapter.
- NEW: reviewed historical question -> real local meaning search -> explicit
  selected OCR review -> DISTINCT Gemini saved-text permission -> bounded text-only
  generated answer -> validated citations/capture times -> optional revalidated speech.
  No current-image fallback, historical images, whole-history dump, continuous
  hosted requests or stored questions/answers. See HISTORY_ANSWERING.md.
- Fixed confirmed harness defect: failed race observation no longer bypasses
  rollback/thread joins. Separate blocker/application/observer connections and
  observable lock dependencies replace the earlier same-connection observation.
  Current SQL behavior still requires the private real retest; not declared fixed
  merely from Python thread tests.
- Fixed new-code defects found during verification: narrow evidence-panel overflow,
  rapid consent-on/off ordering, and cancel-before-registration. Cancels are bounded
  to 256 transient request-ID markers, pruned after60 seconds on later cancels.
- Existing phone UX/repeated taps and imperfect microphone transcription remain
  OPEN; no physical retest or speculative product change was made for them.

## Actual evidence
| Check | Actual result and limits |
| --- | --- |
| Fresh MySQL backup/restore | User report 20261126T145847_509383Z_ee23c7c4 PASSED all eight tables; restore sandbox cleaned; source unchanged. Post-migration backup 73,409 bytes, SHA-256 2297c608bb09a97c1567b2cdaabb22d7fcdd3cb9e0050b4f21016eff404d7361. |
| Migrations | 002–004 already applied/shape verified by earlier report; no reapplication or new migration. |
| Real application run 20261126T151433_9465794e | Seven real checks passed: source/schema gate, OCR fixtures, consent/saves/empty/repeats/idempotency, recovery, literal/time/owner isolation, real local semantic indexing/ranking, dashboard component permissions. Overall cleanup_or_preservation_unverified; tail checks NOT passed. |
| Real semantic SQL evidence in that run | 3/3 eligible indexed, 1 empty skipped; failed indexing retried; model-metadata namespace probe; local model init5.8s and warm query37ms. Unrelated neighbors are NOT answers. |
| Earlier real Gemini image | User-confirmed one public synthetic image, correct shapes/colors/positions, 2.89s; 1206input/41output/1247total tokens. Not a history-answer, accuracy or billing-tier guarantee. |
| New history contract | 15 focused OFFLINE SQL-double + mocked HTTP cases passed, including owner/time/hash/reference limits, empty/conflicting/insufficient, cancellation/withdrawal/deletion, expired budget, early Cancel, HTML-like text, quota/auth/timeout and EN/FR language propagation. |
| New local HTTPS history endpoints | 2 passed using actual loopback TLS, SQL double and mocked adapter: cookie/phone role, separate permission, validation and withdrawal. |
| Smoke orchestration | 2 mocked cases passed: exactly two text-only attempts, quota failure stops after the first, no key in output, no images/retries. No Google request was made. |
| Harness shutdown | 2 pure real-thread/callback failure-path tests passed; no SQL connection or DB double. Private --plan passes the real saved backup hash/schema gate; NOT live SQL proof. |
| Directly affected Python regressions | 27 provider/visual checks passed; 64 endpoint/dashboard/history/preflight checks passed; later52 smoke/endpoint/memory/recovery checks passed. Some suites/cases overlap; these are not a new live-service count. |
| Camera/browser | Actual isolated HTTPS/WebRTC decoded changing synthetic frames, either page first, Stop/restart, stall/disconnect and permission simulation passed. No physical camera claim. |
| Automatic OCR/browser | PASSED real cached RapidOCR/local endpoint on synthetic Canvas input, same worker; ROOM204 readings ~0.99–1.47s inference, blank empty readings ~1.06–1.35s. First cold wall time~5.9s. Persistence was a SQL double; speech mocked; no hosted calls. |
| Dashboard/browser | PASSED synthetic WebRTC, SQL double, mock provider, pagination/filters/image auth/revocation/reconnect/DB failure, French360px layout. No reproduced dashboard code defect. |
| Existing history/browser | PASSED deterministic camera-off recall, literal/time/pagination, stale replies, revalidated mocked speech and safe text; SQL/recognition/speech mocked. |
| Bilingual/browser | PASSED mock OCR/recognition/speech/provider routes, explicit FR language, controls/focus, pending-language cancellation and320px layout. |
| Gemini visual/browser | PASSED local real adapter + mocked HTTP, distinct consent, cancellation/error/provenance, explicit mocked speech and unchanged OCR/history; no real inference. |
| New history/browser | PASSED actual Edge/local HTTPS with mocked SQL/history HTTP/speech; review/coverage, keyboard/focus, safe rendering, one in-flight call, Cancel/language stale replies, playback revalidation, withdrawal and controlled rapid consent ordering. |
| Semantic/browser incident | One initial readiness timeout was observed. Diagnostic rerun passed without a product change; cause NOT established. Preserve test-output/semantic-readiness-incident.json; do not call this intermittent startup issue fixed. |

## Critical pending private action — safe database closeout
Retained test database: oraya_live_test_254ba69b1c824012a70d2e344e944a1b.
Retained inventory/images: private-backups/mysql-live-tests/20261126T151433_9465794e.
The original report/backups are preserved, not edited/deleted. No SQL cleanup or
post-test original-record verification was performed by Codex without credentials.
Current process check found no other relevant Oraya test/model workers; no listener
was reported on8443. These are snapshots, NOT proof of SQL-session/transaction state.
The private command rechecks both process identities and SQL activity before deletion.

Run only this first, in your own PowerShell terminal:
```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\prepare_live_mysql.py' --live-tests --user root --database oraya --preflight-report 'E:\Oraya\private-backups\mysql\20261126T145847_509383Z_ee23c7c4\preflight_report.json' --recover-test-report 'E:\Oraya\private-backups\mysql-live-tests\20261126T151433_9465794e\live_application_report.json'
```
Masked MySQL prompt only. No Gemini key/call. It refuses active/ambiguous workers,
sessions, transactions or locks, validates inventories, cleans only the stopped
owned run, then tests a fresh isolated real database including real cached embeddings
and the history contract with a MOCKED provider. Tail race/expiry/failure/cleanup
checks and full source-preservation comparison must actually pass. Unknown files/
records are retained. No service/process is killed. Do not rerun blindly on failure.
Share only the NEW live_application_report.json, never SQL dump/password/environment.
Production application least-privilege grants and full browser-to-real-MySQL remain
separate from root-owned isolated component tests.

## Remaining real hosted test and launch
After the SQL report is reviewed, read HISTORY_ANSWERING.md for the precise masked
run-gemini.ps1 -HistorySmokeTest -ConfirmFreeTier command: at most TWO synthetic
text-only requests, one answerable and one unsupported. Confirm current AI Studio
Free tier/quota/no billing privately first. No retries or paid fallback. A key in a
different terminal is not automatically available to an already-running server.
No real historical inference was run here; it remains PENDING, including French.

Startup is documented exactly in HISTORY_ANSWERING.md. Read-only current Wi-Fi:
172.16.56.248, covered by the EXISTING certs-172.16.56.248-20261125-002323 certificate
(valid through24December2026). Recheck IP/SAN/8443 before launch. Use the combined
private launcher with explicit -EnableLiveMemory and the configured application
DbUser; memory and hosted permissions still default OFF on the phone. It needs
server restart + phone/viewer reload once. Pair through the private terminal links,
not a token printed in this handoff. No production demo server was started here.
Stop camera on phone and Ctrl+C in its terminal. No trust/firewall/certificate change.

## Missing versus implemented-but-unverified
- Missing scope if required by the assignment: structured object detections or
  object information stored/indexed/retrievable. Gemini can describe a CURRENT
  image on demand; live memory/semantic search store OCR text/images, not object
  records or historical visual embeddings. Those capabilities are not equivalent.
- Implemented, configuration/verification pending: combined Gemini+MySQL launch,
  actual application-account grants, real historical inference and final live SQL
  cleanup/race/expiry/failure results. General historical reasoning beyond selected
  OCR is unsupported; do not imply OCR proves objects/places.
- Implemented, physical verification pending: Samsung touch/aiming reliability,
  automatic-capture battery/performance, audible bilingual historical playback,
  microphone accuracy/recovery, independent TalkBack and iPhone/VoiceOver. Existing
  sighted user confirmed camera/OCR/audio/Stop/Repeat/no overlapping voices only;
  repeated taps and transcription remain unresolved. No blind-participant pass.
- Evaluation/documentation/presentation/Git still remain: reconcile the actual
  assignment brief when supplied; evaluate fixed noisy EN/FR phone OCR and historical
  questions with human-verified ground truth/citations, unsupported/conflicting
  cases and measured latency; conduct accessible physical tasks with assistance
  recorded separately for controls and camera aiming; prepare final report/slides
  and limitations. Git review/commit/handoff is deferred by instruction.

Files: live_mysql_application.py, prepare_live_mysql.py, test_mysql_preflight.py;
history_answering.py, history_answers.js, gemini_visual.py, server.py, app.js,
phone.html, dashboard_access.py, dashboard.js, style.css, translations.js;
test_history_answering.py, test_history_answers_browser.cjs, test_semantic_browser.cjs
(readiness diagnostics only), smoke_history_gemini.py, run-gemini.ps1; this handoff,
HISTORY_ANSWERING.md, LIVE_MYSQL_VERIFICATION.md, COMPLETION_CHECKLIST.md and status
notes in ANSWERING.md/GEMINI.md/README.md/SEMANTIC_RETRIEVAL.md; synthetic test-output
reports/screenshots. Recorded-video/still-image scripts/tables, physical results,
models/environments, Git, certificates and production data were not modified.
## Final verification handoff — 28 November 2026

Read the repository [final verification report](../docs/FINAL_VERIFICATION.md),
[teammate handoff](../docs/TEAMMATE_HANDOFF.md), and
[physical accessibility protocol](../docs/PHYSICAL_ACCESSIBILITY_PROTOCOL.md)
before continuing. The report supersedes older broad milestone summaries where
they conflict, while preserving the historical database checkpoints below.

The final review fixed compound visual-intent routing before camera capture.
`test_answer_browser.cjs` passes. The Gemini and OpenAI local mock-provider
browser harnesses still fail at the expected-answer path; investigate adapter
mock exceptions before any claim of provider workflow verification. They did not
contact external services. Final local Python, mobile and browser test counts and
all unverified physical/deployment/database gates are in the report.

No live MySQL connection, migration, deletion, live Gemini request or hosted
deployment was performed in this closeout. The previously retained database and
inventory remain subject to the gated private recovery procedure below. Do not
delete them or rerun the harness without following that procedure.


## Voice-first Home interaction update — 29 November 2026

Changed `mobile-app/App.tsx`, `mobile-app/voiceInteraction.cjs`, `mobile-app/tests/voiceInteraction.test.cjs`, and mobile/project handoff documentation. Home now starts with a large accessible push-to-talk control, status feedback, Repeat and Stop; camera/OCR, manual image questions, memories and Settings remain available as fallbacks. First activation requests microphone permission and, if granted, begins that single explicit bounded session. No always-listening/wake-word behavior was added. English/French deterministic routes now include start/stop Environmental Awareness and memory retrieval; question-shaped English/French speech routes to the existing selected-image Gemini workflow. Environmental awareness remains local and continuous after activation while the camera/Home workflow stays foregrounded.

Verification: all six mobile suites passed (36 tests total: phone modes 4, accessibility 6, voice 5, recovery 3, camera quality 5, environmental 13); `npx tsc --noEmit` passed. Voice parser/state/source tests are synthetic/automated. No physical Samsung microphone, Expo Speech, TalkBack, iPhone microphone, or VoiceOver test was performed in this pass. Previous Samsung logs confirm TFLite/model initialization only; they do not establish object callbacks or audible notifications. The phone is currently not attached to ADB. Do not claim voice-first independent task completion until physical checks are recorded.
Release follow-up: Expo Android export bundled successfully and the Gradle release build passed (R8 remains disabled). Lint passed cleanly. Updated APK: mobile-app/android/app/build/outputs/apk/release/app-release.apk. The Samsung was disconnected, so the APK has not been physically installed/tested in this pass.
