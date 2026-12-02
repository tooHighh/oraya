# Oraya physical Samsung / TalkBack test plan

Launch update: see the local device handoff for the newly generated current-IP certificate, running server and manual trust steps. The preparation snapshot below is historical.

Prepared 25 November 2026 (Asia/Beirut). Test date/time: __________.
**All physical cases are PENDING.** Record outcomes in [PHYSICAL_TEST_RESULTS.md](PHYSICAL_TEST_RESULTS.md).
Print [the two-page English/French sheet](output/pdf/Oraya_EN_FR_Test_Sheet.pdf), or its adjacent HTML.
This handoff does not change application features.

For the final blind-participant consent protocol, platform-specific TalkBack and
VoiceOver sequence, and reproducible OCR/retrieval/answer/latency/resource
measurement definitions, see [docs/PHYSICAL_ACCESSIBILITY_PROTOCOL.md](docs/PHYSICAL_ACCESSIBILITY_PROTOCOL.md).
The protocol is prospective; it does not alter the pending outcomes below.

## 1. Readiness and boundaries

Checked against the actual launch/worker/capture/speech/intent code, migrations 002/003/004/005,
and README, LANGUAGES, SPEECH, QUESTION_INPUT, ANSWERING, LIVE_MEMORY, READ_TEXT and
OPENAI_VISUAL guides under live-demo. Old IP/PID examples are historical, not startup inputs.

Read-only preparation snapshot (25 November local):

- Current Wi-Fi: **172.16.56.248**. No TCP listener found on 8443. Recheck on test day.
- live-demo/certs/server.pem covers 172.16.131.193, 127.0.0.1 and localhost;
  expires 17 December 2026, 10:10:03 UTC.
- live-demo/certs-192.168.1.2-20261123/server.pem covers 192.168.1.2, 127.0.0.1
  and localhost; expires 23 December 2026, 11:31:07 UTC.
- **Neither certificate covers today's Wi-Fi IP. Physical-phone HTTPS is blocked on
  this network until a covered/trusted URL is available.** No certificate/trust change was made.
- Both E: Python interpreters start with the intended prefixes. Server-role imports
  passed. Cached OCR SHA-256 checks passed; CPUExecutionProvider is available. No new
  OCR inference/download was needed for this handoff.
- Prior documented evidence: 142 Python tests, 11 browser suites, eight real cached-OCR
  fixtures (LANGUAGES.md). Those suites were not repeated for documentation preparation.
  Mocked speech/recognition/provider/database evidence is not physical success.

| Feature | MySQL required? | Other prerequisites |
| --- | --- | --- |
| Camera to laptop viewer | No | Trusted matching HTTPS, same trusted Wi-Fi, camera permission, direct WebRTC reachability |
| Read text / predefined current-view Ask | No | Existing .venv-ocr and cached CPU models; current usable camera frame |
| Read aloud / Stop / Repeat | No | Browser exposes an EN/FR voice; it may use its provider's network |
| Typed question / transcript review | No | Explicit Ask for supported requests; no automatic submission |
| Ask by voice | No | Recognition service/API, microphone permission and privacy acceptance; may send audio to browser provider |
| English / Français UI and intents | No | Default English, only language preference persisted; never translates OCR |
| Remember / history / recalled speech / Clear | **Yes** | Section 5 database gates, 002+003, privileges, authorized session/cookie and writable managed root |
| General visual AI answers | Not the gate | Hosted provider remains disabled; real inference **UNVERIFIED and SKIPPED** |

Use public signs only. Keep Remember and Allow OpenAI OFF for A–E/G. Camera/OCR are
local; browser speech, recognition and screen-reader voice services have separate
privacy/network behavior. Do not promise offline speech. No recording is required.
No walking, navigation, road crossing, medicine or safety-decision tasks.

## 2. Exact startup prerequisites and commands

Use the interactive VS Code PowerShell terminal at E:\Oraya. Keep devices awake on
the same trusted Wi-Fi, with one phone page and one optional viewer. Avoid guest/client
isolation, VPN routing and duplicate phone tabs. Do not change firewall/trust automatically.

### 2.1 Determine today's Wi-Fi IP and inspect port 8443

```powershell
Set-Location 'E:\Oraya'
$ErrorActionPreference = 'Stop'
Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } |
    Select-Object InterfaceAlias, InterfaceIndex,
        @{n='IPv4';e={$_.IPv4Address.IPAddress}},
        @{n='Gateway';e={$_.IPv4DefaultGateway.NextHop}}
# Use the actual Wi-Fi alias shown above; edit 'Wi-Fi' if the adapter was renamed.
$orayaWifi = Get-NetIPConfiguration -InterfaceAlias 'Wi-Fi' -ErrorAction Stop
$orayaIPs = @($orayaWifi.IPv4Address | Where-Object {
    $_.IPAddress -notlike '169.254.*'
} | Select-Object -ExpandProperty IPAddress)
if ($orayaIPs.Count -ne 1) { throw 'Identify the Wi-Fi IPv4 address before continuing.' }
$orayaLanIP = $orayaIPs[0]

$orayaListeners = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object { $_.LocalPort -eq 8443 })
if ($orayaListeners.Count) {
    foreach ($orayaListener in $orayaListeners) {
        $orayaOwner = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $orayaListener.OwningProcess)
        [pscustomobject]@{
            Address = $orayaListener.LocalAddress
            Port = $orayaListener.LocalPort
            ProcessId = $orayaListener.OwningProcess
            Name = $orayaOwner.Name
            ExecutablePath = $orayaOwner.ExecutablePath
            OrayaServerArgumentPresent = ($orayaOwner.CommandLine -match '(?i)live-demo[\/]server\.py')
        }
    }
    throw '8443 is occupied. Verify the owning terminal; do not start another server.'
}
```

