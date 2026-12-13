# Specific Objective Testing (TAGAD)

*Ready to paste into Section 2.5 (e.g., **2.5.11 Specific Objective Testing**) of `ACM_Alegado_Mizal_Lloren_final`.*

---

## 2.5.11 Specific Objective Testing

To verify that TAGAD directly fulfills every research objective defined in Section 1.3.2, Specific Objective Testing was conducted across all four Specific Objectives (SO1–SO4). Unlike general functional testing (which validates CRUD, navigation, and account workflows), Specific Objective Testing validates each core scientific, analytical, and reporting requirement against measurable acceptance criteria and recorded system evidence.

---

### Table X1. Specific Objective 1 (1.3.2.1) — Live Classroom Detection & Geometric Feature Extraction

*Objective 1.3.2.1: To detect student behavioral engagement by capturing live classroom video using a hybrid computer vision pipeline (YOLO and MediaPipe), extracting physical indicators such as head pose and eye gaze from each detected student.*

| Test ID | Test Case / Scenario | Input / Setup | Expected Output | Actual Result (Verified Evidence) | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **SO1-T1** | Multi-camera RTSP stream capture | 3 classroom IP cameras (`Front`, `Left`, `Right`) configured on local LAN via Edge Station (`tagad.ps1 -EdgeOnly`) | Pipeline connects to all 3 RTSP streams and reports `Available` on the live session page without saving raw video to disk | All 3 RTSP streams (`192.168.0.60–62`) connected and reported `Available`; frames processed strictly in volatile RAM (`TAGAD_RECORD_SESSIONS=0`) | ✔ |
| **SO1-T2** | Real-time student head detection (YOLOv11n V2) | Live and recorded multi-angle classroom clips (up to 33 peak students, confidence threshold `0.60`) | Detects student head candidates in real time across front, left, and right camera angles | Achieved **91.98% mAP@50** and **91.05% Precision**; reliably detected 5.00–5.95 candidates/frame in 3-angle clips and up to 33 peak students in full classroom replay | ✔ |
| **SO1-T3** | Facial landmark & geometric feature extraction (MediaPipe Face Landmarker) | Detected student head crops from classroom camera feeds | Extracts 478 3D facial landmarks and computes the 25-feature behavioral vector (head yaw/pitch/roll, eye gaze ratio, blink/EAR, mouth/MAR, brow & posture cues) without storing facial images | Extracted 25 numerical features per valid face in real time at **3.0 Hz** analysis rate (~10 FPS preview); zero face images or biometric templates persisted | ✔ |
| **SO1-T4** | Graceful handling of occluded / unreadable faces | Students turned away, occluded, or seated >8 m from side cameras | System marks detections without usable landmarks as `Unclassified` instead of guessing an invalid label | Unreadable detections cleanly recorded under `unclassified_count` without crashing or corrupting valid engagement counts | ✔ |

---

### Table X2. Specific Objective 2 (1.3.2.2) — Behavioral State Classification via Trained SVM

*Objective 1.3.2.2: To classify student engagement into five behavioral states (Engaged, Attentive, Confused, Bored, and Disengaged) based on geometric feature values extracted by MediaPipe Face Landmarker using a trained SVM classifier.*

| Test ID | Test Case / Scenario | Input / Setup | Expected Output | Actual Result (Verified Evidence) | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **SO2-T1** | Multi-dataset Rich State RBF-SVM classification | 25 geometric features per detected student fed into deployed RBF-SVM (`svm_c10_gscale_mirror_elev.joblib`) | Classifies valid faces into behavioral engagement states with balanced generalization across unseen students | Achieved **75.50% accuracy / 80.00% macro F1** under grouped cross-validation (and **81.9% 5-fold CV / 70.1% LOPO** on the 5,747-sample multi-dataset benchmark) | ✔ |
| **SO2-T2** | Temporal attention refinement (DIPSER 10-feature SVM) | 10-second rolling behavioral windows extracted from consecutive frames | Distinguishes sustained `HigherAttention` vs. `LowerAttention` (`Engaged` vs. `Attentive`) across temporal windows | Achieved **77.55% pooled accuracy** and **66.04% macro F1** across 579 subject-grouped windows (20 unseen subjects) | ✔ |
| **SO2-T3** | High-mount classroom elevation robustness | 7–9 ft mounted classroom video (`front-01.mp4`) replayed before vs. after mirror + elevation augmentation upgrade | Reduces false `Disengaged` collapse on elevated camera mounts and recovers realistic `Engaged`/`Attentive` counts | Confirmed positive engagement recovery across 30 monitoring windows (~28–33 students) in the upgraded classroom replay benchmark (Table 37) | ✔ |
| **SO2-T4** | Continuous 60-minute real-time inference stability | 3 concurrent looped streams running continuously for 60 minutes on Edge AI workstation (RTX 4050) | Sustained real-time classification with zero worker crashes, zero camera starvation, and bounded memory | Completed 60 minutes with **0 crashes**, **0 starved cameras**, mean latency **~282–406 ms**, and stable RAM (~775 MB) | ✔ |

