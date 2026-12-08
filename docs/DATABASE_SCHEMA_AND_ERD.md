# TAGAD Database Schema, ERD Reference & Data Dictionary

**Source of Truth:** `backend/core/models.py` (PostgreSQL, Django 5.2, `DEFAULT_AUTO_FIELD = BigAutoField`).  
**Total Application Tables:** **25 concrete Django models + 1 Many-to-Many junction table = 26 physical tables** (excluding Django framework tables such as `django_migrations`, `django_content_type`, and `auth_permission`).

> **Key Schema Conventions**
> - Every table uses an auto-incrementing surrogate primary key named `id` (`BIGINT`, `BigAutoField`).
> - Six core models inherit from `ArchiveableModel` (`organizations`, `classrooms`, `subjects`, `cameras`, `presentations`, `classroom_sessions`), adding two soft-delete audit columns: `archived_at` (`TIMESTAMP`, nullable, indexed) and `archived_by_id` (`BIGINT`, FK -> `users.id`, nullable, `ON DELETE SET NULL`).
> - **Privacy by Design (RA 10173):** TAGAD intentionally has **no `students` or `enrollments` table**, and never stores raw video frames, facial images, or student identities.

---

## 1. Summary of Schema Changes vs. Old Capstone Paper (§2.3.5)

### 11 New Models (+ 1 Junction Table) Added Since the Original 14-Table Draft
1. `academic_terms` (`AcademicTerm`) — Term/semester date boundaries and status per organization.
2. `core_classschedule` (`ClassSchedule`) — Recurring weekly timetable slots per subject.
3. `core_scheduledoccurrence` (`ScheduledOccurrence`) — Materialized dated class meetings from weekly slots.
4. `core_schedulestation` (`ScheduleStation`) — Provisioned local classroom Edge Stations and hashed API keys.
5. `core_schedulestation_classrooms` *(M2M junction)* — Maps Edge Stations to the classrooms they serve.
6. `core_schedulestationsignal` (`ScheduleStationSignal`) — Controller and recorder heartbeat/idle signals per station.
7. `camera_availabilities` (`CameraAvailability`) — Live pre-session camera reachability checks reported by Edge Stations.
8. `lesson_progress` (`LessonProgress`) — Multi-meeting lesson continuity ("Save & Continue Later" / "Finish Lesson").
9. `camera_worker_statuses` (`CameraWorkerStatus`) — Per-session, per-camera live CV worker health & heartbeats.
10. `subscription_plans` (`SubscriptionPlan`) — SaaS monthly plan tiers and resource quotas (classrooms, cameras, teachers).
11. `organization_subscriptions` (`OrganizationSubscription`) — Active/trial/past-due/suspended subscription per organization (1:1).
12. `payment_records` (`PaymentRecord`) — Stripe checkout and institutional invoice/admin-grant payment ledger.

### Critical Corrections to the Original 14 Tables
- **`users`:** `organization_id` is **nullable** (null for `system_admin`); inherits Django `AbstractUser` (`date_joined`, `last_login`, `is_active`, `is_staff`, `is_superuser`); `email` is unique case-insensitively only when non-empty.
- **`classrooms`:** `room_code` is unique **per organization** (case-insensitive), not globally unique; adds `archived_at` / `archived_by_id`.
- **`subjects`:** `subject_code` is **not** globally unique—it is unique per `(academic_term, subject_code, section)` when term-scoped (or per `(classroom, subject_code)` for legacy un-termed rows); adds `academic_term_id`, `section`, `archived_at`, `archived_by_id`.
- **`cameras`:** Adds `ip_address` (`INET`/IPv4, nullable), `archived_at`, `archived_by_id`; unique constraints on `(classroom, Lower(camera_name))` and `(classroom, position)`.
- **`presentations`:** Adds `request_id` (UUID), `file_type` (`pdf`/`pptx`), `preview_path`, `processing_status`, `processing_error`, `archived_at`, `archived_by_id`.
- **`classroom_sessions`:** Adds `prepared_at` (while `started_at` is nullable until started), lesson continuation fields (`lesson_id`, `continued_from_id`, `continuation_request_id`, `end_action`), scheduled meeting fields (`occurrence_id`, `reserved_room_id`, `scheduled_station_id`, `scheduled_starts_at`, `scheduled_ends_at`), and `archived_at` / `archived_by_id`.
- **`slide_events`:** Adds `disengagement_alert_active` (`BOOLEAN`).
- **`engagement_summaries`:** Adds `camera_id` (nullable FK -> `cameras.id`), `unclassified_count`, `ingestion_id` (UUID, unique for idempotency), `schema_version`, `pipeline_version`, `diagnostics` (`JSONB`).
- **`organizations`:** Adds `archived_at`, `archived_by_id`, case-insensitive unique `organization_code`.

---

## 2. Recommended ERD Domain Layout

To avoid overlapping lines when redrawing the ERD (e.g., in Draw.io, Lucidchart, or dbdiagram.io), group the 26 tables into six zones:

| Zone | Domain | Tables |
| :--- | :--- | :--- |
| **Zone A** | Multi-Tenant Identity & Audit (3) | `organizations`, `users`, `system_logs` |
| **Zone B** | Academic Setup & Scheduling (5) | `classrooms`, `academic_terms`, `subjects`, `core_classschedule`, `core_scheduledoccurrence` |
| **Zone C** | Edge Stations & Cameras (5) | `cameras`, `core_schedulestation`, `core_schedulestation_classrooms`, `core_schedulestationsignal`, `camera_availabilities` |
| **Zone D** | Presentations, Lessons & Sessions (5) | `presentations`, `presentation_slides`, `lesson_progress`, `classroom_sessions`, `session_cameras` |
| **Zone E** | Monitoring, Alerts & Reports (5) | `slide_events`, `engagement_summaries`, `camera_worker_statuses`, `engagement_alerts`, `reports` |
| **Zone F** | SaaS Plans & Billing (3) | `subscription_plans`, `organization_subscriptions`, `payment_records` |

---

## 3. Complete Entity-Relationship Diagram (Mermaid)

> *Note: Soft-delete audit references (`archived_by_id -> users.id`) exist on `organizations`, `classrooms`, `subjects`, `cameras`, `presentations`, and `classroom_sessions` and are listed in Section 4 & Section 5; they are omitted from the Mermaid lines below to keep the visual diagram readable.*

