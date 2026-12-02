> Current database checkpoint: migration 004 is already applied and schema-verified. The 15:14 real isolated-MySQL run passed indexing/retry/coverage/model separation/owner-time retrieval (3/3 eligible, one empty skipped; initialization 5.8s, warm query 37ms). Overall cleanup/preservation remains UNVERIFIED after its race-harness failure. See LIVE_MYSQL_VERIFICATION.md; do not reapply migrations or claim the whole integration passed.

# Authorized local semantic retrieval
Implementation and real local-model verification: 26 November 2026.

## Current availability — REAL model operational, 26 November 2026
The local CPU embedding backend is installed and real English/French retrieval has
been evaluated. It uses the cached publisher ONNX export, not test vectors or a
hosted inference service. Existing .venv and .venv-ocr were preserved. Live MySQL
verification and migration 004 remain PENDING; saved-history use on the real server
still needs those database prerequisites. This checkpoint supersedes the earlier
unavailable-backend stage described in historical offline test notes below.

Environment: .venv-embed, Python 3.14.4 x64. Main dependencies: numpy 2.5.5,
onnxruntime 1.32.0, onnx 1.23.2, tokenizers 0.23.3. All 23 installed dependencies
are pinned in requirements-embed.lock.txt. pip 26.0.1; pip check passed. PyTorch,
transformers and sentence-transformers were not installed. huggingface_hub 2.4.0
was installed as a tokenizers dependency but is not used by the inference worker.

## Using the interface
Phone: open the secondary saved-text section, then Search by meaning / Rechercher par sens. Enter an English or French meaning query; the existing UTC receipt-time filters also apply. Check availability/coverage or explicitly Update index; each call handles at most two observations. Search requires configured live memory, an authorized phone and a real configured embedding backend. Missing configuration produces an explicit unavailable message and never silently performs a keyword search.

Existing literal keyword/time search remains usable without an embedding backend. Ask Oraya's predefined history routing remains literal: this milestone adds explicit retrieval controls, not generated answers or automatic semantic intent routing.

Results reuse evidence cards, original recognized text, capture/receipt times, playback, selection revalidation, pagination and cancellation. Matching chunks are shown separately with cosine similarity. Original OCR is never rewritten. A similarity is a ranking measurement, not a probability; no universal relevance threshold is imposed. Unrelated queries can still return irrelevant ranked observations. OCR alone cannot establish scene objects or locations.

The dashboard offers the same explicit meaning search only after the owning phone approves history for that exact viewer connection. Its semantic endpoint is read-only; it cannot index or receive the phone recovery credential. Existing revocation, image ownership, expiry and disconnect handling remain enforced. A room link alone grants no saved-history access.

## Model contract and limits
The persistent private stdio worker uses local ONNX Runtime CPU only. No network client or download fallback exists. Optional dependencies load only in its separate environment, so the server and normal OCR start without them. One model worker is reused and cleaned up on server exit.

Identity includes model identifier, immutable revision, artifact-manifest SHA-256, exact runtime versions, dimension, L2 normalization and chunk/pooling/query pipeline. Model files and tokenizer checksums must match the manifest; files must stay inside the configured project models directory and be self-contained (no external ONNX tensor files). Dimensions are 1–1024; manifest token budget is 8–512. Different identities have separate index keys and are never mixed.

OCR text limit: 16,384 UTF-8 bytes. Chunks preserve original Unicode offsets, at most 320 characters, overlap up to 32 characters, and shrink to fit the real tokenizer budget without truncation. At most 128 chunks per observation; over-budget text reports an indexing failure rather than quietly omitting its end. Empty/whitespace OCR is skipped, not failed. A query is at most 500 characters / 2,000 UTF-8 bytes; its chunk embeddings are combined by normalized mean.

Indexing handles two observations per explicit/background batch, at most eight chunks per model inference, one semantic operation at a time. The existing manual-priority gate yields to interactive OCR between native calls. In-progress native inference is not forcibly interrupted; it uses one CPU thread and no concurrent indexing queue. Post-commit saves coalesce into one pending client notification, not an unbounded capture queue. Background failures are suspended until explicit retry/reconfiguration; OCR commit success never depends on embedding success.

