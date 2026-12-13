# 2.3.5 Data Dictionary (Updated — All 26 Tables, ACM Format)

*Formatted to match Section 2.3.5 of `ACM_Alegado_Mizal_Lloren_final.pdf`. Table numbers continue cleanly from **Table 14** (right after Table 13 on Page 16).*

---

## Complete List of All 26 Database Tables

1. **Organizations** (`organizations`)
2. **Users** (`users`)
3. **Classrooms** (`classrooms`)
4. **Academic_Terms** (`academic_terms`)
5. **Subjects** (`subjects`)
6. **Class_Schedules** (`core_classschedule`)
7. **Scheduled_Occurrences** (`core_scheduledoccurrence`)
8. **Cameras** (`cameras`)
9. **Edge_Stations** (`core_schedulestation`)
10. **Edge_Station_Classrooms** (`core_schedulestation_classrooms`) *(Many-to-Many bridge table)*
11. **Edge_Station_Signals** (`core_schedulestationsignal`)
12. **Camera_Availabilities** (`camera_availabilities`)
13. **Presentations** (`presentations`)
14. **Presentation_Slides** (`presentation_slides`)
15. **Lesson_Progress** (`lesson_progress`)
16. **Classroom_Sessions** (`classroom_sessions`)
17. **Session_Cameras** (`session_cameras`)
18. **Slide_Events** (`slide_events`)
19. **Engagement_Summaries** (`engagement_summaries`)
20. **Camera_Worker_Statuses** (`camera_worker_statuses`)
21. **Engagement_Alerts** (`engagement_alerts`)
22. **Reports** (`reports`)
23. **System_Logs** (`system_logs`)
24. **Subscription_Plans** (`subscription_plans`)
25. **Organization_Subscriptions** (`organization_subscriptions`)
26. **Payment_Records** (`payment_records`)

---

### Table 14. Organizations (`organizations`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Organization ID | PK, Not Null |
| organization_name | VARCHAR | 150 | Organization name | Not Null |
| organization_code | VARCHAR | 20 | Organization code | Unique, Not Null |
| address | VARCHAR | 255 | Address | |
| contact_email | VARCHAR | 100 | Contact email | |
| contact_no | VARCHAR | 20 | Contact number | |
| status | VARCHAR | 20 | Organization status | Not Null |
| created_at | TIMESTAMP | - | Date created | Not Null |
| archived_at | TIMESTAMP | - | Date archived | Nullable |
| archived_by_id | BIGINT | - | Archived by user | FK, Nullable |

The Organizations table stores the information of schools or institutions registered in the TAGAD platform. It is connected to the Users, Classrooms, Academic_Terms, Edge_Stations, Lesson_Progress, Organization_Subscriptions, and Payment_Records tables through the organization_id foreign key. This table enables the system to support multiple organizations under a Software-as-a-Service (SaaS) architecture while keeping each organization's data separate.

---

### Table 15. Users (`users`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | User ID | PK, Not Null |
| organization_id | BIGINT | - | Organization ID | FK, Nullable |
| username | VARCHAR | 150 | Username | Unique, Not Null |
| email | VARCHAR | 254 | Email | Unique (when set) |
| password | VARCHAR | 128 | Hashed password | Not Null |
| first_name | VARCHAR | 150 | First name | |
| middle_name | VARCHAR | 50 | Middle name | |
| last_name | VARCHAR | 150 | Last name | |
| contact_no | VARCHAR | 20 | Contact number | |
| role | VARCHAR | 20 | User role | Not Null |
| status | VARCHAR | 20 | Account status | Not Null |
| is_active | BOOLEAN | - | Active login flag | Not Null |
| is_staff | BOOLEAN | - | Staff flag | Not Null |
| is_superuser | BOOLEAN | - | Superuser flag | Not Null |
| last_login | TIMESTAMP | - | Last login date | Nullable |
| date_joined | TIMESTAMP | - | Date created | Not Null |

The Users table stores the account and profile information of all authorized users, including System Administrators, Organization Administrators, and Teachers. It is connected to the Organizations, Subjects, Presentations, Lesson_Progress, Classroom_Sessions, Reports, System_Logs, and Payment_Records tables through foreign keys, while organization_id stays empty for System Administrators. This table is used for user authentication, role-based access control, and activity tracking throughout the system.

