> Current provider checkpoint — 26 November 2026: Google/Gemini is selected for normal server launches. See [GEMINI.md](GEMINI.md) for private setup, unpaid-tier consent and the one-shot smoke test. Hosted processing stays off by default; OpenAI is not a fallback. Earlier OpenAI/unconfigured statements below describe prior milestones. Real Gemini inference is pending the user’s private terminal result.

# Visual provider decision — 24 November 2026

## Current capability

No usable general VLM backend was found in the checked project configuration,
package metadata, standard model caches or running Ollama/LM Studio/llama-server
process names. Both environments lack torch, transformers, llama-cpp-python,
OpenAI/Anthropic SDKs and Ollama. .venv-ocr has RapidOCR 3.10.0 and ONNX Runtime
1.31.1 plus the existing three OCR ONNX models; these are not general VLMs.
No OPENAI_API_KEY, ANTHROPIC_API_KEY or HF_TOKEN variable was present in the current
process, and no project-root .env file exists. Only presence was checked; no secret
value was printed. Standard HF/Ollama/LM Studio caches and project models/ were
absent. This is a scoped inspection, not a claim to have searched every disk/account.
The available Platform key-setup connector is not a configured Oraya vision backend.

Official documents were read over the internet; no model/package/image was fetched
and no inference/API request or paid resource was created.

## Two practical candidates (not configured or benchmarked)

| Candidate | Capability / resources | Data, setup and costs |
| --- | --- | --- |
| Hosted OpenAI GPT-5.4 mini | Officially accepts image+text and returns text through Responses; no local model weights/GPU needed. | Image AND reviewed question leave the LAN. Requires explicit approval, a server-side API credential and funded/eligible API access. Published text rates are $0.75 input / $4.50 output per million tokens; images have token-based billing too. Check actual image-resolution/detail costs, account availability, budgets and current prices before use. No per-image price is promised. |
| Local HuggingFaceTB/SmolVLM-256M-Instruct, CPU/ONNX route | Small English image/text model with an official CPU example and ONNX examples. Existing ORT CPU runtime helps, but processor/runtime compatibility and all model files still need setup. | Image/question can remain on the laptop after setup. Downloads include weights plus processor/tokenizer/config; package changes are also needed. No hosted per-call charge; disk, RAM and CPU time still matter. |

Hosted capabilities/rates: [official GPT-5.4 mini model page](https://developers.openai.com/api/docs/models/gpt-5.4-mini).
Local capabilities/examples/license: [official SmolVLM-256M model card](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct).

Hardware assessment (inference, NOT a measured benchmark): 256 million FP32
parameters alone are about 1 GB before runtime/activation/cache overhead. This is
a realistic small-model experiment on an i3/8-GB CPU laptop, but total RAM, Windows
Python 3.14 wheel compatibility, short-answer latency and correctness MUST be
measured in an isolated approved setup. Chrome, VS Code, OCR and MySQL share that
8 GB. Limit one small image and short generation; do not assume GPU demo memory
claims describe CPU system RAM. Do not download a multi-billion-parameter model
as a default on this machine or alter either existing environment now.

A later hosted adapter could use Python standard-library HTTPS without installing an
SDK if package installation remains blocked; it still requires separately approved
API credentials, network transmission and billing. No API client is implemented now.

## Recommendation and one decision

Prefer a later hosted GPT-5.4 mini trial if external image/question processing and
metered cost are acceptable: it avoids competing with OCR/MySQL for this laptop's
limited RAM/CPU. This is a hardware-based recommendation, not a verified claim of
answer quality. If LAN-only privacy is essential, defer real inference until small
local-model downloads/setup are authorized; do not substitute OCR for visual reasoning.

ONE decision needed: **May a future hosted visual-answer adapter send one explicitly
captured image and its reviewed question to OpenAI, with separately reviewed API
billing limits, or must visual processing stay entirely local?** No key needs to
be pasted into chat. Credential provisioning, explicit external configuration,
real-provider adapter implementation and actual quality/safety tests would follow
that decision as a separate milestone. Setting an environment variable alone will
NOT activate this implementation; external providers are deliberately disabled.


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
