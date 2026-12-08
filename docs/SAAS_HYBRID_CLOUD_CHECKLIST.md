# TAGAD Hybrid Edge-Cloud SaaS Checklist

Prepared November 30, 2026.

**Status: S0–S3 complete; S4 code/packaging complete (host-side Redis/SMTP verification paired with S5).**

This checklist tracks the five-stage upgrade from TAGAD's current local single-station pilot to a multi-school **Hybrid Edge-Cloud SaaS**:

- **Classroom Edge Node (school laptop + PoE cameras):** Runs `pipeline/` locally on the camera VLAN, processes RTSP video in RAM only, and sends only anonymized JSON aggregates, health heartbeats, camera reachability, and opt-in temporary preview frames over HTTPS.
- **Central Cloud Application (Django + PostgreSQL + Redis + Vue):** Hosts multi-organization accounts, class schedules, lesson progress, live dashboards, analytics, reports, and B2B school subscriptions.

Check an item only after its stated verification gate passes. Complete one stage at a time using the repository's engineering loop (`AGENTS.md`), and preserve existing local pilot workflows (R0–R7.1, C1–C6, T1–T5) at every step.

## Non-negotiable rules

- Raw classroom video, audio, face crops, landmarks, and temporary tracking IDs must never be uploaded to cloud storage or saved in PostgreSQL.
- Camera credentials and RTSP URLs remain only in local ignored edge configuration, never in Git, API responses, logs, or cloud databases.
- Follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and reuse `frontend/src/assets/main.css` tokens and patterns for every new screen or dialog.
- Always back up PostgreSQL before applying any schema migration, and verify migration safety without deleting existing records.
- Do not start or stop live TAGAD services without explicit user authorization.

## Stage overview

| Stage | Name | Scope | Status |
| --- | --- | --- | --- |
| S0 | Safety checkpoint | Commit current beta work and back up PostgreSQL before schema edits | Complete |
| S1 | Multi-tenant database cleanup | Scope room and legacy subject uniqueness per organization | Complete |
| S2 | Multi-station edge architecture & camera probe | Per-org edge stations, per-station keys, edge RTSP probe, edge-only launcher | Complete |
| S3 | B2B organization billing & subscriptions | Plans, quotas, invoices/payments, System Admin & Org Admin billing UI | Complete |
| S4 | Production runtime hardening (R8) | Production settings, HTTPS, Redis cache/WebSockets, Docker/Caddy packaging, health checks, deploy check | Code & packaging complete (host verification in S5) |
| S5 | Cloud hosting & live hybrid verification | Deploy central app over HTTPS and verify live classroom edge-to-cloud flow | Pending |

---

## S0 — Safety checkpoint

**Status: Complete (November 30, 2026)**

### Objective

Create a clean, reversible baseline before modifying database constraints, station authentication, or runtime settings.

### Checklist

- [x] Confirm prior verified work (Camera Preview readings and Focus Mode sidebar fix) is committed on `main` (`74aeaa4d`).
- [x] Run a PostgreSQL backup (`manage.py backup_database`) and verify the `.dump` file exists under ignored `backend/backups/`.
- [x] Record baseline automated test counts across backend, frontend, and pipeline suites.

### Verification gate

- [x] Clean rollback point exists in Git and local database backups.
- [x] Baseline automated suites pass before S1 begins.

### S0 evidence (November 30, 2026)

- Git base commit: `74aeaa4d` on `main`.
- PostgreSQL backup created: `backend/backups/tagad-20261130-063213.dump` (295,884 bytes, ignored by Git).
- Backend suite (`manage.py test core.tests --settings=tagad.test_settings --noinput`): **320 tests ran, OK** (`9` PostgreSQL-only concurrency checks skipped by SQLite).
- Frontend suite (`npm test`): **64/64 passed**; `npm run build` passed (`7.52s`).
- Pipeline suite (`python -m unittest discover -s tests`): **84/84 passed**.
- Django `check`, `makemigrations --check --dry-run`, and `migrate --check`: **all passed**.

---

## S1 — Multi-tenant database cleanup

**Status: Complete (November 30, 2026)**

### Objective

Allow different organizations (schools) on the same TAGAD instance to use their own room and subject codes without colliding across tenants.

### Checklist

