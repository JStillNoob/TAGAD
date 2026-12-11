# TAGAD Hardware & System Requirements

This document specifies the **minimum** and **recommended** hardware, software, and network requirements for deploying **TAGAD** across two roles:

1. **Teacher / Administrator Client Laptop** — accesses TAGAD purely through a modern web browser (no Python, GPU, or camera connection required).
2. **Classroom Edge AI Pipeline Laptop / Server** — runs the local Computer Vision pipeline (`YOLOv11n` + `MediaPipe Face Landmarker` + `Multi-Dataset RBF SVM` + `DIPSER Temporal Attention SVM`) in RAM for 1 to 3 live RTSP cameras (and optionally hosts the local Django/PostgreSQL/Redis stack).

> All pipeline resource figures below are grounded in TAGAD’s recorded 60-minute three-camera stability benchmark ([PIPELINE_BENCHMARK_REPORT.md](PIPELINE_BENCHMARK_REPORT.md): ~1.67 GB peak process RSS, ~422–656 MiB GPU VRAM, 47–52 °C on an NVIDIA RTX 4050 Laptop GPU).

---

## 1. Teacher / Administrator Client Laptop (Browser Only)

Because all AI video processing runs on the Edge AI workstation (and slide conversion/analytics run on the backend server), the teacher’s laptop only renders the Vue 3 web interface, WebSocket updates, and slide projector output.

| Component | Minimum Specification | Recommended Specification | Notes |
| --- | --- | --- | --- |
| **Processor (CPU)** | Dual-core 2.0 GHz (Intel Core i3 / AMD Ryzen 3 / Apple M1 or equivalent) | Quad-core (Intel Core i5 / AMD Ryzen 5 / Apple M1+) | Smooth rendering of Chart.js analytics and PDF previews |
| **Memory (RAM)** | **4 GB** | **8 GB or higher** | Comfortable multitasking with browser + teaching materials |
| **Storage** | 2 GB free disk space | 10 GB free SSD space | For temporary browser cache and downloaded PDF/CSV reports |
| **Graphics (GPU)** | Integrated graphics (Intel UHD / AMD Radeon / Apple GPU) | Integrated graphics with HDMI / USB-C display output | Dedicated GPU is **not** required |
| **Display** | 1366 × 768 resolution | 1920 × 1080 (Full HD) + external projector/HDMI support | Responsive UI supports desktop, tablet, and projector fullscreen mode |
| **Operating System** | Windows 10/11, macOS 12+, Linux, or ChromeOS | Windows 11 (64-bit) or macOS 13+ | Cross-platform browser-based client |
| **Web Browser** | Chrome 110+, Microsoft Edge 110+, Firefox 115+, or Safari 16+ | Latest Google Chrome or Microsoft Edge | Requires JavaScript, Cookies (`sessionid`/`csrftoken`), and WebSockets (`ws://`/`wss://`) |
| **Network** | 5 Mbps Wi-Fi or Ethernet | 10+ Mbps stable Wi-Fi or Ethernet | Only transmits lightweight JSON, slides, and opt-in 640px preview JPEGs |

---

## 2. Classroom Edge AI Pipeline Laptop / Server

This machine connects to the classroom IP cameras over local LAN/RTSP, processes frames strictly in volatile RAM, and sends anonymous 5-second engagement counts to the TAGAD backend.

### A. Single-Camera or CPU-Only Edge Workstation vs. 3-Camera GPU Workstation (Recommended)