Access denied or a failed listener command is not evidence of a free port. Use an
authorized local terminal or netstat -ano -p TCP and identify the port owner. Do not
share raw process arguments: they may contain pairing values. An Oraya argument match
is only a clue; verify executable/project/owning terminal. Stop a verified Oraya instance
with Ctrl+C in its own terminal, then recheck. Never kill an unrelated/unverified process
or evade exclusive-port protection by launching another server on another port.

### 2.2 Check both explicit environments and cached models

```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B -c "import sys,ssl,PIL,mysql.connector; print(sys.executable); print(sys.prefix)"
if ($LASTEXITCODE -ne 0) { throw 'Server environment gate failed.' }
& 'E:\Oraya\.venv-ocr\Scripts\python.exe' -B -c "import sys; sys.path.insert(0,r'E:\Oraya\live-demo'); from ocr_worker import check_cached_models; check_cached_models(); import onnxruntime as ort; assert 'CPUExecutionProvider' in ort.get_available_providers(); print(sys.executable); print('Cached CPU OCR prerequisites OK')"
if ($LASTEXITCODE -ne 0) { throw 'OCR environment/cache gate failed; do not install/download during the session.' }
```

No environment activation/pip launcher is required. The server lazily starts its
persistent .venv-ocr worker on first Read text; record cold versus warm latency.
An initialization/worker failure is an error, not successful empty OCR.

### 2.3 Verify certificate coverage and dates using public metadata

This checks candidate IP SANs and localhost coverage; it reads no private-key contents.
Trust on both devices is a separate manual prerequisite.

```powershell
$orayaCertificateCheck = @"
import json, ssl, sys, time
from pathlib import Path
ip=sys.argv[1]
candidates=[]
for certificate in sorted(Path('E:/Oraya/live-demo').glob('certs*/server.pem')):
    info=ssl._ssl._test_decode_cert(str(certificate))
    names=info.get('subjectAltName',())
    valid=ssl.cert_time_to_seconds(info['notBefore']) <= time.time() < ssl.cert_time_to_seconds(info['notAfter'])
    print(json.dumps({'directory':str(certificate.parent),'SAN':names,'expires_UTC':info['notAfter'],'valid_now':valid}),file=sys.stderr)
    if valid and ('IP Address',ip) in names and ('DNS','localhost') in names:
        candidates.append(certificate.parent)
if not candidates:
    print('BLOCKED: no existing valid certificate covers this Wi-Fi IP.',file=sys.stderr)
    sys.exit(2)
print(candidates[-1])
"@
$orayaCertDir = & 'E:\Oraya\.venv\Scripts\python.exe' -B -c $orayaCertificateCheck $orayaLanIP
if ($LASTEXITCODE -ne 0) { throw 'Resolve the IP/certificate gate before phone launch.' }
$orayaCertDir = [string]$orayaCertDir
if (-not (Test-Path -LiteralPath (Join-Path $orayaCertDir 'server-key.pem'))) { throw 'Matching private key file is absent. Do not print it.' }
if (-not (Test-Path -LiteralPath (Join-Path $orayaCertDir 'oraya-local-ca.crt'))) { throw 'Public CA is absent.' }
Get-FileHash -Algorithm SHA256 (Join-Path $orayaCertDir 'oraya-local-ca.crt')
```

If several valid certificates match, choose the directory whose public CA is already
trusted on BOTH devices, not just the last candidate. Verify its public fingerprint
locally. Correct device clocks are required. The phone URL must use the covered Wi-Fi
IP: localhost on a phone means that phone. Certificate warnings are a blocker, not an
instruction to bypass verification. The actual server also refuses an uncovered --lan-ip.

If tomorrow's Wi-Fi gives an already covered IP with an already trusted CA, no setup
change is necessary. Otherwise pause physical testing for a separately authorized manual
certificate setup. Existing setup script requires PowerShell 7.5+ and refuses overwrites:

```powershell
# Later authorized setup only; NOT executed for this preparation task.
$orayaNewCertDir = Join-Path 'E:\Oraya\live-demo' ('certs-' + $orayaLanIP + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
& 'C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe' -NoProfile -File 'E:\Oraya\live-demo\setup-https.ps1' -LanIP $orayaLanIP -OutputDirectory $orayaNewCertDir
# Review the new public CA before any manual trust step.
```

An authorized operator must manually review/trust that public CA on Windows and Samsung
(Settings search: CA certificate → install a CA certificate). Transfer only
oraya-local-ca.crt, never server-key.pem. Follow README.md's manual trust steps, repeat
coverage checks, and reopen Chrome. No trust/firewall commands are run by this handoff.
Resolve network isolation separately with the network owner; mark phone cases not tested
if secure reachability is still blocked. Do not spend the participant's timed session
repairing certificates, installing tools or reconfiguring the network.