---

### Table 16. Classrooms (`classrooms`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Classroom ID | PK, Not Null |
| organization_id | BIGINT | - | Organization ID | FK, Not Null |
| room_code | VARCHAR | 30 | Room code | Unique per org, Not Null |
| building | VARCHAR | 100 | Building | |
| capacity | INT | - | Seating capacity | Nullable |
| archived_at | TIMESTAMP | - | Date archived | Nullable |
| archived_by_id | BIGINT | - | Archived by user | FK, Nullable |

The Classrooms table stores information about physical classrooms belonging to each organization. It is connected to the Organizations, Cameras, Subjects, Edge_Station_Classrooms, Lesson_Progress, and Classroom_Sessions tables through foreign keys. This table allows the system to identify where classroom sessions are conducted and which cameras are assigned to each room.

---

### Table 17. Academic_Terms (`academic_terms`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Academic term ID | PK, Not Null |
| organization_id | BIGINT | - | Organization ID | FK, Not Null |
| academic_year | VARCHAR | 30 | Academic year | Not Null |
| name | VARCHAR | 80 | Term or semester name | Not Null |
| start_date | DATE | - | Term start date | Not Null |
| end_date | DATE | - | Term end date | Not Null |
| timezone | VARCHAR | 64 | Local timezone | Not Null |
| status | VARCHAR | 10 | Term status | Not Null |

The Academic_Terms table stores the school years and semesters configured by each organization, along with their start dates, end dates, and status (draft, active, or closed). It is connected to the Organizations table through organization_id and to the Subjects table through academic_term_id. This table helps schools group their subjects and weekly timetables by term so old semesters stay organized.

---

### Table 18. Subjects (`subjects`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Subject ID | PK, Not Null |
| classroom_id | BIGINT | - | Classroom ID | FK, Not Null |
| teacher_id | BIGINT | - | Teacher (User) ID | FK, Not Null |
| academic_term_id | BIGINT | - | Academic term ID | FK, Nullable |
| subject_code | VARCHAR | 30 | Subject code | Not Null |
| subject_name | VARCHAR | 150 | Subject name | Not Null |
| section | VARCHAR | 80 | Class section | |
| archived_at | TIMESTAMP | - | Date archived | Nullable |
| archived_by_id | BIGINT | - | Archived by user | FK, Nullable |

The Subjects table stores information about each subject or course offered within a classroom, including its section and the teacher assigned to it. It is connected to the Classrooms, Users, Academic_Terms, Class_Schedules, Scheduled_Occurrences, Lesson_Progress, and Classroom_Sessions tables through foreign keys. Since a single physical classroom can host different subjects and sections at different times, this table separates what is being taught and by whom from the physical room itself.

---

### Table 19. Class_Schedules (`core_classschedule`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Schedule slot ID | PK, Not Null |
| subject_id | BIGINT | - | Subject ID | FK, Not Null |
| weekday | SMALLINT | - | Day of the week (0–6) | Not Null |
| start_time | TIME | - | Class start time | Not Null |
| end_time | TIME | - | Class end time | Not Null |
| effective_start | DATE | - | Effective start date | Not Null |
| effective_end | DATE | - | Effective end date | Not Null |
| dirty | BOOLEAN | - | Needs schedule refresh | Not Null |
| removed | BOOLEAN | - | Removed slot flag | Not Null |

The Class_Schedules table stores the recurring weekly time slots assigned to each scheduled subject, such as the day of the week and start and end times. It is connected to the Subjects table through subject_id and generates dated meetings in the Scheduled_Occurrences table. This table allows Organization Administrators to build weekly timetables while preventing overlapping teacher or room schedules.

---

