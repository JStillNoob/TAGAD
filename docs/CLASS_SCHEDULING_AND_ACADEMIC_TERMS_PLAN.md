# Class scheduling and academic terms

Prepared November 18, 2026. Updated November 19 with the screen and interaction plan.

**Status: T1–T5 software complete. T6 pilot acceptance remains pending.**

Implement this feature in separate, verified stages. This document describes
the proposed application behavior and how to verify it.

## Purpose

Let an organization manage recurring classes in shared physical classrooms,
with assigned teachers, sections/groups, start/end times, and academic terms.
Teachers should see today's assigned classes and use the existing presentation,
camera-readiness, Save & Continue Later, and Finish Lesson workflows.

## Essential distinction

| Concept | Meaning | Illustrative example |
| --- | --- | --- |
| Classroom | Physical room owned by an organization. Its cameras stay attached to it. | Room 201 |
| Academic term | School-defined period with a label, start date, end date, and timezone. | AY 2026–2027, Semester 1 |
| Class offering | One subject taught to a particular section/group by an assigned teacher during a term. | IT23, BSIT-2A, Teacher A, Room 201 |
| Weekly schedule | Recurring weekdays and local start/end times for that offering. | Monday/Wednesday/Friday, 08:00–09:00 |
| Scheduled occurrence | One dated instance of that timetable. | Wednesday, November 18, 08:00–09:00 |
| Lesson | Uploaded presentation and saved teaching progress, potentially covering several occurrences. | A 25-slide lesson saved at slide 12 |
| Actual meeting | A teacher-started TAGAD session with its own timestamps, analytics, and recordings. | Teaching from 08:04 to 08:57 |

A timetable reserves planned time. An actual meeting records what really
happened. Their dates, durations, and statuses must remain distinguishable.

## Recommended first version

1. The organization admin creates a term, class offerings, and weekly schedules.
2. Each offering has one primary teacher, one section/group label, and one
   classroom. Multiple weekday/time slots can belong to the same offering.
3. Different offerings reuse that physical room and its camera records at
   different times. Do not create another set of cameras for each subject.
4. A teacher sees only their own eligible offerings and saved lessons.
5. Start and end times guide availability and show reminders. Teachers explicitly
   start, save, or finish meetings. Timetables do not automatically record rooms.
6. Term completion preserves class history. A new term gets new offerings;
   old offerings are not repurposed or overwritten.

The academic-year label can live on the term record initially. A separate
school-year model, subject catalog, student roster, attendance system, grading,
automatic timetable optimization, and unattended timetable-triggered recording
are outside version 1. Existing automatic recording of teacher-started sessions
is preserved.

### Configurable school calendars

Use the neutral internal name **Academic Term**. Each school supplies its actual
calendar and labels. A college can name terms Semester 1 and Semester 2; an SHS
organization can use the periods its school actually follows. These are design
examples, not claims about a required school calendar.

Do not assume every school uses identical dates or exactly two semesters.
Grading periods such as quarters need not create new class offerings if the
class continues unchanged. Separate grading-period support can be added later.
Allow overlapping term dates for different school programs. Shared room and
teacher conflicts must still be checked across those terms.

### Shared-room example

All entries below are illustrative and belong to the same organization's term.

| Room | Subject | Section/group | Teacher | Days | Time |
| --- | --- | --- | --- | --- | --- |
| 201 | IT23 | BSIT-2A | A | Mon/Wed/Fri | 08:00–09:00 |
| 201 | MATH11 | BSIT-1B | B | Mon/Wed/Fri | 09:00–10:00 |
| 201 | IT23 | BSIT-2B | A | Mon/Wed/Fri | 10:00–11:00 |

These are three offerings, one physical classroom, and one set of room cameras.
IT23 can be repeated for another section or a later term without confusing the
offerings' IDs, lessons, reports, or camera assignments.

## Organization-admin workflow

1. Create a draft term with academic-year label, term name, dates, and timezone.
2. Create offerings using existing classrooms and teachers, adding subject code,
   subject name, and section/group label. No individual student IDs are needed.
3. Enter weekly time slots. Check conflicts before publishing the timetable.
4. Review a room timetable and a teacher timetable, including validation errors.
5. Publish when the calendar, assignments, and processing setup are ready.
6. Cancel a single occurrence for a holiday or cancelled class. Add an approved
   makeup occurrence without changing all remaining weeks.
