# TAGAD Post-Session Recommendation Engine Checklist

Prepared December 9, 2026.

**Status: R1–R4 complete (December 9, 2026).**

This checklist tracks the upgrade of TAGAD's post-session teaching recommendation engine so teachers receive specific, slide-targeted, actionable teaching advice in both the Analytics dashboard and exported PDF reports—supporting a Session 1 (Baseline) → Session 2 (Intervention) improvement workflow without external LLM API dependencies.

Check each item only after its stated verification gate passes, and follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and [`AGENTS.md`](../AGENTS.md) for every change.

---

## Stage overview

| Stage | Name | Scope | Status |
| --- | --- | --- | --- |
| R1 | Backend Rule-Based Recommendation Engine | Deterministic, threshold-driven per-slide recommendations + session-to-session trend in `backend/core/analytics.py` | Complete |
| R2 | Analytics Dashboard Recommendations UI | Structured Teaching Recommendations panel in `frontend/src/views/AnalyticsView.vue` & `frontend/src/assets/main.css` | Complete |
| R3 | Exported PDF Report Recommendations | Clean, non-clipping Teaching Recommendations section in `backend/core/report_generation.py` | Complete |
| R4 | Verification & Full Regression Check | Backend/frontend tests, production build, and `git diff --check` | Complete |

---

## R1 — Backend Rule-Based Recommendation Engine

**Status: Complete (December 9, 2026)**

### Objective

Replace the single hardcoded confusion sentence in `backend/core/analytics.py` with a deterministic, transparent, rule-based recommendation engine grounded in each slide's measured engagement states, slide duration, and previous-session comparison—while preserving full backward compatibility and existing data-quality safeguards.

### Checklist

- [x] Keep `insights.recommendation` as the concise top-priority summary string so existing consumers remain backward-compatible.
- [x] Add `insights.recommendations` returning a prioritized list of **2–4 structured recommendations**, each containing:
  - `category` (`confusion`, `boredom`, `disengagement`, `pacing`, `strength`, `trend`, `steady`)
  - `severity` (`high`, `medium`, `positive`, `neutral`)
  - `focus_label` (short teacher-facing tag: e.g., `Clarify concept`, `Tighten pacing`, `Reset attention`, `Split slide`, `Keep doing`, `Session trend`)
  - `slide_number` & `slide_title` (or `None` for session-level items)
  - `metric_label` (measured evidence, e.g., `24% confused · 6m 10s`)
  - `summary` (what TAGAD observed)
  - `action` (concrete teaching adjustment for the next session)
- [x] Implement deterministic threshold rules over slides with classified data (`has_data=True`):
  - **High Confusion (`confused >= 15%`):** Target the slide with highest confusion; recommend breaking down the concept with a worked example, visual walkthrough, or quick comprehension check.
  - **High Boredom (`bored >= 25%`):** Target the slide with highest boredom; recommend tightening pacing, trimming dense bullets, or adding a real-world example / interactive prompt.
  - **High Disengagement (`disengaged >= 25%`):** Target the slide with highest disengagement; recommend adding an attention reset (short poll, cold-call question, or 2-minute pair activity).
  - **Long Low-Focus Slide (`duration_seconds >= 300` and `engaged + attentive < 50%`):** Target the longest low-focus slide; recommend splitting the slide into shorter segments or adding a midpoint checkpoint.
  - **Strongest Slide (`engaged + attentive >= 50%`):** Highlight the highest positive-focus slide so the teacher knows what delivery style to repeat next session.
  - **Session-to-Session Trend (`engagement_change` available):** Call out overall engagement improvement or decline vs. the previous compatible session of the same subject (supporting Session 1 → Session 2 tracking).
  - **Healthy Fallback:** When no negative threshold is triggered, confirm engagement remained steady across slides instead of inventing a false issue.
- [x] Preserve the **data-quality safeguard**: when `data_quality['level'] == 'insufficient'` (or no classified slide data exists), keep `insights = None` so TAGAD never produces misleading recommendations.

### Verification gate