- [x] Replace global `Classroom.room_code` uniqueness with per-organization case-insensitive uniqueness `(organization, Lower(room_code))`.
- [x] Audit legacy (non-term) `Subject.subject_code` uniqueness and scope it safely within organization/classroom boundaries without breaking existing scheduled offering constraints (`academic_term`, `subject_code`, `section`).
- [x] Verify serializers, Quick Setup, forms, search, filters, and archive/restore checks enforce per-organization uniqueness cleanly.
- [x] Test migration forward and backward safety against a realistic multi-organization fixture and preserve all existing local database records.
- [x] Add cross-organization regression tests proving School A and School B can both create identical room codes while remaining isolated.

### Verification gate

- [x] Two organizations can create and run sessions in classrooms with the same `room_code` (e.g., `ROOM-201`) with strict tenant isolation.
- [x] All backend, frontend, and migration checks pass, and existing local records remain intact after backup + migration.

### S1 evidence (November 30, 2026)

- `backend/core/models.py` and migration `0021_multi_tenant_code_uniqueness`:
  - Dropped global `Classroom.room_code` uniqueness (`unique=True`, `classrooms_room_code_ci_unique`) and added `classrooms_org_room_code_ci_unique` on `('organization', Lower('room_code'))`.
  - Replaced global `subjects_legacy_code_unique` with `subjects_classroom_legacy_code_unique` on `('classroom', Lower('subject_code'))` when `academic_term__isnull=True`; scheduled term offering constraints remain unchanged.
  - Added reverse-migration guard `protect_shared_codes` so rollback stops cleanly with an actionable error if cross-organization duplicate codes exist.
- `backend/core/serializers.py`, `backend/core/views.py`, and `backend/core/management/commands/seed_demo.py`:
  - Scoped `ClassroomSerializer` duplicate checks (and race-safe `save()`) to the target organization; scoped legacy `SubjectSerializer` duplicate checks (with organization row lock on save) to `classroom__organization_id`.
  - Added deterministic `('room_code', 'pk')` classroom list ordering and scoped `seed_demo` `update_or_create` lookups by organization/classroom.
- Automated verification:
  - Backend suite (`manage.py test core.tests --settings=tagad.test_settings --noinput`): **323 tests ran, OK** (`9` PostgreSQL-only concurrency checks skipped by SQLite), including new cross-organization room/subject/Quick Setup/session isolation and `seed_demo` tests.
  - Isolated PostgreSQL schema rehearsal (`0020 -> 0021`, same-org `IntegrityError`, cross-org shared codes, reverse-migration `RuntimeError` guard, clean rollback `0021 -> 0020 -> 0021`): **passed** with temporary schema removed.
  - Frontend suite (`npm test`): **64/64 passed**; `npm run build` passed (`6.32s`).
  - Applied `0021_multi_tenant_code_uniqueness` to local PostgreSQL (backed up in S0 at `backend/backups/tagad-20261130-063213.dump`): preserved all existing records (`2` organizations, `7` classrooms, `12` subjects, `21` cameras, `39` sessions, `9` lessons, `7` reports, `2` academic terms).
  - Django `check`, `makemigrations --check --dry-run`, `migrate --check`, and `git diff --check`: **all passed**.

---

## S2 — Multi-station edge architecture & edge camera probe

**Status: Complete (November 30, 2026)**

### Objective

Allow multiple schools and multiple classrooms to run independent local edge laptops connected to one central backend, including camera availability checks when Django is hosted outside the school's private LAN.

### Checklist

- [x] Replace the single-row `ScheduleStation(id=1)` limit with multi-row per-organization edge stations (`organization`, station name, active status, hashed station key, generation, last seen, assigned classrooms/scope).
- [x] Issue per-station credentials (stored hashed in Django; shown once at creation/rotation) so each edge controller and recorder authenticates strictly for its own organization and assigned classrooms.
- [x] Retain safe local-pilot compatibility (or explicit migration path) for existing single-laptop setups.
- [x] Scope `PipelineWorkDiscoveryView`, `CameraWorkerHeartbeatView`, `EngagementIngestionView`, `ScheduleStationSignalView`, and `PipelineCameraPreviewView` to the authenticated station's organization and authorized classrooms.
- [x] Move RTSP port-554 camera reachability probing from Django to the local edge controller, which reports non-secret camera reachability snapshots (`available` / `offline` + timestamp) to the backend.
- [x] Update the Live Session setup camera-availability endpoint and UI to read fresh edge-reported reachability (with a clear *"Station offline"* state when the edge node has not checked in).
- [x] Add an **edge-only mode** to `scripts/tagad.ps1` that runs only `controller.py` (and optional `recording_controller.py`) against a configured remote HTTPS `--backend-url`, without launching local Django or Vite.
- [x] Add Org Admin station registration, key rotation, revocation, and status visibility (without exposing secret keys or camera credentials).
- [x] Add backend, pipeline, and frontend tests for multi-org station isolation, revoked keys, stale station signals, and edge-reported camera availability.

