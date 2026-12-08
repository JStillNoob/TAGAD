# TAGAD Launch Readiness & Compliance Checklist

Prepared December 6, 2026.

**Status: L1–L5 complete (ready for cloud host deployment in S5 of [`SAAS_HYBRID_CLOUD_CHECKLIST.md`](SAAS_HYBRID_CLOUD_CHECKLIST.md)).**

This checklist tracks the legal, privacy (RA 10173 / Philippine Data Privacy Act), performance, metadata, and launch-readiness items needed so TAGAD is safe and polished for capstone defense, institutional pilots, and public cloud launch.

Check each item only after its stated verification gate passes, and follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and [`AGENTS.md`](../AGENTS.md) for every change.

---

## Stage overview

| Stage | Name | Scope | Status |
| --- | --- | --- | --- |
| L1 | Legal, Privacy & Billing Policy Pages | Public `/privacy` (RA 10173, minor/student institutional consent, strictly necessary cookies) and `/terms` (ToS, monthly billing, refund & cancellation policy, business/support contact) | Complete |
| L2 | Consent Capture & Data Deletion UX | Required consent checkbox on Registration, legal footer links on Login/Billing, and Data Retention & Deletion section in Settings | Complete |
| L3 | Image Compression & Load Speed | Compress 8 hero/empty-state PNGs (`~12.6 MB` total) without hurting visual quality, preserving aspect ratios and layout | Complete |
| L4 | Browser Metadata, Favicon & Crawl Hygiene | Link `favicon.svg`, add meta title/description & social preview tags in `index.html`, and add `robots.txt` blocking private app/API paths | Complete |
| L5 | Final Pre-Launch Audit (with S4/S5) | Force HTTPS, verify zero broken links, check mobile + light/dark themes, and confirm automated tests + build stay green | Complete |

---

## L1 — Legal, Privacy & Billing Policy Pages

**Status: Complete (December 6, 2026)**

### Objective

Provide clear, honest, accessible legal and privacy documentation tailored specifically to TAGAD's Hybrid Edge-Cloud classroom architecture and Philippine schools.

### Checklist

- [x] Add public route `/privacy` (`PrivacyPolicyView.vue`) accessible without login (and reachable while signed in):
  - Explain **RA 10173 (Philippine Data Privacy Act of 2012)** alignment: raw classroom video, audio, face crops, landmarks, and temporary tracking IDs stay in local classroom edge RAM and are never uploaded or stored in PostgreSQL/cloud storage.
  - List the exact categories of data TAGAD stores (educator/admin account info, organization & classroom metadata, uploaded slides, anonymized engagement aggregate counts, and operational `SystemLog` records).
  - Include a **Strictly Necessary Cookies** section (`sessionid`, `csrftoken` only; zero advertising or third-party tracking cookies).
  - Include a **Student & Minor Classroom Consent** section clarifying that students do not create accounts and subscribing institutions are responsible for classroom privacy notices/signage and institutional consent.
  - Document data retention schedules matching `cleanup_data` (failed presentations, reports, engagement summaries, system logs) and how to request correction or deletion.
- [x] Add public route `/terms` (`TermsView.vue`) accessible without login (and reachable while signed in):
  - Define acceptable institutional use (System Admin, Organization Admin, Teacher roles) and school responsibilities for classroom edge hardware and camera credentials.
  - Include **Monthly Subscription, Renewal, Grace Period & Refund Policy** (30-day prepaid monthly cycles, 5-day `past_due` grace period, read-only report access when suspended, cancellation/refund terms for institutional billing and Stripe card checkouts).
  - Include **Operator / Institutional Support Contact** details (project/organization identity, support email, Philippines jurisdiction).
- [x] Keep both views styled with [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) tokens (`page-card`, readable light/dark themes, zero CSS gradients, clean back/navigation links).

### Verification gate

- [x] Both `/privacy` and `/terms` load cleanly for signed-out and signed-in users, render with `<h1>`, pass light/dark contrast checks, and contain no broken links.

### L1 evidence (December 6, 2026)

- Added shared shell [`frontend/src/components/LegalPageShell.vue`](../frontend/src/components/LegalPageShell.vue), [`frontend/src/views/PrivacyPolicyView.vue`](../frontend/src/views/PrivacyPolicyView.vue), and [`frontend/src/views/TermsView.vue`](../frontend/src/views/TermsView.vue), wired in [`frontend/src/router/index.js`](../frontend/src/router/index.js) as public routes with `allowAuthenticated: true`.
- Verified with `npm test` (**71/71 passed**, including 4 new checks in [`frontend/tests/legal-pages.test.js`](../frontend/tests/legal-pages.test.js) and gradient/accessibility tests), `npm run build` (`4.32s`), and `git diff --check`.

---

## L2 — Consent Capture & Data Deletion UX

**Status: Complete (December 6, 2026)**

### Objective

Ensure users explicitly acknowledge TAGAD's Terms and Privacy Policy before registering, can reach billing/refund terms before paying, and know how to request data deletion.

