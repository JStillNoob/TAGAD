# TAGAD System Logs Usability Improvement Checklist

Prepared December 9, 2026.

**Status: SL1–SL3 complete (December 9, 2026).**

This checklist tracks the usability upgrade of TAGAD's System Logs feature (`backend/core/views.py`, `backend/core/serializers.py`, `backend/core/urls.py`, `frontend/src/views/SystemLogsView.vue`, `frontend/src/systemLogs.js`, and `frontend/src/assets/main.css`) so school admins and teachers can quickly inspect, filter, understand, and export audit logs—without requiring any database schema migration.

Check each item only after its stated verification gate passes, and follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and [`AGENTS.md`](../AGENTS.md) for every change.

---

## Stage overview

| Stage | Name | Scope | Status |
| --- | --- | --- | --- |
| SL1 | Backend Category Classification, Filtering & CSV Export | Deterministic activity categories, `?category=` filter, `category` field in `SystemLogSerializer`, and role-scoped `/api/auth/logs/csv/` export | Complete |
| SL2 | Easy-to-Use System Logs UI | Default 7-day range + 1-click date presets, category filter + semantic badges, live debounced search, Refresh & Export CSV, shared `PaginationControls`, and `UI_STYLE_GUIDE.md` polish | Complete |
| SL3 | Tests, Verification & Regression Check | Backend/frontend unit tests, full regression suites, Vite production build, and `git diff --check` | Complete |

---

## SL1 — Backend Category Classification, Filtering & CSV Export

**Status: Complete (December 9, 2026)**

### Objective

Make TAGAD's existing `SystemLog` records immediately filterable by activity domain and exportable as audit CSVs while preserving strict organization/teacher access boundaries and requiring zero database migrations.

### Checklist

- [x] Add deterministic activity categorization (`auth`, `sessions`, `classes`, `reports`, `billing`, `accounts`, `general`) shared by both `SystemLogSerializer` and `SystemLogListView`.
- [x] Add optional `?category=` filter to `GET /api/auth/logs/` (`SystemLogListView`) rejecting invalid category values with HTTP `400`.
- [x] Include read-only computed `category` field in `SystemLogSerializer` (backward-compatible).
- [x] Add `GET /api/auth/logs/csv/` (`SystemLogCsvView`) reusing the exact same role-scoped, filtered queryset with formula-injection protection (`_safe_csv_value`).

### Verification gate

- [x] Add backend unit tests in `backend/core/tests/test_system_logs.py` verifying category classification, `?category=` filtering, invalid category `400`, CSV export content + escaping, and strict org/teacher/system-admin permissions.

---

## SL2 — Easy-to-Use System Logs UI

**Status: Complete (December 9, 2026)**

### Objective

Replace the bare legacy System Logs table with a clean, scannable, low-friction audit log viewer that shows recent activity immediately and matches the rest of TAGAD's interface in light/dark mode and on mobile.

### Checklist

- [x] Default the date window to **Last 7 days** instead of Today-only, and provide 1-click date preset pills (**`Today`**, **`Last 7 days`**, **`Last 30 days`**, **`All time`**) synchronized with the custom `From` / `To` date inputs.
- [x] Add a **Category** filter (`All`, `Auth`, `Sessions`, `Classes`, `Reports`, `Billing`, `Accounts`, `General`) and render a readable semantic category badge on every log row.
- [x] Add live debounced search (`300ms`), a **`Refresh`** button, a **`Reset`** button that restores default filters cleanly, and an **`Export CSV`** link reflecting the active filters.
- [x] Display a clear role-scope indicator (*Organization activity* for Org Admins vs. *Your activity* for Teachers).
- [x] Upgrade layout and controls to [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) standards (`btn-primary` / `btn-secondary`, shared `PaginationControls`, 44px touch targets, Inter 400/600, light/dark tokens, responsive labeled cards, zero CSS gradients).

### Verification gate

- [x] Add frontend unit tests in `frontend/tests/system-logs.test.js` covering date range presets, category badge mapping, CSV URL generation, and UI style compliance.
- [x] Run `npm test` and `npm run build` in `frontend/` with zero errors.

---

## SL3 — Tests, Verification & Regression Check

**Status: Complete (December 9, 2026)**

### Objective

Confirm the entire TAGAD backend and frontend remain green after SL1–SL2.

### Checklist

- [x] Run backend test suite: `.\backend\venv\Scripts\python.exe backend\manage.py test core.tests --settings=tagad.test_settings` — **345 tests ran, OK** (`9` PostgreSQL-only skips).
- [x] Run frontend test suite and production build: `npm test` (**91/91 passed, 0 failed**) and `npm run build` (**succeeded**) inside `frontend/`.
- [x] Run `git diff --check` to confirm clean formatting and zero stray markers.
- [x] Update this checklist's stage statuses and checkboxes once verified.
