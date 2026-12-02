# Verification after move to E:\Oraya — 23 November 2026

## Outcome

Project-owned paths and live-demo guides now use E:\Oraya. No application feature,
OCR model/threshold, existing environment, data, database or Git history changed.
There were no applicable AGENTS.md files in the project/parent/live-demo locations.

Both explicit interpreters work:

- E:\Oraya\.venv\Scripts\python.exe — Python 3.14.4, pip 26.0.1.
- E:\Oraya\.venv-ocr\Scripts\python.exe — Python 3.14.4, pip 26.0.1.

sys.executable and sys.prefix point to the intended moved environments. Both use
the still-existing Python314 base installation under the user's AppData. Both
`python.exe -m pip check` calls passed. Server/test/still-image role imports passed
(ssl, http.server, Pillow, OpenCV, NumPy, pytesseract, mysql.connector; importing the
connector did not connect to MySQL). OCR imports passed (Pillow, OpenCV, NumPy,
rapidocr, onnxruntime, omegaconf).

## Remaining generated-launcher limitation

Both standalone pip.exe launchers exit with code 1 and no diagnostic output. Their
embedded interpreter paths still reference the old project directory. Generated
activate/activate.bat files also contain that old directory. pyvenv.cfg command
history and OCR executable provenance likewise still record the old creation path;
actual runtime prefixes/base paths were checked separately and are correct.

Use the explicit interpreter plus `-m pip`, not pip.exe or the moved batch activation
scripts. Nothing inside either environment was rewritten. No rebuild is required
for the verified live demo, and no package installation or model download occurred.
If future tools need regenerated entry-point launchers, diagnose those separately;
retain these environments and capture installed package versions before proposing
any new side-by-side environment. Do not delete or overwrite these environments.

## OCR and automated checks

All three cached models passed checksum checks before construction:
PP-OCRv6_det_small.onnx, ch_ppocr_mobile_v2.0_cls_mobile.onnx,
PP-OCRv6_rec_small.onnx. OCREngine initialized in approximately 0.879 seconds with
CPUExecutionProvider only, valid cached files, and no downloads.
The default bridge resolves E:\Oraya\.venv-ocr\Scripts\python.exe and
E:\Oraya\live-demo\ocr_worker.py; no hardcoded old project paths exist there.

- 37 existing Python tests passed, including exclusive port binding and cleanup.
- test_browser.cjs passed: actual WebRTC frame delivery/decoding with synthetic
  camera tracks; opening order, Stop/restart, loss and viewer reconnection.
- test_read_text_browser.cjs passed: synthetic camera, real HTTPS endpoint and real
  CPU RapidOCR worker at the new location; cached engine reused across requests.
  Known signs were recognized; real blank image returned empty. Diagnostics,
  path-safe transient snapshots and stale-response behavior remained intact.
- test_speech_browser.cjs passed: mocked speech and OCR responses; real browser
  controls/keyboard/state logic. No audible playback was verified.

Existing evidence under test-output was refreshed with synthetic test results.
All isolated test servers/browser processes were stopped by their test harnesses.

## Current HTTPS/server

Wi-Fi address from ipconfig: 192.168.1.2. The original certs/server.pem covers
172.16.131.193, localhost and 127.0.0.1, but not the new Wi-Fi IP. It is preserved.

The existing setup-https.ps1 generated a separate folder:
E:\Oraya\live-demo\certs-192.168.1.2-20261123

The new leaf covers 192.168.1.2, localhost and 127.0.0.1, and expires
23 December 2026 UTC. Only its public oraya-local-ca.crt should be transferred.
Public CA SHA-256:
E37A7810B9A5890AC482B6ADE200FEC07EF824E18D9F5B45D6E630E7C4939E31

The server was started hidden from E:\Oraya, preserving the existing pairing code.
Listener PID at handoff: 6912 (verified moved Oraya server; parent launcher 12588).
No unrelated process was terminated. There was no existing listener before launch.
Only one listener remains. A competing SO_REUSEADDR bind was rejected with Windows
error 10013. HTTPS health passed on localhost and the current Wi-Fi IP using explicit
CA-chain and hostname verification; phone/viewer/speech assets also passed on
localhost. These
checks do not change OS trust and do not prove a physical phone can connect.
The production OCR worker remains lazy until a user activates Read text.

