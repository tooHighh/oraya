# Simpler phone controls and pairing recovery

The current certificate and CA are unchanged. OpenAI and live memory stay disabled.
On the laptop open https://localhost:8443/pair with the existing trusted certificate.
It shows the complete current paired phone and viewer links; the phone link selects
simple=1. A blank room query cannot join signaling, so camera controls stay unavailable
and no camera permission request occurs. The incomplete-link status now explains this.
This proves the empty-link issue; it does not prove the physical phone had no other
permission, trust or connectivity problem.

The /pair response is restricted to loopback callers after Host/private-network checks;
LAN callers receive 403. API authentication is unchanged. No tokens are logged, and
pair responses use no-store/referrer protections. Do not share paired URLs outside the
intended devices. Pair links change after restart; /pair always displays the live ones.

Simple mode keeps Start camera, Stop camera, Read text and explicit speech controls
visible. Longer question/history/memory controls remain behind the native More options
summary, with all consent/defaults preserved. English/French wording remains available.
The detailed presentation remains available without simple=1 for existing workflows.

Verification: 3 new offline pairing tests and 8 existing room/port tests passed. The
existing speech browser suite passed in simple mode (synthetic camera, mock OCR/speech),
including incomplete-link guidance, expandable advanced controls and English/French
instructions. The real cached-OCR browser suite also passed, including decoded WebRTC
video, viewer-independent OCR, blank OCR, Stop/restart and stale-response checks. Speech
and physical permissions/TalkBack were not verified by those browser tests.

Only the verified Oraya console was gracefully interrupted and restarted with the same
certificate directory. Local verified-TLS pairing/phone/viewer pages passed; LAN access
to /pair was rejected. Actual Samsung audio, permission dialogs and TalkBack remain
pending. No database, package, Git, model or certificate/trust changes were made.


## Optional automatic selection

The simpler view now includes off-by-default Automatic capture / Capture automatique.
Eligible selected frames now go to the local laptop OCR worker. Results stay temporary unless the separate Remember consent is enabled. It never enables OpenAI or automatic spoken playback.
See [AUTOMATIC_CAPTURE.md](AUTOMATIC_CAPTURE.md) for bounds, lifecycle, event contract
and automated versus pending physical verification. Existing repeated-tap UX and voice
transcription findings remain unresolved; physical UX/TalkBack testing is postponed.
