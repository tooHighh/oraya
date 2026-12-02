# English and French support

Implemented 24 November 2026. Interface/routing/voice/provider checks are automated;
physical Samsung, audible speech, TalkBack, iPhone/Safari and VoiceOver are pending.
No hosted API request, real database operation, installation, download or trust change
was performed for this milestone.

## Use and language preference

The first phone control is **Language / Langue**, with **English** and **Français**.
English is the default. Switching changes document `lang`, interface/consent/error
wording, predefined routing and the next browser recognition/playback language.
The camera continues without restarting and the typed question is retained. Pending
OCR, visual/history requests, listening and speech are cancelled explicitly. Late
callbacks cannot become a response to a new request. Recalled selections are cleared;
load history again to get localized wrappers. Existing saved observations are unchanged.
The current raw OCR text remains verbatim; a language switch never translates it.

Only `localStorage['oraya.language']` persists (`en` or `fr`). No questions, evidence,
transcripts, or consent are added to browser storage. Blocked preference storage
leaves the current page usable and reports that the preference could not be saved.
Memory consent and hosted consent remain separate and off on reload/rejoin.

Restart an older local server once to load the additional static routes/backend
language support, then reload each page. Continue using the configured, trusted
LAN URL printed by that server: this milestone does not change pairing, certificates,
network setup or database configuration. Language changes after that need neither
server restart nor page reload. Do not kill an unverified competing server.

## Predefined question examples

Select the corresponding interface language; type/review the question, then explicitly
activate Ask Oraya / Demander à Oraya. No automatic submission or answer is implied.

| Action | English | Français |
| --- | --- | --- |
| Fresh OCR | What does this say? | Que dit ceci ? |
| Fresh OCR | What is written here? | Qu’est-ce qui est écrit ici ? |
| Fresh OCR | Read the text in front of me. | Lis le texte devant moi. |
| Fresh OCR | Read this text. | Lis ce texte. |
| Last saved | What was the last text you read? | Quel est le dernier texte que tu as lu ? |
| Previous saved | Read the previous capture. | Lis la capture précédente. |
| Keyword | Find earlier text containing library. | Trouve du texte contenant ÉCOLE. |
| Quoted literal phrase | Find earlier text containing "Library, OPEN!". | Cherche du texte contenant «L’école, à droite!» ? |
| Five-minute history | What text did you read in the last five minutes? | Quel texte as-tu lu au cours des cinq dernières minutes ? |

Also accepted French OCR forms: `Qu’est-ce que ça dit ?`, `Lis le texte visible.`,
`Que dit le texte ?`, `Lis le texte.`, `Peux-tu lire ce texte ?`.
`Quel texte as-tu lu dans les cinq dernières minutes ?` is a second window form.
French keyword prefixes also include `Retrouve le texte contenant` and
`Trouve un texte antérieur contenant`. History requires authorized unexpired saved
session data, not temporary reads; with unavailable MySQL, fresh OCR still works.

Intent phrases use Unicode NFC, case folding, normalized whitespace, straight/curly
apostrophes and one optional trailing `.`, `?` or `!` (with French spacing).
Literal keyword suffixes are sliced from the original question. Case, accents,
composed/decomposed characters and internal apostrophes/punctuation are not changed.
An unquoted keyword is one Unicode letter/mark/digit token with internal hyphens or
apostrophes; quoted English double quotes or French guillemets permit phrases.
The keyword limit is 200 characters. Outside quote delimiters/final question punctuation
are syntax, not part of the keyword. Structured keyword fields remain available for
arbitrary literal substrings and inclusive server-receipt time bounds. Database
collation determines actual matching; no accent-insensitive or semantic-search promise
is added. The five-minute window is anchored by server time, inclusively.

Unsupported/compound or ambiguous requests are explicit, not silently interpreted.
History routes run before current-view routes, and unsupported past questions do
not become new captures. French current-image visual requests are intentionally
restricted to current-view forms such as `Décris cette image.`, `Qu’y a-t-il devant
moi ?`, `De quelle couleur est cette tasse ?`, and `Combien de tasses dans cette
image ?`. Extra historical clauses are rejected. This is deterministic bilingual
routing, not unrestricted multilingual understanding.

## Recognition, playback and mixed-language evidence

Browser recognition feature detection and typed fallback are unchanged. New attempts
use `en-US` or `fr-FR`. Recognition may send microphone audio to the browser provider,
require Internet, or be unsupported/unavailable. No voice/model download is initiated.
Stop retains the final transcript when available; Cancel preserves the entered question.
Switching language aborts the attempt. Typed input is fully usable without recognition.

Explicit playback selects an exposed voice whose base language is `en` or `fr`,
preferring `en-US`/`fr-FR`, otherwise any matching variant (for example en-GB/fr-CA).
`voiceschanged` handles delayed voices without starting speech. With no matching
voice, playback controls remain unavailable and the text remains screen-reader readable.
No particular voice is promised or installed. Voices may send text to a provider and
are not guaranteed offline. Stop, Repeat, chunked long text, cancellation and stale
callback protections are retained. Spoken past-capture introductions and UTC date
wording use the chosen locale; original stored timestamps/identifiers stay unchanged.