```mermaid
erDiagram
    %% Zone A: Multi-Tenant Identity & Audit
    organizations ||--o{ users : "has members"
    users ||--o{ system_logs : "generates"

    %% Zone B: Academic Setup & Scheduling
    organizations ||--o{ classrooms : "owns"
    organizations ||--o{ academic_terms : "defines"
    classrooms ||--o{ subjects : "hosts"
    users ||--o{ subjects : "teaches"
    academic_terms o|--o{ subjects : "scopes"
    subjects ||--o{ core_classschedule : "has weekly slots"
    subjects ||--o{ core_scheduledoccurrence : "has occurrences"
    core_classschedule o|--o{ core_scheduledoccurrence : "generates"

    %% Zone C: Edge Stations & Cameras
    classrooms ||--o{ cameras : "equipped with"
    organizations ||--o{ core_schedulestation : "provisions"
    core_schedulestation ||--o{ core_schedulestation_classrooms : "serves"
    classrooms ||--o{ core_schedulestation_classrooms : "served by"
    core_schedulestation ||--o{ core_schedulestationsignal : "emits signals"
    core_schedulestation ||--o{ camera_availabilities : "probes"
    cameras ||--o{ camera_availabilities : "availability"

    %% Zone D: Presentations, Lessons & Sessions
    users ||--o{ presentations : "uploads"
    presentations ||--o{ presentation_slides : "renders into"
    organizations ||--o{ lesson_progress : "owns lessons"
    users ||--o{ lesson_progress : "owns"
    subjects ||--o{ lesson_progress : "tracks"
    classrooms ||--o{ lesson_progress : "held in"
    presentations ||--o{ lesson_progress : "uses"
    presentation_slides ||--o{ lesson_progress : "resumes at last_slide"

    users ||--o{ classroom_sessions : "conducts"
    subjects ||--o{ classroom_sessions : "for subject"
    presentations ||--o{ classroom_sessions : "presents"
    lesson_progress o|--o{ classroom_sessions : "meetings"
    classroom_sessions o|--o| classroom_sessions : "continued_from"
    core_scheduledoccurrence o|--o{ classroom_sessions : "scheduled meeting"
    classrooms o|--o{ classroom_sessions : "reserved_room"
    core_schedulestation o|--o{ classroom_sessions : "scheduled_station"
    classroom_sessions ||--o{ session_cameras : "assigns"
    cameras ||--o{ session_cameras : "assigned to"

    %% Zone E: Monitoring, Alerts & Reports
    classroom_sessions ||--o{ slide_events : "logs slide changes"
    presentation_slides ||--o{ slide_events : "displayed in"
    slide_events ||--o{ engagement_summaries : "aggregates"
    cameras o|--o{ engagement_summaries : "attributed camera"
    engagement_summaries ||--o{ engagement_alerts : "triggers"
    classroom_sessions ||--o{ camera_worker_statuses : "tracks worker health"
    cameras ||--o{ camera_worker_statuses : "worker status"
    classroom_sessions ||--o{ reports : "exports"
    users ||--o{ reports : "generated_by"

    %% Zone F: SaaS Plans & Billing
    organizations ||--|| organization_subscriptions : "subscribes"
    subscription_plans ||--o{ organization_subscriptions : "tier"
    organizations ||--o{ payment_records : "billed to"
    organization_subscriptions ||--o{ payment_records : "covers"
    subscription_plans ||--o{ payment_records : "for plan"
    users o|--o{ payment_records : "created_by / approved_by"
```

---

## 4. Complete Foreign Key & Cardinality Reference (For Crow's Foot ERD)

| Parent Table (1 / 0..1) | Child Table (0..* / 0..1 / 1) | Foreign Key Column | Cardinality | Optional? | `ON DELETE` |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `organizations` | `users` | `organization_id` | `0..1 : 0..*` | Yes (null for System Admin) | `CASCADE` |
| `organizations` | `classrooms` | `organization_id` | `1 : 0..*` | No | `CASCADE` |
| `organizations` | `academic_terms` | `organization_id` | `1 : 0..*` | No | `PROTECT` |
| `organizations` | `core_schedulestation` | `organization_id` | `1 : 0..*` | No | `PROTECT` |
| `organizations` | `lesson_progress` | `organization_id` | `1 : 0..*` | No | `PROTECT` |
| `organizations` | `organization_subscriptions` | `organization_id` | `1 : 0..1` | No (`UNIQUE` 1:1) | `CASCADE` |
| `organizations` | `payment_records` | `organization_id` | `1 : 0..*` | No | `CASCADE` |
| `users` | `subjects` | `teacher_id` | `1 : 0..*` | No | `CASCADE` |
| `users` | `presentations` | `user_id` | `1 : 0..*` | No | `CASCADE` |
| `users` | `lesson_progress` | `owner_id` | `1 : 0..*` | No | `PROTECT` |
| `users` | `classroom_sessions` | `user_id` | `1 : 0..*` | No | `CASCADE` |
| `users` | `reports` | `generated_by_id` | `1 : 0..*` | No | `CASCADE` |
| `users` | `system_logs` | `user_id` | `1 : 0..*` | No | `CASCADE` |
| `users` | `payment_records` | `created_by_id` | `0..1 : 0..*` | Yes | `SET NULL` |
| `users` | `payment_records` | `approved_by_id` | `0..1 : 0..*` | Yes | `SET NULL` |
| `users` | *(6 archiveable tables)* | `archived_by_id` | `0..1 : 0..*` | Yes | `SET NULL` |
| `classrooms` | `subjects` | `classroom_id` | `1 : 0..*` | No | `CASCADE` |
| `classrooms` | `cameras` | `classroom_id` | `1 : 0..*` | No | `CASCADE` |
| `classrooms` | `core_schedulestation_classrooms` | `classroom_id` | `1 : 0..*` | No | `CASCADE` |
| `classrooms` | `lesson_progress` | `classroom_id` | `1 : 0..*` | No | `PROTECT` |
| `classrooms` | `classroom_sessions` | `reserved_room_id` | `0..1 : 0..*` | Yes | `PROTECT` |
| `academic_terms` | `subjects` | `academic_term_id` | `0..1 : 0..*` | Yes | `PROTECT` |
| `subjects` | `core_classschedule` | `subject_id` | `1 : 0..*` | No | `PROTECT` |
| `subjects` | `core_scheduledoccurrence` | `subject_id` | `1 : 0..*` | No | `PROTECT` |
| `subjects` | `lesson_progress` | `subject_id` | `1 : 0..*` | No | `PROTECT` |
| `subjects` | `classroom_sessions` | `subject_id` | `1 : 0..*` | No | `CASCADE` |
| `core_classschedule` | `core_scheduledoccurrence` | `schedule_id` | `0..1 : 0..*` | Yes | `PROTECT` |
| `core_schedulestation` | `core_schedulestation_classrooms` | `schedulestation_id` | `1 : 0..*` | No | `CASCADE` |
| `core_schedulestation` | `core_schedulestationsignal` | `station_id` | `1 : 0..*` | No | `CASCADE` |
| `core_schedulestation` | `camera_availabilities` | `station_id` | `1 : 0..*` | No | `CASCADE` |
| `core_schedulestation` | `classroom_sessions` | `scheduled_station_id` | `0..1 : 0..*` | Yes | `PROTECT` |
| `cameras` | `camera_availabilities` | `camera_id` | `1 : 0..*` | No | `CASCADE` |
| `cameras` | `session_cameras` | `camera_id` | `1 : 0..*` | No | `CASCADE` |
| `cameras` | `engagement_summaries` | `camera_id` | `0..1 : 0..*` | Yes (null for simulator/legacy) | `PROTECT` |
| `cameras` | `camera_worker_statuses` | `camera_id` | `1 : 0..*` | No | `CASCADE` |
| `presentations` | `presentation_slides` | `presentation_id` | `1 : 0..*` | No | `CASCADE` |
| `presentations` | `lesson_progress` | `presentation_id` | `1 : 0..*` | No | `PROTECT` |
| `presentations` | `classroom_sessions` | `presentation_id` | `1 : 0..*` | No | `PROTECT` |
| `presentation_slides` | `lesson_progress` | `last_slide_id` | `1 : 0..*` | No | `PROTECT` |
| `presentation_slides` | `slide_events` | `slide_id` | `1 : 0..*` | No | `CASCADE` |
| `lesson_progress` | `classroom_sessions` | `lesson_id` | `0..1 : 0..*` | Yes | `PROTECT` |
| `core_scheduledoccurrence` | `classroom_sessions` | `occurrence_id` | `0..1 : 0..*` | Yes | `PROTECT` |
| `classroom_sessions` | `classroom_sessions` | `continued_from_id` | `0..1 : 0..1` | Yes (partial `UNIQUE`) | `PROTECT` |
| `classroom_sessions` | `session_cameras` | `session_id` | `1 : 0..*` | No | `CASCADE` |
| `classroom_sessions` | `slide_events` | `session_id` | `1 : 0..*` | No | `CASCADE` |
| `classroom_sessions` | `camera_worker_statuses` | `session_id` | `1 : 0..*` | No | `CASCADE` |
| `classroom_sessions` | `reports` | `session_id` | `1 : 0..*` | No | `CASCADE` |
| `slide_events` | `engagement_summaries` | `event_id` | `1 : 0..*` | No | `CASCADE` |
| `engagement_summaries` | `engagement_alerts` | `summary_id` | `1 : 0..*` | No | `CASCADE` |
| `subscription_plans` | `organization_subscriptions` | `plan_id` | `1 : 0..*` | No | `PROTECT` |
| `subscription_plans` | `payment_records` | `plan_id` | `1 : 0..*` | No | `PROTECT` |
| `organization_subscriptions` | `payment_records` | `subscription_id` | `1 : 0..*` | No | `CASCADE` |