The new CA is absent from both checked Windows root stores. No firewall or
certificate-trust changes were made automatically. Phone trust is not observable.

## Required manual trust

On Windows, review the public CA and run this yourself:

```powershell
Import-Certificate -FilePath 'E:\Oraya\live-demo\certs-192.168.1.2-20261123\oraya-local-ca.crt' -CertStoreLocation 'Cert:\CurrentUser\Root'
```

Copy that same public CA file to Samsung Downloads. In Settings, search for
"Install a certificate" or "CA certificate", choose CA certificate, and install
it using the phone's normal confirmation/PIN flow. Do not choose a Wi-Fi/client
certificate. Do not transfer server-key.pem or bypass certificate warnings.
Refresh/reopen Chrome afterward. Use the same trusted Wi-Fi as the laptop.

Complete paired URLs are in SPEECH.md and READ_TEXT.md. Pairing tokens are not
reproduced in this report. The base addresses are:

- Phone: https://192.168.1.2:8443/phone
- Laptop: https://localhost:8443/viewer

Keep each link's existing pairing query; a bare address will not join the room.

## Manual launch (only when the running server has been stopped)

The server is already running; do not start another copy. The hidden server can
be stopped with `Stop-Process -Id 6912` after verifying that this PID still belongs
to the live Oraya server. For a later foreground launch, the following reads the
existing documented pairing code without displaying its value:

```powershell
Set-Location 'E:\Oraya'
$orayaPairing = [regex]::Match((Get-Content '.\live-demo\SPEECH.md' -Raw), "--room '([^']+)'").Groups[1].Value
if (-not $orayaPairing) { throw 'Existing pairing configuration not found.' }
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --lan-ip '192.168.1.2' --cert-dir 'E:\Oraya\live-demo\certs-192.168.1.2-20261123' --room $orayaPairing
```

A foreground server stops with Ctrl+C. Its normal terminal output includes pairing
links; keep them private. If the IP changes again, verify SAN coverage before use.

## Physical Samsung spoken playback — PENDING

1. Start camera, point at clear printed ROOM 204, activate Read text, and confirm
   the displayed raw result. Browser speech must not start automatically.
2. Activate Read aloud and confirm actual words are audible.
3. During playback, activate Stop speaking and confirm it stops promptly.
4. Activate Repeat and confirm it restarts from the beginning without a queue.
5. While speaking, activate Read text on a different sign. Old speech must stop;
   new raw text must be used by the next explicit Read aloud.
6. Stop/restart the camera. No stale speech or old result may resume.

## Separate TalkBack check — PENDING

Enable TalkBack and navigate by listening. Confirm Start camera, Stop camera,
Read text, Read aloud, Stop speaking and Repeat have clear names/unavailable states.
Check logical focus order, stable focus, concise separate camera/OCR/speech status
announcements, manual navigation back to the raw text, and any interference between
TalkBack and browser speech. Do not expect screen-reader detection or auto speech.
Browser voices may use network services and transmit text to their provider;
offline operation is not guaranteed. Physical iPhone/Safari/VoiceOver remains pending.

## Relocation follow-up — 24 November 2026

The historical saved-video import now accepts only the explicit former project-root
alias, verifies the relocated source against its recorded SHA-256, and retains
original results bytes/provenance. All original 23 database tests and 5 new
relocation cases pass. The six-frame saved-run dry-run passes. See VIDEO_DATABASE.md
at the project root. No video/image/result/record was rewritten. New in-project
video manifests use relative source paths; no live database paths were updated.

Live memory now has protected-cookie recovery across reload/restart, off-by-default
capture consent, fixed configurable retention and bounded expiry cleanup. Apply
new migration 003 after 002 ONLY in the later manual test. See LIVE_MEMORY.md for
exact commands, grants, cleanup implications and pending physical/live checks.
No environment rebuild, package install, certificate change or Git operation was
needed. This task did not start or stop a production live server.

Final 24 November network inspection: Wi-Fi 172.16.56.248. The preserved certificate
covers 192.168.1.2 and loopback only, so phone testing now needs a separately
reviewed certificate/trust setup for the new IP. None was changed in this task.
There were no listeners on 8443 or any isolated test port at final inspection.
LIVE_MEMORY.md provides a working loopback configuration and later phone setup.