### Table 20. Scheduled_Occurrences (`core_scheduledoccurrence`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Occurrence ID | PK, Not Null |
| subject_id | BIGINT | - | Subject ID | FK, Not Null |
| schedule_id | BIGINT | - | Schedule slot ID | FK, Nullable |
| local_date | DATE | - | Class calendar date | Not Null |
| starts_at | TIMESTAMP | - | Scheduled start time | Not Null |
| ends_at | TIMESTAMP | - | Scheduled end time | Not Null |
| revision | INT | - | Schedule version | Not Null |
| cancelled | BOOLEAN | - | Cancelled class flag | Not Null |

The Scheduled_Occurrences table stores the actual calendar dates generated from a subject's weekly schedule. It is connected to the Subjects, Class_Schedules, and Classroom_Sessions tables through foreign keys. This table powers the Today's Classes list on the Live Session page so teachers can pick their scheduled class and track any cancelled dates.

---

### Table 21. Cameras (`cameras`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Camera ID | PK, Not Null |
| classroom_id | BIGINT | - | Classroom ID | FK, Not Null |
| camera_name | VARCHAR | 50 | Camera name | Unique per room, Not Null |
| ip_address | INET | - | Camera IPv4 address | Nullable |
| position | VARCHAR | 30 | Camera position | Unique per room, Not Null |
| status | VARCHAR | 20 | Camera status | Not Null |
| archived_at | TIMESTAMP | - | Date archived | Nullable |
| archived_by_id | BIGINT | - | Archived by user | FK, Nullable |

The Cameras table stores the details of the classroom cameras installed in each room, including their IPv4 address and mounting position (Front, Left, or Right). It is connected to the Classrooms, Session_Cameras, Camera_Availabilities, Engagement_Summaries, and Camera_Worker_Statuses tables through foreign keys. This table allows each classroom to manage up to three positioned cameras while ensuring no two cameras in the same organization share the same IP address.

---

### Table 22. Edge_Stations (`core_schedulestation`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Edge station ID | PK, Not Null |
| organization_id | BIGINT | - | Organization ID | FK, Not Null |
| name | VARCHAR | 100 | Station name | Unique per org, Not Null |
| is_active | BOOLEAN | - | Active station flag | Not Null |
| scheduled_enabled | BOOLEAN | - | Scheduled mode flag | Not Null |
| key_prefix | VARCHAR | 12 | Station key prefix | |
| key_hash | VARCHAR | 128 | Hashed station key | Unique (when set) |
| generation | INT | - | Config version | Not Null |
| last_seen_at | TIMESTAMP | - | Last check-in time | Nullable |
| created_at | TIMESTAMP | - | Date registered | Not Null |

The Edge_Stations table stores the local classroom laptops or server computers authorized to run TAGAD's computer vision pipeline for an organization. It is connected to the Organizations, Edge_Station_Classrooms, Edge_Station_Signals, Camera_Availabilities, and Classroom_Sessions tables through foreign keys. This table secures communication between the local pipeline and the cloud backend using a hashed station key instead of saving raw passwords.

---

### Table 23. Edge_Station_Classrooms (`core_schedulestation_classrooms`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Mapping ID | PK, Not Null |
| schedulestation_id | BIGINT | - | Edge station ID | FK, Not Null |
| classroom_id | BIGINT | - | Classroom ID | FK, Not Null |

The Edge_Station_Classrooms table is a bridge table that links Edge Stations to the specific classrooms they are allowed to handle. It is connected to the Edge_Stations table through schedulestation_id and to the Classrooms table through classroom_id. This table supports a many-to-many setup so one processing computer can monitor one room, several rooms, or all rooms in the school.

---

### Table 24. Edge_Station_Signals (`core_schedulestationsignal`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Signal ID | PK, Not Null |
| station_id | BIGINT | - | Edge station ID | FK, Not Null |
| component | VARCHAR | 12 | Pipeline component | Not Null |
| generation | INT | - | Config version | Not Null |
| idle | BOOLEAN | - | Idle status flag | Not Null |
| seen_at | TIMESTAMP | - | Last heartbeat time | Not Null |

The Edge_Station_Signals table stores live heartbeat signals sent by the pipeline controller running on each Edge Station. It is connected to the Edge_Stations table through the station_id foreign key. This table helps TAGAD check whether a processing computer is online, idle, or still finishing a previous session before starting the next class.

---