### 2.4 Launch the base session, without MySQL or external visual processing

After all gates above, in the SAME interactive PowerShell session:

```powershell
$env:ORAYA_OPENAI_ENABLED = '0'
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --host '0.0.0.0' --port 8443 --lan-ip $orayaLanIP --cert-dir $orayaCertDir
```

Omit --enable-live-memory: no database connection/password prompt is needed. Omit
--room: actual code generates a fresh private pairing value. Open the two COMPLETE
paired URLs printed privately in the interactive terminal: phone on its Wi-Fi IP at
/phone?... and laptop at https://localhost:8443/viewer?... . Bare URLs printed first
lack the room query and do not pair. Do not copy terminal screenshots/full URLs into
results. Do not pipe/redirect output: pairing links are suppressed without a terminal.
No server was launched for this handoff.

Reload pages once after the current version's server starts. Keep both foreground
for video; OCR needs only the phone page. Use Show live video if viewer autoplay is
blocked. Close duplicate role tabs and allow up to eight seconds for a stale lease.
Keep Remember and Allow OpenAI off. Never enter an external-provider key for this test.
Before the timed base cases, select English with Language / Langue and record that choice; an earlier French preference may have persisted. E cases deliberately switch to French. Language changes afterward need neither restart nor reload.

## 3. Method, privacy and independent completion

- Record anonymous participant/facilitator IDs, device/Android/Chrome/TalkBack versions,
  chosen language, voice availability, lighting, sign distance and ambient noise.
- Explain browser voice/recognition privacy before activating them. Participant may
  decline; use typed/screen-reader fallback and mark the declined portion not tested.
- Use a seated participant, fixed camera/sign stand, cup and notebook on a clear table.
  Cover other printed cards so only the chosen ground truth fills the view. Pre-aligning
  the target is setup assistance: log it; do not claim independent camera aiming.
- In C cases, give only the goal; do not name the next control, point or guide swipes.
  Allow two minutes, then offer help if requested. Record prompts/touch/visual help.
  A passed click sequence with assistance is not independent task completion.
- PASS requires the expected outcome AND participant understanding of what happened.
  Record independent completion separately: yes / assisted / incomplete. All cases begin
  PENDING; after the session select PASS / FAIL / NOT TESTED with a reason for omissions.
- Record activation→visible result, activation→understandable status, Read aloud→first
  word, Stop→silence, and Stop listening→final transcript. Note cold/warm OCR. No hard
  response-time SLA is assumed; record whether waiting/status made sense to the participant.
- Keep expected and recognized text verbatim, including accents, errors and line breaks.
  Do not silently correct OCR or infer an accuracy percentage from casual observations.
- For a failure, diagnostics can be enabled locally by adding &diagnostics=1 to the
  private paired PHONE URL. Reload stops the camera; restart explicitly. Preview stays
  temporary in browser memory. Clear preview afterward. Share only a synthetic sign
  crop and request ID, dimensions, MIME/bytes, HTTP status, outcome/error and OCR duration.
  Crop URL/status bars; never include pairing tokens, cookies, credentials or personal data.

## 4. Cases A–G

Each case includes its own record fields below and a matching detailed results block.
The 20–30 minute priority schedule follows the cases. Optional extensions can be deferred.

### A. Camera and OCR

#### A1. Camera start, changing picture and release

- Prerequisites: Base startup gates; optional viewer open; stationary cup and notebook; camera pre-aligned.
- Actions: Start camera and accept permission. Point at the cup then notebook without walking. Stop, then restart. Observer watches the viewer.
- Observable expected outcome: Camera started is distinct from Connected to viewer. Upright picture changes; Stop releases the camera indicator and clears/covers the viewer. Restart produces fresh video, never a frozen image labeled live.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### A2. Fresh OCR and viewer independence

- Prerequisites: A1; E1 and F1 printed cards; memory/hosted permission off.
- Actions: Read E1 (ROOM 204) then F1 (ENTRÉE), copying each raw result. Close only the viewer and read E1 again.
- Observable expected outcome: Each activation reads the current sign. OCR works without the viewer. Camera/OCR statuses remain separate. Record exact mistakes, accents and line breaks; never correct the recorded output.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

### B. Read aloud / Stop / Repeat

#### B1. Read aloud / Stop speaking / Repeat

- Prerequisites: Nonempty OCR; matching English voice; E4 long card; voice privacy accepted.
- Actions: Read E4. Activate Read aloud; Stop speaking mid-passage; Repeat. Activate Read aloud quickly again while it is speaking.
- Observable expected outcome: No automatic speech. Actual words are audible; Stop stops Oraya speech promptly while camera remains on. Repeat restarts at the beginning; rapid taps do not queue overlapping playback. Distinguish TalkBack speech from Oraya speech.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### B2. New request and Stop cancel old speech