### Verification gate

- [x] Two organizations can each register their own edge station and run isolated sessions simultaneously without seeing each other's work discovery, heartbeats, or previews.
- [x] Camera availability on the setup page reflects edge-reported reachability without requiring Django to open sockets to `192.168.x.x`.
- [x] A revoked or mismatched station key fails closed (`403`) on every pipeline endpoint.
- [x] Existing local-laptop pilot tests and workflows remain green.

### S2 evidence (November 30, 2026)

- **Schema & migration** — `backend/core/models.py`, `backend/core/migrations/0022_edge_stations.py`:
  - Removed the `one_schedule_station` (`id=1`) cap and `OneToOneField` limit on `ScheduleStation`; added per-org `name`, `is_active`, `scheduled_enabled`, `key_prefix`, `key_hash` (SHA-256 unique when populated), `classrooms` M2M scope, `last_seen_at`, and `created_at`.
  - Upgraded `ScheduleStationSignal` to per-station `(station, component)` uniqueness so multiple organizations and stations report independent `controller`/`recorder` signals.
  - Added `CameraAvailability` (`station`, `camera`, `state`, `checked_at`) for non-secret edge-reported camera reachability, plus PostgreSQL PK sequence sync and reverse-migration protection.
- **Per-station auth, scoped pipeline APIs & edge camera probe** — `backend/core/edge_stations.py`, `backend/core/engagement_views.py`, `backend/core/session_views.py`, `backend/core/scheduled_sessions.py`, `backend/core/timetable_views.py`, `backend/core/station_views.py`, `backend/core/urls.py`:
  - Added `authenticate_pipeline_request` (resolving hashed per-station keys first, with legacy `PIPELINE_API_KEY` fallback for local pilot compatibility).
  - Scoped work discovery, heartbeats, ingestion, session context, preview uploads, station signals, and the new `POST /api/auth/pipeline/cameras/availability/` endpoint strictly to the authenticated station's organization and assigned classrooms (`403` on mismatch/revocation).
  - Updated `CameraAvailabilityView` to consume fresh edge-reported reachability (`EDGE_AVAILABILITY_TIMEOUT_SECONDS`), show `station_offline` when keyed edge stations are offline (or when `ALLOW_DIRECT_CAMERA_PROBE=False` in cloud mode), and never open server-side sockets for edge-managed rooms.
  - Added Org Admin station management endpoints (`/api/auth/edge-stations/`, `<id>/`, `rotate-key/`, `revoke/`) with one-time key reveal and `SystemLog` auditing.
- **Pipeline & edge-only launcher** — `pipeline/tagad_pipeline/controller.py`, `pipeline/tagad_pipeline/recording_controller.py`, `pipeline/tagad_pipeline/backend_client.py`, `scripts/tagad.ps1`:
  - Added local LAN RTSP port-554 camera probing and throttled reporting to `CameraController.refresh_work()`, plus `TAGAD_STATION_KEY` and `TAGAD_BACKEND_URL` support.
  - Added `-EdgeOnly` and `-BackendUrl` support to `scripts/tagad.ps1` (`check` and `start`) for running classroom edge laptops against a remote HTTPS backend.
- **Frontend UI** — `frontend/src/cameraSelection.js`, `frontend/src/edgeStations.js`, `frontend/src/components/EdgeStationsPanel.vue`, `frontend/src/views/StudentsView.vue`:
  - Added `Station offline` readiness state and the Org Admin **Classes → Stations** tab following `docs/UI_STYLE_GUIDE.md`.
- **Verification:**
  - Backend suite (`manage.py test core.tests --settings=tagad.test_settings --noinput`): **327 tests ran, OK** (`9` PostgreSQL-only concurrency checks skipped by SQLite), including `core.tests.test_edge_stations`.
  - Isolated PostgreSQL rehearsal (`0021 -> 0022`, PK sequence sync with pre-existing `id=1` station, multi-org stations & signals, `CameraAvailability`, reverse guard, clean rollback `0022 -> 0021 -> 0022`): **passed** with temporary schema removed.
  - Pipeline suite (`unittest discover -s tests`): **86/86 passed**, including `EdgeCameraAvailabilityTests`.
  - Frontend suite (`npm test`): **64/64 passed**; `npm run build` passed (`4.27s`).
  - Preflight checks: `.\scripts\tagad.ps1 check -EdgeOnly -BackendUrl https://tagad.example.test` and full `.\scripts\tagad.ps1 check` passed.
  - Local PostgreSQL backed up to `backend/backups/tagad-20261130-065222.dump` and migrated to `0022_edge_stations` with all existing records preserved.