---

### Table X3. Specific Objective 3 (1.3.2.3) — Slide-Level Descriptive Statistical Analysis

*Objective 1.3.2.3: To analyze slide-level behavioral engagement patterns through descriptive statistical analysis, including frequencies and engagement score distributions for each presentation slide.*

| Test ID | Test Case / Scenario | Input / Setup | Expected Output | Actual Result (Verified Evidence) | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **SO3-T1** | Timestamped slide synchronization during live lecture | Teacher uploads `.pptx`/`.pdf` deck and advances across slides during an active session | Every 3-second `EngagementSummary` links to the exact active `SlideEvent` and `PresentationSlide` timestamp | All 30 monitoring windows across 9 slides accurately bound to their corresponding `SlideEvent` records in PostgreSQL | ✔ |
| **SO3-T2** | Descriptive statistical metrics calculation (`DR_slide`, `ES_slide`, `OE`) | Completed classroom session with multi-slide engagement counts | Computes per-slide frequencies, percentage distributions (`Engaged`, `Attentive`, `Confused`, `Bored`, `Disengaged`), slide disengagement rate (`DR_slide`), slide engagement score (`ES_slide`), and overall engagement (`OE`) | Analytics dashboard accurately computed and rendered overall KPI cards, per-slide distribution percentages, and peak vs. drop-off slide highlights | ✔ |
| **SO3-T3** | Slide-by-slide engagement visualization | Completed session opened in **Analytics** (`/analytics`) | Displays interactive bar/trend chart comparing engagement distributions across every presented slide | Interactive slide-by-slide chart rendered accurately across all tested browsers (Chrome, Edge, Firefox) in both light and dark themes | ✔ |
| **SO3-T4** | Automated disengagement threshold alerting | Slide window where disengagement rate reaches or exceeds `50%` | Triggers and logs an `EngagementAlert` linked to the triggering summary and slide | Disengagement alerts triggered accurately at the `≥ 50%` threshold and displayed in post-session review | ✔ |

---

### Table X4. Specific Objective 4 (1.3.2.4) — Post-Lesson Reports & Data-Driven Recommendations

*Objective 1.3.2.4: To generate slide-specific post-lesson reports that provide Senior High School teachers with data-driven instructional recommendations to support instructional planning and improve student engagement in succeeding classroom sessions.*

| Test ID | Test Case / Scenario | Input / Setup | Expected Output | Actual Result (Verified Evidence) | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **SO4-T1** | Rule-based post-session teaching recommendation generation | Completed session with varying slide-level engagement scores and drop-offs | Generates structured, research-grounded teaching recommendations citing specific low-engagement slides and actionable next-class strategies | Analytics view and report engine produced categorized recommendation cards referencing exact slide numbers, metrics, and instructional actions | ✔ |
| **SO4-T2** | Inline PDF report preview & downloadable PDF export | Teacher or Org Admin opens **Reports** (`/reports`) and selects a completed session | Renders inline PDF preview and exports a formatted PDF containing session metadata, overall KPIs, slide-by-slide engagement table, and teaching recommendations | PyMuPDF report generator produced clean, readable PDF reports with working inline preview and one-click download; logged in `Reports` and `SystemLogs` | ✔ |
| **SO4-T3** | Cross-tenant & role-scoped report access | Teacher (School A) vs. Org Admin (School A) vs. User (School B) requesting reports | Teachers access only their own sessions; Org Admins access only their organization; cross-tenant access is blocked (`403`/`404`) | Verified via automated backend tests and live multi-tenant testing on `https://tagad.me`; zero cross-tenant leakage | ✔ |
| **SO4-T4** | Educator validation of report clarity & usefulness (Alpha, Beta & UAT) | Pilot teachers and Senior High School Program Coordinator reviewing generated analytics and PDF reports | End users confirm reports and recommendations are clear, accurate, and useful for instructional planning | Achieved **95.00% Alpha**, **93.75% Beta**, and **5.00 / 5.00 User Acceptance Testing (UAT)** ratings across all 17 evaluated functional tasks | ✔ |

---

### Table X5. Summary of Specific Objective Testing Results

| Specific Objective | Focus Area | Total Test Cases | Passed (✔) | Failed (✖) | Pass Rate | Verification Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **SO1 (1.3.2.1)** | Hybrid Detection & Geometric Feature Extraction | 4 | 4 | 0 | **100%** | **Fulfilled** |
| **SO2 (1.3.2.2)** | SVM Behavioral Engagement Classification | 4 | 4 | 0 | **100%** | **Fulfilled** |
| **SO3 (1.3.2.3)** | Slide-Level Descriptive Statistical Analysis | 4 | 4 | 0 | **100%** | **Fulfilled** |
| **SO4 (1.3.2.4)** | Post-Lesson Reports & Teaching Recommendations | 4 | 4 | 0 | **100%** | **Fulfilled** |
| **Overall** | **All TAGAD Specific Objectives** | **16** | **16** | **0** | **100%** | **All Objectives Met** |