7. At term end, review unfinished lessons and close the term. Copying selected
   offerings and schedules to another term must create new records in draft.

Keep these functions in organization administration. Platform superadmins retain
their separate organization-management scope. Teachers cannot edit another
teacher's timetable or change school term dates.

## Teacher workflow

The Live Session page gains **Today's Classes**, showing subject, section/group,
room, scheduled time, and a clear state such as Upcoming, Ready to Prepare,
Preparing, Live, Class Ended, or Cancelled.

1. Select the assigned class, upload/select a presentation, or choose a saved
   lesson from that same offering.
2. Review details before camera preparation. Opening the page or uploading a
   presentation does not reserve a room or start recording.
3. Prepare when the permitted preparation window opens and the room is free.
   Resolve the selected cameras from this room's current active camera records.
4. Start after camera readiness and schedule eligibility are confirmed again.
5. At scheduled end, show a clear reminder with Save & Continue Later and Finish
   Lesson. Keep Teaching remains available while the teacher resolves the end.
6. A later occurrence can continue the saved lesson from its confirmed slide.
   It receives a new actual meeting and a separate recording folder.

Follow `UI_STYLE_GUIDE.md` and reuse the current cards, tabs, dialogs, validation,
pagination, themes, and recovery patterns. Class selection must show code,
section/group, term, and room wherever subject code alone becomes ambiguous.

## Screen and interaction plan

Use the current Classes page and Live Session page as the design reference.
Keep the sidebar, hero size, spacing, colors, and right-aligned metric numbers.
Use the Classes tabs and `.page-card` surfaces, `.app-data-table` with the
existing mobile card layout, centered `.app-dialog` forms, and `SearchablePicker`
for room and teacher selection. Use the Live Session cards and end-of-class
dialog for the teacher. Keep controls and status messages readable in both themes.

### Organization admin in Classes

Add a **Schedule** tab beside **Subjects**, **Classrooms**, and **Cameras**.
Keep term management in this tab under **Term Actions**. The first
visit with no terms shows **Create Term**. Ask for the academic year, term
name, and inclusive start and end dates. Show the timezone used for scheduling.

| Area | What the admin sees and does |
| --- | --- |
| Schedule toolbar | Term selector, Room and Teacher filters, search by subject or section, and **Add Class**. **Term Actions** includes Close Term, Extend Term, and Copy to New Term when applicable. |
| Published dates | Open to the term's current week with today selected. Use Previous, Next, Today, or a dated day button. Show the selected day's published rows in start-time order, including cancellations and makeup classes. Phones use the existing labeled card layout. |
| Weekly timetable | **Edit Weekly Timetable** opens the recurring slots grouped by weekday. This view has the count of draft changes and **Publish Schedule**. |
| Add or edit class | In the existing dialog style, choose or enter the subject for this offering, enter the section, and pick the teacher and room. Select weekdays and enter one start/end pair. **Add another time slot** handles classes that meet at different times on different days. Prefill the selected term. |
| Draft review | **Save Draft** keeps entries available to the admin. **Publish Schedule** checks the whole term and makes the reviewed timetable available to the assigned teachers. Show a count of draft changes before publishing. |
| Single-date changes | **View Details** opens the selected published occurrence. Use **Cancel This Date** or **Add Makeup Class** there. Show the class and exact date in the cancellation confirmation. |

If a slot conflicts, keep the form values and explain the conflict next to the
slot. For example: **Room 201 is booked for MATH11 · BSIT-1B on Monday,
9:00–10:00. Choose another time or room.** If a conflict arises during publish,
keep the draft and link to the affected row. Editing a published schedule
changes future, unused occurrences after publication and revalidation. Dates
with an ongoing or recorded meeting retain their original schedule context.

### Teacher in Live Session

Put **Today's Classes** above **Saved Lessons**. Each card shows the local time,
subject, section, room, and status. **View Class** opens the existing **Session
Details** card with the schedule and class fields prefilled. The teacher can
select or upload the presentation there. Keep **Prepare Session** inside the
same card so the next action sits beside the readiness information.

| Card state | Available action or explanation |
| --- | --- |
| Upcoming | **View Class** to review the details and select a presentation. Show when preparation opens. |
| Ready to Prepare | **Prepare Session** for the room's configured cameras, or **Continue Lesson** when there is saved progress for this class. Show its last saved slide. |
| Preparing | **Open Preparation** to check camera readiness. Explain when **Start Session** becomes available. |
| Live | **Return to Session**, including after a page refresh. |
| Room still in use or cameras offline | Name the blocker in Session Details. Keep the class and presentation selection available for retry. |
| Cancelled or ended | Show the status on the card. When TAGAD logged a meeting, offer **View Session**. |

