# Oraya demonstration runbook

This is a sit-down feature demonstration, not a navigation trial. Use a non-sensitive printed sample and synthetic saved observations. Do not use medicine, personal mail, payment details, private images or road-crossing scenarios.

## Prepare

1. Install an Expo development build from [mobile-app/README.md](../mobile-app/README.md); verify the phone and server versions are the intended build.
2. For offline phone capabilities, no server is needed. Test capture, local OCR, Read aloud, Stop and Repeat.
3. For Gemini or memory, start the configured Python backend and MySQL using the private local procedure in `live-demo/CODING_HANDOFF.md` / `live-demo/GEMINI.md`. Verify its HTTPS certificate and migrations first. Do not print tokens or private URLs on a projector.
4. Keep Gemini and memory permissions off until the relevant demo segment. Explain what will be sent before enabling either. Avoid public networks and real personal content.
5. The laptop dashboard is optional. If demonstrated, pair the viewer and enable video on the phone only after clearly describing that action. Verify disconnect does not interrupt local OCR.

## Suggested flow

1. With no viewer and (optionally) no server, read a synthetic printed sign aloud.
2. Demonstrate camera-positioning cues and automatic capture only as an experimental capture aid; do not claim they are physically validated.
3. Use a supported still-image question only after showing the Gemini consent and selected-image scope.
4. Demonstrate Stop and Repeat.
5. Save a synthetic observation only after memory consent, retrieve it, and inspect original OCR/time before any historical answer. State when evidence is insufficient.
6. Switch language and show labels/announcements. Do not infer microphone accuracy from typed or parser demonstrations.
7. Optionally connect and disconnect the dashboard. Confirm phone reading still functions.
8. Revoke temporary permissions and clear synthetic memory according to the controls. Do not use a production database for demo fixtures.

## Report what was actually demonstrated

Record build/version, backend state, consent state, language, device/OS, viewer presence, success/failure, response time and any assistance. Separate automated fixtures, local integration, participant tasks and physical phone observation. Never claim TalkBack/VoiceOver or blind-independent success unless it was observed and recorded under the protocol in [PHYSICAL_ACCESSIBILITY_PROTOCOL.md](PHYSICAL_ACCESSIBILITY_PROTOCOL.md).
