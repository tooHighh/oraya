> Closeout update, 26 November 2026: generated historical answers are now implemented behind separate selected-text Gemini consent. See [HISTORY_ANSWERING.md](HISTORY_ANSWERING.md) and [CODING_HANDOFF.md](CODING_HANDOFF.md). Earlier statements that historical generation is unimplemented describe the previous stage. Final real MySQL cleanup and real text-only inference remain pending private reports.

# Google/Gemini visual answering
Checkpoint: 26 November 2026. Gemini is the selected hosted provider; OpenAI is not
selected by normal server launches. Hosted processing and phone consent are still
OFF by default. No actual key was inspected or external inference run during coding.

## Verified official contract and selected model
Default: `gemini-3.5-flash-lite`. It is documented for image input, text output,
structured outputs and free-tier input/output. Current docs warn that 2.5 Flash-Lite
access is restricted for newer users, so it is not the default. The configuration
allowlist also permits that reviewed legacy free-tier model, but never switches to
it automatically. Other model identifiers are rejected pending review.

Official references read for this implementation:
- [Model/capabilities](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)
- [Pricing/free tier](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)
- [REST generateContent](https://aistudio.google.com/api-reference/generate-content/generate-content)
- [Content, schema and usage fields](https://aistudio.google.com/api-reference/generate-content)
- [API-key authentication](https://aistudio.google.com/docs/api-key)
- [Model metadata](https://aistudio.google.com/api-reference/models)
- [Unpaid-service data terms](https://aistudio.google.com/docs/terms#unpaid-services)

Stdlib verified-TLS HTTPS sends x-goog-api-key in a header, never a URL. The fixed
endpoint is generativelanguage.googleapis.com/v1beta/models/MODEL:generateContent.
It sends inlineData (base64 JPEG/PNG), the reviewed question, systemInstruction and
generationConfig with application/json, responseJsonSchema and one candidate. No
SDK/packages, tools, grounding/search, file-upload API, caching, chat history,
redirect, alternate origin or automatic retry is used. English/French response
language is explicit. Local validation still rejects malformed/incomplete answers.

A documented model does NOT prove key/project access, free quota or billing tier.
The metadata endpoint can verify lookup/generateContent support, not account-tier
or available quota. The one real inference remains pending the local user action
below. Do not claim that a listed model has been successfully used.

## Consent, privacy and scope
The phone now names Google/Gemini and describes unpaid-service data use BEFORE
opt-in: Google may use inputs/responses for improvement and human review is possible.
Use only non-sensitive test content. Free quotas are finite and can fail. This is
neither offline nor guaranteed zero retention. No billing account is created/linked,
no paid-only model is selected, and Oraya cannot upgrade your tier. Local counters
are not an account-wide spending cap; verify the project's tier in AI Studio.

Consent is separate from memory, bound to the provider/model and reset on
reload/rejoin/provider change. Gemini opt-in must name Gemini at the server;
old OpenAI approval cannot authorize it. Withdrawing cancels pending UI and future
sends; transmitted data cannot be recalled. Existing cancellation, camera restart,
language-change and stale-response checks remain in force. No automatic capture
or background task invokes Gemini. The existing DOM identifier allow-openai is
retained for compatibility only; its accessible name/notice reflect the provider.

Only the explicitly captured current image and reviewed question are submitted.
Optional OCR must match that exact capture/hash; the phone currently supplies none.
No saved history, microphone audio, tokens or unrelated observations are transmitted.
Current history answering is verbatim authorized OCR retrieval, not model generation;
there is no existing text-only generation contract to implement. Its selection,
ownership and dashboard-sharing checks stay unchanged. Any future hosted historical
answer would require separate selected-evidence approval, never this visual consent.
No new DB table, stored question/answer/image or history-transmission path was added.

### Stable Android app

In Oraya **Settings**, enter the Oraya HTTPS server address and pairing code, then
choose **Connect to Oraya services**. Review the Gemini notice and check **Allow
Gemini to receive selected image questions**. In **Home**, scroll to **Ask a
question**, enter a question, and tap **Ask Oraya**. Uncheck the same box in
Settings to withdraw permission. The box is available when paired to a server
configured for Gemini.

The checkbox sends `POST /api/visual-consent` with the selected provider and the
new on/off choice. The backend keeps that choice in memory for the active phone
session. Re-enable it after a new phone session or server restart. The stable
APK omits the consent generation on image uploads. For an authenticated native
Gemini request from a native phone session, the server binds the upload to that
session's current explicit consent and verifies it again before sending to Google.
Browser uploads still require the generation header. Saving captures in memory
has its own checkbox and cannot grant Gemini permission.

The stable app forwards **describe surroundings** and variants such as **describe
the surroundings** as short image questions. The backend maps complete
surroundings commands to the Home button's prompt in the selected reply language.
The accepted forms describe the surroundings or scene, describe what the camera
can see nearby, or ask what is visible around the user. Only a complete match is
rewritten. Other questions go through the existing current-image policy.
When comparing the button and voice command with the default
Gemini limits, wait at least one minute between requests. The launcher also allows
three hosted attempts per server run. Timed-out or rejected attempts that reached
the provider can count against the allowance. Oraya does not resend an image
automatically after provider errors.

To keep a description, turn on **Enable saving captures** in Settings.
After the description appears on **Home**, tap **Save this observation**, or say
**Save this** before capturing another image. The save writes the original
capture and OCR, then attaches the description and visible objects to the same
observation. Search **Memories** for text in the description or an object label.
Gemini answering alone creates no memory entry.

To troubleshoot the next server run, set `$env:ORAYA_VISUAL_DIAGNOSTICS = '1'`
before starting the launcher. The server reports endpoint, request and observation
IDs, HTTP status, authorization, image receipt and validation, OCR/Gemini outcome,
question-policy category, reply language, and memory staging or save outcome.
`question_policy=surroundings_alias` identifies a matched command without logging
the words received. `request_shape` identifies the matched grammar or a coarse
unmatched category. Separate `/api/visual-config` and `/api/visual-consent` lines
show the HTTP outcome and the provider, configured, and consent flags where
available. The stable phone can show a configuration warning after an unsuccessful
status check, so compare that line with the image request before diagnosing the
provider. A single observation ID connects the answer,
read-text upload and save requests. The trace contains no question, image,
transcript, answer text, or credentials. An `answered` outcome confirms that the
server prepared an answer. Use Oraya's **Last answer** card to check receipt and
the phone's voice diagnostics to check playback.

## Limits and errors
Existing image bounds: 2 MiB encoded image, 4096 per side / 4 million decoded pixels;
question 500 characters; encoded provider payload 3 MiB; provider response 64 KiB;
answer 1200 characters / five limitations of 300 each. One shared visual/OCR gate.
The prior launcher allowed three generation attempts per process. The default is now
12 per server run and one per rolling 60 seconds, with 512 output tokens and a
20-second provider timeout. Use launcher arguments `-MaxRequests` (1–100) and
`-RequestsPerMinute` (1–6), or the corresponding `ORAYA_GEMINI_MAX_REQUESTS`
and `ORAYA_GEMINI_REQUESTS_PER_MINUTE` variables when launching Python directly.
The synthetic image and history smoke modes retain their separate one- and
two-request bounds.

Saved-memory answers, Describe Surroundings, and other visual questions share
this budget. Local OCR, YOLOE, frame selection, and no-match history searches do
not consume it. A repeated request ID within the same phone consent state cannot
send another generation after a POST starts. Connection failures before the
POST release their reservation. A POST that starts still counts if its result
fails or is lost. Requests are never automatically retried.

To reset the local development counters, restart the Oraya server through the
masked launcher. The counters live only in the server process. Restarting does
not reset Google quota or enable paid service. Confirm the project is on the
free tier in AI Studio before launching.

A local HTTP 429 reports `local_budget` (run cap, reset by restart) or
`local_rate_limit` (includes the wait in seconds), both with
`google_called: false`. Google's HTTP 429 is `provider_quota`, including the
sanitized `RESOURCE_EXHAUSTED` status when supplied, with
`google_called: true`. The server prints only category, model, remaining
local budget, generation POST count, whether a POST was started, and rejection
code for budget diagnostics. It stores neither request text nor media in the
budget ledger.

401/403 => authentication/access; 429 => quota/rate unavailable; rejected model =>
configuration; timeout/network/service/malformed/incomplete => distinct errors.
Blocked content is a refusal, never an empty scene. Insufficient evidence is distinct
from failure. Google returned token counts map to input_tokens/output_tokens/
total_tokens; totals may include thinking and need not equal the first two counts.
No token cost is invented. No image/question/response/provider exception or key is
logged. Answers render as plain text with provider/model/capture provenance.

## Private entry and ONE real smoke test — USER TERMINAL ONLY
Do not paste your key in chat, a command, .env, source file or screenshot. Use the
existing VS Code PowerShell terminal. Before running:
1. In Google AI Studio, verify the key's exact project still shows Free tier, has
   no billing upgrade, and its rate-limit/quota screen permits the selected model.
   Do not enable billing to fix a missing model/quota; stop instead. If you cannot
   establish this, do not run inference. The script's confirmation is your check,
   not automatic proof of tier/quota.
2. Run:

```powershell
Set-Location 'E:\Oraya'
& 'E:\Oraya\live-demo\run-gemini.ps1' -SmokeTest -ConfirmFreeTier
```

The script displays the unpaid-tier notice, asks you to type YES, then uses a masked
Read-Host prompt. Enter the key only at that private prompt. It exists in the local
process GEMINI_API_KEY environment while its Python child runs, and is removed in
finally; it is not written to disk/history. As with all runtime secrets, plaintext
must briefly exist in process memory. Do not record that terminal during entry.

This does not start/stop the camera or any server. It first makes one authenticated
model-metadata GET. Failure stops before sending an image. Then it generates a PNG
in memory: one red circle on the left, one blue square on the right, white background.
It asks 'What shapes and colors are in this image?' through the REAL Gemini adapter
and VisualService. At most ONE image-answer request, 512 output tokens, no retries
or alternate model. Any auth/quota/access/schema error stops real work.

The console prints sanitized JSON: model metadata, number of image requests, actual
latency, answer/status, usage, provenance, expected contents and a basic word check.
Send only that JSON back. The word check is not a semantic accuracy metric: inspect
whether the actual answer matches the shapes/colors; one success proves no general
accuracy or accessibility claim. No smoke answer/report is persisted automatically.

A key set in a terminal is NOT available to a server already running, a different
terminal or this Codex process. This task therefore stops for your private terminal
action rather than attempting to discover/read your key. If execution policy blocks
the script, use this per-process invocation (no persistent policy/trust change):

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'E:\Oraya\live-demo\run-gemini.ps1' -SmokeTest -ConfirmFreeTier
```

Do not repeat a failed real request or try several models automatically. Share the
sanitized failure first. Do not send screenshots containing a key or environment dump.

## Later server launch, after the smoke result is reviewed
Use your CURRENT verified Wi-Fi IPv4 and EXISTING certificate directory. Do not
assume an old IP/certificate or start another 8443 server. Stop only your verified
server using Ctrl+C in its terminal before launching the replacement. No certificate
or trust change is part of this milestone.

```powershell
& 'E:\Oraya\live-demo\run-gemini.ps1' -ConfirmFreeTier -LanIP '<CURRENT_VERIFIED_WIFI_IPV4>' -CertDir '<EXISTING_VERIFIED_CERT_DIRECTORY>'
```

Replace the placeholders with actual verified values. This prompts privately again,
sets OpenAI off, launches one .venv server and leaves live memory disabled (no DB
flag). It does not migrate/connect to MySQL. Reload the phone page, review the new
notice and explicitly enable Allow Google/Gemini visual answers before a supported
visual question. Read text still uses local RapidOCR. Stop camera on the phone;
Ctrl+C stops the server and the launcher removes its key variable.

Server configuration names: GEMINI_API_KEY, ORAYA_GEMINI_ENABLED,
ORAYA_GEMINI_MODEL, ORAYA_GEMINI_MAX_OUTPUT_TOKENS,
ORAYA_GEMINI_REQUESTS_PER_MINUTE, ORAYA_GEMINI_MAX_REQUESTS,
ORAYA_GEMINI_TIMEOUT_SECONDS. Disabled mode never reads either provider key.
ORAYA_OPENAI_ENABLED has no activation effect in normal Gemini-selected launches.
The OpenAI adapter remains for offline compatibility tests only; no silent fallback.

## Files and verification
New: gemini_visual.py, smoke_gemini.py, run-gemini.ps1, test_gemini_visual.py,
test_gemini_integration.py, test_gemini_server.py, test_gemini_browser.cjs, GEMINI.md.
Updated: server.py, hosted_access.py, app.js, phone.html, translations.js and linked
guides/checklist. Existing providers, OCR/models, memory schema and certificates
were preserved. test-output holds synthetic mocked browser reports only.

Initial focused results: 12 Gemini adapter tests and six endpoint/transport/smoke
orchestration tests passed, all external HTTP mocked. Existing OpenAI 19, language
seven, visual-boundary 15, history 15, server eight and OCR 22 tests passed sequentially.
The Gemini browser suite passed with real isolated HTTPS, synthetic camera, mocked
Gemini HTTP/OCR/speech, bilingual consent and stale-response protection. Its first
run exposed an inherited test-fixture counter that expected zero storage attempts
although it now changes language; corrected to one language-preference attempt.
This was a test expectation correction, not a product storage/security change.
PowerShell parser/syntax passed without running the private launcher.

Directly affected legacy hosted/history/language browser regressions are recorded
at the final checkpoint below. No unrelated full-suite rerun was requested.
Pending: the ONE real smoke response/account access/quota/latency, real quality,
Samsung/TalkBack, French physical speech, iPhone/VoiceOver and general accuracy.
No key entry, billing/certificate/Git action, DB operation or physical test occurred.

### Final offline checkpoint
104 Python tests passed in focused sequential runs: 18 new Gemini tests plus 86
existing directly affected provider/language/visual/history/server/OCR tests.
Four browser suites passed: Gemini (mock external HTTP), legacy OpenAI compatibility
(mock HTTP only), authorized history and English/French behavior. Language regression
initially expected the superseded OpenAI notice; its assertion now checks Gemini,
human-review wording and transmitted-data limitations. Only that failed suite was
rerun; other passing regressions were not repeated. test_languages_browser.cjs is
also part of the changed-file inventory. Python/JavaScript/PowerShell syntax passed.
Real inference, real model access/free quota and actual latency remain PENDING your
private terminal result. No API inference, real credential entry, package, DB, Git,
certificate or billing operation was performed by Codex.

### Reported local smoke failure: safe diagnostic checkpoint
The user supplied terminal output showing real_inference=not_run, image_requests=0,
model=null and generic smoke_failed. No real answer/latency is established. Exact
cause is UNKNOWN: the same launcher configuration loads successfully with a dummy
key. Do not infer a wrong key, quota failure or model failure from that screenshot.

The smoke helper now reports stage and safe configuration codes. Invalid key format
(whitespace/control/non-ASCII/oversize) is distinguished from invalid model/limits;
no key content is exposed. Unknown failures include only an exception class and
stage, never a raw traceback or provider exception message.

Before any further inference, run the NETWORK-FREE private diagnostic:

```powershell
& 'E:\Oraya\live-demo\run-gemini.ps1' -CheckConfiguration -ConfirmFreeTier
```

Type YES at its prompt, then enter the key at the masked prompt only. Share only
sanitized JSON. Even when configuration is valid, this does NOT establish key
validity/project access: no Google request is made. Wait for that result before
another smoke attempt. The earlier one-request smoke limit is unchanged.

Changes: gemini_visual.py, smoke_gemini.py, run-gemini.ps1 and new
test_gemini_configuration.py. Four new configuration tests plus the affected 12
adapter and six integration tests passed sequentially (22 total); PowerShell syntax
passed. All used dummy keys/mocked network. No passing unrelated suite was rerun,
no real credential was accessed and no external inference was attempted by Codex.

## Real Gemini smoke checkpoint — user-reported success, 26 November 2026
Supersedes the earlier pending/local-configuration-failure checkpoint. Source: the
user's sanitized terminal JSON, not a new API call by Codex. Real inference PASSED
for this ONE locally generated non-sensitive image, with image_requests=1.
Model: gemini-3.5-flash-lite; returned version: 3.5-flash-lite-07-2026;
authenticated metadata advertised generateContent. Reported end-to-end visual
request latency: 2.89 seconds (not an OCR or physical-phone latency measurement).
Expected: one red circle left, one blue square right, white background.
Returned answer: “The image contains a red circle on the left and a blue square on
the right.” The stated shapes/colors/positions match; the answer omits the white
background and does not contradict it. Empty limitations were returned.
Returned usage: input_tokens=1206, output_tokens=41, total_tokens=1247. No cost or
unlimited free quota is inferred. Provenance: Google/Gemini, real_inference=true,
test_double=false, external=true. The user previously reported the project showed
Free tier; this response does not independently establish its billing configuration.
No secret was supplied in the reported result or read by Codex. No additional
external request, retry, billing/package/DB/certificate/Git operation was performed.
One success establishes this smoke path only, not general accuracy or safety.
Samsung integration/audio/TalkBack, French real-provider answers, iPhone/VoiceOver,
real saved-history/database checks and broader visual accuracy remain pending.
No physical result is changed by this terminal-only smoke test.