If a class starts at 9:00, the teacher can review the deck earlier and prepare
at 8:50 if the room and station are free. At 9:00, **Start Session** becomes
available once the selected cameras are ready. At the scheduled end, the
existing end dialog lets the teacher save at the current slide or finish the
lesson. On the next scheduled date, **Continue Lesson** opens the same deck
at the saved slide. An active meeting takes precedence over new setup actions.

### Pilot walkthrough before rollout

Have one admin schedule two back-to-back classes in Room 201 and try to add an
overlap. Then sign in as each teacher and check that their assigned class is easy
to find. Use the first class to test saving and resuming, and the second to test
the room handoff. Repeat the main actions at phone width and with the keyboard.
Review the form labels and blocker messages before enabling schedule-driven
starts for more organizations.

## Timing and occupancy rules

These are the version 1 defaults. Times shown to teachers are in the school's
timezone. The server applies the boundaries even when a browser clock differs.

| Situation | Proposed behavior |
| --- | --- |
| Before the class | Allow preparation up to 10 minutes early, only if the room and station are available. Reviewing/uploading can happen earlier. |
| Before scheduled start | Start remains unavailable. Preparation alone never starts official timing, analytics, or recording. |
| Late teacher | Allow start within the scheduled period after revalidation. Store the real start, not the timetable start. |
| After the slot ends, with no meeting started | Do not backdate a meeting. Show Not recorded in TAGAD and offer an org-admin-approved makeup schedule. This does not mean students were absent. |
| Meeting reaches scheduled end | Prompt the teacher to save or finish. Do not silently finish a lesson, cut recording, or claim the room is free while teaching continues. |
| Previous class is overrunning | Show Room still in use to the next teacher. Allow details/presentation review but block camera preparation and start. |
| Previous meeting has ended and the station is closing its streams | Show Finishing previous session. Recheck station readiness before acquiring it for preparation. |
| Teacher leaves a preparation | Reuse existing preparation expiry/cancellation, capped at the occurrence end. Release reservations and retain saved progress. Legacy preparation expiry stays unchanged. |
| Cameras or processing station unavailable | Keep the class and saved lesson intact. Show the affected readiness issue and allow retry during the valid window. |
| Browser/network failure | Reuse exact meeting/action recovery. A timetable reaching its end does not resolve an unconfirmed save/finish request. |

Use half-open planned intervals: 08:00–09:00 and 09:00–10:00 are adjacent and
allowed. A teacher still has to release an actual meeting before the next
teacher can prepare that room. Schools requiring a setup/turnover buffer need
that policy decided before publishing; no hidden buffer is assumed.

The first version supports same-day slots with end later than start. Overnight
classes require a separately designed date and conflict policy.

## Conflicts and concurrent actions

- Reject overlapping actual dates/times for the same classroom or teacher,
  including occurrences from overlapping terms in the same organization.
- Reject overlaps for the same normalized section/group in the same term.
  The group label identifies a cohort for scheduling, not individual students.
- Evaluate actual occurrence dates. Overlapping effective date ranges and the
  same weekday alone do not prove that two short schedule ranges share a date.
- Validate makeup occurrences against all affected room, teacher, and cohort
  reservations. Cancelling an occurrence releases its planned reservation.
- Recheck eligibility and occupancy in the shared backend lifecycle during
  preparation and start. Frontend checks alone cannot enforce reservations.
- Prevent two teachers from preparing/using the same room simultaneously. Keep
  the existing one-unfinished-meeting-per-teacher and per-lesson guarantees.
- Serialize timetable publication and scheduled prepare/start under the same
  organization lock. Recheck eligibility and conflicts inside the transaction.
- Retry identical requests idempotently. Concurrent clicks or another browser
  tab must resolve to one committed preparation/meeting or an actionable conflict.

A scheduled occurrence may have several sequential actual meetings, for example
after an intentional save and restart during the same class period. Allow at
most one unfinished meeting for that occurrence. Do not impose an all-time
unique occurrence-to-meeting link that would break existing continuation.

For version 1, makeup occurrences retain the offering's teacher and classroom.
Substitute teachers and room transfers require an explicit later extension.
Existing lesson ownership and classroom bindings must never be silently changed
to fit an exception. An admin must not take over another teacher's live lesson
through a schedule edit.