---

## S3 — B2B organization billing & subscriptions

**Status: Complete (November 30, 2026)**

### Objective

Add multi-tenant B2B school subscription management, quota enforcement, and billing/payment workflows suited to institutional customers.

### Payment flow selected

- **Option C (updated December 6, 2026):** Stripe Sandbox (Checkout Sessions in PHP + signed `Stripe-Signature` webhook, activated whenever `STRIPE_SECRET_KEY` is configured) **+** Institutional Invoice / PO with System Admin approval fallback (works immediately offline/locally).

### Checklist

- [x] Define and migrate `SubscriptionPlan` (name, code, billing interval, price, max classrooms, max cameras, max teachers, active flag), `OrganizationSubscription` (`trial`, `active`, `past_due`, `suspended`, current period start/end, plan reference), and `PaymentRecord` / `Invoice` (amount, status, reference, paid timestamp, method, notes).
- [x] Assign a safe default/grandfathered plan during migration so existing organizations continue operating without interruption.
- [x] Enforce plan quotas in backend creation/restoration paths for classrooms, cameras, and active teachers with clear, actionable validation errors.
- [x] Enforce subscription status on new session preparation/start (allowing read-only access to completed history/reports during `past_due` or grace states, and clear teacher-facing messaging when suspended).
- [x] Implement the chosen payment flow (webhook signature verification + idempotent payment recording if using a sandbox gateway, plus System Admin manual confirmation/audit trail).
- [x] Build **System Admin → Plans & Subscriptions** UI (manage plans, inspect tenant billing/usage, record/approve institutional payments, extend or suspend subscriptions) following `docs/UI_STYLE_GUIDE.md`.
- [x] Build **Org Admin → Billing & Plan** UI (view current plan, live usage vs. limits, renewal date, invoice/payment history, upgrade or pay action). Keep billing hidden from Teachers.
- [x] Audit every plan change, payment confirmation, and suspension event in `SystemLog`.
- [x] Add backend unit/permission/isolation tests and frontend unit tests covering quota enforcement, payment/activation, and role boundaries.

### Verification gate

- [x] An organization exceeding its plan's classroom, camera, or teacher limit is blocked by the backend with a clear message and preserved form inputs.
- [x] Completing a payment (or System Admin approval) transitions an organization to `active`, records an auditable invoice/payment, and updates quotas immediately.
- [x] Teachers never see billing controls; Org Admins see only their own organization's billing; System Admin manages all plans and org subscriptions.
- [x] Desktop/mobile layouts and light/dark themes follow `docs/UI_STYLE_GUIDE.md` (verified by style/accessibility/gradient tests and production build).

### S3 evidence (November 30, 2026)

- **Schema & migration** — `backend/core/models.py`, `backend/core/migrations/0023_subscriptions_billing.py`, `backend/tagad/settings.py`, `backend/.env.example`:
  - Added `SubscriptionPlan` (seeded with **Pilot Trial ₱0**, **Starter ₱2,499/mo**, **Standard ₱5,999/mo**, and **Campus ₱12,999/mo**), `OrganizationSubscription` (30-day cycle + 5-day `past_due` grace period), and `PaymentRecord` (with unique non-empty `provider_session_id` idempotency constraint).
  - Grandfathered existing organizations automatically during migration (`UMINDANAO` → `standard` active; `012345` → `pilot` active) with zero record loss.
- **Quota enforcement, session gating & dual payment APIs** — `backend/core/billing.py`, `backend/core/billing_views.py`, `backend/core/serializers.py`, `backend/core/views.py`, `backend/core/session_lifecycle.py`, `backend/core/session_views.py`, `backend/core/urls.py`:
  - Enforced `max_classrooms`, `max_cameras`, and `max_teachers` across create, restore, Quick Setup, user activation, and public teacher self-registration.
  - Enforced `suspended` session blocking on prepare/start/continue while preserving `past_due` grace-period continuity and read-only access to completed analytics and reports.
  - Implemented Org Admin billing endpoints (`/api/auth/billing/`, `invoice/`, `checkout/`, `checkout/verify/`), signed Stripe webhook (`/api/auth/billing/webhook/stripe/`), and System Admin management endpoints (`/api/auth/admin/billing/plans/`, `subscriptions/`, `payments/`, `approve/`, `reject/`) with full `SystemLog` auditing.
