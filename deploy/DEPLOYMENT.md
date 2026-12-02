# Portable Oraya deployment

## Architecture and scope

This deployment keeps the current Python server, MySQL live-memory store, local RapidOCR worker, local ONNX semantic worker, Gemini adapter, phone web app, and optional WebRTC dashboard. The phone reaches the backend through a public DNS name and HTTPS. Caddy terminates TLS and proxies to the backend on a private container network; MySQL has a separate internal-only network and no published port. Gemini keys, the room pairing token, and database passwords are mounted as container secrets. Local development remains supported by the existing HTTPS launcher and `.venv*` environments.

The current authentication model is a **single private Oraya instance**: an unguessable room bearer token is required for backend commands, and session-memory observations remain scoped to the phone's random owner credential. It is not a multi-user account system. For a shared service, add identity-provider-backed user accounts, per-user authorization, per-tenant encryption/key management, rate limits, and abuse controls before onboarding multiple people. Deploy one isolated instance per user until then. The dashboard is optional and receives permitted WebRTC video only when the phone user explicitly enables sharing. WebRTC currently has no public STUN/TURN relay; phones and dashboards on separate networks may need a TURN service and configuration, which this deployment does not include.

The database and saved image volumes are private to Docker networks, but application-level encryption at rest is not implemented. Before storing real observations on a hosted machine, use encrypted host/block storage and encrypted off-host backups, restrict Docker/SSH administration, and document who can administer the host. Docker administrators can access the volumes and mounted secrets.

## Resource estimate

The included Compose defaults reserve up to 5 GiB for the backend and 2 GiB for MySQL. A practical single-user host is **4 vCPU and 8 GiB RAM**, with roughly **20 GiB free disk** for the OS, images, and logs plus separate capacity for database/image retention and backups. OCR inference and semantic indexing share CPU; larger concurrency or use of the optional dashboard needs more headroom. The backend image is large because it contains independent pinned environments and about 160 MiB of OCR/semantic model artifacts. Use a 64-bit Linux host with Docker Engine and the Compose plugin.