- Prerequisites: B1; E4 and F1.
- Actions: Play E4. Aim at F1 and Read text while speaking. Play the new result, Stop camera, then restart.
- Observable expected outcome: Old speech stops on the new request. New text waits for explicit playback and cannot be mislabeled old text. Stop cancels speech; restart does not resume it. Completed OCR may stay available to the screen reader until the next camera session clears it.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

### C. TalkBack without looking

#### C1. Independent listening-only task

- Prerequisites: TalkBack on; participant knows swipe/double-tap; E1 pre-aligned on a stationary stand; no coaching.
- Actions: Give only this goal: “Use this page to hear the writing on the sign, then turn the camera off.” Do not name controls. Participant operates by listening without looking; observer records every prompt and action.
- Observable expected outcome: Participant independently discovers camera start, text reading/result and camera stop; understands success and that camera is off. Visual/control-name/touch assistance must be recorded as assisted, not an independent pass. Stop after two minutes if blocked and offer help.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### C2. Understand status and find speech controls by listening

- Prerequisites: C1 attempted; TalkBack on; observer can close/reopen viewer; E4 available.
- Actions: Ask whether the local camera is on and whether the laptop receives video. Close/reopen viewer. Read E4 and ask participant to stop spoken playback and revisit the text using TalkBack, without naming controls.
- Observable expected outcome: Participant distinguishes camera, connection, OCR and speech status. Focus remains predictable; whole OCR is not repeatedly announced. They can stop Oraya speech and reread text without unacceptable interference. Record exact heard messages and assistance.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

### D. Voice question and explicit submission

#### D1. Voice question, transcript review and explicit submission

- Prerequisites: English; browser recognition usable; microphone/provider privacy accepted. Otherwise test typing and mark microphone portion not tested.
- Actions: Ask by voice: say “What does this say?” Stop listening. Review/edit the final transcript. With E1 in view explicitly activate Ask Oraya. Verify nothing was submitted before Ask.
- Observable expected outcome: Listening begins only after activation. Stop retains final words when available. Review/edit works; only explicit Ask runs supported fresh OCR. No fake/general AI answer. Unsupported recognition explains itself and leaves typed input usable.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### D2. Cancel, edits and playback/listening coordination

- Prerequisites: D1 supported; camera active; previously typed “Read this text.”
- Actions: Dictate a different question then Cancel listening. Retry and manually edit while listening. Review the candidate; Use voice transcript only deliberately. Start listening during Oraya playback.
- Observable expected outcome: Cancel preserves the previous question. Final speech never silently overwrites manual edits. Use voice transcript does not submit. Starting listening stops Oraya playback. Stop/Cancel listening ends microphone work without ending camera streaming.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

### E. English / French

#### E1. French interface, questions and unmodified OCR

- Prerequisites: English OCR from E1 visible; F1–F4; inspect French voice/recognition availability, do not assume it.
- Actions: Select Français without restarting camera. Inspect the unchanged English OCR; read F1–F3. Type “Que dit ceci ?” and Demander à Oraya. Optionally dictate/review that phrase. Try Lire à voix haute, Arrêter la lecture, Répéter.
- Observable expected outcome: French labels, statuses, notices and focus are understandable; camera continues. English OCR is not translated. Record French accents/errors verbatim. Recognition uses French if supported. Playback uses a matching French voice or explains its absence; an English voice does not prove French playback support.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### E2. Language switching during work and reload

- Prerequisites: Both language controls reachable; speech/listening/request can be interrupted naturally.
- Actions: Switch language during speech, dictation and, if possible, just after an Ask/OCR starts. Reload once. Do not artificially slow the application; mark a too-fast in-flight subcase not tested.
- Observable expected outcome: Pending work cancels; no stale answer/transcript/speech resumes. Typed question and camera survive language switch; raw completed OCR stays unchanged. Reload retains language only, clears temporary questions/results, resets consents off and requires explicit camera Start.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

### F. Memory / history — gated

#### F1. Explicit memory, repeated observations and empty OCR

- Prerequisites: ALL Section 5 gates and separately authorized live writes; disposable public-sign session; retention/cleanup effects reviewed. Otherwise SKIP F.
- Actions: Read E1 with Remember off. Enable Remember and wait for confirmation. Read E1 twice and a blank surface. Disable Remember and read F1. Observer verifies authorized scoped counts.
- Observable expected outcome: Only post-consent captures save; save success follows commit. Two repeated views at distinct times are distinct observations; successful empty OCR is separate from failure. Off stops future capture storage. Log “Text read, but not saved” independently from OCR success.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### F2. History, keyword/time filtering and past playback

- Prerequisites: F1 saved known observations; authorized cookie retained; matching voice for playback.
- Actions: Camera and Remember off: open Recent captures and play selected past text. Ask “What was the last text you read?”, “Read the previous capture.”, “Find earlier text containing ROOM.” and the last-five-minutes form. Use inclusive From/To receipt times around a known observation. In French try “Trouve du texte contenant ÉCOLE.”; do not expect a match unless that text was saved.
- Observable expected outcome: Past captures are clearly labeled, with approximate phone time versus server receipt. Last/previous refer to saved observations, including empty ones. No fresh OCR/capture for history. Keywords are literal, not semantic; receipt bounds are inclusive. No-match, empty and database error differ.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### F3. Recovery, fixed retention and consent reset

