# Oraya physical testing results — working record

## Samsung local service connection setup — 29 November 2026

**Verified:** development APK rebuilt/installed and Oraya opened on the Samsung;
phone uses Wi-Fi route `192.168.1.104` to laptop `192.168.1.102`; local HTTPS
backend health returned `status=ok` with the generated CA; phone TCP reachability
to 8443 succeeded. **Pending user action:** install the public CA in Samsung
Settings, enter the server origin and private pairing code in Oraya Settings,
and confirm the in-app connection status. No real Gemini or MySQL operation was
performed. Follow `TODAY_SAMSUNG_START.md`.

## One-photo obstacle check — 29 November 2026

The phone UI now provides an English/French one-photo request that asks the
existing Gemini visual workflow to describe visible objects that may obstruct
walking and speaks the response. Automated tests cover voice routing, UI
accessibility metadata and backend accepted-question routing. **No real Gemini
request or physical Samsung/TalkBack session has been performed for this
feature.** This is not continuous detection or a navigation warning; do not use
it while walking. Use `mobile-app/README.md` and `PHYSICAL_TEST_PLAN.md` for a
stationary physical check. A local detector, distance estimate and reliable
hazard warning remain incomplete.

## Intelligent document camera guidance — 28 November 2026

No physical-device check was performed for the new phone-side camera guidance
or automatic document capture. Pixel and OCR-box tests are synthetic and do not
measure real camera lighting, glare, blur, OCR performance, motion, capture
latency, battery or heat. Samsung and iPhone testing, including TalkBack and
VoiceOver operation, remains NOT TESTED. Use the step-by-step checklist in
`mobile-app/README.md#physical-camera-guidance-test-checklist` and record the
exact spoken guidance and capture outcomes before treating thresholds as
validated. The feature is document-capture assistance, not navigation or
obstacle avoidance.

## Architecture changes, 28 November 2026

No new physical-device test was performed for this checkpoint. The Expo
React Native app has an independent default mode for local camera capture, OCR,
answer speech, and optional backend memory/Gemini actions. The existing browser
phone page remains the connected WebRTC sender, with explicit video sharing
consent and fresh consent after viewer reconnect. This change does not count as
a physical Samsung/iPhone, microphone, TalkBack, or VoiceOver result. See
`live-demo/CODING_HANDOFF.md` for automated evidence and exact manual setup.

The mobile accessibility changes add a physical TalkBack/VoiceOver procedure at
`mobile-app/README.md#physical-talkback-and-voiceover-checklist`. Current physical
TalkBack and VoiceOver status: NOT TESTED. Static accessibility checks do not
establish independent device use.

Full test cases remain PENDING unless explicitly recorded otherwise. Confirmed user-reported sub-observations are recorded below; they do not pass unperformed case steps.
Do not paste private pairing URLs, cookies, credentials, personal images or transcripts.
Use only the public ground-truth sheet; record recognized strings without correcting them.

Date/time/timezone: ______  Participant anonymous ID: ______  Facilitator ID: ______
Phone/model: ______  Android: ______  Chrome: ______  TalkBack version/settings: ______
Laptop/browser: ______  Language(s): ______  Exposed voices (if known): ______
Wi-Fi interface/IP rechecked locally: ______  Certificate SAN/expiry/trust confirmed: ______
Port owner verified/free: ______  Base server started: ______  Hosted OFF confirmed: ______
Remember OFF for base tests: ______  DB gate if applicable: ______
Lighting/distance/noise/font/print scaling: ______  Sign IDs: ______
Camera alignment/setup assistance: ______  Provider privacy/participation agreement: ______

## Evidence categories — never substitute one for another