The language selector is NOT OCR language detection or translation. French playback
of English OCR uses a French voice without changing any words and may pronounce them
poorly; mixed-language captures have the same limitation. Automatic speech stays off.
Actual pronunciation, OS voices, recognition accuracy and screen-reader interference
require physical checks.

## Answer/provider boundary

Current OCR/history wrappers and fixed errors/limitations are localized. Original
question and recognized evidence remain unchanged. The captured visual request pins
`X-Oraya-Language: en|fr`; the server validates it, passes `VisualRequest.response_language`
and echoes `response_language`. The OpenAI adapter explicitly asks for answer and
limitations in English or French while preserving quoted evidence. A language change
cancels pending work instead of relabeling an old response. No hosted inference was
performed. Hosted processing remains disabled by default; enabling/configuration,
separate explicit consent, credentials, limits, usage accounting and no-retry behavior
are unchanged. The language preference never grants external-processing permission.

## Real cached OCR evidence

Reproduce without downloads with:

```powershell
Set-Location 'E:\Oraya'
& 'E:\Oraya\.venv-ocr\Scripts\python.exe' -B '.\live-demo\check_bilingual_ocr.py'
```

The script uses installed `C:\Windows\Fonts\arialbd.ttf`, 72-pixel black text on a
white 1100×260 image. It verifies all cached model checksums before engine construction
and blocks socket connections. It uses the unmodified OCREngine, no translations,
spell corrections or recognition-setting changes. Expected and recognized strings,
status, duration, font hash, packages and model provenance are stored as UTF-8 JSON.
These synthetic images contain no personal camera data.

Cached models: PP-OCRv6_det_small.onnx, ch_ppocr_mobile_v2.0_cls_mobile.onnx,
PP-OCRv6_rec_small.onnx, all configured `ch`, all CPUExecutionProvider, all checksum-valid,
none downloaded. The recognition ONNX model actually embeds a `character` vocabulary
containing é è ê à ç ù œ and É È Ê À Ç Ù Œ. A global list of alternative RapidOCR language
models is not proof of the active model’s language support. The observed fixtures below
demonstrate limited printed French recognition, not complete French capability or phone
accuracy. Engine initialization took 0.603 seconds; fixture inference took 2.095–2.856
seconds. No accuracy percentage is inferred.

Exact strings below use JSON notation: `\n` is an actual newline in recognized output,
and the space after the newline in the sixth result is preserved.

| Language | Expected | Recognized |
| --- | --- | --- |
| en | `"ROOM 204"` | `"ROOM 204"` |
| en | `"LIBRARY OPEN"` | `"LIBRARY\nOPEN"` |
| fr | `"ENTRÉE"` | `"ENTRÉE"` |
| fr | `"SORTIE DE SECOURS"` | `"SORTIE DE SECOURS"` |
| fr | `"CAFÉ OUVERT"` | `"CAFÉ OUVERT"` |
| fr | `"ÉCOLE À DROITE"` | `"ÉCOLE À\n DROITE"` |
| fr | `"BIBLIOTHÈQUE"` | `"BIBLIOTHÈQUE"` |
| fr | `"DÉFENSE D’ENTRER"` | `"DÉFENSE D’ENTRER"` |


Evidence: [exact JSON](test-output/bilingual-ocr/20261124T213014Z_11cc5b7d/results.json).
The engine split LIBRARY OPEN across two lines, and ÉCOLE À DROITE across two regions
with an additional leading space on the second line. These outputs remain untouched.
All eight returned successful nonempty OCR, with no processing error; this does not
prove arbitrary French text, cursive handwriting, adverse lighting or physical-phone OCR.

## Verification and pending physical tests

`test_languages.py` checks language validation and propagation through the real local
endpoint/provider boundary with synthetic images and mock HTTP. The browser suite
`test_languages_browser.cjs` checks dictionary/placeholder coverage, English fallback,
preference/document language/focus, EN/FR intents, accent-preserving keywords/window
routing, no historical capture, recognition locale, matching/missing/delayed voices,
Stop/Repeat/completion, stale callbacks, pending-request cancellation, separate consent,
provider headers, plain-text rendering, reload, blocked storage and 320/360-pixel layout.
Recognition and synthesis are mocked, not actual microphone input or audible speech.
History uses doubles, not real MySQL. Provider responses are mocked, not real inference.
The separate existing Read text browser regression uses real cached OCR with a synthetic
camera through the local endpoint and verifies WebRTC frames continue reaching the viewer.