### Checklist

- [x] Add a required consent checkbox (`I agree to the Terms of Service and Privacy Policy`) with clickable links to `/terms` and `/privacy` in [`frontend/src/views/RegisterView.vue`](../frontend/src/views/RegisterView.vue), with accessible error feedback if unchecked.
- [x] Add subtle footer links to **Privacy Policy** and **Terms & Refund Policy** on [`frontend/src/views/LoginView.vue`](../frontend/src/views/LoginView.vue) and [`frontend/src/views/OrgBillingView.vue`](../frontend/src/views/OrgBillingView.vue) (near checkout actions).
- [x] Add a **Data Privacy & Deletion** card in [`frontend/src/views/SettingsView.vue`](../frontend/src/views/SettingsView.vue) summarizing retention windows, linking to `/privacy` and `/terms`, and explaining how teachers/org admins request account deactivation or institutional data erasure under RA 10173.

### Verification gate

- [x] Registration blocks submission with a clear message until the consent checkbox is checked.
- [x] Legal links work from Login, Register, Billing, and Settings without breaking existing auth or form-validation tests.

### L2 evidence (December 6, 2026)

- Updated [`RegisterView.vue`](../frontend/src/views/RegisterView.vue), [`LoginView.vue`](../frontend/src/views/LoginView.vue), [`OrgBillingView.vue`](../frontend/src/views/OrgBillingView.vue), and [`SettingsView.vue`](../frontend/src/views/SettingsView.vue).
- Verified with `npm test` (**73/73 passed**, including new L2 assertions in [`frontend/tests/legal-pages.test.js`](../frontend/tests/legal-pages.test.js) and existing `validation-ui.test.js`), `npm run build` (`3.25s`), and `git diff --check`.

---

## L3 — Image Compression & Load Speed

**Status: Complete (December 6, 2026)**

### Objective

Shrink the heavy uncompressed illustrations under `frontend/public/illustrations/` (`~12.0 MB` total across 8 PNG files) so pages load rapidly over school Wi-Fi and cloud connections.

### Checklist

- [x] Measure baseline file sizes for all 8 PNG assets in `frontend/public/illustrations/` (`administrators.png`, `classes-hero.png`, `login-classroom.png`, `organizations.png`, `platform-hero.png`, `teacher-engagement-empty.png`, `teacher-hero.png`, `teacher-sessions-empty.png`).
- [x] Optimize/compress illustrations (downscaling from `1536×1024` to crisp `960×640` RGBA WebP at `quality=88, method=6`) while preserving visual sharpness, clean alpha transparency, and exact `3:2` `.app-page-hero` layout dimensions.
- [x] Update all 14 asset references across 8 Vue files (`AuthShell.vue`, `DashboardView.vue`, `OrganizationsView.vue`, `OrgBillingView.vue`, `PlatformBillingView.vue`, `SessionView.vue`, `StudentsView.vue`, `UserManagementView.vue`), remove superseded PNG copies, and add `loading="lazy"` on below-the-fold empty-state/card illustrations.
- [x] Record before/after total asset size in this checklist.

### Verification gate

- [x] Total illustration payload drops substantially (`12.00 MB` → `575.4 KB`, **95.3% smaller** — well under the `< 2 MB` target).
- [x] `npm test` (`73/73` passed) and `npm run build` (`3.28s`) pass, and hero/empty-state visuals remain crisp with clean alpha transparency and zero layout shift.

### L3 evidence (December 6, 2026)

| Illustration | Before (1536×1024 PNG) | After (960×640 WebP) | Savings |
| --- | ---: | ---: | ---: |
| `administrators` | 1,411.8 KB | 78.2 KB | 94.5% |
| `classes-hero` | 1,655.0 KB | 63.8 KB | 96.1% |
| `login-classroom` | 1,442.7 KB | 74.8 KB | 94.8% |
| `organizations` | 1,569.2 KB | 79.3 KB | 94.9% |
| `platform-hero` | 1,879.8 KB | 106.6 KB | 94.3% |
| `teacher-engagement-empty` | 1,140.7 KB | 32.2 KB | 97.2% |
| `teacher-hero` | 1,674.3 KB | 64.8 KB | 96.1% |
| `teacher-sessions-empty` | 1,519.0 KB | 75.7 KB | 95.0% |
| **Total** | **12.00 MB** | **575.4 KB** | **95.3%** |

---

## L4 — Browser Metadata, Favicon & Crawl Hygiene

**Status: Complete (December 6, 2026)**

### Objective

Ensure browser tabs, shared links, and search-engine crawlers receive clean metadata without exposing internal application routes.

### Checklist