- Prerequisites: F1/F2; unexpired session; same browser/cookie.
- Actions: Reload and recover history without enabling Remember. Verify expiry is unchanged. If separately authorized and time allows, stop/relaunch only the known memory server with the same configuration and repeat.
- Observable expected outcome: History can recover with Remember off; no automatic camera/speech restart; expiry does not extend. Record server-restart recovery separately if omitted. Never export/copy the recovery cookie.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### F4. Clear confirmation and scoped deletion

- Prerequisites: Separate deletion approval for this disposable session only; known rows/images; unrelated-data baseline verified locally.
- Actions: Open Clear session memory and Keep saved captures. Verify nothing deleted. Reopen and Delete saved captures only for the disposable current session. A pending-save/clear race is an optional separately timed extension.
- Observable expected outcome: Cancel preserves data. Confirmed clear disables memory and removes only current-session owned rows/images; cleared data cannot return from a late save. Temporary displayed OCR may remain. Partial failure is honest/retryable. Verify unrelated still/video/other-session data unchanged without sharing it. Never force SQL/file deletion.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

### G. Failure recovery

#### G1. Empty OCR versus failure

- Prerequisites: Base gates; unprinted back of sheet; memory off.
- Actions: Read the completely blank surface, then E1.
- Observable expected outcome: Successful empty OCR says “I couldn’t read any text in this image.” or localized equivalent. It is distinct from a worker/server error, never old text. The next printed sign can succeed. Participant can explain the difference by listening.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### G2. Camera/microphone denial and typed fallback

- Prerequisites: Operator can safely change and restore only this site’s permissions manually; participant agrees to permission dialogs.
- Actions: Deny camera once on Start and listen to guidance. Restore permission and retry. Separately deny microphone for Ask by voice, then type “What does this say?” and explicitly Ask with camera active.
- Observable expected outcome: Camera denial gives actionable guidance, not empty OCR. Microphone denial keeps typed Ask usable, without repeated permission prompts. Record restored settings. If permissions cannot safely be reset, mark those subcases not tested. Do not change certificate trust.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### G3. Viewer/server connection loss and recovery

- Prerequisites: Camera streaming; safe dedicated test Wi-Fi; no other critical laptop network use.
- Actions: Close/reopen viewer first. Then briefly disconnect/reconnect laptop Wi-Fi while leaving the server process alone and phone foreground. Follow status and explicitly restart camera if needed.
- Observable expected outcome: Viewer-only loss is not falsely called camera-off. Signaling loss is announced once per loss; phone releases camera, viewer clears/covers stale picture. Recovery is understandable. If IP changes, stop and redo certificate gates; never bypass TLS.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### G4. Cancel, Stop/restart and background lifecycle

- Prerequisites: Base gates; two signs; naturally interruptible request; memory off.
- Actions: Begin Ask/OCR; use Cancel request when available, otherwise Stop camera. Restart, read a different sign. Switch apps briefly and return. Stop during playback/listening too.
- Observable expected outcome: Stop remains usable. Old responses/transcripts/speech never reappear in the new session. Backgrounding stops active camera; return needs Start. Microphone work ends on Stop/page departure. If operation finished before interruption, mark stale-response subcase not tested.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

#### G5. Unsupported history and unavailable visual provider

- Prerequisites: Hosted forced off; memory may remain unavailable; camera initially stopped.
- Actions: Ask “What was on the door?”. With camera active optionally Ask “Describe this image.” without hosted permission. Return to “What does this say?” on E1.
- Observable expected outcome: Unsupported past question never becomes a fresh capture. General visual answers are honestly unavailable, not a successful scene answer, and OCR remains usable. This verifies routing/unavailability only. Real visual AI inference stays UNVERIFIED; do not enable a provider.
- Result: **PENDING** → [ ] PASS [ ] FAIL [ ] NOT TESTED. Independent completion: [ ] yes [ ] assisted [ ] incomplete.
- Response time(s): ______. Exact error/status: ______. Assistance needed (type/count): ______.

## 5. Live MySQL prerequisites — F is optional and separately gated

**Do not run database commands, migrations, writes or deletion for this preparation.**
For the later physical session, F is NOT TESTED unless an operator separately authorizes
live database testing and verifies these gates before the participant arrives:

1. Existing local MySQL service reachable and the intended existing database/account
   confirmed locally. Passwords are entered only at local prompts, never in URLs,
   commands, files, logs or results. No credentials are requested by this handoff.
2. Additive migrations **002_live_memory.sql then 003_live_memory_retention.sql** are
   already correctly applied. Migration 001 is for recorded videos, not required by
   the live tables; the still-image frames table is not used for live memory. Do not
   alter still/video records. 003 backfills session expiry and has implicit DDL commits.
   Neither migration is safely repeatable blindly; inspect partial applications first.
3. live_sessions has the non-null expires_at_utc and ix_live_expiry index from 003;
   live_observations has its scoped identity/receipt indexes and foreign key from 002.
4. Actual app account has SELECT/INSERT/UPDATE/DELETE on live_sessions and
   SELECT/INSERT/DELETE on live_observations. Review existing grants locally; do not
   grant extra privileges blindly or change unrelated tables/accounts for the session.