- [x] Add backend unit tests in `backend/core/tests/` verifying:
  - Each individual trigger threshold (confusion, boredom, disengagement, pacing/duration, strongest slide, previous-session trend).
  - Healthy fallback when all slides have strong engagement.
  - Backward compatibility of `insights['recommendation']`.
  - Strict withholding (`insights is None`) when `data_quality['level'] == 'insufficient'`.

---

## R2 — Analytics Dashboard Recommendations UI

**Status: Complete (December 9, 2026)**

### Objective

Present TAGAD's slide-specific teaching recommendations clearly inside `AnalyticsView.vue` so teachers can immediately see which slides to adjust before their next class, using existing TAGAD design tokens.

### Checklist

- [x] Keep the 3 summary highlight cards (`Highest Engagement`, `Most Confusion`, `Most Disengaged`) in the **Key Insights** section of `frontend/src/views/AnalyticsView.vue`.
- [x] Upgrade the single recommendation box into a scannable **Teaching Recommendations** list showing:
  - Slide pill (`Slide N`) or `Session` tag
  - Focus badge (`Clarify concept`, `Tighten pacing`, `Reset attention`, `Keep doing`, etc.) styled with semantic borders/tokens
  - Measured evidence label (`metric_label`)
  - Clear observation + concrete next-session teaching action
- [x] Preserve the **Insights withheld** amber notice whenever `analytics.insights` is `null`.
- [x] Follow [`UI_STYLE_GUIDE.md`](UI_STYLE_GUIDE.md) and reuse tokens in `frontend/src/assets/main.css` (light/dark themes, responsive layout, Inter 400/600, zero CSS gradients).

### Verification gate

- [x] Add/update frontend unit tests in `frontend/tests/` verifying structured recommendations render cleanly and fall back properly when insights are withheld.
- [x] Run `npm test` and `npm run build` in `frontend/` with zero errors.

---

## R3 — Exported PDF Report Recommendations

**Status: Complete (December 9, 2026)**

### Objective

Include TAGAD's actionable slide-by-slide teaching recommendations in exported PDF reports so teachers can save or print them after Session 1 and apply them directly in Session 2.

### Checklist

- [x] Keep the concise headline `insights['recommendation']` cleanly fitted inside the Page 1 **KEY INSIGHTS** box in `backend/core/report_generation.py`.
- [x] Add a cleanly formatted **Teaching Recommendations** section to the PDF (properly spaced/paginated so text never clips or overlaps) displaying each recommendation's slide target, focus label, measured metric, and next-session action.
- [x] When `insights` is `None`, continue showing the **INSIGHTS WITHHELD** explanation cleanly without broken layout.

### Verification gate

- [x] Add/update PDF report tests in `backend/core/tests/` verifying the generated PDF contains the slide-specific teaching recommendations when quality is sufficient, and omits them with the withheld explanation when quality is insufficient.

---

## R4 — Verification & Full Regression Check

**Status: Complete (December 9, 2026)**

### Objective

Confirm the entire TAGAD backend, frontend, and PDF report pipeline stay completely green after R1–R3.

### Checklist

- [x] Run backend test suite: `.\backend\venv\Scripts\python.exe backend\manage.py test core.tests --settings=tagad.test_settings` — **342 tests ran, OK** (`9` PostgreSQL-only skips).
- [x] Run frontend test suite and production build: `npm test` (**82/82 passed, 0 failed**) and `npm run build` (**succeeded**) inside `frontend/`.
- [x] Run `git diff --check` to confirm clean formatting and zero stray markers.
- [x] Update this checklist's stage statuses and checkboxes once verified.

---

## Optional Validation (If Time Permits): Session 1 vs. Session 2 Field Test

- [ ] **Session 1 (Baseline):** Teacher teaches normally while TAGAD monitors in the background; generate and review the post-session Analytics + PDF Recommendations report.
- [ ] **Session 2 (Intervention):** Teacher applies TAGAD's top slide recommendations (same subject, teacher, and classroom cameras, or comparable section) while TAGAD monitors again.
- [ ] **Comparison:** Record the `Avg. Engagement` delta (`engagement_change`), per-slide confusion/boredom/disengagement shifts, and brief teacher feedback on recommendation practicality.