---

## 5. Complete Data Dictionary (26 Tables)

All tables below follow the exact column format of Section 2.3.5 in the capstone manuscript (`Field Name | Data Type | Field Size | Description | Constraints`).

---

### Zone A: Multi-Tenant Identity & Audit

#### Table D1. `organizations` (`Organization`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the organization | PK, Not Null, Auto-Increment |
| `organization_name` | VARCHAR | 150 | Official name of the school or institution | Not Null |
| `organization_code` | VARCHAR | 20 | Short uppercase institution code | Unique (case-insensitive), Not Null |
| `address` | VARCHAR | 255 | Institution street/campus address | Default `''` |
| `contact_email` | VARCHAR | 100 | Primary administrative contact email | Default `''` |
| `contact_no` | VARCHAR | 20 | Institutional contact phone number | Default `''` |
| `status` | VARCHAR | 20 | Organization status (`active`, `inactive`) | Not Null, Default `'active'` |
| `created_at` | TIMESTAMP | — | Timestamp when the organization was registered | Not Null, Auto-Now-Add |
| `archived_at` | TIMESTAMP | — | Soft-delete archival timestamp | Nullable, Indexed |
| `archived_by_id` | BIGINT | — | User who archived the organization | FK -> `users(id)`, Nullable, `SET NULL` |

The `organizations` table stores each tenant school or institution registered in the TAGAD SaaS platform. It isolates multi-tenant records across `users`, `classrooms`, `academic_terms`, `core_schedulestation`, `lesson_progress`, `organization_subscriptions`, and `payment_records`, and supports non-destructive archival via `archived_at`.

---

#### Table D2. `users` (`User`, extends Django `AbstractUser`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the user account | PK, Not Null, Auto-Increment |
| `organization_id` | BIGINT | — | Organization to which the user belongs (`NULL` for `system_admin`) | FK -> `organizations(id)`, Nullable, `CASCADE` |
| `username` | VARCHAR | 150 | Login username | Unique (case-insensitive), Not Null |
| `email` | VARCHAR | 254 | User email address | Unique (case-insensitive when non-empty) |
| `password` | VARCHAR | 128 | Hashed user password (Django PBKDF2/Argon2) | Not Null |
| `first_name` | VARCHAR | 150 | User's first name | Default `''` |
| `middle_name` | VARCHAR | 50 | User's middle name | Default `''` |
| `last_name` | VARCHAR | 150 | User's last name | Default `''` |
| `contact_no` | VARCHAR | 20 | User contact phone number | Default `''` |
| `role` | VARCHAR | 20 | Role (`system_admin`, `org_admin`, `teacher`) | Not Null, Default `'teacher'` |
| `status` | VARCHAR | 20 | Account status (`active`, `inactive`) | Not Null, Default `'active'` |
| `is_active` | BOOLEAN | — | Django authentication active flag | Not Null, Default `TRUE` |
| `is_staff` | BOOLEAN | — | Django admin site staff flag | Not Null, Default `FALSE` |
| `is_superuser` | BOOLEAN | — | Django superuser flag | Not Null, Default `FALSE` |
| `last_login` | TIMESTAMP | — | Timestamp of the user's most recent login | Nullable |
| `date_joined` | TIMESTAMP | — | Timestamp when the account was created | Not Null |

The `users` table stores authentication credentials, profile details, and role-based access control (RBAC) assignments for System Administrators, Organization Administrators, and Teachers. `organization_id` is nullable so platform-level System Administrators operate outside any single school tenant.

---

