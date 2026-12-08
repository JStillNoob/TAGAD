# TAGAD Super Admin (System Admin) UX Improvement Checklist

Prepared December 9, 2026.

**Status: SA1–SA3 complete (December 9, 2026).**

This checklist tracks the usability and visual cleanup of the System Admin (Super Admin) pages (`backend/core/views.py`, `backend/core/billing_views.py`, `frontend/src/billing.js`, `frontend/src/views/PlatformBillingView.vue`, `frontend/src/views/DashboardView.vue`, and `frontend/src/assets/main.css`) so platform administrators have clear billing visibility on their Dashboard, properly aligned contextual actions on Plans & Subscriptions, and faster invoice/subscription workflows—with zero database migrations.

Check each item only after its stated verification gate passes, and follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and [`AGENTS.md`](../AGENTS.md) for every change.

---

## Stage overview

| Stage | Name | Scope | Status |
| --- | --- | --- | --- |
| SA1 | Backend Super Admin Billing Summary & Payment Method Filter | Add `billing` summary block to `DashboardSummaryView` for `SYSTEM_ADMIN` and optional `?method=` filter + `at_risk` / pending / collected totals in `billing_views.py` | Complete |
| SA2 | Cleaner Plans & Subscriptions UI | Fix stretched hero button bug, keep 1 context-aware primary hero CTA, move `+ New Plan` into Monthly Plans tab, upgrade to clean segmented tabs with counts, clickable summary cards, method filter, payment details modal, and `?tab=&status=` deep-linking | Complete |
| SA3 | Upgraded Super Admin Dashboard & Full Verification | Add **Needs Attention** strip + **Plans & Subscriptions** quick-access card on `DashboardView.vue`, add backend/frontend tests, run full regression suites + Vite build + `git diff --check` | Complete |

---

## SA1 — Backend Super Admin Billing Summary & Payment Method Filter

**Status: Complete (December 9, 2026)**

### Objective

Surface real-time SaaS billing health on the System Admin Dashboard and let Super Admins filter payment records by payment method without altering existing API contracts or adding migrations.

### Checklist

- [x] Add an additive `billing` object to `DashboardSummaryView` for `SYSTEM_ADMIN` containing:
  - `active_subscriptions`
  - `trial_subscriptions`
  - `past_due_subscriptions`
  - `suspended_subscriptions`
  - `pending_invoices`
  - `collected_this_month_php`
- [x] Add optional `?method=` filtering (`stripe`, `institutional_invoice`, `admin_grant`) to `AdminPaymentRecordListCreateView` (`GET /api/auth/admin/billing/payments/`) and unfiltered totals (`pending_invoices`, `collected_total_php`, `at_risk` status filter) to `AdminOrganizationSubscriptionListView`.

### Verification gate

- [x] Add backend unit tests in `backend/core/tests/test_dashboard.py` and `backend/core/tests/test_billing.py` verifying System Admin billing metrics and payment method filtering.

---

## SA2 — Cleaner Plans & Subscriptions UI

**Status: Complete (December 9, 2026)**

### Objective

Fix the broken stretched button layout in the hero, remove competing top-level buttons, place every action where it naturally belongs, and make reviewing pending invoices and at-risk schools effortless.

### Checklist

- [x] Fix `.platform-management-hero` button alignment in `frontend/src/assets/main.css` so hero buttons never stretch vertically.
- [x] Keep **one clear, context-aware primary hero action** in `frontend/src/views/PlatformBillingView.vue`: **`Review Pending Invoices (N)`** when invoices await approval, otherwise **`Record Offline Payment`**; move **`+ New Plan`** cleanly into the **Monthly Plans** tab header.
- [x] Replace competing `btn-primary`/`btn-secondary` tab buttons with a clean segmented `.classes-section-switcher` tab bar showing live counts: **`Subscriptions (N)`**, **`Invoices & Payments (N pending)`**, **`Monthly Plans (N)`**.
- [x] Make the 4 summary cards actionable & high-signal (`Active & Trial`, `Pending Invoices`, `At-Risk Schools`, `Total Collected`) so clicking a card jumps straight to that filtered view.
- [x] Add a **Method** filter (`All methods`, `Stripe Online / Card`, `Institutional Invoice / PO`, `System Admin Grant`) and a **Details** modal to the **Invoices & Payments** table.
- [x] Support `?tab=payments&status=pending` / `?tab=subscriptions&status=at_risk` query parameters for direct deep-linking from the Dashboard.
- [x] Follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) tokens (light/dark themes, responsive labeled tables, Inter 400/600, zero CSS gradients).

### Verification gate

- [x] Add frontend tests in `frontend/tests/billing.test.js` covering hero clarity, segmented tabs, payment details modal, method filter, and deep-link query support.
- [x] Run `npm test` and `npm run build` in `frontend/` with zero errors.

---

## SA3 — Upgraded Super Admin Dashboard & Full Verification

**Status: Complete (December 9, 2026)**

### Objective

Give Super Admins a complete SaaS command center on `/dashboard` covering Organizations, Administrators, and Plans & Subscriptions, and verify the entire repo stays green.

### Checklist

- [x] Update System Admin hero copy in `frontend/src/views/DashboardView.vue` to cover organizations, administrators, monthly plans, and billing.
- [x] Add a compact **Needs Attention** callout whenever `organizations_without_admin > 0`, `pending_invoices > 0`, or `past_due_subscriptions + suspended_subscriptions > 0`, with 1-click links to `/users` or `/plans`.
- [x] Add a **Plans & Subscriptions** quick-access card alongside **Organizations** and **Organization Administrators** (balanced 3-column desktop grid, responsive on mobile) showing live billing highlights.
- [x] Run full backend test suite (`core.tests`: **349 tests ran, OK**, `9` PostgreSQL-only skips), frontend test suite (`npm test`: **97/97 passed, 0 failed**), Vite production build (`npm run build`: **succeeded**), and `git diff --check`.
- [x] Update this checklist's stage statuses and checkboxes once verified.