| Category | Prior evidence (not a result of this session) | This session status | Evidence / limitations |
| --- | --- | --- | --- |
| Automated tests | LANGUAGES.md records 142 Python and 11 browser suites passed on 24 Nov; current run is separate | PASSED in this session | 300 Python tests, 8 skipped; mobile mode tests 4/4; accessibility source audit 4/4; Expo TypeScript/lint/doctor; WebRTC/dashboard/read-text/Gemini visual/history-answer/semantic browser suites passed. Browser media is synthetic; providers and storage use doubles except the local OCR engine. See CODING_HANDOFF.md. |
| Real local OCR | Eight printed fixtures with actual cached CPU engine; exact errors in LANGUAGES.md | PASSED in synthetic browser session | Cached CPU RapidOCR processed synthetic Canvas frames through the actual local HTTPS endpoint. This does not update physical print accuracy. |
| Physical Samsung capture/OCR | Earlier screenshots are separate evidence | CONFIRMED for capture and OCR only | User reports Samsung camera capture and local RapidOCR work. OCR has errors; exact text, timing and accuracy percentage not supplied. Viewer/stop/restart and independent operation not established by this report. |
| Physical Samsung audible playback | Desktop synthesis tests were mocked | CONFIRMED for Read aloud only | User heard text spoken aloud on the Samsung. Stop speaking, Repeat, overlap, timing, voice/language and independent completion remain pending or unknown. |
| Physical Samsung microphone recognition | Not verified; desktop recognition mocked | PENDING | ______ |
| TalkBack independent use | Not verified; labels/DOM tests cannot prove this | PENDING | ______ |
| Live MySQL persistence/history/deletion | Offline doubles only; current real DB state unknown | PENDING / BLOCKED UNTIL GATES | ______ |
| Real hosted inference / general visual AI | Adapter mocked; no real inference authorized or verified | PENDING / SKIP | ______ |
| iPhone / Safari / VoiceOver | Not performed; cannot infer from Android/desktop | PENDING / SKIP | ______ |

Status after testing: PASS / FAIL / NOT TESTED. Pending means not yet performed.
Do not mark voice input passed merely because typed fallback works; record subcases.
Assisted success is not independent completion. Functional results and accessibility
results may differ; keep both. Do not report an accuracy percentage from casual checks.

## Confirmed physical observations — recorded 25 November 2026

Source: the project user's explicit report, not an automated test or an observation
by the coding assistant. Exact attempt date/time, participant identity, vision status,
TalkBack state, device/browser versions, assistance and response times were not supplied.

| Capability | Expected | Observed, verbatim in meaning | Limited outcome |
| --- | --- | --- | --- |
| Samsung capture + local OCR | Capture current printed text and return recognized text | Camera capture and local RapidOCR work; OCR has errors | PASSED for basic capture/OCR functioning only; no accuracy percentage |
| Samsung Read aloud | Produce audible speech for a recognized result | Read aloud produces audible speech | PASSED for audible output only |
| Stop speaking | Stop promptly and remain stopped | User reports immediate stop, then confirms it stayed silent for five seconds without resuming | PASSED for immediate stopping and remaining stopped for that observed five-second period |
| Repeat | Restart the recognized text from the beginning | User reports restart from the beginning and no overlapping voices | PASSED for restart and reported absence of overlap; assistance unknown |
| Independent TalkBack use | Locate/operate by listening, stable focus and understandable status without looking | No physical observation supplied | NOT TESTED / pending |

Independent versus assisted completion is **unknown**, not inferred as independent.
No exact OCR text is invented and no raw output is corrected. This does not constitute
testing by a blind participant. A sighted/developer check cannot substitute for that.
Repeat restarting from the beginning is now user-confirmed. No observed defect has been reported in Stop or Repeat; no code fix or retest is claimed.
Microphone input, French playback, recovery, live MySQL, real hosted inference and
iPhone/VoiceOver remain pending. Existing automated evidence is unchanged.

### Next interactive case: B1, Stop speaking / Repeat

Expected: Stop promptly silences Oraya speech and it remains stopped; Repeat starts
at the beginning of the captured paragraph, without queued/overlapping Oraya voices.
Observed: user reports “Repeat: restarted from beginning”.
Outcome: Repeat restart-from-beginning PASSED on this reported attempt. Stop promptness
PASSED (user reports immediate stop). Remaining stopped: user confirmed silence for five seconds without spontaneous resumption. Full B1 remains pending for overlap/assistance details.
Independent/assisted: unknown. Timing: unknown. Overlap: unknown.
Fix: none. Retest: not applicable; this is a user physical observation, not a speech double.
TalkBack state for this first functional check: unknown until reported; no accessibility
pass is inferred. Later TalkBack/developer and blind-participant results must be labeled
separately with the actual tester and assistance, if those details are supplied.

