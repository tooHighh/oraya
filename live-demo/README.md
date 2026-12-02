> Closeout update, 26 November 2026: generated historical answers are now implemented behind separate selected-text Gemini consent. See [HISTORY_ANSWERING.md](HISTORY_ANSWERING.md) and [CODING_HANDOFF.md](CODING_HANDOFF.md). Earlier statements that historical generation is unimplemented describe the previous stage. Final real MySQL cleanup and real text-only inference remain pending private reports.

> Current provider checkpoint — 26 November 2026: Google/Gemini is selected for normal server launches. See [GEMINI.md](GEMINI.md) for private setup, unpaid-tier consent and the one-shot smoke test. Hosted processing stays off by default; OpenAI is not a fallback. Earlier OpenAI/unconfigured statements below describe prior milestones. Real Gemini inference is pending the user’s private terminal result.

# Oraya accessible local camera demo

Portable hosted deployment is now prepared while the private local HTTPS mode
remains available. See [`../deploy/DEPLOYMENT.md`](../deploy/DEPLOYMENT.md) for
the container stack, secret handling, database setup, HTTPS, and remote-phone
instructions. The deployment has not been published or connected to a paid
service.

English/French language selection, supported questions, OCR evidence and pending bilingual tests: [LANGUAGES.md](LANGUAGES.md).

The phone browser supports foreground use in Android Chrome (including Samsung phones) and iPhone Safari when the local HTTPS certificate is trusted. It sends optional video directly to one laptop browser using WebRTC. Samsung Internet and other browsers may work but are not part of the compatibility target.
Python's standard library serves HTTPS and relays signaling messages via small
same-origin polling requests. The server does **not** carry or save video.
Camera/WebRTC video uses no microphone. There is no public STUN/TURN service,
framework, or runtime package installation. Either page can open first.
The phone also has an on-demand **Read text** action, using the existing local
RapidOCR environment. Manual recognition remains the default. Optional Automatic capture explicitly enables bounded selected-frame local OCR; no video recording is performed.
The phone camera and OCR work without an open laptop viewer. Live video is
off until the phone user separately enables **Allow live video to the connected
laptop viewer**. Camera access alone does not start WebRTC. If the viewer leaves,
Oraya turns video sharing off and leaves phone reading running; reconnecting a
viewer does not resume video until the user enables sharing again. OCR, Gemini,
memory, semantic retrieval, and speech are available through the phone session
without viewer presence.
See [READ_TEXT.md](READ_TEXT.md) for the Read text setup, limits, automated checks,
and pending physical accessibility test.
The phone now offers explicitly activated **Read aloud**, **Stop speaking**, and
**Repeat** using browser speech synthesis. Video/OCR stay local; browser voices
may use an external voice service. See [SPEECH.md](SPEECH.md) for controls, privacy
limitations, test evidence, and separate pending Samsung/TalkBack and iPhone tests.

## Current setup on this laptop

- Wi-Fi IPv4 confirmed with `ipconfig`: **192.168.1.2** (23 November 2026).
- A local CA and 30-day server certificate have already been generated in `certs-192.168.1.2-20261123`; the original `certs` folder is preserved.
- Certificate SANs cover **192.168.1.2**, **127.0.0.1**, and **localhost**.
- No Windows/phone trust store or firewall settings were changed automatically.
- Server tests are stopped after verification; launch it below for the phone test.
- The CA's private signing key was discarded, not saved. Keep `server-key.pem`
  private; transfer only the public `oraya-local-ca.crt` to the phone.
- CA certificate SHA-256:
  `E37A7810B9A5890AC482B6ADE200FEC07EF824E18D9F5B45D6E630E7C4939E31`.

## 1. Trust the public CA

On Windows, review and import this project's public CA into the **current user's**
root store. Run this yourself in the VS Code PowerShell terminal:

```powershell
Set-Location 'E:\Oraya'
Import-Certificate -FilePath '.\live-demo\certs-192.168.1.2-20261123\oraya-local-ca.crt' -CertStoreLocation 'Cert:\CurrentUser\Root'
```