- **Frontend UI** — `frontend/src/billing.js`, `frontend/src/views/OrgBillingView.vue`, `frontend/src/views/PlatformBillingView.vue`, `frontend/src/router/index.js`, `frontend/src/layouts/AppLayout.vue`, `frontend/src/views/SessionView.vue`:
  - Built **Org Admin → Billing & Plan** (`/billing`) and **System Admin → Plans & Subscriptions** (`/plans`) using `.app-page-hero`, `.page-card`, `.stat-card`, `.app-data-table.responsive-data-table`, zero CSS gradients, and strict role separation (hidden from Teachers).
  - Added calm suspended / past-due banners on Live Session setup.
- **Verification:**
  - Backend suite (`manage.py test core.tests --settings=tagad.test_settings --noinput`): **334 tests ran, OK** (`9` PostgreSQL-only concurrency checks skipped by SQLite), including `core.tests.test_billing` (7 tests covering RBAC, tenant isolation, quotas, institutional invoices, early renewal, grace vs. suspended sessions, and Stripe checkout/webhook idempotency).
  - Isolated PostgreSQL schema rehearsal (`0022 -> 0023`, automatic small/medium grandfathering, clean rollback `0023 -> 0022 -> 0023`): **passed** with temporary schema dropped.
  - Frontend suite (`npm test`): **67/67 passed** (including `frontend/tests/billing.test.js`); `npm run build` passed.
  - Local PostgreSQL backed up to `backend/backups/tagad-20261130-191712.dump` and migrated cleanly to `0023_subscriptions_billing`.

---

## S4 — Production runtime hardening (R8)

**Status: Code & packaging complete (December 7, 2026) — live host Redis/SMTP verification paired with S5**

### Objective

Prepare Django, Channels, caching, media storage, and email for secure multi-process HTTPS cloud deployment. Aligns with **R8** in [`SYSTEM_RELIABILITY_ROADMAP.md`](SYSTEM_RELIABILITY_ROADMAP.md).

### Checklist

