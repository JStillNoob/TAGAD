# 2.5 Testing (Adapted for TAGAD — ACM / UM CCE Format)

> **Legend:** `✔` = Passed / Supported &nbsp;·&nbsp; `✖` = Failed / Not Supported (or Hardware Limitation)
>
> **Usage note:** This section follows the exact University of Mindanao CCE testing structure from `SD-LEGALTRACK` (including Hardware Compatibility, Browser Compatibility, Connectivity, Data Visualization, Descriptive Analytics, Security/Privacy, Live Session Tracking, Software Functionality, Automated Regression, Alpha Testing, and Beta Testing), tailored 100% to **TAGAD’s Hybrid Edge–Cloud AI Classroom Engagement Monitoring System**. Your recorded **Alpha Testing (95%)** and **Beta Testing (93.75%)** results from `ACM_Alegado_Mizal_Lloren_final.md` are preserved intact at the end.

---

## **2.5 Testing**

The researchers conducted a comprehensive series of technical, functional, security, and user-level testing activities to verify that **TAGAD** meets its operational, privacy, and performance requirements in a real classroom setting. Testing covered hardware compatibility (client and edge AI workstation), web browser compatibility, network and RTSP camera connectivity, data visualization and descriptive analytics, security and RA 10173 privacy safeguards, live session synchronization, web application functionality, computer vision pipeline performance, automated regression suites, Alpha Testing, and Beta Testing.

---

### **2.5.1 Hardware Compatibility Testing**

Hardware compatibility testing verified both deployment tiers of TAGAD: (a) the **Teacher/Administrator browser client** and (b) the **Classroom Edge AI Pipeline workstation**. Results confirmed that teachers can operate the web interface smoothly on standard school laptops, while multi-camera AI inference requires a CUDA-capable GPU for sustained 3-camera classroom load.

**Table T1. Hardware Compatibility Testing (Client & Edge AI Workstation)**

| Role / Device Tier | Tested Hardware Specs | Activities Performed | Result | Status |
| --- | --- | --- | --- | :---: |
| Teacher / Admin Client (Entry Laptop) | Dual-core CPU, 4 GB RAM, Integrated GPU, Windows 10/11 | Login, Dashboard, Slide Presentation, Analytics, Reports PDF Preview | Runs smoothly; lightweight browser workload only | ✔ |
| Teacher / Admin Client (Standard Laptop) | Intel Core i5 / Ryzen 5, 8 GB RAM, Integrated GPU, 1080p + HDMI | Fullscreen slide projection, live WebSocket updates, Analytics charts, PDF/CSV downloads | Runs smoothly with responsive chart rendering and zero UI lag | ✔ |
| Edge AI Workstation (CPU-Only — 3 Cameras) | Multi-core x86 CPU, 8–16 GB RAM, No discrete GPU | 3 concurrent camera streams (`2.5 Hz`/camera), YOLO + MediaPipe + SVM | Functional for 1-camera pilot, but 3-camera load saturated CPU at **842.92%** (`~362 ms`/frame) | ✖ *(3-cam)* / ✔ *(1-cam)* |
| Edge AI Workstation (CUDA Laptop — Recommended) | Intel Core i5-12450H, 16 GB RAM, **NVIDIA RTX 4050 GPU (CUDA 12.6)**, 512 GB SSD | 3 concurrent RTSP streams (`3.0–3.5 Hz`/camera), 60-minute endurance run + `~10 FPS` opt-in preview | Passed 60-min run (`37,779` analyses, **121.18%** CPU, **422–656 MiB VRAM**, **47–52 °C**, zero starvation) | ✔ |

---

### **2.5.2 Web Browser Compatibility Testing**

The researchers tested TAGAD’s Vue 3 web application across four major desktop browsers in both **Light Mode** and **Dark Mode** to verify layout consistency, WebSocket streaming, inline PDF previews, and canvas-based camera previews.

**Table T2. Web Browser Compatibility Testing**