## Academic-term end

- Enforce the term's end date on new starts even if an administrator has not
  yet marked the term Closed. Date eligibility is checked by the server.
- Allow an already-started meeting to save/finish after the boundary. Do not
  truncate its real duration or silently mark its lesson completed.
- Keep old offerings, dates, analytics, lesson progress, and report references.
  Read access remains subject to existing teacher ownership and organization scope.
- Saved lessons remain saved. Continuing in an ended/closed term is blocked by
  default. Finishing a saved lesson remains possible without working cameras.
- An approved extension must explicitly change the eligible calendar and recheck
  conflicts. Cross-term lesson transfer is outside version 1. A teacher can reuse
  an authorized presentation for a new lesson without rewriting the old history.
- New-term cloning copies chosen setup into new draft offerings/slots. It copies
  no live sessions, analytics, student attendance, or recording files.
- Academic history retention and raw-video retention are separate policies.
  Term closure does not extend the recorder's approved media-retention deadline.

## Proposed data changes

`Subject` currently combines a subject, one teacher, and one classroom. Reuse it
as the initial class-offering record internally instead of introducing a separate
subject catalog immediately. Its stable ID remains the reference for lessons.

| Record | Proposed additions or responsibility |
| --- | --- |
| AcademicTerm | Organization, academic-year label, term label, inclusive local start/end dates, timezone, Draft/Active/Closed state. |
| Subject / class offering | Nullable term for legacy classes, section/group label, existing subject code/name, teacher, and default classroom. The term identifies the organization for scheduled offerings. |
| ClassSchedule | Offering, one weekday per row, local start/end times, effective dates inside the term, and publication/archive state. |
| ScheduledOccurrence | Schedule reference or makeup origin, local class date, planned UTC start/end, revision, and cancellation state. Materialize a bounded term's occurrences when publishing, avoiding a new background scheduler. |
| ClassroomSession | Nullable occurrence link, classroom and station reservation references for pilot work, and planned context snapshot. Actual start and end remain authoritative. |

Store operational timestamps in UTC and display them in the organization's
configured timezone, initially defaulted from the existing project timezone.
Keep recurring weekly times in that timezone. Reject nonexistent/ambiguous local
times that cannot be resolved explicitly. Changing a timezone or timetable must
not rewrite a historical meeting's planned-context snapshot.

Preserve both planned and actual information. A scheduled 08:00–09:00 class taught
08:04–08:57 reports 53 minutes of actual teaching. Saving for another day does
not count the gap as teaching time. Recording and ingestion keep using actual
session IDs and actual slide events, never a recurring schedule ID alone.

### Uniqueness and migration

Room codes remain globally unique. In T2, legacy subject codes retain their
separate, case-insensitive uniqueness rule. Scheduled offerings use term ID,
normalized subject code, and section. Term IDs already identify an organization,
so the subject does not need a second organization field. The API requires the
term, classroom, and teacher to belong to the same organization. Audit room-code
scoping for different organizations/buildings separately.

1. Back up and audit current subjects, room usage, and unfinished meetings.
2. Introduce additive nullable links first. Preserve old IDs and historical data.
3. Leave existing records unassigned. Create a new offering when scheduling an
   existing subject code in a term. History remains attached to its original ID.
4. Let an org admin review assignments. Publishing makes the timetable visible.
   After a pilot walkthrough, an org admin explicitly enables schedule-driven
   starts for that organization. Until then teachers keep the current manual
   flow. After activation, every new meeting and continuation in the pilot must
   select an eligible published occurrence. Flag unscheduled classes so the
   admin can schedule them before activation.
5. Keep pre-existing open meetings recoverable. Enforce new schedule eligibility
   on newly scheduled work without preventing an old meeting from closing.
6. Freeze the code, section, teacher, room, and term for published offerings and
   offerings with linked teaching history. Another term or section receives a
   new offering. Within-term teacher or room reassignment requires the deferred
   versioned-transfer design.
7. Review API serializers, Quick Setup, source selectors, access queries, filters,
   analytics labels, exports, and all lifecycle entry points before enforcing
   new constraints. Direct API requests must obey the same policies as the UI.

Actual reservation constraints need a persisted classroom reference rather than
a uniqueness check through a related subject. Audit conflicting legacy open
meetings before adding any database constraint; never auto-delete them to make
a migration pass.