### Table 25. Camera_Availabilities (`camera_availabilities`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Availability ID | PK, Not Null |
| station_id | BIGINT | - | Edge station ID | FK, Not Null |
| camera_id | BIGINT | - | Camera ID | FK, Not Null |
| state | VARCHAR | 20 | Reachability state | Not Null |
| checked_at | TIMESTAMP | - | Last checked time | Not Null |

The Camera_Availabilities table stores the latest connection check results (available, offline, or uninitialized) reported by each Edge Station for its classroom cameras. It is connected to the Edge_Stations and Cameras tables through station_id and camera_id. This table lets teachers see right away on the Live Session page whether their room's cameras are online before preparing a class.

---

### Table 26. Presentations (`presentations`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Presentation ID | PK, Not Null |
| user_id | BIGINT | - | Uploaded by user | FK, Not Null |
| request_id | UUID | - | Upload request ID | Unique per user, Not Null |
| title | VARCHAR | 150 | Presentation title | Not Null |
| file_name | VARCHAR | 255 | Original file name | Not Null |
| file_path | VARCHAR | 500 | Stored file path | Not Null |
| file_type | VARCHAR | 10 | File type (PDF/PPTX) | Not Null |
| preview_path | VARCHAR | 500 | Preview PDF path | |
| processing_status | VARCHAR | 20 | Conversion status | Not Null |
| processing_error | TEXT | - | Conversion error note | |
| total_slides | INT | - | Total slide count | Not Null |
| uploaded_at | TIMESTAMP | - | Date uploaded | Not Null |
| archived_at | TIMESTAMP | - | Date archived | Nullable |
| archived_by_id | BIGINT | - | Archived by user | FK, Nullable |

The Presentations table stores the PDF and PowerPoint lecture files uploaded by teachers along with their slide conversion status. It is connected to the Users, Presentation_Slides, Lesson_Progress, and Classroom_Sessions tables through foreign keys. This table allows teachers to reuse their lecture decks across multiple sessions while keeping the original file preserved.

---

### Table 27. Presentation_Slides (`presentation_slides`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Slide ID | PK, Not Null |
| presentation_id | BIGINT | - | Presentation ID | FK, Not Null |
| slide_number | INT | - | Slide number | Unique per deck, Not Null |
| slide_title | VARCHAR | 150 | Slide title | |
| image_path | VARCHAR | 500 | Rendered slide image | |

The Presentation_Slides table stores each individual slide extracted from an uploaded presentation deck, including its slide number and rendered image path. It is connected to the Presentations, Lesson_Progress, and Slide_Events tables through foreign keys. This table enables TAGAD to display slides during class and match classroom engagement data to each specific slide.

---

### Table 28. Lesson_Progress (`lesson_progress`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Lesson progress ID | PK, Not Null |
| organization_id | BIGINT | - | Organization ID | FK, Not Null |
| owner_id | BIGINT | - | Teacher (User) ID | FK, Not Null |
| subject_id | BIGINT | - | Subject ID | FK, Not Null |
| classroom_id | BIGINT | - | Classroom ID | FK, Not Null |
| presentation_id | BIGINT | - | Presentation ID | FK, Not Null |
| last_slide_id | BIGINT | - | Last slide reached | FK, Not Null |
| state | VARCHAR | 12 | Lesson status | Not Null |
| revision | INT | - | Version number | Not Null |
| created_at | TIMESTAMP | - | Date started | Not Null |
| updated_at | TIMESTAMP | - | Last updated date | Not Null |

The Lesson_Progress table keeps track of unfinished lessons when a teacher saves a presentation to continue in the next class meeting. It is connected to the Organizations, Users, Subjects, Classrooms, Presentations, Presentation_Slides, and Classroom_Sessions tables through foreign keys. This table allows teachers to resume right from the last slide they reached without mixing the analytics of different class dates.

---