Run offline checks sequentially with the existing interpreters and bundled Playwright;
see test-output/*-results.json for evidence. No live database test is included.

### Samsung / TalkBack — pending

1. Reload the updated phone page. Locate Language / Langue using TalkBack and select
   Français. Confirm localized control names, French reading of labels and stable focus.
2. Show a printed ENTRÉE / ROOM 204 sign. Start camera, Lire le texte, inspect the exact
   OCR. Activate Lire à voix haute, Arrêter la lecture, then Répéter. Confirm actual audio
   and whether a suitable voice exists; record mixed-language pronunciation limitations.
3. Type Que dit ceci ?, review then Demander à Oraya. Try the history examples only if
   authorized history has separately been configured. Confirm no new capture for history.
4. After reading the microphone privacy note, try Dicter une question; Stop versus Cancel.
   Deny permission once and check typing still works. Do not assume recognition is offline.
5. Switch to English during speech, listening and a slow OCR request: old work must stop,
   the typed question must remain, and the camera must remain active. Stop/restart camera.
6. Check status announcements are concise, no entire OCR result is announced twice, no
   unexpected focus movement occurs and playback does not interfere unacceptably with
   TalkBack. Reload: only language persists; questions and both consents reset.

### iPhone / Safari / VoiceOver — separately pending

Repeat selector/focus/status, typed OCR, explicit Read aloud/Stop/Repeat, camera restart,
portrait layout and reload in both languages. Check exposed voices and actual language/
pronunciation. Check recognition capability before trying it; unsupported recognition
must leave typing usable. Verify microphone privacy, permission denial and Cancel if
recognition is exposed. Confirm VoiceOver interaction and speech interference physically.
No Samsung/TalkBack or iPhone/VoiceOver pass is claimed by the automated tests.


## Files in this milestone

- New runtime dictionaries/helpers: translations.js, i18n.js, intents.js.
- Phone/viewer integration: phone.html, viewer.html, app.js, speech.js, style.css.
- Existing backend boundary: server.py, visual_answering.py, openai_visual.py.
- New verification: test_languages.py, test_languages_browser.cjs, check_bilingual_ocr.py.
- Existing browser suites: test_browser.cjs (selector-first keyboard order), and speech,
  question, answer, history, memory, memory recovery, visual and OpenAI fixture files
  (speech doubles explicitly declare their language). Read-text/browser test reports
  and synthetic screenshots were regenerated by the regression runs.
- Documentation: this guide plus README.md, READ_TEXT.md, QUESTION_INPUT.md,
  ANSWERING.md, SPEECH.md, LIVE_MEMORY.md, VISUAL_ANSWERING.md, OPENAI_VISUAL.md.
- Synthetic fixtures/results: test-output/bilingual-ocr/20261124T213014Z_11cc5b7d/;
  browser evidence: test-output/bilingual-browser-results.json,
  bilingual-fr-360.png and bilingual-fr-top.png.

No root OCR/video/database scripts, migrations, cached models, certificate files,
credentials, production records or package installations were changed.


## Final automated results (24 November 2026)

- 142 live-demo Python tests passed, including 7 new bilingual boundary/endpoint tests.
- All 11 browser suites passed sequentially: languages, speech, OpenAI adapter,
  visual boundary, captured answers, history, memory, memory recovery, real endpoint
  Read text, question input and WebRTC/stream lifecycle. Final bilingual rerun passed
  after the retention-refresh and Unicode-prefix fixes.
- Both dictionaries have 491 matching keys, matching parameter placeholders, and no
  missing referenced runtime/HTML keys. French layouts checked at 320 and 360 pixels;
  the 360-pixel screenshot was visually inspected.
- Eight fixtures used the real cached CPU OCR engine with sockets blocked. All were
  nonempty with no processing errors; exact text differences are documented above.
- Existing real Read text endpoint/browser checks reused one OCR worker, distinguished
  blank OCR from failures, and verified decoded WebRTC frames during OCR.

Earlier verification failures: the streaming keyboard test expected Start camera to
be first; it now verifies Language then Start then Stop. A repeated-tap test initially
waited for the disabled button to become enabled; it now dispatches an immediate tap.
One unchanged 50-millisecond mocked transport-deadline test failed on an earlier full
run and passed on the final sequential rerun. One earlier browser run could not load
the intents global; this was not reproduced on the subsequent and final runs. No
unverified production network/certificate fix was inferred from that isolated failure.
Those transient failures are recorded rather than treated as physical-device evidence.
No final automated test is failing. Audible output, actual recognition/voices, real
MySQL, real hosted inference and physical bilingual accessibility remain unverified.


## Laptop dashboard language

The viewer now has its own English/Français selector and localized dashboard/sharing/history/status wording. Only the existing language preference persists. OCR evidence, submitted questions, identifiers and provider answers are not automatically translated. Phone speech settings and camera remain independent of viewer language. Automated layout/keyboard checks do not verify physical bilingual TalkBack/VoiceOver. See DASHBOARD.md.

## Meaning-search controls (26 November 2026)

Search by meaning / Rechercher par sens, availability, indexing, coverage, errors and ranking warnings are translated in the shared dictionaries. Original OCR and query keywords are not translated. The optional backend contract accepts bilingual text, but the installed local embedding model has now been evaluated on a small fixed English/French corpus (11/12 top-1 and top-3 hits), with a documented cash-payment failure; general quality and real MySQL behavior remain unverified. Explicit meaning search and existing literal search remain distinct. See SEMANTIC_RETRIEVAL.md. Physical bilingual accessibility remains pending.