| Component | Minimum (1 Camera / Light Pilot, CPU-Only) | Recommended (3 Live Cameras at `3.0 Hz` + Smooth `10 FPS` Preview) | High-Capacity / All-in-One Host (3 Cameras + Local Backend + DB + Redis + Cloudflare Tunnel) |
| --- | --- | --- | --- |
| **Processor (CPU)** | Intel Core i5 (10th Gen+) or AMD Ryzen 5 (4 cores / 8 threads) | Intel Core i5-12450H / Ryzen 5 5600H+ (6–8 cores) | Intel Core i5-12450H / Core i7 / Ryzen 7 (8+ cores) |
| **Graphics (GPU)** | Integrated GPU *(CPU-only mode; keep `analysis_hz` at `2.0–2.5 Hz` for 1 camera)* | **NVIDIA CUDA GPU with ≥ 4 GB VRAM** (e.g., GTX 1650 / RTX 3050 / RTX 4050) | **NVIDIA CUDA GPU with ≥ 6 GB VRAM** (e.g., RTX 4050 / RTX 4060 Laptop GPU) |
| **Memory (RAM)** | **8 GB** | **16 GB** | **16 GB – 32 GB** |
| **Storage** | 256 GB SSD (≥ 15 GB free) | 512 GB NVMe SSD (≥ 30 GB free) | 512 GB – 1 TB NVMe SSD |
| **Operating System** | Windows 10/11 (64-bit) or Ubuntu 22.04/24.04 LTS | Windows 11 (64-bit) or Ubuntu 24.04 LTS | Windows 11 (64-bit) or Ubuntu 24.04 LTS |
| **Python / CUDA Runtime** | Python 3.11+ (`pipeline/.venv`) | Python 3.11+ + PyTorch with CUDA 12.x | Python 3.11+ + PyTorch CUDA 12.x + PostgreSQL 16 + Redis 7 + Node.js 20+ + LibreOffice |
| **Network Interface** | 100 Mbps Ethernet or 5 GHz Wi-Fi | **Gigabit Ethernet** to camera router (+ Wi-Fi/WAN uplink if connecting to cloud host) | **Gigabit Ethernet** to camera router + stable WAN uplink for Cloudflare Tunnel |
| **Power & Cooling** | Plugged into AC power | Plugged into AC power (Performance power profile, unobstructed vents) | Plugged into AC power with cooling pad recommended for back-to-back classes |

> **Why a CUDA GPU is strongly recommended for 3 cameras:**
> In TAGAD’s benchmark ([PIPELINE_BENCHMARK_REPORT.md](PIPELINE_BENCHMARK_REPORT.md)), running 3 concurrent camera streams on CPU-only saturated the processor at **842.9% CPU utilization** (`~360 ms/frame`), whereas moving YOLOv11 inference to an **NVIDIA RTX 4050 Laptop GPU** dropped CPU usage to **121.2%** (`~275–282 ms/frame` at `3.5 Hz/camera` across 37,779 continuous frames over 60 minutes) while using only **~422–656 MiB VRAM** at **47–52 °C**.

---

## 3. Classroom IP Cameras & Local Network Requirements

| Component | Minimum Specification | Recommended Specification | Notes |
| --- | --- | --- | --- |
| **Camera Type** | 1 × RTSP-capable IP camera (`H.264`, TCP port `554`) | **3 × RTSP IP cameras** (`front`, `left`, `right`, e.g., TP-Link Tapo C200/C210/C310) | Static/DHCP-reserved local LAN IPs (e.g., `192.168.0.60–.62`) |
| **Stream Resolution & FPS** | 720p @ 10 FPS | **1080p (`1920 × 1080`) @ 15 FPS** | Clear facial landmarks for MediaPipe without wasting H.264 decode bandwidth |
| **Mounting Height & Angle** | Stable fixed mount or tripod | **4.5 – 5.5 ft** (near seated eye level, slight downward tilt) | Avoid steep 7–9 ft mounts, which foreshorten eyelids and increase `Drowsy` false positives |
| **Local Router** | Dual-band Wi-Fi / 100 Mbps LAN router | Dual-band Wi-Fi 5/6 router with Gigabit LAN ports | 3 × 1080p @ 15 FPS uses ~6–10 Mbps total local LAN bandwidth |

---

## 4. Optional Cloud Web Server (If Hosting Frontend + Backend Separately)

If the web application is hosted separately on a cloud VPS (using `docker-compose.prod.yml` + `deploy/Caddyfile`) while the Edge AI laptop runs in `-EdgeOnly` mode:

| Component | Minimum Specification | Recommended Specification | Notes |
| --- | --- | --- | --- |
| **CPU** | 2 vCPU (x86_64) | 2–4 vCPU (Singapore region for PH latency) | No cloud GPU required — AI stays on the classroom edge laptop |
| **RAM** | **2 GB** | **4 GB** | Covers PostgreSQL 16, Redis 7, Django/Daphne, Caddy, and LibreOffice PPTX conversion |
| **Storage** | 25 GB SSD | 50 GB SSD | Stores uploaded slide decks, generated PDF/CSV reports, and PostgreSQL data |
| **OS & Runtime** | Ubuntu 22.04/24.04 LTS + Docker Engine & Compose | Ubuntu 24.04 LTS + Docker Compose v2 | Automatic HTTPS/WSS via Caddy |