5. Managed E:\Oraya\data\live_memory is writable and within limits. Use ONE configured
   server per database/managed root, not several ports. Starting with --enable-live-memory
   can create session metadata during recovery AND runs expiry cleanup every 60 seconds,
   **even while Remember is off**. Review/preserve existing live data and authorize those
   effects first. Expired legacy live data may be removed. If this is unacceptable, skip F.
6. Same trusted phone browser profile retains its secure HttpOnly recovery cookie.
   Recovery is scoped to that authorized unexpired session, never a user-entered session ID. Keep the same phone URL origin/IP during F: a different IP/hostname has a different browser cookie scope and cannot be assumed to recover prior history.
   No cookie copying, exporting or cross-session browsing. Memory is off after rejoin/reload.

### Later operator commands (documented, not executed)

Read-only schema/grant inspection first, after separate local authorization:

```powershell
$orayaMysql = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe'
$orayaDbUser = Read-Host 'Existing application database account (enter locally)'
& $orayaMysql --host=127.0.0.1 --port=3306 --user=$orayaDbUser --password --database=oraya --execute="SHOW TABLES LIKE 'live_%'; SHOW CREATE TABLE live_sessions; SHOW CREATE TABLE live_observations; SHOW GRANTS;"
```

check_database.py checks the existing frames table only; it does not prove the live
schema, privileges, save commits or file cleanup work. If migrations are absent, defer
F and arrange an explicitly authorized operator preparation outside the timed session.
Exact apply-once commands for that later preparation, only after partial-state inspection:

```powershell
$orayaDbAdmin = Read-Host 'Authorized schema administrator account (enter locally)'
# ONLY if 002 is absent and schema state has been reviewed:
& $orayaMysql --host=127.0.0.1 --port=3306 --user=$orayaDbAdmin --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/002_live_memory.sql"
# ONLY after complete 002, if 003 is absent and partial state reviewed:
& $orayaMysql --host=127.0.0.1 --port=3306 --user=$orayaDbAdmin --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/003_live_memory_retention.sql"
```

Do not batch these blindly after an error; DDL may already have committed. Privilege
adjustments are an administrator's separate task using the actual account/host from
local grants. After successful schema/grants/retention review, stop only the verified
base Oraya server with Ctrl+C, recheck 8443, then use the base launch variables from
Section 2 and the existing authorized app account:

```powershell
$env:ORAYA_OPENAI_ENABLED = '0'
$orayaDbUser = Read-Host 'Existing application database account (enter locally)'
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --host '0.0.0.0' --port 8443 --lan-ip $orayaLanIP --cert-dir $orayaCertDir --enable-live-memory --memory-retention-hours 24 --db-host '127.0.0.1' --db-port 3306 --db-user $orayaDbUser --db-name 'oraya'
```

The server prompts privately through getpass. A memory-unavailable startup message
means F prerequisites did NOT pass, even if camera/OCR continue. Never claim a save
from a checked checkbox alone: wait for confirmation and verify scoped observation
counts locally with the existing migrations/verify_live_memory.sql after reviewing
its session-ID placeholder. Do not paste unrelated OCR, session cookies or file paths
from other sessions into the participant record.

Storage/lifecycle for participant explanation: only new captures after acknowledged
Remember enable can save image, OCR and timestamps/provenance. Disable stops future
storage and keeps old records. Questions/audio/answers are not stored. Successful
empty OCR is a saved observation; processing failure is not. Two times are distinct:
phone capture is approximate/untrusted, server receipt is trusted UTC. Keyword/time
history uses literal substring matching under existing MySQL collation, not semantics.
Past-capture speech is labeled with time and never describes the current scene.

Default fixed expiry is 24 hours, not renewed by reload/save; allowed configuration
is 1–168 hours for NEW sessions. Cleanup is bounded to four expired sessions per
60-second pass, at most 60 owned files per session; it cannot run while server/DB is
off. This is not guaranteed wall-clock erasure. Limits include 50 observations/session,
2 MiB/image, 4096 pixels/side, four million decoded pixels, 512 MiB/500 images managed
globally and 60 files/session. Do not fill storage or wait for retention during a
20–30-minute session. Clear affects only the authorized session and may report partial
failure; retry only through its UI, never arbitrary SQL/filesystem deletion. The
current displayed OCR may remain temporarily after Clear and is not proof of a saved row.

## 6. Prioritized 20–30 minute participant session

Complete network/certificate/port/printing and optional DB gates BEFORE the clock starts.
Use TalkBack from the start. A facilitator may do the technical A1 sanity check before
the participant sees the controls; record it as operator setup, not independent use.
Do not teach control locations before C1. If HTTPS is blocked, stop the physical session
and mark cases not tested rather than using certificate bypasses or mock audio.