| Functions / Modules | Google Chrome | Microsoft Edge | Mozilla Firefox | Brave Browser |
| --- | :---: | :---: | :---: | :---: |
| Sign Up, Sign In, Password Reset & Role Routing | ✔ | ✔ | ✔ | ✔ |
| Dashboard KPIs, Engagement Breakdown & Quick Actions | ✔ | ✔ | ✔ | ✔ |
| Live Session Setup Guide, Slide Presenter & Fullscreen | ✔ | ✔ | ✔ | ✔ |
| Real-Time WebSocket Engagement & Camera Health | ✔ | ✔ | ✔ | ✔ |
| Opt-In Live Camera Preview (`~10 FPS` Canvas + Boxes) | ✔ | ✔ | ✔ | ✔ |
| Classes, Cameras, Schedules & Edge Stations Management | ✔ | ✔ | ✔ | ✔ |
| Analytics Charts (Chart.js) & Teaching Recommendations | ✔ | ✔ | ✔ | ✔ |
| Polished PDF Inline Preview, PDF/CSV Download & Logs | ✔ | ✔ | ✔ | ✔ |
| Billing & Plan (Stripe Checkout / Institutional Invoices) | ✔ | ✔ | ✔ | ✔ |
| Light / Dark Theme Persistence & Responsive Layout | ✔ | ✔ | ✔ | ✔ |

---

### **2.5.3 Network, RTSP Camera & Hybrid Edge–Cloud Connectivity Testing**

Connectivity testing evaluated local LAN RTSP IP camera streams, real-time WebSocket delivery, disconnect recovery, and hybrid edge-cloud communication (`-EdgeOnly` via outbound HTTPS + `TAGAD_STATION_KEY`).

**Table T3. Network and Camera Connectivity Testing**

| Test Scenario | Setup / Action | Expected Behavior | Result | Status |
| --- | --- | --- | --- | :---: |
| Single & Triple RTSP Camera Stream | Connect 1–3 IP cameras (`1080p @ 15 FPS`, TCP port `554`) on local router (`~6–10 Mbps`) | Local `controller.py` probes cameras as `Available` and opens streams in RAM without starvation | All 3 cameras reported `Online` and streamed independently | ✔ |
| Camera Disconnect & Recovery | Unplug/drop RTSP stream mid-session | Worker transitions `Online → Reconnecting → Offline`, retries with backoff, slides unaffected | Slides remained responsive; camera recovered automatically on reconnect | ✔ |
| Camera-Free Fallback Mode | Prepare and start session with zero cameras selected | Teacher can present slides and manage session lifecycle without camera analytics | Session ran cleanly without requiring hardware cameras | ✔ |
| WebSocket Disconnect Mid-Session | Interrupt WebSocket connection during active class | UI displays non-blocking *"Live updates unavailable"* notice with **Retry connection** | Slides continued uninterrupted and reconnected cleanly | ✔ |
| Hybrid Edge–Cloud Outbound Polling | Run `tagad.ps1 start -EdgeOnly -BackendUrl <host>` with `TAGAD_STATION_KEY` | Edge laptop polls `/api/auth/pipeline/work/` outbound without router port-forwarding | Station reported `Online` and synced camera availability | ✔ |

---

### **2.5.4 Data Visualization & Descriptive Analytics Testing**

Data visualization and descriptive analytics testing verified that TAGAD’s charts, KPIs, slide-by-slide engagement distributions, Data Quality metrics, and Teaching Recommendations accurately reflect underlying session records across screen sizes and Light/Dark themes.

**Table T4. Data Visualization and Descriptive Analytics Testing**