Requests have a 45-second work budget checked between native/SQL operations, a 15-second worker reply timeout and the existing database timeouts; an operation already executing can extend the boundary. Browser requests time out after 60 seconds. No hardware throughput promise is made.

Derived vector budget: 512 KiB per observation/model, 512 MiB total and four model identities. Memory holds up to 300 observations per session. Interactive results are ten per page. Registry changes beyond four identities need later local review, not automatic deletion.

## Authorization, coverage and lifecycle
Every candidate query checks authorized owner/session and unexpired retention, plus inclusive requested receipt-time filters, BEFORE vectors are fetched or ranked. Vector reads are restricted to those eligible observation IDs and the exact model key. Multiple chunks collapse into one observation using its best score; repeated captures remain separate observations. Equal scores sort by server receipt time then observation identity; equal chunk scores keep the earlier chunk.

Index coverage reports eligible, indexed, pending, failed and empty-skipped observations in the authorized search window. An incomplete index cannot stand for a complete search. Pagination pins the time anchor and a candidate/model/index snapshot; changed coverage requires a fresh search.

Only saved observation vectors/chunk offsets/model provenance are persisted. Query text/vectors exist only during the request and are not saved or logged. Technical errors are generic and contain no OCR/query text. Browser query fields remain temporary DOM content, not browser storage.

Index commits recheck source existence/hash, authorization, session generation and retention. A complete observation is written atomically; retrying an identical observation/model is a no-op. A failed transaction leaves original OCR saving usable. Clear/expiry cascade derived rows; lifecycle guards prevent a late index commit from restoring cleared data. Evidence existence/ownership is revalidated before returning and again when selected. Model metadata may remain after its observation vectors are deleted; it contains no OCR or query content.

## Additive migration — LATER ONLY
migrations/004_live_semantic.sql creates live_embedding_models and live_observation_embeddings. The latter has a cascading composite foreign key to live_observations and a model-key/dimension foreign key. Released migrations and existing records are unchanged. DDL implicitly commits: review partial failures rather than blindly rerunning.

After existing live-memory migrations 002/003 are verified, apply 004 manually in MySQL's CLI (use your actual authorized local account, with an interactive password prompt):
```powershell
mysql --host=127.0.0.1 --port=3306 --user=root --password oraya
```
Then, in MySQL:
```sql
SOURCE E:/Oraya/migrations/004_live_semantic.sql;
SHOW CREATE TABLE live_embedding_models;
SHOW CREATE TABLE live_observation_embeddings;
```
Use the existing project's actual administrator if it is not root. The configured application account needs SELECT/INSERT on live_embedding_models and SELECT/INSERT/DELETE on live_observation_embeddings, in addition to its existing live-memory privileges. Inspect its actual account host/privileges locally; do not guess or broaden grants. No account or grant was changed in this task.

Later live verification: save non-sensitive English/French signs with explicit memory consent; update index until coverage is complete; retry and verify row counts do not grow; compare literal and meaning searches with UTC time bounds; verify another unapproved phone/viewer cannot read metadata/images; clear only this test session and verify its vector rows vanish. Repeat expiry/race checks on disposable test observations. Doubles do not prove MySQL FK, locking, commit or retention behavior.

## Verified isolated setup and reproduction
The existing registered Python launcher reported no installations, but the explicit
project interpreter and its pre-existing Python 3.14.4 base executable worked.
Windows x64 wheels were confirmed on PyPI. The native ORT CPU session initialized,
so no missing Visual C++ prerequisite or system runtime change was needed.
Laptop: Intel Core i3-1115G4, two cores/four logical processors, 8 GB-class RAM.
NumPy CPU feature inspection confirmed AVX2. Free RAM was about 490 MiB at setup;
this machine can experience memory pressure with OCR/browser/MySQL also open.

