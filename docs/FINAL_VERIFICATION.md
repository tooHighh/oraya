# Oraya final verification report

## Local Samsung backend connection update — 29 November 2026

The current Samsung debug build now trusts user-installed local CAs only in
debug mode. A fresh certificate for laptop Wi-Fi `192.168.1.102` was generated
outside the project directory; the Python backend's HTTPS health check and
phone TCP reachability succeeded. The Android build succeeded and Oraya opened.
The CA is copied to Downloads, but device-side installation and app pairing are
still **pending**. The launched backend has Gemini and MySQL disabled, so no
real obstacle answer or memory operation is claimed. See
the local device handoff for exact steps.

## Obstacle-assistance workflow update — 29 November 2026

Added a bilingual, accessible one-photo “Check for visible obstacles” control
and English/French push-to-talk commands. It reuses the existing camera capture,
Gemini authorization/backend request and spoken-answer path. Automated routing,
prompt-support and accessibility source tests were added. This is **not** a
local detector, automatic/continuous alarm, distance measurement, or validated
hazard warning. Gemini inference and TalkBack/physical phone behavior have not
been verified in this update; check the new action only in a stationary,
controlled scene and never during navigation.

## Assignment alignment update — 29 November 2026

The attached Multimedia Database and Image Processing brief is now mapped in
[ASSIGNMENT_REQUIREMENTS.md](ASSIGNMENT_REQUIREMENTS.md). Native Settings now
labels and explains the connected assignment workflow in English and French.
The focused accessibility/UI-source test passed 5/5; TypeScript and Expo lint
passed (lint still reports the installed Node 20.17 is below the SDK 58 minimum
of 22.13).

This update does not close the architectural gaps in that mapping: continuous
WebRTC media still terminates at the laptop browser peer, Python receives only
selected frame uploads, frame selection is client-side, and automatic object
detection for every selected frame is absent. Migration 005 and live MySQL
closeout remain gated. No media server dependency, detector model, API credential,
database write, or external inference was introduced during this update.

**Run date:** 28 November 2026. **Scope:** repository review and automated/local integration verification in the current Windows workspace. No MySQL connection, schema migration, credentialed Gemini request, hosted deployment, physical Android/iPhone test, TalkBack/VoiceOver test or blind-participant session was performed during this run.

## Completion assessment

**Not ready to claim blind-independent completion.** The native phone architecture and most major workflows have implementation and automated/local test evidence, but there is no completed TalkBack/VoiceOver session or consenting blind-participant task evaluation. The legacy browser provider fixture tests still fail. Live MySQL closeout and hosted deployment gates are unresolved. No independent physical navigation claim is made.

## Required status vocabulary

Each feature below uses exactly one of the requested statuses. “Implemented and only automatically tested” includes isolated UI/provider fixtures and synthetic input; it does not imply real service integration. “Implemented and integration tested” identifies local real inference or component integration, with the boundary stated.

| Workflow / feature | Status | Evidence and limits |
|---|---|---|
| Start the native app and use local camera/OCR without viewer | Implemented and only automatically tested | Expo mode tests pass; no full physical native build/workflow re-run in this final verification. The older browser PWA has local HTTPS browser tests. |
| Capture and read printed text aloud | Implemented and integration tested | Real local RapidOCR CPU inference on synthetic browser frames and prior synthetic OCR cases; native mobile tests are automatic. No fixed real-document accuracy corpus or blind use result. |
| Camera positioning guidance / quality gating | Implemented and only automatically tested | Camera-quality unit and browser fixtures pass. No physical aiming, lighting, glare, movement or spoken-guidance validation. |
| Current surroundings questions | Implemented and only automatically tested | Provider/consent UI tests and mocked HTTP adapters; no current real Gemini call in this run. |
| Stop / Repeat | Implemented and physically verified | Limited owner-reported Samsung observations: immediate Stop, silence for five observed seconds, Repeat from beginning, no overlap. Tester vision, TalkBack, assistance and device metadata unknown; this does not establish accessibility or independent completion. |
| Save and retrieve observations | Implemented and only automatically tested | Browser/memory and app mode tests with doubles; previous reported isolated MySQL component checks are not a current cleanup/source-preservation pass. |
| Evidence-grounded historical answers | Implemented but unverified | Code, migration and automated answer tests exist; no real historical Gemini inference and no verified live DB closeout. |
| English/French UI and command routing | Implemented and only automatically tested | Automated bilingual parser/language tests; no physical speech recognition/playback accuracy verification. |
| Common failure recovery / cancellation / duplicates | Implemented and only automatically tested | Mobile failure-recovery and browser controlled-failure suites pass; OS permission, background and restart behavior not physically validated. |
| Optional dashboard connect/disconnect | Implemented and only automatically tested | Real local HTTPS/WebRTC negotiation with synthetic Canvas video; provider/DB doubles and no physical phone/viewer integration in this run. |
| TalkBack independent operation | Implemented but unverified | Accessibility labels/order/announcements have automated checks; physical TalkBack use and blind-participant completion are pending. |
| VoiceOver independent operation | Implemented but unverified | Native accessibility properties and automated checks only; no iPhone/VoiceOver test. |
| Portable hosted deployment | Implemented but unverified | Configuration/docs and YAML parsing exist; no Docker runtime, host, DNS, TLS or remote-network test. |
| Safe physical navigation | Incomplete | Not an Oraya-supported or validated feature. Do not use it as navigation/obstacle avoidance. |

## Tests run

### Python