| Activity / Criterion | Description | Result | Status |
| --- | --- | --- | :---: |
| Data Integrity | Per-slide percentages (`Engaged`, `Attentive`, `Confused`, `Bored`, `Disengaged`) sum to 100% of classified samples; `Unclassified` preserved separately | Verified on Session `#66` (`30` windows, `9` slides, `90.7%` coverage) | ✔ |
| Visual Encoding | Stacked bar chart (Chart.js) and Dashboard bars use distinct, WCAG-compliant tokens with zero gradients | Consistent and legible in both Light Mode and Dark Mode | ✔ |
| Readability & Labeling | Slide numbers, timestamps, durations, sample counts, and legend labels remain visible without overlap | Clean alignment on desktop and responsive viewports | ✔ |
| Dashboard Consistency | Dashboard KPIs, Today’s Engagement bars, Analytics charts, and PDF reports reference the same session dataset | Values match identically across Dashboard, Analytics, and PDF | ✔ |
| Session Trend Comparison | Average Engagement KPI displays `▲ / ▼` delta compared to the previous session of the same subject | Delta indicator renders accurately when prior session exists | ✔ |
| Data Quality Transparency | Displays Data Quality badge (**Good / Moderate / Limited**) and `Unclassified` count | Session `#66` accurately reported `Good` (`90.7%` coverage, `74.6%` confidence) | ✔ |
| Actionable Insights & Recommendations | Key Insights highlight peak engagement, confusion, and disengagement; Teaching Recommendations give slide-targeted actions | Generated 2 actionable slide-targeted recommendations in UI and PDF | ✔ |
| Export Accuracy (PDF & CSV) | Polished PDF inline preview/download and raw CSV export match on-screen Analytics values | Both exports generated cleanly and logged in `SystemLog` | ✔ |

---

### **2.5.5 Security, Role-Based Access & Data Privacy (RA 10173) Testing**

Security and privacy testing verified tenant isolation, authentication hardening, error safety, and TAGAD’s RAM-only video processing guarantee aligned with the Philippine Data Privacy Act of 2012 (RA 10173).

**Table T5. Security, Access Control, and Privacy Testing**

| Test Case | Action / Input | Expected Behavior | Result | Status |
| --- | --- | --- | --- | :---: |
| Role-Based Route Enforcement | Teacher attempts to open `/users`, `/organizations`, `/plans`, or `/billing` | Router guard and backend DRF permissions deny access (`403` / redirect to `/dashboard`) | Access blocked; user redirected safely to `/dashboard` | ✔ |
| Cross-Tenant Organization Isolation | Org Admin A requests classrooms, sessions, logs, or reports belonging to Org B | Backend queryset scoping returns `404` / empty set; zero cross-tenant leakage | Zero records exposed across organizations | ✔ |
| Login Brute-Force Throttling | Submit 5 consecutive invalid passwords | Account/client temporarily rate-limited for 15 minutes via Redis cache | Rate limit triggered on 5th failed attempt | ✔ |
| Mid-Session Expiry (`401`) | Expire session cookie while user is on a protected page and click an action | `api.js` clears auth state, redirects to `/?expired=1&redirect=...`, shows sign-in alert | Clean redirect with session-expired banner and post-login return | ✔ |
| Edge Station Key Hashing | Register Edge Station and inspect PostgreSQL `EdgeStation` table | Plain-text `sk_station_...` shown once in UI; only SHA-256 `key_hash` stored in DB | Plain-text key never persisted in PostgreSQL | ✔ |
| RAM-Only Video & Opt-In Preview Privacy | Run live session, open Camera Preview, then close modal / switch tab | Raw video never written to disk/DB; preview JPEG expires in Redis (`3s` TTL / `6s` lease) and auto-closes on tab hide | Zero video/photo files saved; preview cleared immediately on tab hide | ✔ |
| Unhandled Backend & UI Error Safety | Trigger simulated `500` API failure and Vue render exception | Backend returns generic error + `X-Request-ID`; `App.vue` shows safe recovery screen | No stack traces leaked; recovery screen allows retry/reload | ✔ |

---

### **2.5.6 Live Session, Slide Synchronization & Safeguard Testing**

Live session testing validated the end-to-end teacher workflow from class selection to slide-synchronized engagement recording, lesson continuation, and accidental-exit protection.

**Table T6. Live Session and Presentation Workflow Testing**