#### Table D3. `system_logs` (`SystemLog`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the log entry | PK, Not Null, Auto-Increment |
| `user_id` | BIGINT | — | User who performed the logged action | FK -> `users(id)`, Not Null, `CASCADE` |
| `activity` | TEXT | — | Human-readable description of the user action | Not Null |
| `ip_address` | VARCHAR | 45 | Client IPv4/IPv6 address | Default `''` |
| `logged_at` | TIMESTAMP | — | Timestamp when the activity occurred | Not Null, Auto-Now-Add |

The `system_logs` table records an immutable audit trail of user actions (authentication, classes setup, sessions, reports, billing, and account updates). Access is scoped so Organization Administrators view their organization's logs while Teachers view only their own activity logs.

---

### Zone B: Academic Setup & Timetable Scheduling

#### Table D4. `classrooms` (`Classroom`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the classroom | PK, Not Null, Auto-Increment |
| `organization_id` | BIGINT | — | Owning organization | FK -> `organizations(id)`, Not Null, `CASCADE` |
| `room_code` | VARCHAR | 30 | Uppercase room code (e.g., `RM-201`) | Not Null, Unique per `(organization_id, Lower(room_code))` |
| `building` | VARCHAR | 100 | Building or wing name | Default `''` |
| `capacity` | INT | — | Seating capacity (`1`–`10000`) | Nullable |
| `archived_at` | TIMESTAMP | — | Soft-delete archival timestamp | Nullable, Indexed |
| `archived_by_id` | BIGINT | — | User who archived the classroom | FK -> `users(id)`, Nullable, `SET NULL` |

The `classrooms` table represents physical teaching rooms inside each organization. Each classroom hosts subjects, mounts up to three positioned cameras (`front`, `left`, `right`), and can be mapped to one or more Edge Stations.

---

#### Table D5. `academic_terms` (`AcademicTerm`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the academic term | PK, Not Null, Auto-Increment |
| `organization_id` | BIGINT | — | Owning organization | FK -> `organizations(id)`, Not Null, `PROTECT` |
| `academic_year` | VARCHAR | 30 | School year label (e.g., `2025-2026`) | Not Null |
| `name` | VARCHAR | 80 | Term or semester label (e.g., `1st Semester`) | Not Null |
| `start_date` | DATE | — | Inclusive start date of the term | Not Null |
| `end_date` | DATE | — | Inclusive end date of the term | Not Null, Check `end_date >= start_date` |
| `timezone` | VARCHAR | 64 | IANA timezone used to localize class slots | Not Null, Default `Asia/Manila` |
| `status` | VARCHAR | 10 | Term lifecycle status (`draft`, `active`, `closed`) | Not Null, Default `'draft'` |

*Composite Unique Constraint:* `(organization_id, Lower(Trim(academic_year)), Lower(Trim(name)))`.

The `academic_terms` table defines institutional semesters or grading periods so subject offerings and recurring class timetables are organized cleanly per school term.

---

#### Table D6. `subjects` (`Subject`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the subject offering | PK, Not Null, Auto-Increment |
| `classroom_id` | BIGINT | — | Default physical classroom assigned to the subject | FK -> `classrooms(id)`, Not Null, `CASCADE` |
| `teacher_id` | BIGINT | — | Assigned teacher account | FK -> `users(id)`, Not Null, `CASCADE` |
| `academic_term_id` | BIGINT | — | Academic term of the subject offering | FK -> `academic_terms(id)`, Nullable, `PROTECT` |
| `subject_code` | VARCHAR | 30 | Uppercase subject code (e.g., `CS101`) | Not Null |
| `subject_name` | VARCHAR | 150 | Descriptive title of the subject | Not Null |
| `section` | VARCHAR | 80 | Class section label (required when `academic_term_id` is set) | Default `''`, Check non-blank when term set |
| `archived_at` | TIMESTAMP | — | Soft-delete archival timestamp | Nullable, Indexed |
| `archived_by_id` | BIGINT | — | User who archived the subject | FK -> `users(id)`, Nullable, `SET NULL` |

*Composite Unique Constraints:*
- `(academic_term_id, Lower(Trim(subject_code)), Lower(Trim(section)))` when `academic_term_id IS NOT NULL`
- `(classroom_id, Lower(subject_code))` when `academic_term_id IS NULL` (legacy rows)

The `subjects` table decouples what is taught, by which teacher, and for which section from the physical classroom, allowing multiple subjects to share a single room across different timetable slots.

---

#### Table D7. `core_classschedule` (`ClassSchedule`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the weekly timetable slot | PK, Not Null, Auto-Increment |
| `subject_id` | BIGINT | — | Subject offering associated with this slot | FK -> `subjects(id)`, Not Null, `PROTECT` |
| `weekday` | SMALLINT | — | Day of week (`0` = Monday through `6` = Sunday) | Not Null, Check `0 <= weekday <= 6` |
| `start_time` | TIME | — | Local start time of the recurring class | Not Null |
| `end_time` | TIME | — | Local end time of the recurring class | Not Null, Check `end_time > start_time` |
| `effective_start` | DATE | — | First date the weekly rule takes effect | Not Null |
| `effective_end` | DATE | — | Last date the weekly rule applies | Not Null, Check `effective_end >= effective_start` |
| `dirty` | BOOLEAN | — | Marks slot for schedule-occurrence rematerialization | Not Null, Default `TRUE` |
| `removed` | BOOLEAN | — | Soft-removal flag for deactivated weekly slots | Not Null, Default `FALSE` |

The `core_classschedule` table stores recurring weekly class meetings for a subject. Organization Administrators configure these slots, and Teachers view their assigned timetable in read-only mode (`My Schedule`).

---

#### Table D8. `core_scheduledoccurrence` (`ScheduledOccurrence`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the materialized class occurrence | PK, Not Null, Auto-Increment |
| `subject_id` | BIGINT | — | Subject offering for this class date | FK -> `subjects(id)`, Not Null, `PROTECT` |
| `schedule_id` | BIGINT | — | Source weekly timetable rule | FK -> `core_classschedule(id)`, Nullable, `PROTECT` |
| `local_date` | DATE | — | Local calendar date of the scheduled class | Not Null |
| `starts_at` | TIMESTAMP | — | Timezone-aware UTC start timestamp | Not Null, Indexed |
| `ends_at` | TIMESTAMP | — | Timezone-aware UTC end timestamp | Not Null, Check `ends_at > starts_at` |
| `revision` | INT | — | Monotonic revision counter for edge sync | Not Null, Default `1` |
| `cancelled` | BOOLEAN | — | Marks a specific date as cancelled | Not Null, Default `FALSE` |

*Composite Unique Constraint:* `(schedule_id, local_date)`.

