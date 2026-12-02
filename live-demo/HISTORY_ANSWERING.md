# Generated answers from selected historical OCR

Implementation: 26 November 2026. Real historical Gemini inference and final live
MySQL cleanup/integration are PENDING private terminal reports. This is distinct
from the user's earlier successful single-image Gemini smoke test.

## Phone workflow
Open More options, recover your saved session, then Search saved OCR by meaning.
Use its existing receipt-time filters and Update / retry meaning index if needed.
Coverage reports indexed/eligible/empty/pending/failed observations; incomplete
coverage means the search excludes unindexed text. Similarity is not probability
or proof of relevance. The real local model is the existing cached multilingual
MiniLM ONNX worker; no provider/keyword substitution is added.

Expand Answer a question using selected saved text. Inspect the unchanged OCR and
browser-reported capture times; select the relevant captures. Edit the
existing Your question field and review it. Enable the DISTINCT saved-text Gemini
permission, then activate Answer using selected text. This never starts a camera
or sends historical images. Search may be used without this permission or a key.
The normal Ask Oraya button retains its predefined current-text and last/previous/
literal-history routes; unsupported history requests cannot become fresh captures.

The generated answer is explicitly past OCR, not the current environment. It shows
provider/model provenance, citations and source capture times. Valid membership
only proves a cited ID was supplied, not that the statement is factually grounded.
Inspect original evidence. Missing/irrelevant/conflicting evidence can produce no
asserted answer. Only Read answer aloud/Repeat initiates speech, through existing
voice/language controls. Evidence is revalidated before playback. Browser voices
may use network services; real Samsung/TalkBack/VoiceOver behavior is not inferred.

## Privacy, authorization and lifecycle
Google may use unpaid-service inputs/responses for improvement and human review.
Use non-sensitive content. No zero-retention/offline/unlimited-free claim is made.
Only reviewed question + selected original OCR + observation IDs + browser capture
and trusted receipt UTC times go to Google. No images, whole-history dump, audio,
recovery cookie, owner identity, vector, pairing token or unrelated capture is sent.
Question and generated answer remain transient, outside SQL/files/browser storage
and application logs. Public synthetic test reports are separate evaluation evidence.

Hosted image consent and memory consent do NOT authorize stored-text transmission.
History permission defaults off; it binds to the provider/model/current phone,
resets on recovery/rejoin/restart and can be withdrawn. Pending jobs are cancelled
on withdrawal, page departure, camera Stop/restart, language change and Clear.
Language changes cancel instead of relabelling an older submitted question.
Already transmitted data cannot be recalled. No automatic Gemini request occurs.

Every protected handler requires pairing/phone role, same-origin/local checks and
memory recovery cookie. Browser-supplied owner/session/path fields are rejected.
Selected IDs must be owned, unexpired, in the requested inclusive receipt-time
window and match the SHA-256 of the reviewed OCR. They are revalidated before send,
after inference, before UI display and before speech. Sending serializes with
Clear via operations -> state guard; network response waits do not hold those locks.
External changes after a completed validation are not continuously polled; words
already spoken/transmitted cannot be recalled.

Limits: one shared manual OCR/visual/history gate; manual priority over automatic
OCR and indexing; 1–500-character question. Voice ranks the entire authorized
collection and selects relevant evidence within a 19 KiB evidence budget and a
24 KiB encoded provider body. The frame count varies with relevance and size.
Evidence records stay whole. Answers are capped at 1,200 characters with up to
five limitations of 300 characters each. Every citation must name selected evidence.
The overall history permit budget is 35 seconds (checked between bounded SQL calls),
provider timeout defaults to 20 seconds/max25, client timeout45 seconds. A running
SQL call still has the existing connection timeout. Existing shared Gemini counters
apply across image and historical requests: normal launcher 1/minute, 12/server run,
512 output tokens, no retries or provider/model fallback. These are NOT account-wide
spending caps. Authentication, quota, timeout and changed-evidence messages differ.

