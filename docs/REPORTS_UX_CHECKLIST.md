# TAGAD Reports Usability Improvement Checklist

Prepared December 9, 2026.

**Status: RP1–RP3 complete (December 9, 2026).**

This checklist tracks the usability upgrade of TAGAD's Reports feature (`backend/core/report_views.py`, `backend/core/urls.py`, `frontend/src/reports.js`, `frontend/src/views/ReportsView.vue`, and `frontend/src/assets/main.css`) so teachers and school admins can find meetings faster, filter/search generated reports, preview PDFs in one click, jump directly to Analytics, and see accurate report totals—without any database schema migrations.

Check each item only after its stated verification gate passes, and follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and [`AGENTS.md`](../AGENTS.md) for every change.

---

## Stage overview

| Stage | Name | Scope | Status |
| --- | --- | --- | --- |
| RP1 | Backend Report Filters, Accurate Totals & PDF Preview | `date_from`/`date_to` filtering, dedicated `/api/auth/reports/summary/` totals, meeting option search (`?search=`), and inline PDF preview (`?inline=1`) in `backend/core/report_views.py` | Complete |
| RP2 | Easy-to-Use Reports UI | Instant post-generate Download/Preview/Analytics actions, searchable meeting picker, date presets + format/search filter toolbar, Analytics & Preview row actions, and `UI_STYLE_GUIDE.md` polish | Complete |
| RP3 | Tests, Verification & Regression Check | Backend/frontend unit tests, full regression suites, Vite production build, and `git diff --check` | Complete |

---

## RP1 — Backend Report Filters, Accurate Totals & PDF Preview

**Status: Complete (December 9, 2026)**

### Objective

Expose complete filtering, accurate cross-page totals, meeting search, and inline PDF preview on the existing report API endpoints while keeping full backward compatibility and strict organization/teacher scoping.

### Checklist

- [x] Add optional `date_from` and `date_to` filtering (`session__session_date`, inclusive `YYYY-MM-DD`, rejecting invalid dates with HTTP `400`) and `generated_by` first/last name matching to `GET /api/auth/reports/`.
- [x] Reject invalid `report_type` query values with HTTP `400` and expose accurate role-scoped totals (`total`, `pdf_count`, `csv_count`, `latest_session_date`) via `GET /api/auth/reports/summary/` (preserving the strict `count/next/previous/results` pagination contract on `/api/auth/reports/`).
- [x] Add optional `?search=` filtering to `GET /api/auth/reports/options/` matching subject code, subject name, classroom room code, and teacher name/username.
- [x] Support `?inline=1` on `GET /api/auth/reports/<id>/download/` for PDF reports so browsers can preview PDFs in a new tab (keeping `as_attachment=True` as the default for downloads and CSVs).

### Verification gate

- [x] Add backend unit tests in `backend/core/tests/test_reports.py` verifying report search, format filter, date filter, invalid filter `400`, accurate summary totals, meeting option search, and inline PDF preview headers.

---

## RP2 — Easy-to-Use Reports UI

**Status: Complete (December 9, 2026)**

### Objective

Upgrade `ReportsView.vue` into a calm, fast, high-utility report hub matching the rest of TAGAD's interface (including System Logs' clean filter/preset pattern) in both light and dark themes.

### Checklist

- [x] Add instant post-generate actions (**Download now** + **Preview PDF** for PDFs + **View Analytics**) right inside the success banner after creating a report, and update generator copy to highlight that PDFs include **Teaching Recommendations**.
- [x] Add a quick debounced search input for closed class meetings in the generator panel so finding older sessions takes seconds.
- [x] Add a clean filter toolbar to **Generated Reports**:
  - 1-click session date presets (**`All time`** [default], **`Today`**, **`Last 7 days`**, **`Last 30 days`**) synced with custom `From` / `To` date inputs.
  - Debounced live search (`300ms`), **Format** select (`All formats`, `Polished PDF`, `Raw CSV`), **`Refresh`**, and **`Reset`**.
- [x] Drive the 4 summary stat cards from the backend's accurate `/api/auth/reports/summary/` totals (`total`, `pdf_count`, `csv_count`, `latest_session_date`) instead of counting only the current page.
- [x] Add **`Preview`** (for PDFs, new tab) and **`Analytics`** (`/analytics?session=<id>`) alongside **`Download`** and **`Delete`** in each row, following [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) tokens (44px controls, Inter 400/600, light/dark themes, responsive labeled cards, zero CSS gradients).

### Verification gate

- [x] Add frontend unit tests in `frontend/tests/reports-ux.test.js` covering date presets, preview URL helper, summary fallback helper, and `ReportsView.vue` / `main.css` contracts.
- [x] Run `npm test` and `npm run build` in `frontend/` with zero errors.

---

## RP3 — Tests, Verification & Regression Check

**Status: Complete (December 9, 2026)**

### Objective

Confirm the entire TAGAD backend and frontend stay completely green after RP1–RP2.

### Checklist

- [x] Run backend test suite: `.\backend\venv\Scripts\python.exe backend\manage.py test core.tests --settings=tagad.test_settings` — **346 tests ran, OK** (`9` PostgreSQL-only skips).
- [x] Run frontend test suite and production build: `npm test` (**95/95 passed, 0 failed**) and `npm run build` (**succeeded**) inside `frontend/`.
- [x] Run `git diff --check` to confirm clean formatting and zero stray markers.
- [x] Update this checklist's stage statuses and checkboxes once verified.
