> Current provider checkpoint — 26 November 2026: Google/Gemini is selected for normal server launches. See [GEMINI.md](GEMINI.md) for private setup, unpaid-tier consent and the one-shot smoke test. Hosted processing stays off by default; OpenAI is not a fallback. Earlier OpenAI/unconfigured statements below describe prior milestones. Real Gemini inference is pending the user’s private terminal result.

# Optional OpenAI visual adapter — offline implementation only

English/French language selection, supported questions, OCR evidence and pending bilingual tests: [LANGUAGES.md](LANGUAGES.md).

No hosted choice for the final project is assumed. This task implemented and tested
an OPTIONAL adapter; it did not provision credentials/resources, make live API calls,
transmit images/questions externally, install packages, download models or run a
smoke test. OCR/history remain usable with no key and hosted processing off.

## Verified API contract (24 November 2026)

Official docs were accessible and checked before implementation:

- [Images/vision](https://developers.openai.com/api/docs/guides/images-vision):
  Responses accepts user content parts input_text plus input_image, including a
  base64 data URI. The adapter sends one JPEG/PNG as detail=low, with one reviewed
  question; optional OCR is accepted only for the same capture ID AND image hash.
- [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs):
  text.format uses type=json_schema, name, strict=true and a schema with required
  fields/additionalProperties=false. Refusals/incomplete responses still need
  separate handling and local validation. Fine-tuned models have extra schema
  restrictions; choosing a different model is not a compatibility guarantee.
- [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini):
  the published model supports image+text input, text output, Responses and
  structured outputs. It is a verified example, NOT an auto-selected model. A
  supplied model must be available to the operator/account and support this
  contract. Actual account access/quality have not been tested.
- [Responses reference](https://developers.openai.com/api/reference/resources/responses/methods/create):
  max_output_tokens bounds generation; store=false requests no stored response
  application state. Returned output content, completion state and usage require
  parsing; no SDK-only output_text convenience property is assumed.
- [Errors](https://developers.openai.com/api/docs/guides/error-codes) and
  [data controls](https://developers.openai.com/api/docs/guides/your-data):
  authentication, rate/quota and service failures are distinct. store=false does
  NOT establish zero retention; abuse-monitoring and other applicable policies
  remain. The phone notice makes no offline/zero-retention promise.

No SDK is installed or needed: openai_visual.py uses Python stdlib verified TLS
HTTPS to the fixed api.openai.com:443 /v1/responses endpoint. No configurable base
URL, redirect-following, proxy forwarding, tool execution, alternate provider or
automatic retry exists. HTTP debug logging is explicitly off. No response, API error
body or provider exception is written to a log.

The POST contains grounding instructions, current reviewed question, one fresh
encoded image and (only if supplied/verified) same-capture OCR. It contains NO
history, previous_response_id, pairing code, cookie, capture date, client/session
ID or unrelated observation. The phone currently supplies no OCR evidence and does
not run OCR twice for visual questions. Browser microphone audio is never sent.

The response schema is status/answer/limitations. Answered, insufficient evidence
and unsupported requests are parsed explicitly; refusals are labeled as OpenAI
refusals with no scene answer. Auth/quota/rate/network/timeouts/malformed/incomplete
results are errors, never successful empty OCR or an invented scene. Hidden
reasoning/extra confidence fields are rejected. Grounding/identity/safety rules and
the existing output guard remain; they are not proof of a real model's compliance.
Returned integer input_tokens/output_tokens/total_tokens are shown as temporary
metadata when available (including parsed incomplete-response errors/refusals).
Missing/unknown usage is not invented; no currency cost is calculated. Cancelled or
lost responses may prevent receiving usage; provider billing remains authoritative.
Provenance identifies the configured requested model, which can be an alias; actual
snapshot/account eligibility still needs later verification.

## Three independent gates

1. Server configuration must explicitly set ORAYA_OPENAI_ENABLED=1. Default/off
   startup does not read OPENAI_API_KEY. Tests/make_server default to disabled,
   rather than inheriting ambient credentials. No .env file is loaded or written.
2. Required model and server-side credential must be configured. Missing settings
   produce unavailable, never fallback. Invalid limits/configuration fail clearly
   without echoing values.
3. The authenticated current PHONE must explicitly activate Allow OpenAI visual
   answers AFTER reading the notice. This checkbox is distinct from Remember this
   session. Memory consent never authorizes external processing.

/api/visual-config and /api/visual-consent require the existing room, Host, Origin,
private-network and active-phone checks. Consent stays server-side in memory,
keyed by the server-issued active phone nonce, with a consent generation. It is
OFF after reload/rejoin/server restart, is not persisted in cookies/storage, and
cannot be inherited by another phone or viewer. There is no browser-supplied owner
or session restore for hosted permission.

Until opt-in acknowledgement, the phone sends no hosted snapshot. Every hosted
image request must carry the active consent generation. The server verifies it
before upload/inference; the adapter rechecks it before transport and immediately
at transmission. Withdrawal cancels local result/speech state and signals pending
work; old responses cannot appear after permission/session changes. A send guard
serializes withdrawal acknowledgement with request transmission (bounded send).
Withdrawal stops FUTURE requests. It cannot recall data already sent or prevent
charges for requests already received; Cancel has the same limitation. Text/audio
memory is independent. Unchecking does not silently alter memory consent/history.

## Configuration names and limits — no secret values

| Variable | Default / accepted values |
| --- | --- |
| ORAYA_OPENAI_ENABLED | Off; only literal 1 enables the server adapter |
| ORAYA_OPENAI_MODEL | Required public model ID; no default/fallback |
| OPENAI_API_KEY | Required server process environment credential; never sent to browser |
| ORAYA_OPENAI_MAX_OUTPUT_TOKENS | 512; integer 128–1024 |
| ORAYA_OPENAI_REQUESTS_PER_MINUTE | 2; integer 1–6, rolling 60 seconds |
| ORAYA_OPENAI_MAX_REQUESTS | 10; integer 1–100 attempted calls per server process |
| ORAYA_OPENAI_TIMEOUT_SECONDS | 20; 1–25 seconds, capped by the existing 30-second request deadline |

Limits are shared by the single configured adapter across phone rejoin/consent
changes; those actions do not reset counts. Failed/cancelled attempts after
reservation also count conservatively. No automatic retries/backoff or silent
model fallback occurs. A manual retry is another explicit, potentially billable
fresh capture. Restarting the server resets these local counters. Multiple servers,
other apps/keys and requests received remotely are outside them: these limits are
NOT a guaranteed account-wide spending cap. Review account/project billing and
budgets separately before any live use. No spending limit is configured here.

Existing 2 MiB image/3 MiB encoded POST, 500-character question, decoded 4096/side
and 4-million-pixel limits remain. Output answer <=1200 characters plus at most
five <=300-character limitations; provider response body <=64 KiB. One in-flight
camera/provider job shares the real OCR gate with no queue. The upload limit is
8 seconds, request acceptance deadline 30 seconds, client abort 35 seconds. The
transport watchdog shuts down its socket on cancellation/deadline; send is capped
at 5 seconds. OS DNS resolution may not be forcibly interruptible, so a stuck worker
holds the one gate until exit; accepted results are still deadline-guarded. This
requires real-network verification later; offline mocks are not a latency guarantee.

No visual question, answer, capture or usage record is persisted to MySQL/files or
browser storage. Usage/provenance/results are transient in-memory/DOM responses.
Recognized/generated text stays plain text. Existing browser speech may itself use
its voice provider per SPEECH.md; this consent is specifically for OpenAI visual
processing, not a change to browser voice or recognition privacy settings.

## Launch OFF (safe current configuration)

No server was started for live use. Restart only a verified Oraya server when ready
and reload pages to load the new controls/routes. Exact laptop-only launch using
the preserved certificate (no database flag, no credential prompt):

```powershell
Set-Location 'E:\Oraya'
$env:ORAYA_OPENAI_ENABLED='0'
$orayaPairing = [regex]::Match((Get-Content '.\live-demo\SPEECH.md' -Raw), "--room '([^']+)'").Groups[1].Value
if (-not $orayaPairing) { throw 'Existing pairing configuration not found.' }
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\server.py' --host '127.0.0.1' --lan-ip '127.0.0.1' --cert-dir 'E:\Oraya\live-demo\certs-192.168.1.2-20261123' --room $orayaPairing
```

Use the printed paired /phone URL on the laptop. Ctrl+C stops that verified server.
For a physical phone, use an already trusted URL/certificate covering its current
LAN IP. Pending certificate/trust setup is a separate later step; none was changed.
Leave any unrelated listener alone. OCR and history need no OpenAI key; existing
history still needs its separately configured MySQL setup for a LIVE history test.

## Later opt-in smoke test — DO NOT RUN AS PART OF THIS TASK

Remaining prerequisites: separately decide whether to trial hosted processing;
review account/model availability, data policy and billing; arrange a legitimate
server-side credential through an authorized secure method (never paste it into
chat/history or put it in a URL); configure the variables; restart/reload. No key
or paid resource is requested/provisioned by this implementation task.

For one later authorized attempt, after the environment credential is securely
available in that launch process, set these NONSECRET options:

```powershell
$env:ORAYA_OPENAI_ENABLED='1'
$env:ORAYA_OPENAI_MODEL='gpt-5.4-mini'
$env:ORAYA_OPENAI_MAX_REQUESTS='1'
$env:ORAYA_OPENAI_REQUESTS_PER_MINUTE='1'
$env:ORAYA_OPENAI_MAX_OUTPUT_TOKENS='512'
$env:ORAYA_OPENAI_TIMEOUT_SECONDS='20'
```

Launch with the same explicit Python command above, without re-running its OFF
assignment. Do not restart to bypass the one-attempt allowance. This does not
establish an account-wide budget. Then:

1. Use ONE non-sensitive image/object (e.g. an unbranded colored cup on a clear
   table; no people, private documents or location details). Keep Remember off.
2. Start camera. With OpenAI permission OFF, review What color is this cup? and
   Ask. Expect a permission message and no uploaded hosted capture.
3. Read the full notice, explicitly enable Allow OpenAI visual answers, wait for
   confirmation, then Ask ONCE. Expect a generated answer OR a specific honest
   error/refusal/insufficient-evidence result, with capture time/model/returned
   usage where available. Do not treat confidence or visible words as verified truth.
4. Uncheck permission. Do not resend after a network error or to test the local cap
   without separately authorizing a further attempt. Data already sent cannot be
   recalled. Confirm a future Ask is blocked while permission is off. Close server.
5. Compare the response to the real object locally; check actual provider billing
   and policies. Test TalkBack and, separately, iPhone/VoiceOver names/focus/status
   and optional speech. These physical, live-network, cost and quality checks are
   PENDING. The smoke test was not performed during development.

## Offline verification and changed files

New: openai_visual.py, hosted_access.py, test_openai_visual.py,
test_openai_server.py and test_openai_browser.cjs (under live-demo), plus this guide.
Updated: visual_answering.py, server.py, app.js, phone.html, style.css and linked
visual/answer/privacy guides. Test-output contains only refreshed synthetic evidence.
Existing environments/models, migrations, certificates and saved data were preserved.

Adapter tests mock HTTP; the actual stdlib HTTP transport is exercised with a
mock HTTPSConnection, never an API connection. Browser tests run actual local TLS,
consent APIs and adapter parsing against mocked OpenAI HTTP; the process forbids
live API connections, and its UI is marked TEST DOUBLE. They test permission off,
separate memory consent, keyboard focus, opt-in, output/usage/plain text, withdrawal,
stale replies, reload, OCR/history availability and no content/secret logs. These
are NOT proof of real inference, safety/accuracy, provider retention or billing.

Re-run all tests sequentially with hosted processing forced OFF:

```powershell
Set-Location 'E:\Oraya'
$env:ORAYA_OPENAI_ENABLED='0'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\live-demo' -p 'test_*.py'
$env:ORAYA_PLAYWRIGHT_PACKAGE='C:\Users\LENOVO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright'
foreach ($suite in @('test_openai_browser.cjs','test_visual_browser.cjs','test_answer_browser.cjs','test_history_browser.cjs','test_memory_browser.cjs','test_memory_recovery_browser.cjs','test_read_text_browser.cjs','test_question_browser.cjs','test_speech_browser.cjs','test_browser.cjs')) {
    node (Join-Path 'E:\Oraya\live-demo' $suite)
    if ($LASTEXITCODE -ne 0) { throw "Browser suite failed: $suite" }
}
```


## Final outcome — 24 November 2026

- 135 live-demo Python tests passed, including 19 new OpenAI configuration,
  consent, schema/payload, error/refusal, usage, frequency/budget, privacy and
  transport/TLS/deadline checks.
- Existing video-database 23/23, relocation 5/5 and pipeline 17/17 passed.
- All TEN browser suites passed sequentially with ORAYA_OPENAI_ENABLED=0 for
  ordinary test instances. The hosted harness uses only explicit dummy settings
  and mocked HTTP, and forbids real HTTPS API connections. Its focused rerun also
  passed error-usage validation and stale replies after withdrawal.
- Existing OCR still uses the real cached CPU engine on synthetic signs; streaming
  still decodes real WebRTC frames from synthetic tracks. No actual OpenAI model
  inference, account access, network billing, physical TalkBack/audio or iPhone
  behavior was tested. MySQL suites use offline doubles, not a real database.
- An existing visual fixture initially compared identical bytes because it captured
  before its new colored frame arrived. The test now waits for the expected decoded
  frame; its differing-image assertion remains intact. No product timeout, consent
  requirement, authentication check or other security limit was weakened.

Full changed-file inventory (all under live-demo):

New: openai_visual.py, hosted_access.py, test_openai_visual.py,
test_openai_server.py, test_openai_browser.cjs, OPENAI_VISUAL.md.
Updated implementation/test: visual_answering.py, server.py, app.js, phone.html,
style.css, test_visual_browser.cjs.
Updated guides: VISUAL_ANSWERING.md, VISUAL_PROVIDER_DECISION.md, ANSWERING.md,
QUESTION_INPUT.md, README.md, READ_TEXT.md.
Synthetic JSON/screenshots in test-output were refreshed. No migration, existing
still/video record, model/environment, credential or certificate was modified.

Remaining before REAL inference: independently choose/authorize a hosted trial;
review model/account eligibility, data handling and actual billing controls;
securely configure a legitimate server environment (no key in chat/URLs/history);
restart the verified server and reload a trusted phone page; explicitly opt in on
that phone; separately authorize and run the single non-sensitive smoke test above.
This task does not choose hosted processing for the final project or authorize
that later test. No live-use server was launched by this task.