- [x] Link existing `frontend/public/favicon.svg` in [`frontend/index.html`](../frontend/index.html) (`<link rel="icon" type="image/svg+xml" href="/favicon.svg" />`).
- [x] Add `<meta name="description" ...>` and basic Open Graph (`og:title`, `og:description`, `og:type`, `og:image`) metadata to [`frontend/index.html`](../frontend/index.html).
- [x] Add [`frontend/public/robots.txt`](../frontend/public/robots.txt) allowing only public entry/legal pages (disallowing `/api/`, `/dashboard`, `/session`, `/analytics`, `/classes`, `/students`, `/reports`, `/logs`, `/users`, `/organizations`, `/billing`, `/plans`, `/settings`, `/reset-password/`).

### Verification gate

- [x] Browser tab displays the TAGAD favicon cleanly; `dist/index.html`, `dist/favicon.svg`, and `dist/robots.txt` are emitted by `npm run build`.

### L4 evidence (December 6, 2026)

- Updated [`frontend/index.html`](../frontend/index.html) with SVG favicon + Apple touch icon, meta description, theme color (`#5A77DF`), and Open Graph / Twitter preview metadata.
- Added [`frontend/public/robots.txt`](../frontend/public/robots.txt).
- Verified with `npm test` (**75/75 passed**, including 2 new L4 checks in [`frontend/tests/legal-pages.test.js`](../frontend/tests/legal-pages.test.js)), `npm run build` (`3.02s`, verified `dist/index.html`, `dist/favicon.svg`, and `dist/robots.txt`), and `git diff --check`.

---

## L5 — Final Pre-Launch Audit (Paired with S4 & S5)

**Status: Complete (December 6, 2026)**

### Objective

Verify security transport, mobile ergonomics, link integrity, and automated checks before public hosting or live defense.

### Checklist

- [x] Enforce HTTPS, HSTS, secure cookies, `ALLOWED_HOSTS`, proxy SSL header, and optional `REDIS_URL` cache/channel layers in production (`DJANGO_DEBUG=False`) inside [`backend/tagad/settings.py`](../backend/tagad/settings.py) and [`backend/.env.example`](../backend/.env.example), passing `manage.py check --deploy --fail-level WARNING` with zero warnings.
- [x] Verify zero broken internal links across all routes (including `/privacy`, `/terms`, `/billing`, `/plans`, `/404`) and zero missing/uncompressed illustration assets via [`frontend/tests/launch-audit.test.js`](../frontend/tests/launch-audit.test.js).
- [x] Verify desktop + mobile responsive tables and light + dark theme contrast/zero-gradient compliance across Login, Register, Billing, Plans, Settings, Privacy, and Terms.
- [x] Run full backend (`manage.py test`), pipeline (`unittest`), frontend (`npm test` + `npm run build`), and preflight (`.\scripts\tagad.ps1 check`) suites with zero regressions.

### L5 evidence (December 6, 2026)

- **Production deployment check:** `DJANGO_DEBUG=False` `manage.py check --deploy --fail-level WARNING` → **0 warnings / 0 errors** (`System check identified no issues`).
- **Backend suite:** `manage.py test core.tests --settings=tagad.test_settings --noinput` → **334 tests ran, OK** (`9` PostgreSQL-only concurrency checks skipped on SQLite); `makemigrations --check --dry-run` and `migrate --check` passed.
- **Frontend suite & build:** `npm test` → **77/77 passed** (including `launch-audit.test.js`, `legal-pages.test.js`, `billing.test.js`, `navigation-smoke.test.js`, `accessibility-styles.test.js`, and `gradient-removal.test.js`); `npm run build` succeeded (`3.56s`).
- **Pipeline & preflight:** `unittest discover -s tests` → **86/86 passed**; `.\scripts\tagad.ps1 check` passed (Django, database, models, camera configuration, frontend, and CUDA ready); `git diff --check` passed.

---

## Already Verified in TAGAD (No New Work Needed)

- **API keys off frontend:** Stripe secret key, pipeline/station keys, DB password, and camera RTSP credentials remain server/edge-only and gitignored.
- **Custom 404 page:** Implemented in [`frontend/src/views/NotFoundView.vue`](../frontend/src/views/NotFoundView.vue).
- **Color contrast & keyboard navigation:** Enforced by `frontend/tests/accessibility-styles.test.js`, focus rings, and `AppDialog` focus management.
- **Form validation & brute-force/spam protection:** 12-char password rules, serializer validation, login & password-reset throttling (`core/auth_throttling.py`), and organization-code registration gating.
- **Data minimization:** Raw video stays on the local classroom edge device in RAM; zero student identities or face crops are persisted.
- **Transparent pricing & clean SDKs:** Clear PHP monthly tiers with no hidden fees, no dark patterns, and zero third-party ad/analytics trackers.

## Intentionally Not Applicable (Skipped to Avoid Bloat)

- **Cookie consent popup banner:** TAGAD sets only strictly necessary authentication/CSRF cookies (`sessionid`, `csrftoken`) and zero marketing/tracking cookies; disclosed cleanly in `/privacy`.
- **Email unsubscribe link:** TAGAD only sends transactional password-reset emails, not marketing newsletters.
- **Third-party web analytics / fake reviews / stock photo licensing:** Internal B2B school app with custom illustrations and built-in classroom engagement analytics.