| Minutes | Priority and task | Record |
| --- | --- | --- |
| 0–2 | Participation/privacy, versions, pre-aligned E1 and camera initially off | Setup assistance and whether provider voice/mic use accepted |
| 2–8 | **C1 then C2**: independent listening-only read/stop; understand camera versus viewer status | Completion without prompts, exact spoken status, focus, interference |
| 8–12 | A2 + B1/B2 essentials: current sign changes, viewer-independent OCR, Read aloud/Stop/Repeat, new-request cancellation | Raw OCR and latency; actual audible behavior, not a mock |
| 12–16 | D1; D2 Cancel/edit if recognition works, otherwise typed fallback | Real mic/transcript versus typed path separately |
| 16–20 | E1; E2 switch during speech/request if naturally possible | French accents, labels/voice availability, retained raw English, stale-work behavior |
| 20–24 | G1 and G4 first: blank versus error, Stop/restart and cancellation | User comprehension and camera/mic indicators |
| 24–27 | Record issues, participant feedback and shutdown | Camera/speech/mic stopped; own server exited |
| Optional to 30 | If ALL DB gates were cleared in advance, choose a brief F1/F2 demonstration; otherwise G2 or G3 | Omitted/subcases NOT TESTED; do not squeeze schema setup into this time |

Do not try to complete all 19 cases by rushing. Defer extended D2/E2, actual permission
reset, network loss and F3/F4 to a follow-up when needed. A brief F demonstration does
not count as full MySQL/recovery/deletion verification. Keep general visual AI, live
hosted inference and all iPhone/VoiceOver checks **PENDING / SKIPPED**. Do not enable an
external provider, request keys, add services or perform navigation tasks.

## 7. Stop and leave the test safely

1. Activate Stop listening or Cancel listening, then Stop speaking and Stop camera.
   Confirm microphone/camera indicators are released and viewer is cleared/covered.
2. Clear a diagnostic preview if used. Close the phone/viewer pages; no automatic
   restart is expected. Only language preference and an optional authorized memory
   recovery cookie may remain. Ask before deleting any explicitly saved test session.
3. Press Ctrl+C in **this verified Oraya server's terminal**. This closes its OCR worker
   and optional memory maintenance. Do not terminate unrelated processes or run a
   blanket Python kill command. Recheck port 8443 and identify any remaining owner.
4. Restore site permissions changed for G2 to their prior settings. Restore test Wi-Fi
   if disconnected; do not alter certificate trust or firewall rules as cleanup.
5. Preserve the filled results and only sanitized, non-sensitive sign/diagnostic evidence.
   Record whether any synthetic memory was retained or explicitly cleared. Do not delete
   existing project data, still images, recorded-video runs or other sessions.

## 8. Preparation verification (not participant results)

Current scripts/controls and test prerequisites were inspected, both interpreter paths
and server imports checked, cached model checksums/CPU provider verified, and fresh
network/port/public certificate metadata inspected. The 19 cases were checked against
actual labels/intents/state handling. No concrete application defect blocking the
planned tests was identified; the immediate blocker is current IP/certificate mismatch.
No production application code changed, so no full regression suite was rerun.
Printable HTML/PDF rendering and template integrity were checked separately. The
physical/audio/TalkBack/live-database/real-provider/iPhone result fields remain pending.


## 9. Printable ground truth

A4 portrait, actual size/100%, browser headers/footers off; two pages. A PDF and
self-contained printable HTML use installed Arial with no network assets. Capture
one bordered target at a time; cover ID labels/other cards so they do not contaminate
the reference. Use an unprinted reverse side for G1. Line wrapping may differ from
OCR region line breaks: preserve the engine output exactly, then note differences.

- **E1**: ROOM 204
- **E2**: LIBRARY OPEN
- **E3**: PLEASE KEEP THIS TABLE CLEAR
- **E4**: This is a printed reading test. The cup and the notebook stay on the table. Read the words exactly as they appear. Stop speaking when asked, then repeat from the beginning. No question is answered automatically.
- **F1**: ENTRÉE
- **F2**: CAFÉ OUVERT
- **F3**: BIBLIOTHÈQUE
- **F4**: Ceci est un test de lecture imprimée. Le café est ouvert. La bibliothèque est fermée. Le garçon laisse son cahier sur la table. Écoutez les mots reconnus, arrêtez la lecture, puis répétez depuis le début.


### Handoff artifact checks

All 19 case IDs match the results template, all begin pending, and each includes
prerequisites, actions, expected outcomes, response time, errors and assistance fields.
Eight documented PowerShell blocks parsed without execution; the public-only certificate
check was exercised and correctly returned BLOCKED for the observed uncovered Wi-Fi IP.
The print sheet has two A4 pages and eight targets matching this ground truth. Both PDF
pages were rendered with existing Poppler and visually inspected for intact text/accents,
legibility and clipping. Bundled pdftotext is unavailable, so no PDF text-extraction pass
is claimed; source/HTML target checks plus PDF visual review were used. No package was
installed. Local artifact QA evidence is under tmp/pdfs/handoff-checks.json and the
sheet-1.png / sheet-2.png previews; these are not physical participant results.

## Additive visual-memory schema follow-up — 28 November 2026

Migration `005_visual_observation_fields.sql` adds nullable saved scene/object evidence fields. It has not been applied. Do not run it as part of physical-test preparation. An authorized database operator must first back up and review the additive SQL, apply it only after confirming existing schema state, then verify columns/check constraint and test scoped save, semantic retrieval, clear-session deletion, and expiry on non-production data. Do not delete or rewrite existing records.
## Android Chrome / Samsung and iPhone Safari PWA checks — 28 November 2026