## Per-case records

### A1. Camera start, changing picture and release

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Confirmed sub-observation: User confirms Samsung camera capture works. Viewer changes, release and restart are not established; full A1 pending.
- Prerequisites actually checked: remaining details unknown.
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### A2. Fresh OCR and viewer independence

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Confirmed sub-observation: User confirms local OCR returns text with errors. Exact ground truth/output and viewer independence are not supplied; full A2 pending.
- Prerequisites actually checked: remaining details unknown.
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### B1. Read aloud / Stop speaking / Repeat

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Confirmed sub-observation: User confirms Read aloud is audible on Samsung and reports “Repeat: restarted from beginning”. Repeat restart is passed for that attempt only. User also reports Stop stopped immediately. User confirmed it remained silent for five seconds without spontaneous resumption. No overlap is user-confirmed. Tester is the sighted project user; assistance, whether they looked at the screen, TalkBack state and measured stopping latency remain unknown. Full B1 context remains pending.
- Prerequisites actually checked: remaining details unknown.
- Participant goal / sign ID(s): ______
- Independent control operation: [x] yes [ ] assisted [ ] incomplete, per user report. Camera-aiming independence and whether the screen was viewed remain unknown. Status comprehension not separately tested.
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance operating controls: user reports operating them themselves; no help reported. Camera aiming/setup help not reported. This does not establish independent TalkBack operation.
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up: Stop was immediate and stayed stopped for five seconds; Repeat restarted from the beginning; no overlap reported. User operated controls themselves. Repeated taps were needed before an unspecified button worked: record an unresolved activation/usability issue, not a diagnosed code defect. User requests UX work later. TalkBack verification remains pending.

### B2. New request and Stop cancel old speech

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### C1. Independent listening-only task

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### C2. Understand status and find speech controls by listening

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### D1. Voice question, transcript review and explicit submission

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### D2. Cancel, edits and playback/listening coordination

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### E1. French interface, questions and unmodified OCR

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### E2. Language switching during work and reload

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### F1. Explicit memory, repeated observations and empty OCR

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### F2. History, keyword/time filtering and past playback

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### F3. Recovery, fixed retention and consent reset

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### F4. Clear confirmation and scoped deletion

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### G1. Empty OCR versus failure

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### G2. Camera/microphone denial and typed fallback

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### G3. Viewer/server connection loss and recovery

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### G4. Cancel, Stop/restart and background lifecycle

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

### G5. Unsupported history and unavailable visual provider

- Status: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Reason if skipped: ______
- Prerequisites actually checked: ______
- Participant goal / sign ID(s): ______
- Independent completion: [ ] yes [ ] assisted [ ] incomplete. Goal understood: ______
- Response times: activation→visible ______ s; activation→understood status ______ s;
  speech→first word ______ s; Stop→silence ______ s; recognition finalization ______ s.
- Expected text (verbatim): ______
- Actual recognized text/transcript (verbatim, including line breaks):

```text
PENDING — no physical result recorded
```

- Exact visible status: ______  Exact heard status / participant interpretation: ______
- Camera / viewer / microphone indicators observed: ______
- Focus, duplicate announcements, TalkBack/Oraya overlap: ______
- Error code/message / diagnostic request ID (no tokens): ______
- Assistance: [ ] none [ ] verbal clue [ ] control named [ ] touch guidance [ ] visual help.
  Number of interventions: ______  Details: ______
- Cold/warm, retries and why: ______  Sanitized evidence filename(s): ______
- Outcome and follow-up (do not invent a cause): ______

## Session conclusion and shutdown