The `core_scheduledoccurrence` table stores concrete dated class instances materialized from `core_classschedule`. Both the teacher's Live Session selector and classroom Edge Stations synchronize against these occurrences.

---

### Zone C: Edge Stations & Camera Infrastructure

#### Table D9. `cameras` (`Camera`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the camera | PK, Not Null, Auto-Increment |
| `classroom_id` | BIGINT | — | Classroom where the camera is installed | FK -> `classrooms(id)`, Not Null, `CASCADE` |
| `camera_name` | VARCHAR | 50 | Display label of the camera | Not Null, Unique per `(classroom_id, Lower(camera_name))` |
| `ip_address` | INET | — | Local LAN IPv4 address of the IP camera | Nullable |
| `position` | VARCHAR | 30 | Mounting angle (`front`, `left`, `right`) | Not Null, Unique per `(classroom_id, position)` |
| `status` | VARCHAR | 20 | Operational status (`active`, `inactive`) | Not Null, Default `'active'` |
| `archived_at` | TIMESTAMP | — | Soft-delete archival timestamp | Nullable, Indexed |
| `archived_by_id` | BIGINT | — | User who archived the camera | FK -> `users(id)`, Nullable, `SET NULL` |

The `cameras` table registers up to three physical camera angles (`front`, `left`, `right`) per classroom. RTSP credentials remain exclusively on the local Edge Station environment—only the LAN IPv4 address and metadata are stored in PostgreSQL.

---

#### Table D10. `core_schedulestation` (`ScheduleStation`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the Edge Station | PK, Not Null, Auto-Increment |
| `organization_id` | BIGINT | — | Owning organization | FK -> `organizations(id)`, Not Null, `PROTECT` |
| `name` | VARCHAR | 100 | Human-readable Edge Station name | Not Null, Default `'Primary Station'`, Unique per `(organization_id, Lower(Trim(name)))` |
| `is_active` | BOOLEAN | — | Enables or revokes station authentication | Not Null, Default `TRUE` |
| `scheduled_enabled` | BOOLEAN | — | Allows station to serve scheduled recordings/sessions | Not Null, Default `TRUE` |
| `key_prefix` | VARCHAR | 12 | Non-secret prefix of the station API key for UI display | Default `''` |
| `key_hash` | VARCHAR | 128 | SHA-256 hash of the station's secret API token | Indexed, Unique when non-empty |
| `generation` | INT | — | Configuration version incremented on scope/schedule edits | Not Null, Default `0` |
| `last_seen_at` | TIMESTAMP | — | Most recent heartbeat received from the Edge Station | Nullable |
| `created_at` | TIMESTAMP | — | Timestamp when the station was provisioned | Not Null |

The `core_schedulestation` table registers local classroom edge computers running the Python CV pipeline (`YOLOv11n` + `MediaPipe` + SVMs). It stores only a hashed API token (`key_hash`) and links to served rooms via `core_schedulestation_classrooms`.

---

#### Table D11. `core_schedulestation_classrooms` *(M2M Junction Table)*

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Surrogate primary key of the mapping row | PK, Not Null, Auto-Increment |
| `schedulestation_id` | BIGINT | — | Assigned Edge Station | FK -> `core_schedulestation(id)`, Not Null, `CASCADE` |
| `classroom_id` | BIGINT | — | Classroom monitored by the Edge Station | FK -> `classrooms(id)`, Not Null, `CASCADE` |

*Composite Unique Constraint:* `(schedulestation_id, classroom_id)`.

This Django-managed join table implements the many-to-many relationship between `core_schedulestation` and `classrooms`, defining which physical classrooms an Edge Station is authorized to monitor.

---

#### Table D12. `core_schedulestationsignal` (`ScheduleStationSignal`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the station signal | PK, Not Null, Auto-Increment |
| `station_id` | BIGINT | — | Reporting Edge Station | FK -> `core_schedulestation(id)`, Not Null, `CASCADE` |
| `component` | VARCHAR | 12 | Subsystem reporting (`controller`, `recorder`) | Not Null |
| `generation` | INT | — | Last schedule/config generation acknowledged by component | Not Null |
| `idle` | BOOLEAN | — | Whether the component is currently idle | Not Null |
| `seen_at` | TIMESTAMP | — | Timestamp of the latest component heartbeat | Not Null |

*Composite Unique Constraint:* `(station_id, component)`.

The `core_schedulestationsignal` table tracks live liveness and configuration synchronization of the local camera controller and recording controller running on each Edge Station.

---

#### Table D13. `camera_availabilities` (`CameraAvailability`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the availability record | PK, Not Null, Auto-Increment |
| `station_id` | BIGINT | — | Edge Station that probed the camera | FK -> `core_schedulestation(id)`, Not Null, `CASCADE` |
| `camera_id` | BIGINT | — | Probed classroom camera | FK -> `cameras(id)`, Not Null, `CASCADE` |
| `state` | VARCHAR | 20 | Reachability (`available`, `offline`, `uninitialized`) | Not Null |
| `checked_at` | TIMESTAMP | — | Timestamp of the probe result | Not Null |

*Composite Unique Constraint:* `(station_id, camera_id)` | *Index:* `(camera_id, checked_at)`.

The `camera_availabilities` table stores pre-session RTSP reachability statuses reported by Edge Stations so teachers can verify camera availability before preparing a live session.

---

### Zone D: Presentations, Lessons & Live Sessions

#### Table D14. `presentations` (`Presentation`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the presentation | PK, Not Null, Auto-Increment |
| `user_id` | BIGINT | — | Teacher/user who uploaded the deck | FK -> `users(id)`, Not Null, `CASCADE` |
| `request_id` | UUID | — | Client idempotency token for upload retries | Not Null, Unique per `(user_id, request_id)` |
| `title` | VARCHAR | 150 | Presentation title | Not Null |
| `file_name` | VARCHAR | 255 | Original uploaded filename | Not Null |
| `file_path` | VARCHAR | 500 | Stored path to the uploaded original file | Not Null |
| `file_type` | VARCHAR | 10 | Source file format (`pdf`, `pptx`) | Not Null, Default `'pdf'` |
| `preview_path` | VARCHAR | 500 | Path to converted preview PDF (for PPTX decks) | Default `''` |
| `processing_status` | VARCHAR | 20 | Render pipeline status (`pending`, `processing`, `ready`, `failed`) | Not Null, Default `'pending'` |
| `processing_error` | TEXT | — | Error details if slide rendering failed | Default `''` |
| `total_slides` | INT | — | Total number of rendered slides | Not Null, Default `0` |
| `uploaded_at` | TIMESTAMP | — | Timestamp when the file was uploaded | Not Null, Auto-Now-Add |
| `archived_at` | TIMESTAMP | — | Soft-delete archival timestamp | Nullable, Indexed |
| `archived_by_id` | BIGINT | — | User who archived the presentation | FK -> `users(id)`, Nullable, `SET NULL` |