### Table 29. Classroom_Sessions (`classroom_sessions`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Session ID | PK, Not Null |
| user_id | BIGINT | - | Teacher (User) ID | FK, Not Null |
| subject_id | BIGINT | - | Subject ID | FK, Not Null |
| presentation_id | BIGINT | - | Presentation ID | FK, Not Null |
| session_date | DATE | - | Session date | Not Null |
| prepared_at | TIMESTAMP | - | Date prepared | Not Null |
| started_at | TIMESTAMP | - | Date started | Nullable |
| ended_at | TIMESTAMP | - | Date ended | Nullable |
| lesson_id | BIGINT | - | Lesson progress ID | FK, Nullable |
| continued_from_id | BIGINT | - | Previous session ID | FK, Nullable |
| continuation_request_id | UUID | - | Continuation request ID | Nullable |
| end_action | VARCHAR | 6 | End action (save/finish) | |
| occurrence_id | BIGINT | - | Scheduled occurrence ID | FK, Nullable |
| reserved_room_id | BIGINT | - | Reserved classroom ID | FK, Nullable |
| scheduled_station_id | BIGINT | - | Assigned station ID | FK, Nullable |
| scheduled_starts_at | TIMESTAMP | - | Scheduled start time | Nullable |
| scheduled_ends_at | TIMESTAMP | - | Scheduled end time | Nullable |
| archived_at | TIMESTAMP | - | Date archived | Nullable |
| archived_by_id | BIGINT | - | Archived by user | FK, Nullable |

The Classroom_Sessions table stores every live classroom monitoring session conducted in TAGAD, including who taught the class, which presentation was used, and when the session was prepared, started, and ended. It is connected to the Users, Subjects, Presentations, Lesson_Progress, Scheduled_Occurrences, Classrooms, Edge_Stations, Session_Cameras, Slide_Events, Camera_Worker_Statuses, and Reports tables through foreign keys. This table acts as the central record for live session locking, lesson continuation, engagement analytics, and reporting.

---

### Table 30. Session_Cameras (`session_cameras`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Session camera ID | PK, Not Null |
| session_id | BIGINT | - | Session ID | FK, Not Null |
| camera_id | BIGINT | - | Camera ID | FK, Not Null |

The Session_Cameras table records which classroom cameras were selected and activated for a specific classroom session. It is connected to the Classroom_Sessions table through session_id and to the Cameras table through camera_id. This bridge table allows a teacher to monitor a session using all three cameras, a single camera, or camera-free mode depending on availability.

---

### Table 31. Slide_Events (`slide_events`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Slide event ID | PK, Not Null |
| session_id | BIGINT | - | Session ID | FK, Not Null |
| slide_id | BIGINT | - | Slide ID | FK, Not Null |
| entered_at | TIMESTAMP | - | Time slide opened | Not Null |
| disengagement_alert_active | BOOLEAN | - | Active alert flag | Not Null |

The Slide_Events table logs every time a teacher moves to a slide during an ongoing classroom session. It is connected to the Classroom_Sessions, Presentation_Slides, and Engagement_Summaries tables through foreign keys. This table allows TAGAD to track how long each slide was shown and group incoming engagement results under the exact slide being discussed.

---

### Table 32. Engagement_Summaries (`engagement_summaries`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Summary ID | PK, Not Null |
| event_id | BIGINT | - | Slide event ID | FK, Not Null |
| camera_id | BIGINT | - | Camera ID | FK, Nullable |
| engaged_count | INT | - | Engaged student count | Not Null |
| attentive_count | INT | - | Attentive student count | Not Null |
| confused_count | INT | - | Confused student count | Not Null |
| bored_count | INT | - | Bored student count | Not Null |
| disengaged_count | INT | - | Disengaged student count | Not Null |
| total_detected | INT | - | Total students detected | Not Null |
| unclassified_count | INT | - | Unclassified student count | Not Null |
| average_confidence | DECIMAL | 5,2 | Average model confidence | Not Null |
| captured_at | TIMESTAMP | - | Capture timestamp | Not Null |
| ingestion_id | UUID | - | Unique upload ID | Unique, Not Null |
| schema_version | SMALLINT | - | Data format version | Not Null |
| pipeline_version | VARCHAR | 50 | AI pipeline version | Not Null |
| diagnostics | JSONB | - | Pipeline telemetry details | Not Null |

