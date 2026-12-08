# TAGAD Teacher Classes & My Schedule UX Checklist

Prepared December 9, 2026.

**Status: T1–T3 complete (December 9, 2026).**

This checklist tracks the role-tailored upgrade of `/classes` for Teachers (`backend/core/timetable_views.py`, `backend/core/urls.py`, `frontend/src/views/StudentsView.vue`, `frontend/src/components/TeacherSchedulePanel.vue`, and `frontend/src/classManagement.js`) so teachers see their assigned **My Subjects** and read-only **My Schedule** (weekly timetable + dated week view) instead of admin hardware tables (`Camera Setup` / camera IPs / room capacity).

Check each item only after its stated verification gate passes, and follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and [`AGENTS.md`](../AGENTS.md) for every change.

---

## Stage overview

| Stage | Name | Scope | Status |
| --- | --- | --- | --- |
| T1 | Read-Only Teacher Timetable Endpoint | Add `GET /api/auth/my-schedule/timetable/` scoped strictly to `subject__teacher=request.user` in active academic terms (leaving `/api/auth/my-schedule/` and `/api/auth/cameras/` untouched for Live Session) | Complete |
| T2 | Teacher-Focused Classes & My Schedule UI | Replace Teacher `/classes` tabs (`Subjects \| Classrooms \| Cameras`) with `My Subjects \| My Schedule`, hide admin Camera Setup / IP addresses and admin stats from Teachers, and build read-only `TeacherSchedulePanel.vue` | Complete |
| T3 | Tests, Verification & Regression Check | Backend/frontend unit tests, full regression suites, Vite production build, and `git diff --check` | Complete |

---

## T1 — Read-Only Teacher Timetable Endpoint

**Status: Complete (December 9, 2026)**

### Objective

Give signed-in Teachers read-only access to their published weekly recurring slots and dated weekly classes across active academic terms without exposing other teachers' schedules or admin write endpoints.

### Checklist

- [x] Add `GET /api/auth/my-schedule/timetable/` (`TeacherTimetableView`) in `backend/core/timetable_views.py` and register it in `backend/core/urls.py`.
- [x] Scope strictly to `request.user.role == TEACHER`, `subject__teacher=request.user`, `subject__archived_at__isnull=True`, and active academic terms in `request.user.organization_id`.
- [x] Support optional `?term=<id>` and `?start=YYYY-MM-DD` (week start) parameters returning:
  - `terms`: active academic terms in the organization
  - `selected_term`: selected term metadata (`id`, `academic_year`, `name`, `start_date`, `end_date`, `timezone`, `has_ended`)
  - `slots`: published weekly recurring slots assigned to the teacher (`weekday`, `start_time`, `end_time`, `effective_start`, `effective_end`, `subject`)
  - `week_start` & `week_dates`: published occurrences for the requested 7-day week (with `cancelled`, `makeup`, `meeting_id`, `meeting_status`)
- [x] Keep `/api/auth/my-schedule/` and `/api/auth/cameras/` 100% unchanged so **Live Session** stays untouched.

### Verification gate

- [x] Add backend unit tests in `backend/core/tests/test_timetable.py` verifying strict teacher isolation, active-term filtering, weekly slot + dated occurrence output, invalid `?start=` `400`, and non-teacher handling.

---

## T2 — Teacher-Focused Classes & My Schedule UI

**Status: Complete (December 9, 2026)**

### Objective

Give Teachers a focused, calm `/classes` experience built around what they actually do (**My Subjects** and **My Schedule**), removing admin hardware clutter (`Camera Setup`, IP addresses, seat capacity) while keeping Org Admin and System Admin views intact.

### Checklist

- [x] Update `orderedClassSections()` and `defaultClassSection()` in `frontend/src/classManagement.js` so Teachers see **`My Subjects`** (`subjects`) and **`My Schedule`** (`my_schedule`) — never `Classrooms` or `Cameras`.
- [x] Update `frontend/src/views/StudentsView.vue`:
  - Show teacher-tailored hero copy (*"View your assigned subjects and weekly teaching schedule."*) and hide admin-only stat cards (`Classrooms`, `Seats`, `Cameras`) for Teachers.
  - Render `<TeacherSchedulePanel v-if="activeSection === 'my_schedule' && isTeacher" />`.
  - Keep Org Admin (`Classrooms → Cameras → Subjects → Schedule → Edge Stations`) and System Admin views untouched.
- [x] Build `frontend/src/components/TeacherSchedulePanel.vue`:
  - Switch cleanly between **This Week (Dated)** (7-day Mon–Sun selector with Previous / Today / Next week, makeup/cancelled pills, session status, and **Open Live Session** / **View Analytics** actions) and **Weekly Timetable** (grouped Mon–Sun recurring schedule).
  - Support term switcher if multiple active terms exist, plus a helpful empty state linking directly to **My Subjects** when no timetable is published yet.
  - Follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) tokens (light/dark themes, responsive labeled tables, Inter 400/600, zero CSS gradients).

### Verification gate

- [x] Update `frontend/tests/classes-ux.test.js` to verify Teachers get `My Subjects` + `My Schedule`, never `Cameras` / `Classrooms`, and verify `TeacherSchedulePanel.vue` contracts.
- [x] Run `npm test` and `npm run build` in `frontend/` with zero errors.

---

## T3 — Tests, Verification & Regression Check

**Status: Complete (December 9, 2026)**

### Objective

Confirm all backend, frontend, and Teacher/Admin Classes workflows stay green after T1–T2.

### Checklist

- [x] Run backend test suite: `.\backend\venv\Scripts\python.exe backend\manage.py test core.tests --settings=tagad.test_settings` — **347 tests ran, OK** (`9` PostgreSQL-only skips).
- [x] Run frontend test suite and production build: `npm test` (**96/96 passed, 0 failed**) and `npm run build` (**succeeded**) inside `frontend/`.
- [x] Run `git diff --check` to confirm clean formatting and zero stray markers.
- [x] Update this checklist's stage statuses and checkboxes once verified.