## Processing capacity and cameras

A timetable does not make one laptop capable of processing every room at once.
The current recording controller supports one local pilot session at a time.
Version 1 must respect that station capacity and verify the selected room's
existing source mapping before preparing. Multiple simultaneous rooms require
separately provisioned stations and an explicitly designed station/organization/
network ownership scheme. They are not promised by this scheduling feature.

Use the current room's camera records and preparation-to-start worker handoff.
Record only after an actual session starts. A cancelled timetable occurrence,
camera reassignment, or term change must not redirect an active capture to a
different room or overwrite an earlier meeting's files.

### Teacher setup and station handoff

IT provisions the pilot laptop, connects and maps the room's cameras, and
verifies the laptop can use the camera network through Ethernet. The desktop
launcher starts TAGAD and its workers. In day-to-day use the teacher plugs in
Ethernet, opens TAGAD, and chooses their class. If the network, launcher, or
room mapping is unavailable, show the relevant status in **Session Details**
and direct the teacher to retry or contact IT. Camera setup and credentials
stay with IT rather than becoming part of the teaching form.

Version 1 is a single processing station assigned to one pilot organization.
The server must scope that station's work discovery to the pilot organization
and verify that work belongs to its reservation. Leaving the lobby or closing
the browser does not release an active meeting. At the scheduled end, the
teacher receives the save/finish prompt and remains the owner of that decision.
If a session is abandoned, support helps the teacher reopen and resolve it.
Automatic cutoffs and administrator force-finish are deferred.

| Operation | Server contract |
| --- | --- |
| Prepare | Require assigned teacher, an active published occurrence, an eligible time, and a ready station. Reserve the room and the station atomically, and pin the occurrence ID and revision. Take the earlier of the existing 30-minute expiry and the slot end. Identical retries for the same occurrence, presentation or saved lesson, and cameras return the same preparation. Changes to a prepared occurrence require its preparation to be cancelled or expired first. |
| Start | Revalidate the occurrence and reservation, enforce `start <= server time < end`, and check fresh worker heartbeats for the selected room cameras. Scheduled starts use the prepared entry point. The legacy direct-start entry point cannot bypass these checks once the pilot is activated. |
| Cancel or expire preparation | Remove prepared work from discovery and retain any previously saved slide. Check expired preparations across the pilot before trying to reserve the station for a different teacher. |
| Save or finish | Commit the actual meeting end and end action using the existing lifecycle. Remove it from work discovery. The room's teaching occupancy ends, and the station remains unavailable until its previous workers and any recorder have closed. |
| Station ready again | T4 must use a fresh station signal to confirm cleanup. A lost or stale signal produces **Processing station unavailable**, with retry. The UI distinguishes this from a room occupied by a live lesson. |
| Continue | Require an occurrence for the saved lesson's same offering. Reuse the existing owner, presentation, latest-save, and revision checks. Start a new actual meeting and recording at the saved slide. Multiple sequential meetings in one slot are allowed if time and capacity permit. |

In scheduled mutations, lock the organization before the existing user →
presentation → lesson → meeting locks. The organization lock owns publication,
exception writes and new reservation acquisition for the single-station pilot.
Keep database uniqueness for unfinished meetings per teacher and lesson and add
database guarantees per occurrence, room, and station for the scheduled pilot.
Slot expiry and reservation release recheck the meeting under lock. Any path
that needs the organization lock takes it first. Run expiry before entering a
transaction that already holds a later lock. Before enabling the pilot, drain
its manual preparations and active meetings so they cannot bypass acquisition.

### T1 design walkthrough

| Scenario | Expected result |
| --- | --- |
| Publish IT23 08:00–09:00 and MATH11 09:00–10:00 in Room 201 | Both publish. Moving MATH11 to 08:45 conflicts. A failed publish keeps the previous published timetable and preserves the draft. |
| Math teacher opens class at 08:50 and IT23 is still live | Presentation setup is available. Camera preparation is blocked. If IT23 ends at 09:03, Math waits for the station to finish closing streams and can start at the actual ready time before 10:00. |
| Teacher opens two tabs, or clicks Start at exactly 10:00 | An identical preparation returns the same meeting. A conflicting preparation is rejected. At 10:00 a new 09:00–10:00 meeting cannot start. |
| IT23 saves slide 12 and continues at its next slot | The next meeting starts at slide 12 with a new session ID. The earlier meeting retains its dates, analytics, and recording. Neither timing nor recording spans the gap. |
| Admin cancels a future Monday class and adds a makeup | Only that date is cancelled. The makeup runs through the same conflict checks. The teacher sees both statuses without changing their saved lesson. |
| Term ends or the admin closes it | After natural or early closure, new starts are blocked. An active meeting can still save or finish. Reports and saved progress remain available. Early closure is rejected while the term has an open preparation and can be retried after it is cancelled or expires. |
| Legacy data or station outage | Uncategorized existing records keep their IDs and reports. An offline station leaves the presentation and saved progress intact. Existing manual flow remains available for organizations outside the pilot. |