On Android, use USB file transfer to copy
`E:\Oraya\live-demo\certs-192.168.1.2-20261123\oraya-local-ca.crt` into the
phone's Downloads folder. On the phone, open **Settings → Security and privacy →
More security settings → Encryption and credentials → Install a certificate →
CA certificate**, select the copied certificate, and review/confirm installation.
Labels vary by manufacturer: search Settings for **CA certificate** if needed.
Select the Oraya CA, not a VPN/client certificate. You may need the phone's PIN.
Reopen Chrome after installation. This is for the browser demo, not an Android APK.

Reference: [Google Android certificate installation instructions](https://support.google.com/pixelphone/answer/2844832).
Chrome considers locally managed roots; see its
[certificate verifier FAQ](https://chromium.googlesource.com/chromium/src/+/a409df55512b6e330e488c1146f84ba0dba7dd76/net/data/ssl/chrome_root_store/faq.md).

Do not bypass a certificate error. Confirm the phone clock, CA installation, and
the exact IP in the URL. A managed phone may prohibit installing a personal CA;
use an unmanaged test phone rather than changing management/security policies.

## 2. Start the local server

Put both devices on the **same trusted Wi-Fi**. Use these exact commands with the
existing certificate and the current IP:

```powershell
Set-Location 'E:\Oraya'
& 'E:\Oraya\.venv\Scripts\python.exe' -B '.\live-demo\server.py' --cert-dir '.\live-demo\certs-192.168.1.2-20261123' --lan-ip '192.168.1.2' --room 'YOUR_ROOM_CODE'
```

Open in the laptop's Edge or Chrome:

**https://localhost:8443/viewer?room=YOUR_ROOM_CODE**

Open in Android Chrome:

**https://192.168.1.2:8443/phone?room=YOUR_ROOM_CODE**

Tap **Start camera**, then allow camera access. The rear camera is preferred,
not required; a device without one may use its other camera. Tap **Stop camera**
to release all camera tracks. **Ctrl+C** in the server terminal stops the server.
The pages detect that loss; the phone releases its camera and the viewer clears.

The room code pairs this one phone/viewer. Anyone on the LAN with the full link
can join a vacant role, so share it only with the intended devices. Omit `--room`
to get a new randomly generated pairing code; use the two URLs printed by the
server in that case. Only one page per role is allowed. Close duplicates and wait
up to eight seconds for a disconnected page's lease to expire.

The server binds local interfaces and rejects non-private peer addresses. No port
forwarding or tunnel is needed or intended. Same-origin/token checks protect the
signaling endpoints. Only five explicitly listed page/assets paths are served;
certificates, keys, Python files, and the rest of Oraya are not exposed.

### If Wi-Fi access is blocked

In an **administrator** PowerShell terminal, on a trusted Private-profile network,
this optional rule permits only local-subnet HTTPS traffic to this Python process:

```powershell
New-NetFirewallRule -DisplayName 'Oraya Live HTTPS (Private LAN)' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -Profile Private -RemoteAddress LocalSubnet -Program 'E:\Oraya\.venv\Scripts\python.exe'
```

This rule has **not** been applied. Keep Windows network protection enabled. If
Edge/Chrome asks for private-network access during WebRTC, handle that permission
locally. Video uses direct local ICE/UDP candidates; a TCP HTTPS rule alone cannot
guarantee UDP connectivity. If signaling works but video does not, check browser
private-network permissions, host firewall rules, VPN routing, and Wi-Fi client
isolation with the network owner. Do not add public-network rules. University/guest
Wi-Fi can block device-to-device traffic even on the same SSID; a trusted home
Wi-Fi is the simplest physical test. Cross-network/NAT traversal is out of scope.

### If the laptop IP changes or the certificate expires

Run `ipconfig` and find **Wireless LAN adapter Wi-Fi → IPv4 Address**, not either
VMware adapter. Generate a **new directory** of certificates for that actual IP.
The setup script refuses to overwrite an existing directory.

This laptop already has PowerShell 7.6.9 bundled at the following path. Example
for regenerating certificates for the current IP (choose a fresh directory each time):

```powershell
Set-Location 'E:\Oraya'
& 'C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe' -NoProfile -File '.\live-demo\setup-https.ps1' -LanIP '192.168.1.2' -OutputDirectory '.\live-demo\certs-new'
Import-Certificate -FilePath '.\live-demo\certs-new\oraya-local-ca.crt' -CertStoreLocation 'Cert:\CurrentUser\Root'
& '.\.venv\Scripts\python.exe' -B '.\live-demo\server.py' --cert-dir '.\live-demo\certs-192.168.1.2-20261123' --lan-ip '192.168.1.2' --cert-dir '.\live-demo\certs-new' --room 'YOUR_ROOM_CODE'
```

Replace the IP in **both** commands when using another Wi-Fi. Install the new
public CA on the phone too, and use the server's new phone URL. The server checks
the public certificate's IP SAN before opening its listener. Certificate creation
uses .NET, with Basic Constraints, key usage, server-auth EKU, SKI, AKI, and IP SANs.
It does not need OpenSSL, mkcert, or an installed Python package. No installation
was blocked or needed here. If PowerShell 7.5+ is unavailable on another Windows
installation, the exact VS Code terminal installation command is:

```powershell
winget install --id Microsoft.PowerShell --exact --source winget
```

Then use `pwsh -NoProfile -File ...` for the setup script; Windows PowerShell 5.1
does not provide the required APIs. CA trust is a separate manual step.

## Accessibility and state behavior

- Native buttons, visible accessible names, at least 76px target height,
  high-contrast colors, clear keyboard focus, and Start → Stop focus order.
- Controls remain in the focus order using `aria-disabled`; inactive actions
  do nothing. Screen readers can hear why a control is unavailable.
- Camera permission is requested **only** after activating Start camera. Its WebRTC
  capture always uses audio:false. Optional browser question dictation requests
  listening separately, only after Ask by voice. Stop also cancels a pending start; if a permission request resolves
  later, its tracks are stopped rather than being attached.
- Rapid restarts wait up to one second for the previous camera to release. A
  recent busy-device error gets one bounded retry; permission denial is not retried.
- Separate polite, atomic camera, OCR, and speech status regions change for
  meaningful events. Recognized text is never copied into a live region. Question
  input has a separate status; interim/final question text is not a live region.
- **Camera started** means the local camera is running. **Connected to viewer**
  is only announced after the viewer reports receiving/displaying video frames.
  Establishing signaling/ICE alone is not presented as successful video delivery.
- Lost connection is announced once per loss. Viewer reload/rejoin reconnects
  while the phone camera remains active; failed RTC connections can be restarted
  with Stop then Start. Server loss stops the phone camera and retries signaling.
- The viewer clears the video on Stop/disconnection. Its fresh-frame watchdog
  covers a stalled image within about three seconds; a frozen image is not left
  labeled live. Fresh frame delivery restores the picture/status.
- `autoplay muted playsinline` supports mobile browser behavior. If playback is
  blocked, a **Show live video** button is provided. No audible media is needed.
- An active phone camera stops when its page goes into the background. Returning
  does not restart it automatically; activate Start again. Keep both devices awake
  and pages in the foreground for the demo.

## What was tested

- Python tests cover signaling roles, either opening order, message order,
  stop/restart messages, single lost-peer notification, session expiry, CA-chain
  and IP verification, wrong-host rejection, same-origin/token protections, and
  private-file exclusion. TLS clients trust the local CA explicitly, without
  changing the Windows trust store.
- Local Wi-Fi-IP HTTPS `/health` succeeded from this laptop with **CA and hostname
  verification enabled**. This does not test another physical device or firewall.
- Isolated headless Edge/Chromium with a **synthetic camera** verifies actual
  inbound decoded frames and changing pixels, both opening orders, camera release
  on Stop, restart, watchdog covering, viewer reconnection, single loss announcement,
  accessible button names and keyboard order, simulated permission denial,
  cancellation of a pending start, and server-loss cleanup.
- The deterministic camera fixture uses native canvas-capture video tracks.
  Camera acquisition and permission responses are stubbed; WebRTC transport,
  receiver decoding, changing-pixel checks, and synthetic track release are real.
  This does not verify physical getUserMedia permission dialogs or camera hardware.
- Only the isolated browser test uses `ignoreHTTPSErrors`; physical pages never
  use a certificate bypass. Tests emulate both pages being foreground on separate
  devices; real mobile visibility/background behavior is not verified. Mobile layout and synthetic viewer screenshots are
  under `test-output`. User screenshots separately confirmed real Samsung video
  and on-demand OCR. TalkBack usability, browser speech, and iPhone Safari/VoiceOver
  remain **PENDING** until a person performs those checks.

Re-run available checks from Oraya:

```powershell
& '.\.venv\Scripts\python.exe' -B -m unittest discover -s live-demo -p 'test_*.py' -v
$env:ORAYA_PLAYWRIGHT_PACKAGE = 'C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
node '.\live-demo\test_browser.cjs'
```

The browser tests use a separate temporary Edge profile, fake camera, loopback
HTTPS test server on port 18443, and generated screenshots/results only. They
close their browser and server afterward. No real camera or existing profile is used.

## Short physical acceptance test — PENDING

1. Install the public CA on both devices; start the server and open the laptop
   viewer URL. Enable TalkBack on Android, then open its phone URL in Chrome.
2. By listening, navigate to **Start camera** and double-tap. Allow the permission
   prompt using TalkBack. Hear **Camera started** first, then **Connected to viewer**
   once the laptop actually receives frames.
3. Point at two visibly different objects. A laptop observer confirms the picture
   changes and remains upright (screen rotation/camera selection are device tests).
4. By listening, find **Stop camera** and double-tap. Confirm the phone camera
   indicator goes off and the laptop shows a stopped/waiting cover, not a live label
   over a frozen picture. Start again and verify video resumes.
5. Close/reopen the laptop viewer and briefly disconnect Wi-Fi: check that a loss
   is announced once and the shown message gives an action. Keep server testing
   separate: Ctrl+C should cause phone camera release and viewer clearing.
6. Repeat with phone first, then laptop viewer. Record device/browser versions and
   any TalkBack focus or permission-dialog issues. All these physical checks remain pending.

For later iPhone testing, install the public CA profile, then enable its full trust
in **Settings → General → About → Certificate Trust Settings** as explained by
[Apple](https://support.apple.com/en-us/102390). Repeat the same acceptance test with
Safari and VoiceOver. Certificate profile installation, rear-camera choice, orientation,
autoplay, background behavior, and VoiceOver announcements are **not yet verified**.

## Question input and captured text-reading responses

The phone has a labeled editable question field and optional **Ask by voice**,
**Stop listening**, and **Cancel listening** controls. Typing needs no microphone.
Voice recognition starts only on activation, uses English (en-US), and may send
microphone audio to a browser provider. It is not guaranteed offline or supported
in every browser. Ask Oraya handles only predefined reading requests using a fresh capture and
existing OCR. No general AI answer, question/audio backend route or persistence
is added. See [QUESTION_INPUT.md](QUESTION_INPUT.md) for editing,
Stop/Cancel, privacy, automated evidence, and pending device checks.

See [ANSWERING.md](ANSWERING.md) for exact phrases, captured evidence, explicit
answer playback, test scope and pending Samsung acceptance.

## Optional live-session memory

[LIVE_MEMORY.md](LIVE_MEMORY.md) documents the
new explicit Remember this session opt-in. Only new camera images, raw OCR and
times/provenance can be saved to separate live MySQL tables. Question/audio data
and answer wrappers remain temporary. History and clear are authorized-session
only. Live MySQL migration/testing is pending; no database was connected during
implementation. With memory off or unavailable, normal OCR still works.


Live memory recovery now uses a Secure HttpOnly SameSite cookie. Reload/restart
restores authorized history with Remember OFF. Default session retention is fixed
24 hours (configurable 1–168); bounded expired-data cleanup requires the configured
server. Apply additive migration 003 after 002 before the later live test. See
[LIVE_MEMORY.md](LIVE_MEMORY.md) for cookie loss/expiry, exact commands and pending
MySQL/physical checks. No general AI or semantic retrieval was added.


Ask Oraya also supports conservative saved-text history requests (last, previous,
literal keyword and last five minutes) plus accessible structured selection.
History works with camera/consent off, returns past capture times/references, and
revalidates selected observations before display/playback. This is deterministic
retrieval, not AI scene reasoning or semantic search. See ANSWERING.md for exact
phrases, privacy/bounds, server restart and pending live/physical acceptance.


## Prepared general visual-answer interface

See [VISUAL_ANSWERING.md](VISUAL_ANSWERING.md) and
[VISUAL_PROVIDER_DECISION.md](VISUAL_PROVIDER_DECISION.md). Certain explicitly
current-image questions now use a fresh capture and the local /api/visual-answer
endpoint. Provider availability and external transmission require existing explicit Gemini consent. Each question uses one selected image and same-capture OCR only; video is not streamed to Gemini. Historical answers use separately selected saved OCR/visual evidence, never a current image. See the visual-memory checkpoint below for migration, consent, retention, and test boundaries.


## Optional OpenAI adapter follow-up (offline only)

[OPENAI_VISUAL.md](OPENAI_VISUAL.md) documents the implemented, disabled-by-default
OpenAI Responses adapter. This does NOT select hosted processing for the final
project. Actual use requires explicit server environment configuration and separate
Allow OpenAI visual answers phone consent, off after reload/rejoin/restart. Memory
consent is unrelated. No credential was requested/provisioned, no live API call or
smoke test was made, and no data was sent externally in implementation/testing.
Model choice, limits, returned usage, retention caveats, withdrawal, exact launch
and the later single-non-sensitive-image procedure are in that guide. Prior text
about no implemented hosted adapter describes the earlier milestone; the new
adapter exists now but remains disabled/unverified against the live service.


## Automatic local OCR integration

The OFF-by-default Automatic capture control now sends eligible selected frames to the existing persistent local CPU OCR worker. Memory and OpenAI stay separate; no automatic provider request or speech occurs. No database is required for temporary results. Optional authorized saving reuses existing migrations 002/003 and transaction/file cleanup, with automatic provenance in engine_json. See AUTOMATIC_CAPTURE.md for data flow, resource/manual-priority limits, verification and exact later startup instructions. Samsung battery/performance, TalkBack and live MySQL remain pending; postponed repeated-tap/voice findings are unchanged.


## Integrated laptop dashboard

The existing viewer now includes real stream freshness, coalesced phone application status, explicitly approved question/answer sharing and an authorized read-only saved timeline. A room link alone cannot read history or images. Two secondary phone permissions bind to the specific viewer connection and owner; reconnect requires fresh approval. No database is needed for video/status/current shared questions; saved history requires the existing live-memory configuration/migrations 002/003. No new migration is added. See DASHBOARD.md for limits, startup/reload, actual verification and pending physical/live-MySQL checks.

## Optional authorized semantic retrieval

The separate English/French Search by meaning controls are implemented for phone and approved dashboard history. REAL cached CPU semantic inference is now operational and evaluated on fixed English/French fixtures; real MySQL integration remains unverified. Literal keyword/time search remains unchanged and is never silently substituted. See [SEMANTIC_RETRIEVAL.md](SEMANTIC_RETRIEVAL.md) for the deferred model setup, identity/bounds, indexing coverage, migration 004 and actual offline verification. Nothing was installed/downloaded and no real database operation or external request was made.

## Evidence-grounded visual memory — 28 November 2026

The current-camera Gemini path can use OCR from the exact selected capture when hosted processing is explicitly enabled. The phone can separately save a scene description and structured object facts to its owner-authorized visual observation, provided session memory is enabled. Existing local semantic retrieval indexes OCR plus explicitly saved visual facts; English and French natural-history prompts use that history path. Historical generated answers receive stored evidence and timestamps and must not invent unsupported locations or objects. Current-image answers and historical answers remain distinct.

Visual fields are supplied by additive `migrations/005_visual_observation_fields.sql`. Until an authorized operator reviews and applies that migration, semantic search falls back to OCR-only and visual saves require the new columns. The migration was not applied during this work. After backup and SQL review, an authorized operator can run `mysql --host=<host> --port=3306 --user=<operator> --password --database=oraya --default-character-set=utf8mb4 < migrations/005_visual_observation_fields.sql` from the repository root; enter the password only at the prompt. Existing 24-hour retention and Clear session memory remove stored observations; individual observation deletion is not available. See [CODING_HANDOFF.md](CODING_HANDOFF.md) and [LIVE_MEMORY.md](LIVE_MEMORY.md). No live MySQL operation or real Gemini inference was performed.
## Android, Samsung and iPhone browser/PWA compatibility — 28 November 2026

The existing browser phone page now includes an install manifest and icons (180, 192 and 512 px), a Chrome install prompt where the browser offers it, and iPhone Safari Add to Home Screen instructions. The manifest is generated only from a valid paired link, is served `no-store`, and launches the simple phone page with that pairing URL. The installed shortcut therefore keeps the pairing secret in the phone's installed-app metadata. Keep the device locked and do not share/export the shortcut. The service worker never caches this manifest or pairing URL.

The service worker caches only the generic `/phone` HTML shell and a fixed allowlist of local CSS, JavaScript, and icon files. It bypasses `/api/*`, all POST requests, and the manifest. It does not cache observations, OCR, questions, credentials, images, or API responses. The offline shell can show controls, but browser OCR/history/semantic memory still need the laptop server; Gemini needs server plus internet. Microphone recognition may also need the browser's speech service/network.

Use a stable private `--room` token if you want the installed shortcut to survive server restarts. If the server starts with a new generated pairing token, the saved shortcut becomes stale: open the new complete phone pairing URL and add/update the Home Screen shortcut. Do not put a pairing token in an independently shared PWA artifact.

Camera access requires HTTPS, a trusted certificate and an explicit browser permission. Use the complete paired link on the same Wi-Fi; do not bypass TLS warnings. Chrome on Android/Samsung supports `getUserMedia` and installs the PWA where Chrome presents Install/Add to Home Screen. iPhone Safari supports camera access and manual Add to Home Screen; its permission/profile behavior differs from Chrome and must be granted again if prompted. Browser speech recognition is optional: when `SpeechRecognition`/`webkitSpeechRecognition` is absent, Oraya disables Ask by voice but keeps typed questions. Browser speech synthesis is optional and uses installed browser/system voices; absent voices or engines leave the text and screen-reader controls available. Recognition audio can be sent by the browser speech provider; Oraya does not capture it continuously. WebRTC, camera and recognition are foreground-only; locking/backgrounding can stop them. Return to Oraya and restart the camera/request if needed.

**Automated compatibility verification:** `node test_pwa_browser.cjs` runs against local HTTPS in desktop Edge with a synthetic pairing token and browser offline mode. It checks manifest authorization/no-store, icon delivery, static-only cache contents, offline shell reopen, viewport fit, and typed-question availability when recognition APIs are removed. It ignores the local test certificate in Edge; that does not verify phone trust or physical installation. Existing speech browser tests use mocked voices and a fake camera. None of these tests emulate TalkBack/VoiceOver or prove Android/iPhone behavior.