Independent tasks completed: ______  Assisted tasks: ______  Incomplete tasks: ______
Most serious blocker (ID, observed behavior): ______
Language/voice/provider limitations: ______  Features not tested and why: ______
Camera/microphone released: PENDING  Oraya speech stopped: PENDING
Own server stopped by Ctrl+C and listener rechecked: PENDING
If memory used, saved synthetic data retained or explicitly cleared: PENDING / NOT USED
No unrelated data/process/trust setting changed: ______
Next action based on evidence only: ______


### Follow-up physical observation: immediate Stop

Source: user report, “it stopped immediatly”. Expected: Stop promptly silences
Oraya playback and it remains stopped. Observed: playback stopped immediately.
Outcome: immediate stopping PASSED; sustained stopped state not explicitly confirmed.
No measured milliseconds, overlap result, assistance level or TalkBack state supplied.
No code change or retest claimed. Other pending features remain pending.


### Follow-up physical observation: sustained Stop

The user answered “yes” to whether playback stayed silent for five seconds without
starting again on its own. Expected and observed sustained stopping agree.
Outcome: PASSED for the reported five-second check, following the confirmed immediate
Stop. Repeat restarting from the beginning is also user-confirmed. Overlapping voices,
independent versus assisted completion and TalkBack use remain unconfirmed.
No code changes, automated rerun or unperformed physical passes are claimed.


### Playback context reported by the tester

Source: user states, “the tester was me i didn't hear overlapping voicue and i am not blind”.
Expected: playback and Repeat should not create overlapping voices; participant context
and assistance must be recorded explicitly rather than inferred.
Observed: the project user performed the test, reports no overlapping voices, and
states they are not blind. Record this as sighted user testing, not a blind-participant
accessibility evaluation. Professional developer status was not reported.
Outcome: no overlapping voices PASSED for the reported playback/Repeat attempt.
Immediate Stop, five-second sustained Stop and Repeat from the beginning remain
confirmed. Independent versus assisted control operation was NOT explicitly answered
and remains unknown. Whether the tester looked at the screen and whether TalkBack
was enabled during this attempt remain unknown. No camera-aiming independence claimed.
No code fix or retest was needed for these reported playback observations.
Basic TalkBack use remains pending, as do microphone input, French playback, recovery,
live MySQL, real hosted inference and iPhone/VoiceOver.


### Native push-to-talk implementation record — 28 November 2026

This is a code and synthetic-test record, not a physical-device test. Added the
native `expo-speech-recognition` module to the Expo app with microphone and
speech-recognition permissions, disabled voice commands by default, and
single-shot push-to-talk capped at 15 seconds. Added EN/FR exact command routing,
state handling, timeout/error feedback, cancellation, repeat/stop, and existing
OCR/Gemini/memory integration paths. Audio files are not persisted by Oraya.

Automated results: English route tests 10/10 commands; French route tests 10/10
commands; unknown phrase rejection 1/1; interaction state transitions 1/1;
push-to-talk source guards 1/1. Combined voice test file: 5/5 tests passed.
These are synthetic parser/source/state tests. They do not invoke a real
microphone, iOS/Android recognizer, TTS engine, permissions, camera, Gemini, or
MySQL.

Physical test status: **NOT TESTED** on Samsung/Android or iPhone/iOS. Exact
native permission prompts, French/English recognition accuracy, timeout timing,
microphone indicator, operation without a laptop, TalkBack/VoiceOver focus and
announcements, playback interruption, speaker-to-microphone self-recognition,
screen-reader overlap, and real user command activation still require the
checklist in `mobile-app/README.md#push-to-talk-voice-checks-android-talkback-and-ios-voiceover`.
An Expo native development build must be rebuilt and installed; Expo Go cannot
load the added native speech module.


### Independent control use and repeated-tap difficulty