Reviewed against the current session create/prepare/start/end APIs, continuation
and preparation expiry, controller work discovery, recorder reconciliation, and
camera source matching. Current code already handles teacher/lesson ownership,
saved slides, fresh camera heartbeats, and session-driven recording. Scheduled
eligibility, scoped work discovery, station signals, and reservations still need
implementation and runtime verification.

## Implementation stages for future goals

T1 is complete as a design review. T2–T4 are implemented and migrated locally.
T5 required no schema change. T6 remains pending.

| Stage | Work | Verification gate |
| --- | --- | --- |
| T1 — Contract and policy (complete) | Define UI, timing rules, manual rollout, closure, station capacity, locks, and date exceptions. | Reviewed against the current code and traced through the design walkthrough above. |
| T2 — Terms and offerings (complete) | Add scoped terms, offering metadata, reviewed uniqueness, and backward-compatible migration. | Existing records and C1–C6 flows survive. The same subject code can belong to distinct valid offerings. |
| T3 — Timetable and exceptions (complete) | Publish weekly occurrences, identify conflicts, and support single-date cancellation and makeup. | Adjacent classes pass. Room, teacher, and cohort overlaps are rejected, including concurrent PostgreSQL requests and overlapping terms. |
| T4 — Teacher/session integration (software complete) | Add Today's Classes, schedule revalidation, room reservations, reminders, and links to actual meetings. | Prepare, start, continue, retry, and expiry retain C1–C6 behavior. Selected cameras belong to the reserved room. |
| T5 — Term closure and history (software complete) | Handle date boundaries, closed term access, unfinished lessons, next term drafts, and planned versus actual reporting. | Closing a term preserves progress and history. Existing reports retain their original contents. |
| T6 — Acceptance and recovery | Run focused backend/frontend checks, migrations, role/isolation tests, production build, and available physical handoff checks. | Complete the scenarios below and record commands, outcomes, limitations, and recovery evidence before rollout. |

### T2 verification

- Organization admins can list, create, and edit their own draft terms through
  `/api/auth/academic-terms/`. The existing subject API accepts term and section.
  Draft classes stay out of session preparation.
- The Django suite ran 297 checks with five PostgreSQL-only continuation checks
  skipped by SQLite. All four new API checks passed in an isolated PostgreSQL
  schema. The migration rehearsal preserved a legacy class and its meeting and
  confirmed rollback protection for saved term data.
- The frontend production build and all 64 frontend tests passed.
- Local backup `backend/backups/tagad-20261119-042046.dump` was created before
  applying migration `0018_academic_terms`. The migration preserved 9 subjects,
  36 sessions, 7 reports, and 6 lessons and left all existing subjects unassigned.

### T3 verification

- **Classes → Schedule** lets organization admins create or edit a draft term,
  create classes with weekly slots, edit draft class details and slot times, and
  review and publish the timetable. Filter by room or teacher, or search by
  subject or section. Use **View Dates** for cancellations and makeup classes.
- Publication checks actual dates and uses the organization lock. A rejected
  publication preserves the previously published timetable and links to the
  draft slot. Republication only changes future dates. The term and draft UI
  use the existing Classes tabs, pickers, tables, and dialogs.
- The scoped teacher API at `/api/auth/my-schedule/` returns their published
  classes for today. T4 must connect this to Live Session, add occurrence
  ownership to preparation and start, and prevent edits to reserved dates.
- Eight timetable checks passed in isolated PostgreSQL, including simultaneous
  overlapping publications. The full Django suite ran 305 checks on SQLite
  with six PostgreSQL-only checks skipped. The frontend build and all 64 unit
  checks passed. The Playwright flow covered mobile term setup and desktop
  publication with conflict recovery, one-date cancellation, and a makeup class.