| Session Scenario | Steps / Action | Result | Status |
| --- | --- | --- | :---: |
| Guided Session Setup | Click **View Class** in Today’s Classes with missing presentation | Smoothly scrolls (`0.4s`), highlights missing field, and displays unlock hint beside **Prepare Session** | ✔ |
| PPTX / PDF Upload & Conversion | Upload `.pptx` / `.pdf` (up to 50 MB) via collapsible `+ Upload` panel | LibreOffice + PyMuPDF converts slides, marks `Ready`, and displays inline preview | ✔ |
| Slide-Synchronized Engagement | Advance slides (`←` / `→` keys or buttons) during live session | Creates timestamped `SlideEvent` records linking each 5-second engagement window to the active slide | ✔ |
| Teacher-Proof 3-Second Countdown | Click **Start Session** and attempt accidental `Esc` / single-click cancel | Initial focus stays on **Start Now**; cancelling requires 2-step confirmation | ✔ |
| Accidental Tab-Close / Leave Guard | Attempt to close tab or navigate away while session is prepared or live | Triggers browser `beforeunload` warning and in-app leave confirmation dialog | ✔ |
| Save for Later & Lesson Continuation | End class via **Save for Later**, then resume from **Saved** tab next meeting | Resumes at exact saved slide index and preserves separate analytics/reports per meeting | ✔ |

---

### **2.5.7 Computer Vision Pipeline & Multi-Dataset SVM Testing**

Pipeline testing evaluated the deployed **Multi-Dataset RBF SVM (`svm_c10_gscale_mirror_elev.joblib`)** and multi-camera real-time execution across five real classroom recordings (detailed further in Section 3).

**Table T7. Computer Vision Pipeline and Model Validation Testing**

| Test Area | Evaluation Dataset / Condition | Recorded Result | Status |
| --- | --- | --- | :---: |
| Model Artifact Integrity | Startup SHA-256 check (`pipeline/artifact-manifest.json`) | Verifies all 4 model files before startup; blocks modified/missing artifacts | ✔ |
| Multi-Dataset RBF SVM (5-Fold Grouped CV) | `2,945` rows / `416` independent groups (`1,624` SC + `1,321` DIPSER, zero overlap) | **75.50%** overall accuracy, **80.00%** Macro F1 (**93.30%** on SC), **`~5.0 ms`/face** | ✔ |
| Unseen Real-Student Generalization | `1,020` expert-labeled real DIPSER `Engaged` frames (18 unseen subjects) | Engaged recall rose **15×** from `3.80%` (SC-only) to **56.90%** | ✔ |
| Real Classroom Replay (Session `#66`) | 90-second replay of 32-student classroom (`front-01.mp4`, 9 slides, `30` windows) | **33** peak students, **90.70%** coverage, **74.60%** confidence (`Good` quality), balanced 5-state output | ✔ |
| 60-Minute 3-Camera CUDA Endurance | 3 concurrent looped streams on NVIDIA RTX 4050 (`CUDA 12.6`) | **37,779** frames completed, `0` crashes, stable RAM (`~1.67 GB` peak), `47–52 °C` | ✔ |

---

### **2.5.8 Software Functionality & Automated Regression Testing**

Functionality testing verified every core user objective across System Admin, Org Admin, and Teacher roles, backed by TAGAD’s **195 automated regression tests** (`109` frontend + `86` CV pipeline).

**Table T8. Functionality Test for TAGAD Web Application**

| Objective | Result | Status |
| --- | --- | :---: |
| Able to register organization / user accounts and sign in securely | Passed | ✔ |
| Able to recover and reset forgotten password via secure token | Passed | ✔ |
| Able to manage Organizations and Organization Admins (System Admin) | Passed | ✔ |
| Able to manage Monthly Plans, approve Institutional Invoices, and record payments (System Admin) | Passed | ✔ |
| Able to view usage quotas, pay via Stripe, or request Institutional Invoice (Org Admin) | Passed | ✔ |
| Able to create, edit, sort, filter, archive, and restore Classrooms, Cameras, and Subjects | Passed | ✔ |
| Able to edit Camera IP inline and toggle Camera Active / Disabled status | Passed | ✔ |
| Able to publish Academic Terms, Weekly Timetables, and view Teacher My Schedule | Passed | ✔ |
| Able to register Edge Stations and issue/rotate SHA-256 hashed station keys | Passed | ✔ |
| Able to upload, convert, preview, archive, and reuse PDF/PPTX presentations | Passed | ✔ |
| Able to prepare, preview cameras (`~10 FPS`), start, save for later, and finish Live Sessions | Passed | ✔ |
| Able to view real-time WebSocket engagement updates and camera worker health | Passed | ✔ |
| Able to search, filter, and reuse past sessions in Class History | Passed | ✔ |
| Able to inspect post-session Analytics charts, Key Insights, and Teaching Recommendations | Passed | ✔ |
| Able to generate, inline-preview, download, and delete Polished PDF and Raw CSV Reports | Passed | ✔ |
| Able to filter System Logs by date preset/category and export CSV audit logs | Passed | ✔ |
| Able to update Profile/Organization/Security settings and toggle Light/Dark Mode | Passed | ✔ |

