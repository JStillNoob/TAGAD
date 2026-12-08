# TAGAD Classes Management UX Improvement Checklist

Prepared December 9, 2026.

**Status: C1–C4 complete (December 9, 2026).**

This checklist tracks the usability, navigation, and setup-clarity improvements for the Classes Management page (`frontend/src/views/StudentsView.vue`, `ClassSchedulePanel.vue`, `EdgeStationsPanel.vue`, and supporting backend camera search) so school admins and teachers can configure classrooms, cameras, subjects, schedules, and edge stations without confusion.

Check each item only after its stated verification gate passes, and follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and [`AGENTS.md`](../AGENTS.md) for every change.

---

## Stage overview

| Stage | Name | Scope | Status |
| --- | --- | --- | --- |
| C1 | Natural Setup Flow, Room Readiness & Tab Consistency | Reorder tabs in setup order, add 4-step setup progress strip, per-room readiness badges + 1-click `+ Camera` / `+ Subject` shortcuts, and keep page header consistent across tabs | Complete |
| C2 | Cross-Tab Search Fix & Subjects-vs-Schedule Clarity | Add backend + frontend camera search (`?search=`), clarify Subjects vs. Schedule roles, and refresh counts when returning from Schedule | Complete |
| C3 | Beginner-Friendly Edge Stations Panel | Rename to `Edge Stations` (keeping `?section=stations`), fetch active org classrooms cleanly, add plain-English guidance, and show a ready-to-copy setup snippet with one-time keys | Complete |
| C4 | Verification & Full Regression Check | Backend/frontend tests, Vite production build, light/dark + mobile checks, and `git diff --check` | Complete |

---

## C1 — Natural Setup Flow, Room Readiness & Tab Consistency

**Status: Complete (December 9, 2026)**

### Objective

Make the Classes Management page follow the real-world order an administrator sets up a school (`Classrooms → Cameras → Subjects → Schedule → Edge Stations`), show at a glance which rooms are ready, and remove jarring layout jumps when switching tabs.

### Checklist

- [x] Reorder tabs in `frontend/src/views/StudentsView.vue` into natural setup order for admins: `Classrooms` → `Cameras` → `Subjects` → `Schedule` → `Edge Stations` (keeping `Subjects` as the default landing tab for Teachers, who only view assigned subjects and click **Start Session**).
- [x] Keep the hero header consistent across all 5 tabs (no abrupt disappearing hero when switching to `Schedule` or `Edge Stations`), showing record-management toolbar/stats only on record tabs cleanly without layout jarring.
- [x] Add a compact **Classroom Setup Guide** step strip (visible to admins when viewing active records) showing live progress across `1. Classrooms`, `2. Cameras`, `3. Subjects / Schedule`, and `4. Edge Stations (optional for local mode)`, with clickable jump-to-tab shortcuts.
- [x] Add a **Readiness** status badge to each active row in the Classrooms table (`Ready`, `Needs camera`, `Needs subject`, `Needs setup`) plus quick `+ Camera` and `+ Subject` row actions that open the existing modals pre-filled with that classroom.
- [x] Follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) tokens in `frontend/src/assets/main.css` (light/dark themes, responsive labeled tables, Inter 400/600, zero CSS gradients).

### Verification gate

- [x] Add pure helper unit tests for room readiness status and role-based tab ordering in `frontend/tests/`.
- [x] Run `npm test` and `npm run build` inside `frontend/` with zero errors.

---

## C2 — Cross-Tab Search Fix & Subjects-vs-Schedule Clarity

**Status: Complete (December 9, 2026)**

### Objective

Fix the broken search bar on the Cameras tab, keep counts accurate when classes are edited in Schedule, and make the difference between on-demand Subjects and term Schedules immediately clear.

### Checklist

- [x] Add `?search=` query filtering to `CameraMixin.get_queryset()` in `backend/core/views.py` matching `camera_name`, `ip_address`, `position`, and `classroom__room_code`.
- [x] Pass `search: search.value.trim()` in `fetchCameras()` inside `frontend/src/views/StudentsView.vue` (both initial load and debounced filter/pagination).
- [x] Add concise plain-English subtitles clarifying:
  - **Subjects:** On-demand or flexible classes teachers can start anytime (and includes scheduled classes linked to a term).
  - **Schedule:** Term-based weekly timetable that generates dated sessions for *Today's Classes*.
- [x] Refresh classroom/subject counts cleanly when switching away from `Schedule` back to `Subjects` or `Classrooms` so newly added scheduled classes immediately reflect in tab badges and lists.

### Verification gate

- [x] Add backend unit tests in `backend/core/tests/test_class_management.py` verifying `/api/auth/cameras/?search=...` filters by camera name, IP address, position, and room code within organization scope.
- [x] Verify frontend search & tab-refresh behavior in unit tests.

---

## C3 — Beginner-Friendly Edge Stations Panel

**Status: Complete (December 9, 2026)**

### Objective

Demystify the `Stations` tab for non-technical school administrators and fix the classroom list bug where archived/paginated table state leaks into the station assignment modal.

### Checklist

- [x] Display the tab label as **Edge Stations** (preserving the `?section=stations` query parameter and `stations-panel` / `stations-tab` IDs for full backward compatibility).
- [x] Add a clear 1-sentence plain-English explainer in `frontend/src/components/EdgeStationsPanel.vue`: explain that an Edge Station is the classroom laptop running TAGAD's local camera AI, and note that it is only needed when connecting classroom laptops to a cloud TAGAD server (not required for single-laptop local testing).
- [x] Fix classroom selection inside `EdgeStationsPanel.vue` so it loads active organization classrooms via `fetchConfigurationOptions('classrooms')` instead of inheriting the paginated/filtered `classrooms` prop (which breaks when `Records: Archived` is selected or when >20 classrooms exist).
- [x] Enhance the one-time station key banner with a **ready-to-copy PowerShell launch snippet** (`$env:TAGAD_STATION_KEY="..."; .\scripts\tagad.ps1 start -EdgeOnly -BackendUrl <url>`) and a dedicated copy button alongside the key copy button.

### Verification gate

- [x] Add frontend unit tests verifying `EdgeStationsPanel.vue` loads active classrooms independently, exposes plain-English setup guidance + copyable command snippet, and preserves `?section=stations` routing.
- [x] Verify existing `navigation-smoke.test.js`, `accessibility-styles.test.js`, and `gradient-removal.test.js` pass.

---

## C4 — Verification & Full Regression Check

**Status: Complete (December 9, 2026)**

### Objective

Confirm the entire backend, frontend, and Classes Management workflows stay completely green after C1–C3.

### Checklist

- [x] Run full backend test suite: `.\backend\venv\Scripts\python.exe backend\manage.py test core.tests --settings=tagad.test_settings` — **343 tests ran, OK** (`9` PostgreSQL-only skips).
- [x] Run frontend test suite and production build: `npm test` (**87/87 passed, 0 failed**) and `npm run build` (**succeeded**) inside `frontend/`.
- [x] Run `git diff --check` and confirm zero broken links, zero gradients, and clean light/dark + mobile CSS.
- [x] Update this checklist's stage statuses and checkboxes once verified.