The `presentations` table stores uploaded PDF/PPTX teaching materials and tracks PyMuPDF/LibreOffice slide rendering status so decks can be presented inside the Live Session interface.

---

#### Table D15. `presentation_slides` (`PresentationSlide`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the slide | PK, Not Null, Auto-Increment |
| `presentation_id` | BIGINT | — | Parent presentation | FK -> `presentations(id)`, Not Null, `CASCADE` |
| `slide_number` | INT | — | Sequential 1-based slide index | Not Null, Unique per `(presentation_id, slide_number)` |
| `slide_title` | VARCHAR | 150 | Extracted or generated slide title | Default `''` |
| `image_path` | VARCHAR | 500 | Path to the rendered PNG image of the slide | Default `''` |

The `presentation_slides` table stores individual rendered slides for each presentation, providing the exact slide index against which `slide_events` and post-lesson analytics synchronize engagement data.

---

#### Table D16. `lesson_progress` (`LessonProgress`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the tracked lesson | PK, Not Null, Auto-Increment |
| `organization_id` | BIGINT | — | Owning organization | FK -> `organizations(id)`, Not Null, `PROTECT` |
| `owner_id` | BIGINT | — | Teacher owning the lesson continuity record | FK -> `users(id)`, Not Null, `PROTECT` |
| `subject_id` | BIGINT | — | Subject being taught | FK -> `subjects(id)`, Not Null, `PROTECT` |
| `classroom_id` | BIGINT | — | Classroom associated with the lesson | FK -> `classrooms(id)`, Not Null, `PROTECT` |
| `presentation_id` | BIGINT | — | Presentation deck used across meetings | FK -> `presentations(id)`, Not Null, `PROTECT` |
| `last_slide_id` | BIGINT | — | Last slide reached when the lesson was saved | FK -> `presentation_slides(id)`, Not Null, `PROTECT` |
| `state` | VARCHAR | 12 | Lesson state (`active`, `saved`, `completed`) | Not Null, Default `'active'`, Check valid state |
| `revision` | INT | — | Optimistic concurrency version (`>= 1`) | Not Null, Default `1`, Check `revision >= 1` |
| `created_at` | TIMESTAMP | — | Timestamp when the lesson started | Not Null, Auto-Now-Add |
| `updated_at` | TIMESTAMP | — | Timestamp of the last slide/state update | Not Null, Auto-Now |

The `lesson_progress` table allows a teacher to end a class meeting with "Save & Continue Later" and resume the same presentation at `last_slide_id` in a subsequent scheduled meeting while keeping each meeting's analytics and reports distinct.

---

#### Table D17. `classroom_sessions` (`ClassroomSession`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the classroom session | PK, Not Null, Auto-Increment |
| `user_id` | BIGINT | — | Teacher conducting the session | FK -> `users(id)`, Not Null, `CASCADE` |
| `subject_id` | BIGINT | — | Subject being taught | FK -> `subjects(id)`, Not Null, `CASCADE` |
| `presentation_id` | BIGINT | — | Presentation deck displayed during the session | FK -> `presentations(id)`, Not Null, `PROTECT` |
| `session_date` | DATE | — | Calendar date of the session | Not Null |
| `prepared_at` | TIMESTAMP | — | Timestamp when the session entered prepared/warm-up state | Not Null |
| `started_at` | TIMESTAMP | — | Timestamp when live monitoring officially started | Nullable |
| `ended_at` | TIMESTAMP | — | Timestamp when the session ended (`NULL` while open) | Nullable |
| `lesson_id` | BIGINT | — | Optional parent multi-meeting lesson record | FK -> `lesson_progress(id)`, Nullable, `PROTECT` |
| `continued_from_id` | BIGINT | — | Previous meeting continued by this session | FK -> `classroom_sessions(id)`, Nullable, `PROTECT` |
| `continuation_request_id` | UUID | — | Idempotency token for lesson continuation requests | Nullable |
| `end_action` | VARCHAR | 6 | How the meeting closed (`''`, `save`, `finish`) | Default `''` |
| `occurrence_id` | BIGINT | — | Scheduled timetable occurrence fulfilled by this session | FK -> `core_scheduledoccurrence(id)`, Nullable, `PROTECT` |
| `reserved_room_id` | BIGINT | — | Room locked while this scheduled session is open | FK -> `classrooms(id)`, Nullable, `PROTECT` |
| `scheduled_station_id` | BIGINT | — | Edge Station assigned to this scheduled session | FK -> `core_schedulestation(id)`, Nullable, `PROTECT` |
| `scheduled_starts_at` | TIMESTAMP | — | Scheduled slot start time snapshot | Nullable |
| `scheduled_ends_at` | TIMESTAMP | — | Scheduled slot end time snapshot | Nullable |
| `archived_at` | TIMESTAMP | — | Soft-delete archival timestamp | Nullable, Indexed |
| `archived_by_id` | BIGINT | — | User who archived the session | FK -> `users(id)`, Nullable, `SET NULL` |

*Key Partial Unique & Check Constraints:*
- At most one open (`ended_at IS NULL`) session per `user_id`, per `occurrence_id`, per `reserved_room_id`, per `scheduled_station_id`, and per `lesson_id`.
- At most one continuation per `continued_from_id` and per `(user_id, continuation_request_id)`.
- All five scheduled fields (`occurrence_id`, `reserved_room_id`, `scheduled_station_id`, `scheduled_starts_at`, `scheduled_ends_at`) must either all be `NULL` or all be populated with `scheduled_ends_at > scheduled_starts_at`.

The `classroom_sessions` table is the central transactional entity linking a teacher, subject, presentation, scheduled timetable slot, Edge Station, and lesson continuation chain to all slide transitions, engagement windows, camera heartbeats, and generated reports.

---

#### Table D18. `session_cameras` (`SessionCamera`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the session-camera assignment | PK, Not Null, Auto-Increment |
| `session_id` | BIGINT | — | Classroom session | FK -> `classroom_sessions(id)`, Not Null, `CASCADE` |
| `camera_id` | BIGINT | — | Classroom camera enabled for this session | FK -> `cameras(id)`, Not Null, `CASCADE` |

*Composite Unique Constraint:* `(session_id, camera_id)`.

The `session_cameras` junction table records which cameras in the classroom were explicitly selected to monitor a given `classroom_sessions` record.