**Table T9. Automated Regression Test Suite Summary**

| Test Suite | Command / Runner | Scope Covered | Result | Status |
| --- | --- | --- | --- | :---: |
| Frontend Automated Suite | `npm test` (`node --test tests/*.test.js`) | Auth/RBAC, Billing, Classes UX, Reports & Logs, Session guide/countdown/leave guard, Global error boundary & `401` redirect, WCAG contrast, zero-gradient rules | **109 / 109 Passed** | ✔ |
| CV Pipeline Automated Suite | `python -m unittest discover -s tests` | SHA-256 artifact check, Geometric tracker confirmation & smoothing, Inference diagnostics, Camera worker recovery, Non-blocking preview, Offline recorder | **86 / 86 Passed** | ✔ |
| Production Build & Preflight | `npm run build` & `.\scripts\tagad.ps1 check` | Vite production bundle, Django checks, PostgreSQL, Redis, CUDA GPU & camera config verification | **Passed (0 errors)** | ✔ |

---

### **2.5.9 Alpha Testing**

Alpha testing was conducted by **Mr. Somerset Elcid R. Siang, DIT**, the research adviser, to assess the overall quality, functionality, reliability, and usability of the TAGAD system. The evaluation followed the Alpha Testing Criteria provided by the College of Computing Education, covering product quality, functional testing, functionality, reliability, usability, efficiency, maintainability, and portability. Based on the completed evaluation form, TAGAD received an overall score of **95%**. The results indicated a strong positive evaluation of the system and guided minor workflow refinements prior to Beta Testing.

*(Insert Figure: Alpha Testing Evaluation Form)*

---

### **2.5.10 Beta Testing**

Beta testing was conducted at the researchers’ partner Senior High School, with **Ma’am Shannel Marie R. Ballen** (Senior High School Program Coordinator) and **three IT professionals** serving as evaluators. This phase assessed TAGAD in an actual educational setting across real-time classroom engagement monitoring, the teacher dashboard, engagement classifications, post-lesson analytics, and report generation.

**Table T10. Beta Testing Summary**

| Evaluation Criteria | Weight | Tester 1 | Tester 2 | Tester 3 | Tester 4 | Average |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Product Quality** | | | | | | |
| a. Reliability | 5% | 5 | 5 | 5 | 5 | 5.0 |
| b. Robustness | 5% | 5 | 4.5 | 4 | 5 | 4.6 |
| c. Efficiency of use | 5% | 5 | 5 | 4 | 5 | 4.8 |
| d. Ease of use | 5% | 5 | 5 | 4 | 5 | 4.8 |
| **Functional Testing** | | | | | | |
| a. Expected results using valid data | 10% | 10 | 9.5 | 8 | 10 | 9.4 |
| b. Appropriate error / warning messages | 10% | 9 | 10 | 9 | 10 | 9.5 |
| **Functionality** | 10% | 10 | 10 | 10 | 10 | 10.0 |
| **Reliability** | 10% | 9 | 9 | 8 | 8 | 8.5 |
| **Usability** | 10% | 10 | 9 | 8 | 10 | 9.3 |
| **Efficiency** | 10% | 9 | 10 | 9 | 10 | 9.5 |
| **Maintainability** | 10% | 9 | 9 | 10 | 9 | 9.3 |
| **Portability** | 10% | 9 | 10 | 9 | 10 | 9.5 |
| **Total (Recorded)** | **100%** | **95** | **95** | **88** | **97** | **93.75** |

Based on the recorded evaluation results across all four testers, TAGAD achieved an overall average score of **93.75%**, confirming that the system is functional, reliable, usable, and well-suited for classroom engagement monitoring.