- [x] Separate development and production settings cleanly (`DEBUG=False` in production, strong `SECRET_KEY`, explicit `ALLOWED_HOSTS`, explicit `CSRF_TRUSTED_ORIGINS`, `TRUSTED_PROXY_COUNT`).
- [x] Enable HTTPS transport security (`SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS after HTTPS verification, proxy SSL header configuration).
- [x] Configure **Redis** support in `settings.py` via `REDIS_URL` for both Django `CACHES` (`RedisCache`) and `CHANNEL_LAYERS` (`channels_redis.core.RedisChannelLayer`), add `redis`, `channels-redis`, and `whitenoise` to `backend/requirements.txt`, and add `cache` check to `/api/health/ready/`.
- [x] Package persistent production storage (`media_data`, `backups_data`, `logs_data` volumes + configurable `MEDIA_ROOT`/`STATIC_ROOT`), LibreOffice headless PPTX conversion (`backend/Dockerfile`), built Vue SPA + automatic HTTPS reverse proxy (`deploy/frontend.Dockerfile`, `deploy/Caddyfile`), and multi-service `docker-compose.prod.yml` + `backend/.env.prod.example`.
- [ ] Configure live production SMTP email credentials (`EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`) on the cloud host and verify password-reset email delivery.
- [ ] Verify `/api/health/ready/` (PostgreSQL, Redis cache, file storage, LibreOffice, WebSockets) and `rehearse_database_recovery` on the live cloud host (local non-superuser DB role lacks `CREATEDB`; Docker `postgres:16-alpine` role supports it directly).
- [x] Run `manage.py check --deploy --fail-level WARNING` with zero unresolved warnings and document deployment & rollback in [`OPERATIONS.md`](OPERATIONS.md).

### Verification gate

- [x] Production `settings.py` loads `RedisCache` and `RedisChannelLayer` cleanly when `REDIS_URL` is set, and `manage.py check --deploy --fail-level WARNING` exits `0`.
- [x] Full backend (`335` tests OK) and frontend (`77/77` tests OK) suites pass with zero regressions.
- [ ] Live cloud host multi-worker `/api/health/ready/` and `rehearse_database_recovery` pass during Stage S5 provisioning.

### S4 evidence (December 7, 2026)

- **Runtime & drivers:** Updated `backend/requirements.txt` (`channels-redis==4.3.0`, `redis==5.2.1`, `whitenoise==6.8.2`), `backend/tagad/settings.py` (HTTPS/HSTS/proxy headers, `ALLOWED_HOSTS`, `REDIS_URL` cache + channels, WhiteNoise, `MEDIA_ROOT`/`STATIC_ROOT`), `backend/core/health.py` (`check_cache()`), and `backend/core/tests/test_operational_health.py`.
- **Container & HTTPS packaging:** Added `backend/Dockerfile` (Python 3.11 + LibreOffice headless + `postgresql-client` + Daphne), `backend/.dockerignore`, `deploy/frontend.Dockerfile`, `deploy/Caddyfile` (automatic Let's Encrypt HTTPS + `/api/*`, `/ws/*`, `/admin/*`, `/static/*` proxy + Vue SPA), `docker-compose.prod.yml`, `backend/.env.prod.example`, and cloud deployment/rollback runbook in [`OPERATIONS.md`](OPERATIONS.md).
- **Verification:**
  - Verified `REDIS_URL` loads `django.core.cache.backends.redis.RedisCache` and `RedisChannelLayer`.
  - `DJANGO_DEBUG=False` `manage.py check --deploy --fail-level WARNING` → **0 warnings / 0 errors**.
  - Backend suite: **335 tests ran, OK** (`9` PostgreSQL-only concurrency checks skipped on SQLite).
  - Frontend suite: **77/77 passed**; `.gitignore` verified (`backend/.env.prod` ignored, `backend/.env.prod.example` tracked); `git diff --check` exited `0`.

---

## S5 — Cloud hosting & live hybrid verification

**Status: Pending**

### Objective

Deploy the central TAGAD application over HTTPS and verify end-to-end hybrid operation with the physical three-camera classroom edge laptop.

### Checklist

- [ ] Provision cloud PostgreSQL, Redis, and the ASGI application host (with LibreOffice installed) + HTTPS domain/TLS certificate.
- [ ] Build and serve the production Vue frontend (`npm run build`) against the HTTPS backend API and WebSocket (`wss://`) endpoints.
- [ ] Apply database migrations (`manage.py migrate --check`) and create the initial System Administrator and pilot Organization/Edge Station.
- [ ] Configure the MSI classroom laptop in **edge-only mode** with the station's private API key, `camera_sources.local.json`, and `--backend-url https://<your-domain>`.
- [ ] Verify from a separate device/network that Teachers and Org Admins can sign in over HTTPS, upload slides, manage schedules, and view analytics/reports remotely.
- [ ] Run a live three-camera hybrid session in the classroom: confirm edge-reported camera availability, Prepare Session, 5-second countdown, live WebSocket engagement updates over `wss://`, Camera Preview with pipeline readings, Save & Continue Later / Finish Lesson, and PDF/CSV report download.
- [ ] Test temporary internet/camera disconnect recovery: confirm the session does not crash, heartbeats/ingestion recover idempotently, and raw video never leaves the local edge machine.
- [ ] Run a final secret and privacy audit (no credentials, RTSP URLs, raw frames, or private recordings in cloud storage, logs, or Git) and document the deployment & rollback procedure in [`OPERATIONS.md`](OPERATIONS.md).

### Final completion gate

- [ ] Two separate organizations operate cleanly on the hosted HTTPS instance with isolated rooms, schedules, billing/quotas, and edge stations.
- [ ] Live three-camera classroom monitoring runs smoothly from the local edge workstation to the hosted cloud app with acceptable latency and zero raw-video uploads.
- [ ] Teachers can complete an entire scheduled class and review reports from any browser without developer intervention.

---

## Related references

- [`SYSTEM_RELIABILITY_ROADMAP.md`](SYSTEM_RELIABILITY_ROADMAP.md) — R0–R8 reliability roadmap
- [`CLASS_SCHEDULING_AND_ACADEMIC_TERMS_PLAN.md`](CLASS_SCHEDULING_AND_ACADEMIC_TERMS_PLAN.md) — T1–T6 scheduling & single-station pilot design
- [`SESSION_CONTINUATION_CHECKLIST.md`](SESSION_CONTINUATION_CHECKLIST.md) — C1–C6 lesson continuation & recovery
- [`OPERATIONS.md`](OPERATIONS.md) — startup, health checks, logging, backups, and privacy rules
- [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) — canonical frontend tokens and component rules