Selected publisher model: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2.
Immutable revision: e8f8c211226b894fcb81acc59f3b34ba3efd5f42.
License declared by publisher: Apache-2.0.
Export: onnx/model_quint8_avx2.onnx (118,453,870 bytes), selected instead of the
470 MB float export to reduce CPU/RAM load. Total seven model/tokenizer/config/card
files: 127,540,690 bytes (127.54 MB). The publisher LFS SHA-256 was checked for the
model; all sizes/hashes are in models/semantic/download_manifest.json.

The verified graph has int64 input_ids, attention_mask and token_type_ids; float32
last_hidden_state [batch, sequence, 384]; opset 14 and no external tensor files.
Publisher pooling is attention-mask mean, 384 dimensions, max sequence length 128;
Oraya normalizes embeddings to L2. IMPORTANT: the downloaded tokenizer's <pad> ID
is 1, despite transformer config.json claiming pad_token_id 0. The actual tokenizer
padding metadata is used. Registration/worker now reject a mismatched padding ID.
This replaces the earlier unverified plan to read that ID from config.json.

Official sources reviewed:
- [Publisher model/card and license](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2)
- [Pinned publisher files](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/e8f8c211226b894fcb81acc59f3b34ba3efd5f42)
- [Sentence Transformers ONNX pooling/AVX2 guidance](https://sbert.net/docs/sentence_transformer/usage/efficiency.html)
- [ORT Windows CPU/runtime requirements](https://onnxruntime.ai/docs/install/)
- [Official PyPI wheel metadata](https://pypi.org/project/onnxruntime/1.32.0/)

The following records the fresh setup already performed. Do not recreate/overwrite
an existing environment or reinstall the current working setup just to evaluate it:
```powershell
Set-Location E:\Oraya
if (Test-Path 'E:\Oraya\.venv-embed') { throw 'Preserve existing embedding environment; use the cached evaluation command instead.' }
& 'E:\Oraya\.venv\Scripts\python.exe' -m venv 'E:\Oraya\.venv-embed'
& 'E:\Oraya\.venv-embed\Scripts\python.exe' -m pip install --only-binary=:all: -r 'E:\Oraya\live-demo\requirements-embed.lock.txt'
& 'E:\Oraya\.venv-embed\Scripts\python.exe' -m pip check
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\setup_semantic_model.py'
& 'E:\Oraya\.venv-embed\Scripts\python.exe' -B 'E:\Oraya\live-demo\prepare_semantic_model.py' --directory 'E:\Oraya\models\semantic' --identifier sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 --revision e8f8c211226b894fcb81acc59f3b34ba3efd5f42 --onnx-file onnx/model_quint8_avx2.onnx --tokenizer-file tokenizer.json --dimension 384 --max-tokens 128 --pad-id 1 --output-name last_hidden_state --output-kind tokens
```
setup_semantic_model.py downloads only explicit public pinned files, verifies sizes
and the publisher checksum, and preserves nonmatching existing/partial files for
inspection. It does not use a key, hosted inference or remote model code. Registration
refuses an existing model.json. New runtime/artifact versions must get their own
model identity/index; never silently overwrite a released cache/manifest.

For the INSTALLED cache (no download, no real database):
```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B 'E:\Oraya\live-demo\evaluate_semantic_local.py'
```
Paths default to .venv-embed/Scripts/python.exe and models/semantic. Optional overrides
remain ORAYA_EMBED_PYTHON and ORAYA_EMBED_MODEL_DIR. No Gemini setting was changed.
The persistent model is lazy-loaded, one CPU inference thread, <=8 chunks per call,
one semantic operation with no backlog, and manual OCR priority between calls.
Native initialization/inference already in progress is not forcibly interrupted.

The worker denies Python DNS/socket operations before importing inference libraries.
The evaluator does too, and a fresh worker reproduced an identical vector from the
local files under that policy (cosine 1.0, same model identity). This is a Python
network-denial test, NOT an OS firewall change or native packet-capture claim.
The worker has no download/API inference path. No model is initialized per query.

The backend's real_model_verified=true means validated real local vector inference
in that live worker only; it is not a claim of general semantic relevance/accuracy.
Worker PID is reported internally so memory sampling measures the actual Python
inference process, not the small Windows virtual-environment launcher.

## Verification and pending checks
The real-model results below supersede the earlier blocked status. Live MySQL
migration/privileges/FK/transaction/retention behavior remain unverified; no real DB
connection was made and no migration was applied. Samsung performance/battery/UX,
TalkBack and iPhone/VoiceOver remain pending. Existing repeated-tap and imperfect
transcription findings were preserved. No general historical reasoning, image-object
recognition or answer generation was added to semantic retrieval.

## Files in this milestone
New runtime files: semantic_contract.py, semantic_backend.py, semantic_worker.py,
semantic_repository.py, semantic_service.py and semantic_ui.js (all in live-demo).
New deferred helpers: prepare_semantic_model.py and evaluate_semantic_local.py.
New additive schema: ../migrations/004_live_semantic.sql (not applied).
Integration changes: server.py, dashboard_access.py, app.js, dashboard.js,
phone.html, viewer.html, translations.js and style.css.
Offline fixtures/checks: semantic_test_support.py, test_semantic.py,
test_semantic_server.py, test_semantic_browser.cjs, and targeted safe waits / animated
synthetic video in test_dashboard_browser.cjs. No production camera behavior was
changed for those fixture corrections.
Guides: this file, README.md, LIVE_MEMORY.md, ANSWERING.md, DASHBOARD.md and LANGUAGES.md.
Generated verification reports/logs/screenshots under test-output use synthetic
fixtures; no real saved observations or physical results were edited.

## Earlier offline integration checks (historical, not rerun wholesale)
- Python unittest discovery: 212 tests passed, including 27 focused semantic tests.
  SQL/model doubles cover isolation and owner/time filters before ranking, empty OCR,
  chunk bounds/ties, model/version mismatch, partial coverage/retry, commit failure,
  clear/expiry/disconnect races, query privacy and the real isolated HTTPS boundary.
- JavaScript selection component: 14 checks passed; automatic OCR component: 11 passed.
- Semantic browser integration passed: actual missing-backend handling, independent
  literal search, explicitly labelled fixed-vector indexing/ranking, pagination,
  approved dashboard reads/revocation, cancellation, French/focus/narrow layout.
- Existing history and English/French browser regressions passed with mocked
  recognition/speech/persistence; no real microphone/semantic inference is established.
- Automatic OCR browser regression passed using real cached CPU RapidOCR and a
  synthetic canvas camera through real local HTTPS. It returned ROOM 204, handled
  blank OCR distinctly, reused one worker, and tested manual priority and cleanup.
  Saving used a SQL double and temporary synthetic images, not live MySQL.
- Simplified-phone speech regression passed with mocked browser speech: completion,
  stop/repeat, long text, errors, stale callbacks and lifecycle cancellation. This
  does not add any new audible Samsung/TalkBack verification.
- Eight semantic/helper Python modules parsed; changed application/test JavaScript
  passed syntax checks. The real-only model evaluation returned BLOCKED, not passed.

Dashboard regression closeout is recorded separately below; earlier failed runs
are not evidence of a passed full dashboard suite.

### Dashboard regression closeout
The final full dashboard browser run PASSED: changing decoded WebRTC frames,
permission grant/withdrawal/reconnect, authorized images, literal pagination,
simulated DB failure with working manual OCR, stale-video cleanup, clear/expiry,
French controls and 360px layout (scroll width 360, no overflow).
Earlier full runs were intermittent: a null initialization assumption in a test
wait, synthetic-stream freshness loss, and unavailable Read text during reconnect.
The fixture now animates a corner of its synthetic camera and waits safely for
initialization; bounded startup/recovery diagnostics are retained. The final run
reported camera/frame ready, no OCR busy job and Read text available. No production
camera behavior was changed based on those intermittent runs. Physical reconnect
reliability remains unverified; this final pass does not establish phone behavior.

Final reports: test-output/semantic-browser-results.json,
history-browser-results.json, dashboard-browser-results.json,
automatic-ocr-browser-results.json, speech-simple-browser-results.json, and the
language browser report/log. Tests were run sequentially. Only the relevant failing
dashboard suite was repeated for its fixture diagnosis; unrelated suites were not
repeated. No remaining deterministic automated failure was reproduced on the final
run. At that earlier stage real semantic inference was blocked; the real-model checkpoint below supersedes it.


## Real-model evaluation and integration checkpoint
Fixed dataset: semantic_eval_fixture.json, 12 observations / 16 queries, SHA-256
ef855346820e0f1425d0bae7c49c5b2411a2b89681621a7ef87e5000aa1b9932.
It was written before the first real ranking run and was not tuned after results.
Twelve unambiguous queries have known expected matches. Two ambiguous and two
unrelated queries are reported separately, excluded from hit-rate denominators.
These are clean synthetic OCR texts, not a representative noisy phone-OCR benchmark.

Authoritative report: ../output/semantic_evaluation/20261126T002343_398159Z_e90a6826/results.json.
Top-1: 11/12 (91.7%); top-3: 11/12 (91.7%). These are fixture retrieval hit rates,
not OCR accuracy or a general relevance estimate. English paraphrases 3/3, French
paraphrases/accents 3/3, literal matches 2/2; cross-language queries 3/4.

| Query | Expected | Actual top 3 (cosine ranking) |
| --- | --- | --- |
| Where should I take the books I borrowed? | library_en | library_en 0.6305, delivery_fr 0.1995, lift_en 0.1662 |
| À quelle heure puis-je acheter des médicaments ? | pharmacy_fr | pharmacy_fr 0.4799, parking_fr 0.3293, library_en 0.1536 |
| L’ascenseur fonctionne-t-il ? | lift_en | lift_en 0.5970, exit_en 0.3090, floor_en 0.3038 |
| Can I pay with cash? | payment_fr | pickup_en 0.2760, entrance_fr 0.1889, parking_fr 0.1525 |
| Emergency exit | exit_en | exit_en 0.8050, floor_en 0.4141, quiet_fr 0.3844 |
| Entrée réservée au personnel autorisé | entrance_fr | entrance_fr 0.9688, parking_fr 0.4075, pickup_en 0.3248 |
| Combien de temps puis-je garer ma voiture ? | parking_fr | parking_fr 0.4317, floor_en 0.2251, pharmacy_fr 0.1754 |
| What should I do to my hands before going into the kitchen? | wash_en | wash_en 0.7241, floor_en 0.4185, quiet_fr 0.1815 |
| Are people taking a test here? | quiet_fr | quiet_fr 0.3113, delivery_fr 0.2215, entrance_fr 0.1383 |
| Où récupérer ma commande passée sur Internet ? | pickup_en | pickup_en 0.5057, lift_en 0.2887, library_en 0.2748 |
| Par quelle porte le livreur doit-il passer ? | delivery_fr | delivery_fr 0.4118, entrance_fr 0.3837, lift_en 0.3711 |
| Why is the floor slippery? | floor_en | floor_en 0.5121, lift_en 0.2400, wash_en 0.2199 |
| Where is the entrance? | entrance_fr, delivery_fr | exit_en 0.5285, delivery_fr 0.4854, lift_en 0.3455 |
| Où dois-je aller ? | ambiguous / no single target | parking_fr 0.2178, delivery_fr 0.2178, lift_en 0.2121 |
| What is the weather forecast for next weekend? | no relevant observation | parking_fr 0.1999, library_en 0.1630, floor_en 0.1515 |
| Comment préparer un gâteau au chocolat ? | no relevant observation | wash_en 0.1521, quiet_fr 0.1516, floor_en 0.0744 |

The failure is unchanged: “Can I pay with cash?” did NOT retrieve payment_fr in its
top three; it ranked pickup_en, entrance_fr and parking_fr. No examples/model were
changed to hide it. Quantized-vs-float quality was not compared, so the cause cannot
be assigned to quantization alone. Unrelated weather/cake queries still return
irrelevant nearest neighbors; ambiguity can rank an exit above an entrance. Similarity
is not correctness probability. No blur/similarity/relevance cutoff was invented.

Measured initialization: 9.357 s. Warm prepare+embed+rank across this 12-observation
corpus: median 0.0162 s, min 0.0103, max/p95-nearest-rank 0.0302 s. This excludes
real SQL/network/browser latency. Fresh offline cache startup plus first vector:
4.384 s. The earlier first initialization was 4.876 s; variability under low available
RAM is material. Do not promise those times for long OCR, concurrency or this phone.

Actual inference-process memory after queries: working set 437,669,888 bytes
(417.4 MiB), peak working set 521,555,968 bytes (497.4 MiB), private bytes 556,548,096
(530.8 MiB). These Windows counters exclude server/OCR/browser processes. Model
weight size is not total runtime RAM. On this 8 GB laptop, a loaded OCR engine plus
browsers/MySQL can increase paging and startup delay.

The first report under ../output/semantic_evaluation/20261126T002203_045784Z_23fed147/
accidentally measured the Windows venv launcher (~3 MB), not inference memory; those
memory fields are INVALID and superseded. A worker-reported actual PID fixed it.
The unchanged fixture was reevaluated only to correct that measurement. A note is
stored alongside the first report; no first-run memory claim is used here.

Actual checks run sequentially: eight opt-in REAL embedding integration tests with
SQL doubles/temp images; two network-policy tests; 27 existing focused semantic
regressions; one semantic browser suite (explicit missing interpreter then labelled
fixed-vector fixtures). All passed. The browser fixture was made independent of
whether this development machine has a real model installed. Its report describes
that deliberately simulated absence, not current model availability. No full,
unrelated suite was rerun. No test double is claimed as live MySQL evidence.

Real integration checks include original-text/reference preservation, empty skipping,
coverage, idempotency, owner/time restrictions BEFORE fetching/ranking vectors,
clear/expiry races, simulated model-version metadata separation, manual priority,
one reused engine and no queued inference. Version fault injection is not a claim
that a second real model/revision was downloaded or evaluated.

Reproduce only the real integration file explicitly (no downloads, no real DB):
```powershell
$env:ORAYA_RUN_REAL_EMBEDDING_TESTS='1'
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\live-demo' -p test_semantic_real.py -v
Remove-Item Env:ORAYA_RUN_REAL_EMBEDDING_TESTS
```
Runtime changes: semantic_worker.py (network denial, actual padding/shape validation,
worker PID), semantic_backend.py (validated real-inference status/PID),
prepare_semantic_model.py (padding validation/one-thread registration), and the
expanded evaluate_semantic_local.py. New setup_semantic_model.py,
requirements-embed.lock.txt, semantic_eval_fixture.json, test_semantic_real.py and
test_semantic_runtime.py. Test harness availability/report labels and related guides
were updated. New local .venv-embed/cache/evaluation files only; no existing images,
video runs, Gemini configuration, certificate, Git or production DB changes.

### Remaining MySQL steps — not performed
Use the earlier additive-migration section after locally inspecting whether 002/003
already exist. Apply 004 only if needed, review its SHOW CREATE TABLE results and
application privileges, then test disposable authorized sessions. Verify index
coverage/retries/time bounds/owner isolation, cascading deletion and retention on
real MySQL before claiming saved-history semantic integration is live-verified.
Restart only the verified demo server later so it imports the updated backend;
retain its current certificate/IP and Gemini configuration, and opt into live
memory through the existing password-prompt configuration. This task started no
production server and made no real DB connection. The real-model SQL-double tests
prove application flow only, not MySQL locking, privileges or DDL correctness.