- Applied `0019_class_timetable` locally after creating
  `backend/backups/tagad-20261119-044420.dump`. The existing 9 subjects, 36
  sessions, 7 reports, and 6 lessons retained their original records.

### T4 verification

- Today's Classes loads the teacher's assigned published dates in Live Session.
  Teachers can review slides before the preparation window, get a specific
  room or station status, and restore their prepared or active meeting.
  At the scheduled end, a reminder opens the existing save-or-finish dialog.
- A scheduled meeting pins its date, planned times, room, and station. Database
  constraints prevent a second unfinished meeting for those resources. The
  station generation changes on acquisition and release. Only fresh cleanup
  signals for the current generation allow the next preparation. A scheduled
  start requires current station signals and online camera heartbeats.
- Seven focused checks passed in PostgreSQL, including competing attempts by
  two teachers and duplicate preparation in two tabs. The full Django suite
  ran 312 checks with eight PostgreSQL-only checks skipped by SQLite. Pipeline
  reconciliation passed 81 checks, including delayed cleanup. The Vue build,
  64 frontend tests, and scheduled and manual browser workflows passed. The
  scheduled browser test checked preparation, camera readiness, the end-slot
  reminder, saving, and restoring slide 2 in a separate preparation.
- Applied migration `0020_scheduled_meetings` after backing up to
  `backend/backups/tagad-20261119-053805.dump`. Preserved 1 term, 10 weekly
  slots, 40 dates, 11 subjects, 36 sessions, 7 reports, and 6 lessons. The local
  launcher restarted successfully. Scheduled starts were left disabled locally.

### T5 verification

- In **Classes → Schedule**, close a published term or extend its end date.
  Term dates use the school's timezone. A live meeting can save or finish after
  the term ends. Explicit closure waits for open preparations to expire or be
  cancelled. An extension requires publishing any additional weekly dates
  through the existing conflict checks.
- **Copy to New Term** copies selected classes and their weekly slot templates
  into a draft. The destination uses the new calendar dates. Review the draft
  before publishing. Meetings, cancellations, makeups, reports, recordings, and
  saved lesson progress remain with their source term.
- Scheduled meeting history, Analytics, and Reports show planned and actual
  times. New CSV and PDF files include that information. Existing export files
  remain available as originally generated.
- The full backend suite ran 318 tests with nine PostgreSQL-only checks skipped
  by SQLite. All six T5 checks passed in isolated PostgreSQL, including a race
  between closing and preparing. The browser verified close, selective copy,
  planned and actual history, and report download. The frontend build and 64
  unit tests passed. The downloaded PDF was rendered and checked for clipping.
  Django confirmed there were no new or unapplied migrations.

## Acceptance checklist

- [ ] Two different subjects use Room 201 sequentially and resolve the same room cameras.
- [ ] The same subject code exists in different sections and terms with distinct offering IDs.
- [x] Teacher, room, and cohort overlaps are rejected; exact end/start adjacency is allowed.
- [ ] Another tab or another teacher cannot acquire the same occupied room concurrently.
- [ ] Unselected/future/cancelled/ended-term occurrences cannot be started by guessed API IDs.
- [ ] Early preparation, late start, expiry, camera failure, and overrun show an actionable next step.
- [ ] A teacher can save slide 12, teach another class, and continue the correct lesson at the next occurrence.
- [ ] Save/restart during one period can create sequential meeting segments without overlapping durations.
- [ ] Actual durations and recordings exclude time between meetings and retain their original session IDs.
- [x] Closing the term preserves existing reports and saved progress. Ongoing recording stays tied to its live meeting.
- [x] Copying setup into the next term creates drafts and carries over no analytics or active reservations.
- [ ] Legacy unscheduled history remains readable, and an existing open meeting can still close.
- [ ] Org-admin management and teacher access remain isolated between organizations.
- [ ] Simultaneous-room options honestly reflect the available processing stations.
- [ ] Desktop/mobile, both themes, keyboard focus, dialogs, loading/error states, and browser recovery pass.

## Pilot inputs to confirm before activation

- The school's actual term/calendar structure and preferred wording for section/group.
- The IT contact, provisioned laptop, room and camera mapping, and rollout date.

Related references: [session continuation contract](SESSION_CONTINUATION_CONTRACT.md),
[continuation checklist](SESSION_CONTINUATION_CHECKLIST.md),
[UI style guide](UI_STYLE_GUIDE.md), and [operations](OPERATIONS.md).