The Engagement_Summaries table stores the anonymized classroom engagement counts produced by the computer vision pipeline every monitoring window without saving any student images or identities. It is connected to the Slide_Events, Cameras, and Engagement_Alerts tables through foreign keys. This table provides the main numerical data used for real-time dashboard updates, slide-level descriptive analytics, and post-lesson recommendations.

---

### Table 33. Camera_Worker_Statuses (`camera_worker_statuses`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Worker status ID | PK, Not Null |
| session_id | BIGINT | - | Session ID | FK, Not Null |
| camera_id | BIGINT | - | Camera ID | FK, Not Null |
| state | VARCHAR | 20 | Worker state | Not Null |
| source_type | VARCHAR | 20 | Video source type | Not Null |
| reason | VARCHAR | 30 | Status reason | |
| pipeline_version | VARCHAR | 50 | AI pipeline version | Not Null |
| analysis_rate | DECIMAL | 6,2 | Analyses per second | Not Null |
| yolo_candidates | INT | - | Detected head count | Not Null |
| valid_faces | INT | - | Valid face count | Not Null |
| confirmed_students | INT | - | Tracked student count | Not Null |
| unclassified_students | INT | - | Unclassified student count | Not Null |
| latest_counts | JSONB | - | Latest state counts | Not Null |
| last_heartbeat | TIMESTAMP | - | Last worker heartbeat | Not Null |
| updated_at | TIMESTAMP | - | Last updated date | Not Null |

The Camera_Worker_Statuses table stores the live health and processing statistics of each camera worker while a classroom session is preparing or running. It is connected to the Classroom_Sessions and Cameras tables through session_id and camera_id. This table lets the Live Session screen show whether each camera is online, reconnecting, or offline in real time.

---

### Table 34. Engagement_Alerts (`engagement_alerts`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Alert ID | PK, Not Null |
| summary_id | BIGINT | - | Summary ID | FK, Not Null |
| alert_type | VARCHAR | 50 | Alert type | Not Null |
| alert_message | TEXT | - | Alert message | Not Null |
| created_at | TIMESTAMP | - | Date created | Not Null |

The Engagement_Alerts table stores alerts generated from engagement analysis when classroom disengagement rises above the threshold during a session. It is connected to the Engagement_Summaries table through the summary_id foreign key. This table helps notify teachers when significant drops in student attention are detected so they can review or adjust their teaching approach.

---

### Table 35. Reports (`reports`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Report ID | PK, Not Null |
| session_id | BIGINT | - | Session ID | FK, Not Null |
| generated_by_id | BIGINT | - | Generated by user | FK, Not Null |
| report_type | VARCHAR | 50 | Report format (PDF/CSV) | Not Null |
| report_path | VARCHAR | 255 | Report file path | Not Null |
| generated_at | TIMESTAMP | - | Date generated | Not Null |

The Reports table stores the records of downloadable PDF and CSV reports generated after completed classroom sessions. It is connected to the Classroom_Sessions and Users tables through session_id and generated_by_id. This table allows teachers and administrators to preview and download historical engagement reports and teaching recommendations for academic review.

---

### Table 36. System_Logs (`system_logs`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Log ID | PK, Not Null |
| user_id | BIGINT | - | User ID | FK, Not Null |
| activity | TEXT | - | User activity | Not Null |
| ip_address | VARCHAR | 45 | IP address | |
| logged_at | TIMESTAMP | - | Log timestamp | Not Null |

The System_Logs table stores records of user activities performed within the TAGAD platform, such as logins, classroom updates, session starts, report exports, and billing actions. It is connected to the Users table through the user_id foreign key. This table is used for monitoring user actions, maintaining audit trails, and supporting overall system security.

---