## Dashboard
Existing activity approval is still required for this specific connected viewer.
Generated historical content is labelled separately from verbatim recalled OCR and
current-image answers. A server receipt binds answer/question hashes, citations and
real/mock provider provenance; an unverified publication cannot claim real inference.
Revocation/disconnect/session recovery clear protected activity. Clear invalidates
historical receipts. No second persistence mechanism or dashboard speech is added.

## Startup after live database verification
Normal local OCR requires no Gemini key. The existing local server/interpreters and
cached models are reused; migrations 002–004 already exist and MUST NOT be reapplied.
History requires configured MySQL memory and the application's required table grants;
least-privilege account verification remains pending (integration uses root in its
fresh isolated schema). Normal live-memory startup includes existing fixed-retention
maintenance; it is NOT launched by the isolated test tool in this task.

At the 26 November read-only check Wi-Fi is 172.16.56.248 and the existing public
certificate in certs-172.16.56.248-20261125-002323 covers that IP/localhost/127.0.0.1
and is valid through 24 December 2026. Recheck IP/SAN/port before a later launch.
No trust or certificate change is needed for that exact current IP.
```powershell
& 'E:\Oraya\live-demo\run-gemini.ps1' -ConfirmFreeTier -EnableLiveMemory -DbUser 'oraya_app' -LanIP '172.16.56.248' -CertDir 'E:\Oraya\live-demo\certs-172.16.56.248-20261125-002323'
```
First manually confirm AI Studio Free tier/quota/no billing. Type YES and enter the
Gemini key only in the launcher's masked terminal prompt. MySQL prompts separately
via existing getpass. A key entered in another terminal or after a server started
is not inherited. Server configuration remains disabled by default. Restart the
server and reload phone/viewer once for these changed Python/JS files; do not start
a second listener. Pair using links printed privately in that interactive terminal;
no pairing token is included here. Stop camera on phone, then Ctrl+C in server terminal.

## Explicit real text-only smoke (not run by Codex)
After offline checks and the MySQL report review, one private command authorizes
at most two public synthetic-evidence requests:
```powershell
& 'E:\Oraya\live-demo\run-gemini.ps1' -HistorySmokeTest -ConfirmFreeTier
```
It privately reads the key, checks the configured model metadata, then asks what to
use instead of an out-of-order lift (expected stairs) and what color the lift was
(expected insufficient evidence). It uses no images or database. The temporary
smoke budget is exactly 2/minute and 2/run; auth/quota/access failure stops immediately.
No retry, extra model, paid fallback or billing upgrade. Share sanitized JSON only.
This tests the text-only adapter, not real MySQL/browser integration or general accuracy.

## Verification boundaries
See CODING_HANDOFF.md and COMPLETION_CHECKLIST.md for actual command results.
Unit/provider tests use existing SQL doubles and mocked Gemini HTTP; endpoint tests
use actual local HTTPS with those doubles. New Edge tests use mocked history HTTP,
speech and SQL, and verify review/consent/keyboard/focus/safe rendering/cancellation/
French/narrow layout. The separate real-MySQL runner uses actual stored OCR, real
cached embeddings and a MOCKED history provider, with no Google request. Its final
report is still pending. Two real text-only requests require the private command.
No physical microphone, audible French, TalkBack or iPhone result is claimed.

Official API contract reused: [Google generateContent](https://ai.google.dev/api/generate-content),
[Google structured-output announcement](https://blog.google/innovation-and-ai/technology/developers-tools/gemini-api-structured-outputs/)
and [official GenerationConfig fields](https://googleapis.github.io/js-genai/release_docs/interfaces/types.GenerationConfig.html).
No SDK/model/dependency installation was needed.

Rapid permission changes are serialized; obsolete queued permission requests are skipped. Cancel-before-registration uses at most256 transient request-ID markers, pruning older-than60-second entries on later cancels; no question/text is stored there. Historical generation uses one live status region rather than duplicate result announcements. These guarantees are automated, not a TalkBack claim.
