# Oraya architecture

## Runtime layout

```text
React Native / Expo phone (primary)
  ├─ camera still capture → Android ML Kit / iOS Vision OCR → on-device speech
  ├─ optional push-to-talk → operating-system recognition service
  └─ optional HTTPS backend pairing
       ├─ Python API and local RapidOCR worker
       ├─ local semantic embedding/retrieval worker
       ├─ MySQL session observations and OCR evidence
       ├─ Gemini visual or selected-text answers (explicit, separate consent)
       └─ optional dashboard signaling → WebRTC phone-to-browser video

Legacy browser client / optional dashboard: live-demo/
Portable deployment: Caddy HTTPS proxy → Python service; private MySQL network
```

Independent mobile mode is the default and has no viewer prerequisite. On-device still capture, OCR and speech do not require the Python server. Gemini answers and backend memory require a reachable configured service; memory additionally requires MySQL and its migrations. The legacy browser phone and dashboard remain available for demonstration and local compatibility. The dashboard is optional; video sharing requires explicit enablement on the phone and disconnection is designed not to stop phone reading.

## Trust and data boundaries

- Mobile/backend traffic uses HTTPS. Local HTTPS certificates must be trusted by the phone; deployment terminates TLS at Caddy.
- Gemini credentials are server-side. Hosted image and selected-saved-text requests use separate consent controls and bounded requests. Memory consent is not external-AI consent.
- MySQL and saved images are private backend storage. The container deployment keeps MySQL on an internal-only network, but Docker administrators can access volumes. Application-level encryption at rest is not implemented.
- Existing deployment authentication is a per-instance pairing bearer token and owner-scoped session credential, not multi-user identity. Do not expose one instance to the public or multiple users without adding accounts, tenant isolation, rate limits and operational controls.
- WebRTC video is optional and sent phone-to-dashboard only after explicit authorization. Public TURN relay is not configured, so cross-network connectivity is not guaranteed.

## Compatibility and evolution

The native Expo client is the preferred smartphone client. `live-demo/` is a separate browser/PWA and dashboard path. Both reuse the Python service. The database schema is expanded through additive migrations; only migrations documented as applied in the current handoff should be treated as deployed. Do not apply pending migrations to a non-empty database without backup, review and explicit authorization.

For backend setup, secrets, resource estimates, persistence, health checks and hosted deployment gates, see [deploy/DEPLOYMENT.md](../deploy/DEPLOYMENT.md). For actual verification scope, see [FINAL_VERIFICATION.md](FINAL_VERIFICATION.md).
