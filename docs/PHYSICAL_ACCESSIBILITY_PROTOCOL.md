# Physical accessibility and participant protocol

This protocol must be completed before claiming blind-independent task completion. It is a plan, not a record of successful testing. No navigation, road crossing, mobility route or hazard avoidance is permitted in this study.

## Participant protection and setup

- Recruit consenting blind or low-vision adults. Explain the purpose, tasks, data handling, external-service boundaries, and the right to stop or skip any task without penalty. Obtain consent before testing; do not record audio/video or retain identifying details unless separately consented and necessary.
- Offer a seated, quiet test with a trained facilitator nearby. The participant controls the phone and may use their normal TalkBack/VoiceOver settings and preferred gestures. Do not guide the camera or take over controls during independent trials.
- Use non-sensitive synthetic documents and synthetic observations. Do not send any participant image or speech to Gemini or a recognition provider unless the participant understands the data flow and explicitly opts into that specific operation. Provide an offline/local-only option or skip such tasks.
- Keep emergency support available, but do not introduce walking, stairs, traffic, medication, personal data or physical safety decisions. Remove captures and synthetic memory after the session when the participant requests it.
- Use Android device + OS/browser/app version and TalkBack version; separately use a physical iPhone + iOS/app version and VoiceOver. Do not infer between platforms.

## Task script

Run one platform at a time, with randomized equivalent document samples and no coaching in the independent condition:

1. Launch Oraya with no laptop viewer; locate language/settings and start an OCR reading task.
2. Position and capture a synthetic printed page, follow or dismiss camera cues, and hear the result.
3. Ask a supported current-image question only if consent and backend are enabled; otherwise verify the local-only explanation.
4. Stop speech, then repeat the answer or OCR result.
5. Switch English/French, locate an action, and complete an equivalent sample in the selected language.
6. Save a synthetic capture, retrieve it by meaning, inspect evidence/time, request a grounded answer if separately consented, and verify an unanswerable query returns insufficient evidence.
7. Inject or simulate recoverable failures: backend unavailable, offline, camera denied, microphone/recognition unavailable, empty OCR, cancellation, duplicate taps, viewer disconnect/reconnect, background/foreground and app restart. Check the spoken and screen-reader message and the recovery path.
8. If wanted, explicitly connect a laptop viewer and authorize video; disable sharing/disconnect and verify phone OCR continues.

Counterbalance task order where possible. Record each task as independent success, assisted success, failure or skipped; count every prompt/intervention and retry. Ask the participant to explain the status they heard and what they expect will happen before the next action.

## Record and report

Record anonymized participant code, platform/build, screen-reader state, language, sample ID, start/end timestamps, outcome, intervention level, exact error/status heard, duplicate announcements, focus movement, time-to-first-understood-feedback, number of attempts, and participant-reported confidence/usability. Never equate “task completed with a hint” with independent completion. Report denominator, skipped cases, failures and uncertainty; do not pool Android with iOS or blind with low-vision without separate results.

## Reproducible quality measures

- **OCR:** Freeze a licensed synthetic/consented corpus with verbatim ground truth, language, font, size, contrast, skew, blur, glare and lighting annotations. Save immutable image and expected text hashes. Report character error rate and word error rate per condition/language, exact-match rate, empty-output rate and sample count; do not tune on the held-out set.
- **Retrieval:** Freeze a set of saved observations and adjudicated English/French queries with relevant evidence IDs. Report precision/recall at k and nDCG@k (k=1,3,5), unsupported/no-match behavior, and per-language results. Manually audit false matches and stale timestamps.
- **AI answers:** Use a versioned, synthetic evidence set with answerable, missing, conflicting and unsupported questions. Two reviewers independently compare each answer and each citation with source evidence; adjudicate disagreement. Report grounded correctness, citation precision, unsupported-answer rate and insufficient-evidence behavior. Record provider/model/version and prompt hash; never include credentials.
- **Latency:** On a named phone/server/network, run at least 30 cold and 30 warm repetitions per workflow. Timestamp user activation, capture complete, OCR complete, response first word and final speech. Report p50/p95, failures/timeouts and sample count; keep OCR-only and backend/Gemini latency separate.
- **Independent completion:** Use the task script above. Report independent completion proportion with a confidence interval, assisted completion separately, time and intervention count. Small formative studies are not population validation.
- **Resources:** Fix session duration and workload; measure app/backend peak memory, CPU time, request bytes, stored bytes and energy/battery delta with named OS tools/device conditions. Report idle baseline, 30-minute mixed workload and variance. Do not infer energy from API counts.

Current physical observations are in [PHYSICAL_TEST_RESULTS.md](../PHYSICAL_TEST_RESULTS.md); all outstanding physical cases remain pending. This protocol does not itself verify accessibility or safety.
