<div align="center">
  <h1>🎬 AI Content Studio — Pro v3.0 (Cinema Obsidian)</h1>
  <p><strong>Autonomous, Local-First AI Video, Podcast, Viral Clipper &amp; Content Intelligence Studio</strong></p>

  [![YouTube](https://img.shields.io/badge/Subscribe_on-YouTube-FF0000?style=for-the-badge&logo=youtube)](https://www.youtube.com/@naqashai)
  [![Buy Me A Coffee](https://img.shields.io/badge/Buy_Me_A_Coffee-FFDD00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/naqash)
  [![Patreon](https://img.shields.io/badge/Support_on-Patreon-f96854?style=for-the-badge&logo=patreon)](https://www.patreon.com/c/naqashafzal)
  [![Instagram](https://img.shields.io/badge/Follow_on-Instagram-E4405F?style=for-the-badge&logo=instagram)](https://www.instagram.com/naqashafzal/)
  ![Version](https://img.shields.io/badge/Version-3.0_Pro-66fcf1?style=for-the-badge)
  ![License](https://img.shields.io/badge/License-MIT-blue?style=for-the-badge)
</div>

---

**AI Content Studio Pro v3.0** is an end-to-end autonomous media production platform that takes you from **live web-grounded trend discovery** to **fact-checked storyboards, cinema-rendered videos, viral vertical shorts, CTR thumbnails, 1-to-10 omnichannel content packs, and closed-loop analytics learning**—designed to run **mostly locally and virtually free**, while routing cloud APIs sparingly under a strict USD budget cap.

If you love this project and want to support ongoing development, consider **[Buying Me a Coffee](https://buymeacoffee.com/naqash)**, supporting on **[Patreon](https://www.patreon.com/c/naqashafzal)**, or following on **[Instagram](https://www.instagram.com/naqashafzal/)** and **[YouTube](https://www.youtube.com/@naqashai)**.

---

## 📸 Studio Showcase (Cinema Obsidian Pro UI)

<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="AI Content Studio Pro v3.0 Dashboard" width="100%" />
  <br />
  <em>Main Command Center — Live telemetry, quick production launchpad, and recent projects preview</em>
</p>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/intelligence-hub.png" alt="AI Intelligence Hub v3" width="100%" />
      <br /><strong>🧠 AI Intelligence Hub v3</strong><br />
      <sub>Live grounded trends, cited research ledger, thumbnail lab, 1-to-10 omnichannel &amp; Channel Brain</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/director.png" alt="Autonomous AI Director & Storyboard" width="100%" />
      <br /><strong>🎬 Autonomous AI Director &amp; Storyboard</strong><br />
      <sub>Supervisory multi-agent research, scene-by-scene storyboarding &amp; QA self-healing loop</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/videofx.png" alt="VideoFX Flow Cinema Viewport" width="100%" />
      <br /><strong>🎥 VideoFX Flow</strong><br />
      <sub>Cinema Viewport with viewfinder reticles, 1-click prompt presets &amp; live browser streaming</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/clipper.png" alt="Magic AI Clipper 3.0" width="100%" />
      <br /><strong>✂️ Magic AI Clipper 3.0</strong><br />
      <sub>Multimodal audio-peak + scene-cut fusion for viral 9:16 shorts &amp; AI Timeline Co-Editor</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/quick-creator.png" alt="Quick Creator Studio" width="100%" />
      <br /><strong>⚡ Quick Creator</strong><br />
      <sub>1-click content presets, voice &amp; aspect controls, and live WebSocket Studio Monitor</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/brand-studio.png" alt="Brand Kit & Style Studio" width="100%" />
      <br /><strong>🎨 Brand Kit &amp; Style Studio</strong><br />
      <sub>Clone pacing &amp; shot rhythms from reference creator videos via OpenCV + Brand Kits</sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/screenshots/settings.png" alt="Settings & FrugalGPT Credit Guard" width="75%" />
      <br /><strong>💸 Settings, APIs &amp; Local-First Credit Guard</strong><br />
      <sub>Configure Ollama Local-First Cascade, 24h SQLite Response Cache &amp; hard USD API Budget Cap</sub>
    </td>
  </tr>
</table>

---

## 🧠 How the Entire App Works (Architecture & Flow)

AI Content Studio runs as a **2-tier local full-stack engine**: a responsive **Next.js 16 (Cinema Obsidian Pro)** web studio on `:3000` talking over REST + WebSockets to a **FastAPI + SQLite** production backend on `:8008`.

```mermaid
flowchart TD
    UI["Next.js 16 Web Studio (:3000)\n12 Responsive Workspaces + Live WebSockets"]
    API["FastAPI Backend (:8008)\nAuth Middleware + 14 Routers + Durable Queue"]

    UI <-->|"REST + WS /api/*"| API

    subgraph Brain["v3.0 Autonomous AI Brain"]
        GW["ModelGateway v3\nFrugalGPT Local-First Cascade\nSQLite Cache + USD Budget Cap"]
        WG["Live Web Grounding\nGoogle News RSS • Wikipedia • HN"]
        AG["Multi-Agent Team\nTrend • Research • Director • QA • Packaging • Channel Brain"]
        MCP["MCP Tool Gateway\n7 Permission-Gated Studio Tools"]
    end

    subgraph Media["Hardware-Accelerated Media Engine"]
        AUD["Local Audio Engine\nEdge-TTS / Offline SAPI + faster-whisper"]
        REN["Cinema Renderer & Clipper\nGPU FFmpeg (NVENC/QSV/VideoToolbox)\nKen Burns Framing • EBU R128 -14 LUFS"]
        TL["Nonlinear Timeline Co-Editor\nTranscript Ripple Cuts + LLM Ops + Undo"]
    end

    subgraph Store["Local Persistent Storage"]
        DB["SQLite (app.db + llm_cache.db)\nJobs • Checkpoints • Memory • Analytics • OAuth"]
        WS["Workspace Media\nVideos • Storyboards • Captions • Exports"]
    end

    API --> Brain
    API --> Media
    Brain --> Store
    Media --> Store
```

### End-to-End Lifecycle of a Production Job
1. **Discover & Ground:** `TrendDiscoveryAgent` and `ResearchAgent` fetch real-time signals and citations from Google News RSS, HackerNews, and Wikipedia (`server/core/web_grounding.py`)—no API key required.
2. **Channel Brain Injection:** `LearningAgent` pulls winning CTR/retention patterns from your past `AnalyticsSnapshot` records and injects them into `CreativeDirectorAgent`.
3. **Plan & Self-Heal:** `CreativeDirectorAgent` writes a scene-by-scene storyboard (`narration`, `visual_description`, `camera_framing`, `broll_query`, `music_cue`, `sfx_cue`). `QualityAssuranceAgent` scores it (0–100); if under 80, the orchestrator automatically critiques and rewrites weak scenes while preserving any locked scenes.
4. **FrugalGPT Model Routing:** Every LLM call passes through `ModelGateway v3` (`server/core/model_gateway.py`), which checks the 24h **SQLite Response Cache** first (`$0.00`), compresses prompts, tries free local **Ollama** first when `LOCAL_FIRST_MODE` is enabled, and enforces your hard `API_BUDGET_CAP_USD`.
5. **Cinema Rendering & Audio Mastering:** `orchestrator.py` synthesizes narration (Free Neural `edge-tts` / Offline SAPI / Gemini / WaveSpeed), sources AI keyframes or Pixabay B-roll, applies Ken Burns camera motion matched to `camera_framing`, normalizes audio to EBU R128 `-14 LUFS`, and encodes with auto-detected GPU acceleration (`h264_nvenc`, `h264_videotoolbox`, `h264_qsv`, `h264_amf`, or `libx264`).
6. **Package, Repurpose & Publish:** `PackagingAgent` generates A/B CTR titles, thumbnail concepts, YouTube chapters, 3s Shorts hooks, X threads, LinkedIn posts, and newsletters—ready for OAuth upload or export in **Publish & Distribution**.

---

## 🌟 Key Features (v3.0 Pro Suite)

### 🧠 1. AI Intelligence Hub v3 (`/studio/agent`)
* **Live Grounded Trends & Cited Research:** Scans live breakout topics and builds a verified `ResearchLedger` with clickable source URLs.
* **Thumbnail & Packaging Lab:** Generates CTR-ranked A/B titles, thumbnail concepts with visual prompts & 2–3 word mobile overlays, SEO tags, and pinned comment hooks.
* **1-to-10 Omnichannel Factory:** Turns one video script into YouTube chapters, 3-second vertical Short hooks, an X/Twitter thread, a LinkedIn authority post, a newsletter digest, and an Instagram caption.
* **Closed-Loop Channel Performance Brain:** Record real video views, CTR, and retention snapshots so the studio learns what works for *your* channel and applies those rules to future scripts.
* **Live Telemetry & MCP Explorer:** Inspect active AI providers, GPU encoder status, SQLite cache hits, token/USD cost breakdown, and 7 permission-gated MCP tools (`web_researcher`, `trend_scanner`, `broll_finder`, `loudness_normalizer`, `packaging_lab`, `channel_brain_analyzer`, and approval-gated `social_publish_dispatcher`).

### 💸 2. FrugalGPT Local-First Engine & API Credit Guard (`/settings`)
* **Local-First Cascade (`LOCAL_FIRST_MODE`):** Routes text & agent tasks to free local **Ollama** (`Qwen 2.5`, `Llama 3.3`, `DeepSeek-R1`, etc.) first and escalates to cloud APIs only on failure or multimodal vision tasks.
* **Persistent SQLite Response Cache:** Hashes prompts into `llm_cache.db` so repeated topics, retries, and re-renders cost **`$0.00` and `0ms`**.
* **Hard API Budget Cap (`API_BUDGET_CAP_USD`):** Set a strict USD limit (e.g. `$0.50`); once hit, paid cloud calls are automatically blocked and routed exclusively to free local models.
* **Zero-Cost Neural Audio (`server/core/local_audio.py`):** Built-in free neural TTS via `edge-tts` (including auto-detected Urdu `ur-PK-AsadNeural` & English) + offline Windows SAPI fallback + `faster-whisper` / `openai-whisper` local transcription.

### 🎬 3. Autonomous AI Director & Visual Storyboard (`/director`)
* **Supervisory Multi-Agent Team:** Coordinates research, storyboarding, QA self-healing loops, scene locking, and selective single-scene regeneration.
* **Semantic Raw Footage Auto-Editor:** Removes dead air via waveform silence detection and uses LLM **Semantic Beat Detection** (`director_engine.py`) to place retention-driven punch-ins and SFX on real reveals, stats, and pivots.

### ✂️ 4. Magic AI Clipper 3.0 & Nonlinear Timeline Co-Editor (`/clipper`)
* **Multimodal Hotspot Fusion:** Combines word-level transcripts with audio RMS energy peaks and OpenCV HSV scene-cut histograms to score and extract viral vertical shorts (`9:16`).
* **Active Speaker Tracking & B-Roll Injection:** Face tracking with cut hysteresis, contextual stock B-roll, and dynamic karaoke captions.
* **AI Timeline Co-Editor:** Playable video preview, transcript ripple-deletion, 1-click **Undo**, and natural-language LLM editing (`"Speed up to 1.15x and duck music to 8%"`) compiled into typed reversible operations.

### 🎥 5. Complete Production & Utility Workspaces
* **Dashboard (`/`)**: Live KPI telemetry, quick launchpad, formatted recent projects with instant video preview modal.
* **Quick Creator (`/studio`)**: 1-click presets (`Tech News Short`, `Scary Story`, `Motivation`, `Historical Deep Dive`, `Product Promo`) with real-time WebSocket progress logs.
* **VideoFX Flow (`/videofx`)**: Cinema Viewport monitor with viewfinder reticles, 1-click cinematic prompt presets, and live browser automation streaming.
* **Movie & Story Explainer (`/explainer`)**: Script, cut, and narrate multi-minute explainers from local movie files or YouTube URLs.
* **Auto-Pilot Campaigns (`/campaigns`)**: Schedule 24/7 hands-free background generation bots.
* **Brand Kit & Style Studio (`/brand`)**: Clone pacing & shot rhythms from reference creator videos via OpenCV + configure watermarks and typography.
* **Project History (`/history`), Media Utilities (`/tools`), Publish & SEO (`/publish`)**: Full archive with job recovery/retry, standalone Auto-Captioner, Aspect Ratio Converter, TTS generator, and OAuth YouTube publishing.

### 🎨 6. Cinema Obsidian Pro UI (100% Responsive)
* Built with **Plus Jakarta Sans** + **JetBrains Mono**, true obsidian surfaces (`#07080c`), framed cinema viewports, and a mobile-first slide-over drawer verified with zero horizontal overflow across Mobile (`390px`), Tablet (`768px`), Laptop (`1024px`), and Desktop (`1440px+`).

---

## 🛠️ Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js 16 (React + Turbopack), Tailwind CSS v4, Lucide React, Plus Jakarta Sans & JetBrains Mono, WebSockets |
| **Backend API** | FastAPI (Python 3.10–3.12), Uvicorn, SQLAlchemy + SQLite (`app.db` & `llm_cache.db`), Token & OAuth CSRF security |
| **AI & Agents** | Multi-Model Gateway v3 (Ollama Local, Google Gemini + Search Grounding & Vision, Anthropic Claude, OpenAI, OpenRouter, WaveSpeed) |
| **Media & CV** | FFmpeg (auto GPU `NVENC`/`QSV`/`AMF`/`VideoToolbox` + EBU R128 `loudnorm`), OpenCV (`cv2`), `yt-dlp`, `pysubs2`, `edge-tts`, `faster-whisper` / `openai-whisper`, Pillow |

---

## 🚀 Getting Started

### Prerequisites
1. **Python 3.10+** (Python 3.12 recommended — add to PATH)
2. **Node.js 20+** & npm
3. **FFmpeg** installed and on your system PATH:
   * *Windows:* `winget install Gyan.FFmpeg`
   * *macOS:* `brew install ffmpeg`
   * *Ubuntu/Debian:* `sudo apt update && sudo apt install -y ffmpeg`
4. **AI Model (Choose Free Local or Cloud):**
   * *Free Local (Recommended):* Install [Ollama](https://ollama.com), run `ollama pull qwen2.5:7b`, and enable **Local-First Cascade** in **Settings & APIs**.
   * *Cloud (Optional):* Add a **Gemini**, **OpenRouter**, **Anthropic**, or **WaveSpeed** API key in **Settings & APIs**, and optionally set an **API Budget Cap ($ USD)**.

### Installation
```bash
git clone https://github.com/naqashafzal/AI-Content-Studio.git
cd AI-Content-Studio

# 1. Setup Python Backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
pip install edge-tts

# 2. Setup Next.js Frontend
cd web
npm ci
cd ..
```

### Running the Application

#### ⚡ 1-Click Launch (Windows)
```cmd
start.bat
```
Automatically checks Python, Node.js, and FFmpeg, launches the FastAPI backend (`http://localhost:8008`) and Next.js studio (`http://localhost:3000`), and opens your browser.

#### 🛠️ Manual Launch (All Platforms)
```bash
# Terminal 1 — Backend API (:8008)
python server/main.py

# Terminal 2 — Frontend Studio (:3000)
cd web
npm run dev
```
Open **`http://localhost:3000`** in your browser (Swagger API docs available at **`http://localhost:8008/docs`**).

---

## 🧪 Testing & Verification

```bash
# Backend unit & v3 intelligence tests
python -m pytest tests/test_v3_intelligence.py tests/test_orchestrator_and_agents.py tests/test_clip_intelligence.py tests/test_job_queue.py tests/test_security_and_config.py -q

# Frontend TypeScript verification
cd web && npx tsc --noEmit
```

See [DEPLOYMENT.md](DEPLOYMENT.md) for production HTTPS proxy, authentication token setup, persistent storage, and release hardening.

---

## ⚠️ Troubleshooting

* **Want $0 API cost?** Install Ollama, pull `qwen2.5:7b` or `llama3`, go to **Settings & APIs**, enable **Local-First Cascade** + **SQLite Response Cache**, and set **API Budget Cap** to `0.00` (or `0.25` for occasional cloud polish).
* **Clipper audio out of sync:** The pipeline forces `-c:a aac` during FFmpeg extraction to prevent PTS drift.
* **Secret keys showing as `sk-***`:** Intentional security masking—updating other settings preserves your saved keys safely without overwriting them.
* **FFmpeg errors:** Confirm `ffmpeg -version` runs in your terminal and is on your system PATH.

---

## 🤝 Support & Connect

* ☕ **Buy Me a Coffee:** [buymeacoffee.com/naqash](https://buymeacoffee.com/naqash)
* 💖 **Patreon:** [patreon.com/c/naqashafzal](https://www.patreon.com/c/naqashafzal)
* 📸 **Instagram:** [@naqashafzal](https://www.instagram.com/naqashafzal/)
* 📺 **YouTube:** [@naqashai](https://www.youtube.com/@naqashai)

## 📄 License

Licensed under the **MIT License**.
