# Teammate handoff

## Current state

The phone-first Expo implementation and the existing Python backend coexist. Independent mode is the intended default; camera stills, OCR and speech on the phone do not require a dashboard. The legacy browser client and WebRTC dashboard remain under `live-demo/`. Container deployment preparation is under `deploy/` and is not hosted or runtime-verified.

Start with [README.md](../README.md), [architecture](ARCHITECTURE.md), [final verification](FINAL_VERIFICATION.md), [mobile guide](../mobile-app/README.md), [deployment guide](../deploy/DEPLOYMENT.md), and the current [physical test plan](../PHYSICAL_TEST_PLAN.md). The per-feature status table and exact test outcomes are in `FINAL_VERIFICATION.md`.

For the submitted course brief, use [ASSIGNMENT_REQUIREMENTS.md](ASSIGNMENT_REQUIREMENTS.md) as the current gap matrix and demo sequence. It explicitly distinguishes the browser-to-dashboard media path from server-side frame uploads; do not call the current implementation a Python WebRTC media server.

## Known blockers and next actions

1. Debug `live-demo/test_gemini_browser.cjs` and `test_openai_browser.cjs` using local mocked transports. Both fail at the rendered provider-answer path; do not enable live network in fixtures.
2. Complete guarded isolated MySQL cleanup and source preservation using the existing private runbook. Existing test database/artifacts are intentionally retained until the documented session/inventory gates pass. Do not drop, truncate, migrate, or clean any database outside that exact reviewed process.
3. Conduct Android TalkBack and iOS VoiceOver physical checks, then consented blind/low-vision task evaluations. Existing user report is limited to basic Samsung OCR/audio Stop/Repeat and has unknown assistance/screen-reader state.
4. Fix the project environment to Node >=22.13 and validate install/build on target devices.
5. Run deployment Compose on an isolated host; no credentials, purchased services or public endpoint have been provisioned.

## Safety and privacy

Do not add credentials, room links, private captures, MySQL dumps, local certificates, `.venv*`, model cache, `node_modules`, Expo build outputs or private backup data to Git. Root `.gitignore` excludes common artifacts and the known private Samsung links filename, but it cannot untrack content already tracked or detect renamed secrets. Inspect ignored/tracked state before a commit. Do not read or copy the private links file.

Do not use Oraya to navigate or make safety/medical decisions. Do not send real images, histories or participant speech to an external provider without specific, informed consent. Never claim a physical, blind-participant, MySQL, hosted deployment or live inference test from an automated mock.

## Changes in this closeout

- Added root project index and `docs/` architecture, user, limitations, demonstration, final verification, physical protocol and teammate handoff documents.
- Added a root `.gitignore` covering environments, secrets, TLS, captures, database backups and generated outputs.
- Tightened legacy browser visual-intent routing so compound requests cannot trigger camera capture; regression is covered by `test_answer_browser.cjs`.
- Corrected provider test answer assertions to match safe plain-text rendering. The fixture tests still fail and remain explicitly open; see final verification.