- `live-demo`: `python -m unittest discover -p "test_*.py"` — **317 tests, 8 skipped, passed**.
- Root `tests`: run with main `.venv` and OCR environment on `PYTHONPATH` — **45 tests passed**. A first attempt without the separate OCR environment failed to import `rapidocr`; it is not counted as a product regression.
- `live-demo/test_semantic_real`: explicit real local model integration — **8 tests passed** on an isolated rerun using cached embeddings. A run concurrent with other resource-heavy suites failed during semantic-worker startup; immediately rerunning the semantic suite alone passed. This reproduces the intermittent startup symptom under concurrent load, but does not prove its root cause. Database connection was a SQL test double; this was not a live MySQL test.
- Real OCR integration: synthetic browser canvas frames through local HTTPS server and packaged RapidOCR CPU model. Sample inference times observed: 0.279–0.461 seconds after initialization; one endpoint cold path was 1.93 seconds. This is a tiny synthetic set, not a benchmark or accuracy claim.

### Mobile and browser

- Mobile automated suites: phone mode **4/4**, accessibility **4/4**, voice **5/5**, camera quality **5/5**, failure recovery **3/3**; TypeScript passed and lint exited zero. Expo emitted a warning: installed Node 20.17 is below its documented supported minimum of 22.13.
- Browser: the initial run reported 14 of 17 suites passing. Fixed the compound-visual-intent routing defect; `test_answer_browser.cjs` then passed all six workflow groups, including the no-capture/no-provider behavior for unsupported safety/compound questions and duplicate/late-response cancellation.
- Remaining provider browser fixtures: Gemini still fails with a `provider_network`/“request was cancelled or the network failed” result, and OpenAI still fails its expected-answer assertion. Both are local mocked-provider browser tests, not live API calls. Treat the browser run as **15/17 suites passed, 2 failed** after the routing fix; do not mark provider flows verified.
- Other passing browser suites in the initial run: automatic capture, automatic OCR, dashboard, history answers, history, languages, memory, memory recovery, PWA, question, read text, semantic retrieval, speech and visual. Dashboard used synthetic Canvas tracks; no physical camera/audio or live Gemini/MySQL.

### Not run / unavailable

- Android/iOS physical device, USB ADB, TalkBack, VoiceOver and blind-participant tests: **not available/performed**.
- MySQL client/server and Docker/Podman runtime: unavailable in this environment. No database connection, data cleanup or migration was attempted.
- Real Gemini image/history inference: not run; provider fixtures block live network. No paid call, key exposure or public deployment.
- Full native device install and hardware camera flow: not performed in this run.

## Reproduction commands

PowerShell from the project root (ensure Node 22.13+ for Expo):

```powershell
Set-Location .\mobile-app
npm ci
npm run test:phone-modes
npm run test:accessibility
npm run test:voice
npm run test:camera-quality
npm run test:recovery
npx tsc --noEmit
npm run lint
```

Python suites from the repository root, with the project environments already present:

```powershell
Push-Location .\live-demo
..\.venv\Scripts\python.exe -m unittest discover -p "test_*.py"
Pop-Location
$env:PYTHONPATH = (Resolve-Path .venv-ocr\Lib\site-packages).Path
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
$env:ORAYA_RUN_REAL_EMBEDDING_TESTS = '1'
Push-Location .\live-demo
..\.venv\Scripts\python.exe -m unittest test_semantic_real
Pop-Location
```

The browser harness requires its local Playwright package and desktop Edge path as shown in its scripts; it serves local HTTPS test servers, creates synthetic camera tracks and writes ignored `live-demo/test-output` results. The provider harnesses intentionally mock HTTP and must not be described as real Gemini/OpenAI integration.

Example focused browser run from `live-demo`:

```powershell
$env:ORAYA_PLAYWRIGHT_PACKAGE = (Resolve-Path '..\tmp\oraya-test-playwright\node_modules\playwright').Path
$env:ORAYA_BROWSER = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
node test_answer_browser.cjs
node test_gemini_browser.cjs
node test_openai_browser.cjs
```

## Measurement readiness

Reproducible measurement procedures are defined in [PHYSICAL_ACCESSIBILITY_PROTOCOL.md](PHYSICAL_ACCESSIBILITY_PROTOCOL.md): fixed OCR corpus with CER/WER/exact match; adjudicated retrieval qrels with precision/recall/nDCG; independently reviewed grounded-answer correctness/citation measures; cold/warm p50/p95 latency; blind-participant independent completion and interventions; app/backend CPU, memory, bandwidth, storage and energy. No broad accuracy, latency, task-completion or resource result is claimed from the small fixtures above.

## Prioritized remaining work

1. Fix and rerun Gemini and OpenAI browser fixtures; keep them offline and inspect adapter/mock exception details.
2. On a backed-up, isolated database, complete the private MySQL closeout, cleanup and original-record/source comparison described in `live-demo/CODING_HANDOFF.md` and `live-demo/LIVE_MYSQL_VERIFICATION.md`. Review migration 005 status before any run; do not execute destructive cleanup without the documented gates.
3. Run the physical protocol on Android TalkBack and a physical iPhone with VoiceOver, first with non-sensitive synthetic content; then run consenting blind/low-vision participant tasks and report assistance separately.
4. Run a real build/install on Android and iOS; validate camera/microphone permissions, voice services, lifecycle, language, viewer disconnect/reconnect and data deletion.
5. Execute fixed-corpus OCR/retrieval/answer/latency/resource benchmarks; report denominators and failure cases.
6. Validate deployment on an isolated Linux host with Docker, test migrations/health checks/backups/remote-phone TLS, and implement multi-user identity before shared service.
7. Use Node 22.13+ and rerun mobile build/lint/types/tests. Review root and nested Git state, ignored files and staged contents before a first commit.

## Safety statement

Oraya is a capture, OCR and evidence-based question assistant. It is not validated for independent physical navigation, obstacle avoidance, crossing, hazard detection or safety decisions.