Source: user reports, “yes i operate them myself they worked but i needed to tap many
time the button til it worked we need later to work on the ux”.
Expected: an available control should respond to its intended activation without
unexplained repeated attempts. Observed: the sighted user operated the controls
themselves and reports they worked, but an unspecified button required many taps.
Assistance: none reported for operating controls. Camera positioning/aiming assistance,
looking at the screen, TalkBack state, exact affected button, number of taps and timing
were not supplied and are not inferred.
Outcome: reported playback functionality remains confirmed; repeated-tap usability
issue is OPEN, with cause undiagnosed. Do not claim reliable single-activation behavior
or mark this as a TalkBack/gesture/code defect without further evidence. User explicitly
wants UX work later, so no implementation change or automated/retest claim is made now.
Next: check whether TalkBack is enabled and whether the tester knows how to turn it off,
then proceed one short physical task at a time. Sighted listening-only testing must be
labeled as such, not blind-participant testing. All other untested features remain pending.


### Physical-session deferral preserved during automatic-selection coding

Physical UX/TalkBack testing is postponed at the user's request. Repeated taps before
an unspecified control responds remain an OPEN usability issue. The user also reported
imperfect voice-question transcription; exact expected/recognized words, timing and
an accuracy percentage were not supplied. That finding remains unresolved and is not
changed into a microphone/TalkBack pass. The new automatic-selection milestone uses
synthetic automated fixtures only; Samsung performance, camera aiming and accessibility
were not physically tested. Prior user-confirmed OCR/playback/Stop/Repeat observations
remain preserved. No physical retest or UX/recognition fix is claimed.

## Visual assistant memory and historical evidence — 28 November 2026

**Automated results:** the full Python suite passed 311 tests with 8 skipped. It includes mocked visual answering/history, fixed-vector bilingual relevance, synthetic image-derived observations, owner/memory-off/deduplication and migration-review cases. Browser route, mocked API/history/semantic/visual checks passed. These are not real Gemini inference or real MySQL integration. Mobile source suites and TypeScript/lint results are recorded in `live-demo/CODING_HANDOFF.md`.

**Not performed:** migration 005 was not applied; no live database records were read or modified. No real Gemini call, physical camera, Samsung/iPhone, TalkBack or VoiceOver check was performed. No real bilingual retrieval-quality evaluation was added. Object descriptions are only as reliable as the saved source capture/provider output; semantic similarity is not proof.

**Manual follow-up:** authorized operator reviews and applies additive `migrations/005_visual_observation_fields.sql` after backup, verifies schema, then tests save/search/clear/24-hour expiry against a non-production MySQL copy. Record results before production use. Existing deletion controls clear the entire session or expire after 24 hours; per-observation delete is not implemented.
## Failure recovery and resource handling — 28 November 2026

**Automated:** Python full suite passed 311 tests (8 skipped). Native recovery failure-injection tests passed 3/3; voice 5/5; accessibility 4/4; phone modes 4/4; camera quality 5/5. TypeScript and lint passed. These tests inject errors in code and inspect source; they do not reproduce actual radio, OS permission, app lock, database or Gemini failures.

**Physical/device checks not performed:** toggle Wi-Fi and internet independently; stop/restart the backend; interrupt MySQL; trigger Gemini quota and timeout; deny/revoke camera and microphone; test recognition unavailable; return from screen lock/background and force-close/relaunch; check whether screen-reader announcements are concise and spoken correctly. No TalkBack/VoiceOver or real provider/database outage verification is claimed.

## PWA / Android and iPhone browser compatibility — 28 November 2026

**Automated:** `test_pwa_browser.cjs` passed in desktop Edge using real local HTTPS with synthetic pairing and offline browser emulation. It verified no-store token-gated manifest, standalone start URL, icon responses, explicit static shell cache, API/manifest exclusion, offline shell reload, narrow viewport fit, and typed question availability when browser speech recognition was removed. The run used `--ignore-certificate-errors`; it does not establish phone CA trust. Existing browser speech checks use mocked synthesis/recognition and fake camera input.

**Not physically tested:** Android Chrome, Samsung hardware, Samsung Internet, iPhone Safari, PWA installation, camera/microphone prompts, CA profile installation, TalkBack, VoiceOver, speech provider/voice catalogs, local-network behavior, background/lock, server restart, or real offline radio transition. Follow the new cross-platform physical test section in `PHYSICAL_TEST_PLAN.md`. No physical compatibility claim is made.