### Table 37. Subscription_Plans (`subscription_plans`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Plan ID | PK, Not Null |
| code | VARCHAR | 30 | Plan code | Unique, Not Null |
| name | VARCHAR | 80 | Plan name | Not Null |
| description | TEXT | - | Plan description | |
| billing_interval | VARCHAR | 20 | Billing cycle | Not Null |
| duration_days | SMALLINT | - | Cycle length in days | Not Null |
| price_php | DECIMAL | 10,2 | Monthly price (PHP) | Not Null |
| max_classrooms | INT | - | Classroom limit | Not Null |
| max_cameras | INT | - | Camera limit | Not Null |
| max_teachers | INT | - | Teacher account limit | Not Null |
| is_active | BOOLEAN | - | Active plan flag | Not Null |
| is_public | BOOLEAN | - | Publicly selectable flag | Not Null |
| sort_order | SMALLINT | - | Display order | Not Null |
| created_at | TIMESTAMP | - | Date created | Not Null |
| updated_at | TIMESTAMP | - | Last updated date | Not Null |

The Subscription_Plans table stores the monthly software subscription tiers managed by the System Administrator, including pricing in Philippine Pesos and usage limits for classrooms, cameras, and teachers. It is connected to the Organization_Subscriptions and Payment_Records tables through the plan_id foreign key. This table enables TAGAD to offer flexible monthly plans to different school sizes under a SaaS model.

---

### Table 38. Organization_Subscriptions (`organization_subscriptions`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Subscription ID | PK, Not Null |
| organization_id | BIGINT | - | Organization ID | FK, Unique (1:1), Not Null |
| plan_id | BIGINT | - | Plan ID | FK, Not Null |
| status | VARCHAR | 20 | Subscription status | Not Null |
| current_period_start | TIMESTAMP | - | Cycle start date | Not Null |
| current_period_end | TIMESTAMP | - | Cycle end date | Not Null |
| grace_period_days | SMALLINT | - | Grace period in days | Not Null |
| suspended_reason | VARCHAR | 255 | Suspension reason | |
| created_at | TIMESTAMP | - | Date created | Not Null |
| updated_at | TIMESTAMP | - | Last updated date | Not Null |

The Organization_Subscriptions table stores each school's active subscription plan, billing period dates, grace period, and account standing (trial, active, past due, or suspended). It is connected to the Organizations table in a one-to-one relationship through organization_id, as well as to the Subscription_Plans and Payment_Records tables through foreign keys. This table allows the system to enforce resource limits and pause new sessions automatically when a subscription expires.

---

### Table 39. Payment_Records (`payment_records`)

| Field Name | Data Type | Field Size | Description | Constraints |
| :--- | :--- | :---: | :--- | :--- |
| id | BIGINT | - | Payment ID | PK, Not Null |
| organization_id | BIGINT | - | Organization ID | FK, Not Null |
| subscription_id | BIGINT | - | Subscription ID | FK, Not Null |
| plan_id | BIGINT | - | Plan ID | FK, Not Null |
| invoice_number | VARCHAR | 40 | Invoice number | Unique, Not Null |
| amount_php | DECIMAL | 10,2 | Amount paid (PHP) | Not Null |
| currency | VARCHAR | 10 | Currency code | Not Null |
| method | VARCHAR | 30 | Payment method | Not Null |
| status | VARCHAR | 20 | Payment status | Not Null |
| provider_session_id | VARCHAR | 120 | Stripe session ID | Unique (when set) |
| provider_payment_id | VARCHAR | 120 | Stripe payment ID | |
| reference_number | VARCHAR | 100 | Bank or PO reference | |
| checkout_url | VARCHAR | 500 | Stripe checkout URL | |
| period_start | TIMESTAMP | - | Covered start date | Nullable |
| period_end | TIMESTAMP | - | Covered end date | Nullable |
| paid_at | TIMESTAMP | - | Date paid | Nullable |
| created_by_id | BIGINT | - | Created by user | FK, Nullable |
| approved_by_id | BIGINT | - | Approved by admin | FK, Nullable |
| notes | TEXT | - | Billing remarks | |
| created_at | TIMESTAMP | - | Date created | Not Null |
| updated_at | TIMESTAMP | - | Last updated date | Not Null |

The Payment_Records table stores every subscription payment transaction and institutional invoice submitted by an organization, whether paid online through Stripe or approved manually by a System Administrator. It is connected to the Organizations, Organization_Subscriptions, Subscription_Plans, and Users tables through foreign keys. This table provides a clear billing history and receipt trail for both school administrators and platform administrators.