Record PASS / FAIL / NOT TESTED separately for Android and iPhone. These steps are not complete until physically performed.

### Prepare the phone and server

1. Connect laptop and phone to the same trusted Wi-Fi. Start Oraya over HTTPS using a certificate whose SAN matches the laptop LAN IP. For a durable installed shortcut, use a stable private room token (at least 16 ASCII characters) and retain it locally; for example, adapt the already approved launch command in `live-demo/README.md` with `--room '<private stable token>'`. Never put the token in a public report or screenshot.
2. On Android, install the Oraya public CA certificate and trust it using the device Settings steps in `live-demo/README.md`. On iPhone, install the CA profile, then enable full trust under Settings > General > About > Certificate Trust Settings. Do not bypass TLS warnings. Confirm the phone's clock and IP SAN.
3. Open the complete paired phone URL on Android Chrome (test Samsung separately) or iPhone Safari. Confirm Oraya shows connected, choose English/French, and inspect at 320 px equivalent / portrait / landscape. Confirm no horizontal scrolling or clipped controls.

### Android Chrome and Samsung

1. Activate Start camera; allow camera permission. Confirm the preview appears, read one printed page, stop camera, restart it. Deny permission once on a second run; verify the browser explains the failure and offers the browser/site settings recovery path.
2. Test typed questions. Test Ask by voice with microphone permission granted, denied, and revoked in Chrome site settings. If speech recognition is unsupported/unavailable, verify Ask by voice is disabled with a clear explanation and typed questions still work. Try English and French; browser voice availability and recognition accuracy vary by model/network.
3. Test Read aloud, Stop speaking and Repeat with each available installed voice. Test with TalkBack on and off; verify focus order, live statuses, no overlapping speech, and usable touch targets.
4. In Chrome's menu choose Install app/Add to Home screen, or use the in-page Install Oraya prompt if shown. Close the browser, launch the icon, verify it opens the paired simple screen, camera permission, and TLS. Lock the screen/background the PWA, return and test camera/request recovery. Turn Wi-Fi off: confirm the static shell opens but server OCR/history are unavailable with an understandable message; restore Wi-Fi and explicitly retry.
5. Restart Oraya with the same stable `--room`; confirm the shortcut reconnects. If a new pairing code was used, open the new full pairing URL and replace/update the installed shortcut. Verify no image/query/observation appears after reload except content deliberately retrieved from server memory.

### iPhone Safari

1. Repeat camera permission allow/deny, still capture and reading, speech output, and microphone recognition checks in Safari. Safari recognition may be unavailable; typed questions must remain usable. Check the iOS camera/microphone indicators and local-network prompt where shown.
2. Tap Share > Add to Home Screen. Launch Oraya from its icon and verify the paired session, standalone layout, language labels, camera prompt, and speech controls. If camera permission is requested again, make the choice and record it.
3. Enable VoiceOver and complete camera start, Read text, typed question, memory/history availability status, Read aloud/Stop/Repeat, Settings and language selection without sighted help. Confirm focus returns after browser permission prompts and app switching.
4. Lock the phone and background Safari/PWA during camera preview, OCR request, and speech recognition. On return, check whether the session is still active; stop/restart camera or explicitly retry if it was interrupted. Test offline shell and online recovery as on Android.

### Record limits and outcomes

Write OS/version, browser/version, phone model, certificate-trust result, permission outcome, exact announcements, recognition/synthesis availability, installation result, offline result, server restart result, and TalkBack/VoiceOver task completion. Record recognition failure as a supported fallback when typed questions still work. These checks validate assistive reading and camera controls only, not navigation or obstacle avoidance.
# One-photo obstacle-check test (not a navigation trial)

Use only a stationary, controlled indoor setup with a sighted safety partner
and consenting participants. Do not ask a blind participant to walk, approach,
or avoid any object based on Oraya's output. Never test near roads, stairs,
moving equipment, or other hazards.

1. Start the configured Oraya server; on the Samsung, connect in Settings and
   verify Gemini is configured. Explicitly enable Gemini permission. Confirm
   the app announces the one-photo obstacle-check progress and the live-warning
   limitation before the answer.
2. From a fixed standing/sitting position, point at a large, stationary object
   in the image. Activate **Check for visible obstacles**. Record the exact
   spoken answer, response time, whether the object was missed/misdescribed, and
   whether its position in the image was sensible. Do not treat the result as a
   reliable distance or path assessment.
3. Repeat with an empty-looking scene, an object partly out of frame, poor
   lighting, and clutter. Record false positives, omissions, uncertainty
   wording, and whether **Stop speaking** and **Repeat the last answer** work.
4. Repeat with TalkBack enabled and in French; verify button name, focus order,
   progress announcement, question completion/error feedback, and French speech.
   Do not mark physical accessibility verified unless a user completed the
   tasks independently with consent and the procedure documented.
5. Disable Gemini permission and disconnect the server. Confirm the app gives
   a clear spoken recovery message and does not claim to have checked for
   obstacles. This check requires backend + internet + Gemini and is not an
   offline feature.

This procedure evaluates a one-photo scene description only. It does not
validate an obstacle detector or independent navigation.