---

### Zone E: Engagement Monitoring, Alerts & Reporting

#### Table D19. `slide_events` (`SlideEvent`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the slide transition event | PK, Not Null, Auto-Increment |
| `session_id` | BIGINT | — | Active classroom session | FK -> `classroom_sessions(id)`, Not Null, `CASCADE` |
| `slide_id` | BIGINT | — | Presentation slide displayed | FK -> `presentation_slides(id)`, Not Null, `CASCADE` |
| `entered_at` | TIMESTAMP | — | Timestamp when the teacher navigated to this slide | Not Null |
| `disengagement_alert_active` | BOOLEAN | — | Tracks active high-disengagement alert state to avoid alert spam | Not Null, Default `FALSE` |

The `slide_events` table logs every slide navigation during a live session, enabling TAGAD to compute exact time spent per slide and link incoming `engagement_summaries` to the active slide.

---

#### Table D20. `engagement_summaries` (`EngagementSummary`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the aggregated monitoring window | PK, Not Null, Auto-Increment |
| `event_id` | BIGINT | — | Active slide event receiving this window | FK -> `slide_events(id)`, Not Null, `CASCADE` |
| `camera_id` | BIGINT | — | Camera that produced this window (`NULL` for simulator/legacy) | FK -> `cameras(id)`, Nullable, `PROTECT` |
| `engaged_count` | INT | — | Count of students classified as `Engaged` | Not Null, Default `0` |
| `attentive_count` | INT | — | Count of students classified as `Attentive` | Not Null, Default `0` |
| `confused_count` | INT | — | Count of students classified as `Confused` | Not Null, Default `0` |
| `bored_count` | INT | — | Count of students classified as `Bored` | Not Null, Default `0` |
| `disengaged_count` | INT | — | Count of students classified as `Disengaged` | Not Null, Default `0` |
| `total_detected` | INT | — | Total confirmed student tracks in the window | Not Null, Default `0` |
| `unclassified_count` | INT | — | Confirmed tracks whose face landmarks failed quality checks | Not Null, Default `0` |
| `average_confidence` | DECIMAL | 5,2 | Mean SVM classification confidence percentage (`0.00`–`100.00`) | Not Null |
| `captured_at` | TIMESTAMP | — | Edge-station capture timestamp of the window | Not Null |
| `ingestion_id` | UUID | — | Unique idempotency key preventing duplicate window ingestion | Unique, Not Null |
| `schema_version` | SMALLINT | — | Payload contract version | Not Null, Default `1` |
| `pipeline_version` | VARCHAR | 50 | Active pipeline tag (e.g., `hierarchical-1`, `simulator-1`) | Not Null, Default `'legacy'` |
| `diagnostics` | JSONB | — | Optional non-identifying runtime telemetry metadata | Not Null, Default `{}` |

The `engagement_summaries` table stores privacy-preserving, anonymized engagement counts posted by the local Edge Station for each active slide event. It feeds both real-time WebSocket updates and post-lesson analytics, data-quality checks, and teaching recommendations.

---

#### Table D21. `camera_worker_statuses` (`CameraWorkerStatus`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the worker status row | PK, Not Null, Auto-Increment |
| `session_id` | BIGINT | — | Active or prepared classroom session | FK -> `classroom_sessions(id)`, Not Null, `CASCADE` |
| `camera_id` | BIGINT | — | Camera handled by this CV worker process | FK -> `cameras(id)`, Not Null, `CASCADE` |
| `state` | VARCHAR | 20 | Worker state (`starting`, `online`, `reconnecting`, `offline`, `stopped`) | Not Null |
| `source_type` | VARCHAR | 20 | Input source (`live`, `simulated`) | Not Null |
| `reason` | VARCHAR | 30 | Status reason (`processing`, `source_unavailable`, `read_failed`, `retry_exhausted`, `heartbeat_stale`, `session_ended`, `shutdown`, `''`) | Default `''` |
| `pipeline_version` | VARCHAR | 50 | Active CV pipeline version string | Not Null |
| `analysis_rate` | DECIMAL | 6,2 | Measured processing throughput (analyses/second) | Not Null, Default `0.00` |
| `yolo_candidates` | INT | — | Latest count of YOLOv11n head detections | Not Null, Default `0` |
| `valid_faces` | INT | — | Latest count of heads with valid MediaPipe landmarks | Not Null, Default `0` |
| `confirmed_students` | INT | — | Latest count of confirmed tracked students | Not Null, Default `0` |
| `unclassified_students` | INT | — | Latest count of unclassified tracked students | Not Null, Default `0` |
| `latest_counts` | JSONB | — | Latest per-state counts snapshot | Not Null, Default `{}` |
| `last_heartbeat` | TIMESTAMP | — | Timestamp of the most recent worker heartbeat | Not Null |
| `updated_at` | TIMESTAMP | — | Timestamp when this status record was last updated | Not Null, Auto-Now |

*Composite Unique Constraint:* `(session_id, camera_id)` | *Index:* `(session_id, last_heartbeat)`.

The `camera_worker_statuses` table tracks real-time operational telemetry for every camera worker attached to a session, powering the **Camera & Worker Health** cards in the Live Session interface without streaming raw classroom video to the cloud.

---

#### Table D22. `engagement_alerts` (`EngagementAlert`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the engagement alert | PK, Not Null, Auto-Increment |
| `summary_id` | BIGINT | — | Engagement window that triggered the alert | FK -> `engagement_summaries(id)`, Not Null, `CASCADE` |
| `alert_type` | VARCHAR | 50 | Alert classification (e.g., `high_disengagement`) | Not Null |
| `alert_message` | TEXT | — | Alert message delivered to the teacher | Not Null |
| `created_at` | TIMESTAMP | — | Timestamp when the alert was generated | Not Null, Auto-Now-Add |

The `engagement_alerts` table records real-time classroom disengagement alerts triggered when `disengaged_count / classified > 50%` persists across consecutive monitoring windows (default: 3 consecutive windows).

---

#### Table D23. `reports` (`Report`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the generated report | PK, Not Null, Auto-Increment |
| `session_id` | BIGINT | — | Completed classroom session covered by the report | FK -> `classroom_sessions(id)`, Not Null, `CASCADE` |
| `generated_by_id` | BIGINT | — | User who generated the report | FK -> `users(id)`, Not Null, `CASCADE` |
| `report_type` | VARCHAR | 50 | Output format (`pdf`, `csv`) | Not Null |
| `report_path` | VARCHAR | 255 | Storage path to the generated PDF or CSV file | Not Null |
| `generated_at` | TIMESTAMP | — | Timestamp when the report was generated | Not Null, Auto-Now-Add |