Costs depend on region, backups, traffic, and provider pricing. As a planning example only, a DigitalOcean 8 GiB/4 vCPU VM is currently around **$48/month** ([Droplet pricing](https://www.digitalocean.com/pricing/droplets)); managed MySQL is about **$15.15/month** for 1 GiB or **$30.45/month** for 2 GiB before storage choices ([managed DB pricing](https://www.digitalocean.com/pricing/managed-databases)). A lower-cost single VM with a private MySQL container avoids a separate DB bill but increases backup and operations responsibility. Gemini is disabled by default; its current paid tier lists $0.30 per million input tokens and $2.50 per million output tokens for Gemini 3.5 Flash-Lite ([Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)). Gemini use, domain registration, backups, and any TURN relay can add costs. Pricing changes; check the provider before ordering. No paid service is required or purchased by these files.

## Files and secrets

From the project root in PowerShell:

```powershell
python deploy/init_secrets.py
notepad deploy/.env
```

`init_secrets.py` generates missing strong room/database secrets and copies the non-secret environment template. It does not display the generated values. Keep `deploy/.env`, `deploy/secrets/`, database backups, and the pairing link private. Configure `ORAYA_DOMAIN` to a DNS name you control and `ORAYA_ALLOWED_HOSTS` to that hostname. `ORAYA_GEMINI_ENABLED=0` is the default. If you separately authorize Gemini use, place the key in `deploy/secrets/gemini_api_key`, then set `ORAYA_GEMINI_ENABLED=1`; the key stays in the backend container and is never sent to the phone. No Gemini request is made at startup.

The room token is a pairing secret, not a user-facing account password. A deployment administrator may make a private phone link from the token file and domain; do not post or log that link. The phone app's existing connection settings accept the hosted `https://` base URL and room token, and store them using Expo SecureStore. PWA use requires a link containing the room token. Never include the token in support screenshots or public issue reports.

For a PWA install link, construct it only on an administrator-controlled machine and copy it directly to the phone over a private channel. For example, on PowerShell:

```powershell
$roomToken = (Get-Content deploy/secrets/room_token -Raw).Trim()
$domain = (Select-String '^ORAYA_DOMAIN=' deploy/.env).Line.Split('=',2)[1]
$phoneLink = "https://$domain/phone?room=$roomToken&simple=1"
Set-Clipboard $phoneLink
Remove-Variable roomToken, domain, phoneLink
```

For the Expo app, enter the origin (`https://your-domain`) and the token from the protected secret file separately in Oraya's connection settings.

## Local container smoke test (loopback only)

This uses a local-only Caddy listener bound to `127.0.0.1`; it does not expose the service on the LAN or Internet. Caddy's local development certificate is not trusted by phones by default.

```powershell
docker compose --env-file deploy/.env -f deploy/compose.yaml -f deploy/compose.local.yaml --profile edge up --build
```

Check `https://localhost:8443/health` (use `curl.exe -k` only for this local self-signed smoke test), then stop with Ctrl+C. In a second terminal, the health endpoint can be checked with `curl.exe -k https://localhost:8443/health`. This smoke test exercises the backend, MySQL health, and local reverse proxy; it does not verify public DNS, publicly trusted certificates, phones, TalkBack/VoiceOver, Gemini inference, or a remote WebRTC path.

## Hosted deployment

1. Provision a Linux host with encrypted storage, install Docker Engine and Compose, and configure DNS A/AAAA records for `ORAYA_DOMAIN`. Restrict SSH to administrators. Permit inbound TCP 80 and 443; UDP 443 is optional for HTTP/3. Do not publish MySQL or backend port 8080.
2. Copy the reviewed project/deployment files to the host over an administrator-controlled channel. Exclude `data/`, `private-backups/`, `.venv*/`, local certificates, and all local user data. Do not upload local database contents as part of this setup.
3. Run the secret setup above on the deployment host and edit `deploy/.env`. Set a real DNS name, a monitored ACME contact email, and an exact hostname allowlist. Keep host firewall rules and cloud security groups aligned.
4. Start only the internal database and backend. No public port is published by this command:

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml up -d db backend
```

5. Apply the fresh-schema migrations (next section) before testing memory workflows.
6. Start the hosted edge proxy:

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml -f deploy/compose.hosted.yaml --profile edge up -d --build
docker compose --env-file deploy/.env -f deploy/compose.yaml -f deploy/compose.hosted.yaml ps
```

Caddy obtains and renews a publicly trusted certificate. Confirm `https://YOUR_DOMAIN/health` returns `{"status":"ok"}`. Enter `https://YOUR_DOMAIN` and the private room token in the phone app's connection settings. The dashboard can be opened at the same origin with the paired viewer link, but the phone's camera, OCR, speech, Gemini, and memories do not require it. Never enable HTTP for phone traffic or point the app at a raw backend port.

## Database migrations and persistence

The MySQL volume `mysql_data` and managed image volume `memory_images` persist across container replacement. MySQL is not bound to a host port. The migration runner applies only the existing additive Oraya live-memory migrations 002–005 to a **completely empty schema**; it refuses to change non-empty or partially migrated databases:

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml exec backend python /app/deploy/migrate.py --apply-empty-schema
```

For existing data, first take and verify an encrypted backup, then inspect the reviewed SQL and use the project's migration procedures. This runner intentionally does not adopt, drop, or rewrite existing data. Migration 001 is the separate legacy video-import schema and is not needed by phone memory. After applying, inspect `migrations/verify_live_memory.sql`. The application retention setting is bounded to 1–168 hours; the default is 24 hours. Also set an encrypted, off-host backup schedule and rehearse restoration. Docker volumes are persistence, not backups.

The included Compose deployment uses a private MySQL container on the same host. A separately managed MySQL service is also supported by the connector, but the included Compose topology targets its local `db` service; using a managed provider requires overriding/removing that service dependency, setting the backend's `ORAYA_DB_HOST/PORT/USER/NAME`, mounting the provider CA and DB-password files, and setting `ORAYA_DB_SSL_CA`. When configured, the connector verifies both the certificate and hostname. Keep MySQL private or firewall it to the backend; never expose port 3306 publicly.

## Health, restart, and operations

Compose checks MySQL initialization and backend `/health`; the endpoint is liveness-only, not a claim that Gemini, semantic embeddings, or memory is ready. OCR and semantic workers start lazily on first use; missing assets produce feature-level errors and do not prevent the static phone shell from starting. Review container status and logs for startup failures, but do not turn on verbose request/body logging: private images, OCR text, pairing tokens, and credentials must not be logged. The backend suppresses request details; the container logger is rotated to three 10 MiB files.

Persist and protect the Caddy data volume for certificate state. Back up MySQL and image volume together on a schedule consistent with retention and consent. Restrict access to Docker and the host because Docker administrators can read mounted secrets and private volumes. Apply OS, Docker image, and dependency security updates; rebuild from reviewed pinned dependency files. The `.env.example` image refs (`python:3.12-slim-bookworm`, `mysql:8.4`, `caddy:2`) are mutable release tags. Before a production release, replace `ORAYA_PYTHON_IMAGE`, `ORAYA_MYSQL_IMAGE`, and `ORAYA_CADDY_IMAGE` with reviewed immutable `name@sha256:...` refs and record them with the release; Docker Compose will then build/pull those exact image contents.

## Future on-phone processing

The existing Expo package includes a local OCR bridge and camera-quality analysis, so those checks can run on the phone without adding another architecture. Browser/PWA mode currently sends selected images to the backend for RapidOCR. Later, OCR could use platform text recognition on Android/iOS; the bundled 127 MiB semantic ONNX model could be evaluated with ONNX Runtime Mobile/Core ML/NNAPI, subject to model compatibility, memory, battery, package size, and offline language coverage. Scene description and Gemini still require an on-device vision model or network service. This phase keeps OCR and semantic inference on the server and does not claim offline visual answering.

## Verification record

The automated proxy tests run only against a loopback-bound HTTP server and synthetic headers. They do not contact MySQL, Google/Gemini, public DNS, or external networks. Container image build/start, Docker Compose validation, TLS issuance, hosted deployment, physical Android/iPhone, TalkBack/VoiceOver, and cross-network WebRTC remain separate checks. Record those results here after the relevant environment is available; do not label them verified beforehand.