The `reports` table indexes all exported post-lesson PDF reports (including Session Summary, Slide-by-Slide Breakdown, and Teaching Recommendations) and raw CSV engagement exports for previewing and downloading.

---

### Zone F: SaaS Plans & Billing

#### Table D24. `subscription_plans` (`SubscriptionPlan`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the monthly plan tier | PK, Not Null, Auto-Increment |
| `code` | VARCHAR | 30 | Unique lowercase plan slug (e.g., `starter`, `campus`) | Unique (case-insensitive), Not Null |
| `name` | VARCHAR | 80 | Display name of the subscription tier | Not Null |
| `description` | TEXT | — | Summary of plan features and target institution size | Default `''` |
| `billing_interval` | VARCHAR | 20 | Billing cycle (`monthly`) | Not Null, Default `'monthly'` |
| `duration_days` | SMALLINT | — | Days granted per billing period (`1`–`365`) | Not Null, Default `30` |
| `price_php` | DECIMAL | 10,2 | Monthly price in Philippine Pesos (`>= 0.00`) | Not Null, Default `0.00` |
| `max_classrooms` | INT | — | Maximum active classrooms allowed (`>= 1`) | Not Null |
| `max_cameras` | INT | — | Maximum active cameras allowed (`>= 1`) | Not Null |
| `max_teachers` | INT | — | Maximum active teacher accounts allowed (`>= 1`) | Not Null |
| `is_active` | BOOLEAN | — | Whether the plan is currently active | Not Null, Default `TRUE` |
| `is_public` | BOOLEAN | — | Whether organizations can self-select the plan | Not Null, Default `TRUE` |
| `sort_order` | SMALLINT | — | Display ordering weight in billing UI | Not Null, Default `10` |
| `created_at` | TIMESTAMP | — | Timestamp when the plan was created | Not Null, Auto-Now-Add |
| `updated_at` | TIMESTAMP | — | Timestamp when the plan was last modified | Not Null, Auto-Now |

The `subscription_plans` table defines configurable SaaS monthly tiers managed by the System Administrator, enforcing tenant quotas on classrooms, cameras, and teacher accounts.

---

#### Table D25. `organization_subscriptions` (`OrganizationSubscription`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the organization's subscription | PK, Not Null, Auto-Increment |
| `organization_id` | BIGINT | — | Subscribed organization (1:1) | FK -> `organizations(id)`, Unique, Not Null, `CASCADE` |
| `plan_id` | BIGINT | — | Active subscription tier | FK -> `subscription_plans(id)`, Not Null, `PROTECT` |
| `status` | VARCHAR | 20 | Subscription state (`trial`, `active`, `past_due`, `suspended`) | Not Null, Default `'trial'` |
| `current_period_start` | TIMESTAMP | — | Start of the active billing period | Not Null |
| `current_period_end` | TIMESTAMP | — | Expiration of the active billing period | Not Null, Check `current_period_end >= current_period_start` |
| `grace_period_days` | SMALLINT | — | Days allowed after expiry before suspension (`0`–`30`) | Not Null, Default `5` |
| `suspended_reason` | VARCHAR | 255 | Reason recorded if the subscription is suspended | Default `''` |
| `created_at` | TIMESTAMP | — | Timestamp when the subscription was created | Not Null, Auto-Now-Add |
| `updated_at` | TIMESTAMP | — | Timestamp when the subscription was last updated | Not Null, Auto-Now |

The `organization_subscriptions` table maintains each organization's active SaaS plan, billing period, grace window, and standing (`trial`, `active`, `past_due`, or `suspended`) in a strict one-to-one relationship with `organizations`.

---

#### Table D26. `payment_records` (`PaymentRecord`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | BIGINT | — | Primary identifier of the payment or invoice record | PK, Not Null, Auto-Increment |
| `organization_id` | BIGINT | — | Organization being billed | FK -> `organizations(id)`, Not Null, `CASCADE` |
| `subscription_id` | BIGINT | — | Organization subscription being renewed/upgraded | FK -> `organization_subscriptions(id)`, Not Null, `CASCADE` |
| `plan_id` | BIGINT | — | Plan tier paid for | FK -> `subscription_plans(id)`, Not Null, `PROTECT` |
| `invoice_number` | VARCHAR | 40 | Unique institutional invoice identifier | Unique, Not Null |
| `amount_php` | DECIMAL | 10,2 | Billed amount in Philippine Pesos (`>= 0.00`) | Not Null |
| `currency` | VARCHAR | 10 | Currency code | Not Null, Default `'PHP'` |
| `method` | VARCHAR | 30 | Payment channel (`stripe_checkout`, `stripe_card`, `institutional_invoice`, `admin_grant`) | Not Null, Default `'institutional_invoice'` |
| `status` | VARCHAR | 20 | Settlement state (`pending`, `paid`, `failed`, `cancelled`, `void`) | Not Null, Default `'pending'` |
| `provider_session_id` | VARCHAR | 120 | Stripe Checkout session ID (unique when non-empty) | Indexed, Partial Unique |
| `provider_payment_id` | VARCHAR | 120 | Stripe PaymentIntent / transaction ID | Default `''` |
| `reference_number` | VARCHAR | 100 | Bank deposit / PO / offline receipt reference | Default `''` |
| `checkout_url` | VARCHAR | 500 | Hosted Stripe Checkout redirect URL | Default `''` |
| `period_start` | TIMESTAMP | — | Subscription period start granted by this payment | Nullable |
| `period_end` | TIMESTAMP | — | Subscription period end granted by this payment | Nullable |
| `paid_at` | TIMESTAMP | — | Timestamp when payment was settled/approved | Nullable |
| `created_by_id` | BIGINT | — | User who initiated the checkout or invoice | FK -> `users(id)`, Nullable, `SET NULL` |
| `approved_by_id` | BIGINT | — | System Administrator who approved an offline payment | FK -> `users(id)`, Nullable, `SET NULL` |
| `notes` | TEXT | — | Optional billing notes or PO remarks | Default `''` |
| `created_at` | TIMESTAMP | — | Timestamp when the record was created | Not Null, Auto-Now-Add |
| `updated_at` | TIMESTAMP | — | Timestamp when the record was last updated | Not Null, Auto-Now |

*Index:* `(organization_id, status, -created_at)`.

The `payment_records` table tracks every online Stripe checkout transaction, institutional invoice/purchase order, and System Administrator grant, providing a complete billing audit trail linked to `organizations`, `organization_subscriptions`, `subscription_plans`, and `users`.
