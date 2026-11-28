# Mote Planner — Adaptive DDL & Multi-Agent Companion App

> **Pure PySide6 (Qt 6) Native Desktop Application + Local FastAPI Engine + MACP v1.0 Multi-Agent Constraint Framework**
> *(Zero WebView / Zero Electron — 100% native Qt widgets & custom 60fps `QPainter` companion graphics)*

Mote Planner is an interactive scheduling and deadline-management desktop application designed around three core human-centered problems and one systems-engineering challenge:

1. **1–3 Minute Zero-Friction Onboarding (`Scenario 1`)**: New users capture their full deadline list via **Text brain-dump**, **Voice dictation**, or **Photo / Syllabus image upload**, calibrate their focus rhythm in 10 seconds, and launch a time-blocked DDL plan before cold-start friction sets in.
2. **<5-Second Mid-Flight Disruption Rescheduling (`Scenario 2`)**: One-tap quick signals (`Running Late`, `Low Energy`, `Urgent Drop-in`, `Finished Early`, `Push Tomorrow`) or natural-language chat trigger a constraint-preserving replan with transparent **Before → After diff cards** and **1-click atomic Undo**.
3. **Living Companion Pet — Mote (`Scenario 3`)**: Inspired by the tactile ambient minimalism of **ChatGPT Dot** and the expressive warmth of **Muse**, Mote is rendered directly via 60fps Qt `QPainter` graphics with 6 live schedule-reactive moods (`calm`, `focused`, `cheering`, `cozy_tired`, `alert`, `thinking`), natural blinking, cursor-tracking gaze, and interactive bounce feedback.
4. **Multi-AI Agent Interface & Constraint Protocol (`MACP v1.0`)**: Allows users to connect their own AI Agents (**OpenAI-compatible**, **Anthropic-compatible**, **Custom MACP Webhook**, or built-in baseline/adversarial test agents) and enforces a **5-layer deterministic constraint pipeline** (`SCHEMA_REPAIR`, `LOCKED_TASK_GUARD`, `DDL_PRESERVATION`, `NON_DESTRUCTIVE_GUARD`, `CAPACITY_GUARD`) plus a **5-case Parity Benchmark** so heterogeneous agents achieve reliable, comparable efficacy.

---

## Core 2-Page Interface (Native PySide6 Screenshots)

- **Page 1 — 2D Calendar & Dual-Rail Workspace (`日历任务`)**:
  - **Left Rail (10% / 80% / 10%)**: Middle 80% displays the 7 week mini-cells (`Sun → Sat` or `Mon → Sun`); clicking the clean 10% top blank zone smoothly slides to **Previous Week**, and clicking the 10% bottom blank zone slides to **Next Week**.
  - **Giant Center Timetable**: Dot-grid 2D notebook showing `上午` / `下午` / `晚上` time segments (animated vertical ↔ horizontal toggle), blank-slot click to create a task pre-filled with that date & hour, and inline `提前完成` / `推到明天` / `推到后面` at the back of every task card.
  - **Right Rail 1**: Large crisp HiDPI (`224px` on 1K / `248px` on 2K) **ZipZipPipe 2D AI-chan** companion stage supporting BOTH **Full-HD Standard Art (`目前立绘`)** and **Full-HD Q-Chibi (`Q版萌系`)**, with **120 hand-drawn pixel-locked anime facial expression variants** (`neutral`, `blink`, `happy`, `shy`, `sleepy`, `surprised`, `wink` across all 10 characters × both Standard & Chibi), smooth cross-fade transitions, natural periodic blinking, poised vertical breathing (zero cardboard sideways wobbling), a 1-line `开心 / 害羞 / 俏皮 / 犯困 / 惊慌` expression switcher strip, **community-lore persona voice lines**, and prominent **`一键告诉 {品牌}`** buttons (`晚了 45 分钟`, `有点累了`, `紧急插入`) that auto-switch when you connect an Agent.
  - **Right Rail 2**: User-customizable front-layer **ZipZipPipe AI-chan** quick-switch wall (pick which characters appear in Settings), **Upcoming DDL Radar**, and active Agent quick-switcher.
  - **4 Workspace Layout Presets**: Switch freely in Settings between **`经典四栏` (`balanced`)**, **`三栏精简` (`compact`)**, **`AI 娘在左侧` (`companion_left`)**, and **`顶栏周历宽屏` (`focus_wide`)**.
  - **Full Tactile Motion & Selectable Click Particles**: 60fps hover-lift + click squish-rebound (`HoverPressMotion`), **6 click particle styles × 3 intensity levels (`少 / 中 / 多`)** in Settings with instant live preview, and directional slide/fade transitions across every view switch.
- **Page 2 — AI Chat (`AI 对话`)**: Multimodal composer (Text + Voice + Image/Clipboard Paste/Drag-Drop), dynamic `{品牌} 助手` persona synced with the connected Agent, inline `ProposalDiffCard`s with **MACP Compliance Shields**, and 1-click Apply/Dismiss.
- **Unified Normal Task Creation (`新建任务`)**: Merges **Single Task** and **Quick-Add (`文字 / 语音 / 拍照速建`)** inside the same regular task dialog — zero redundant top-bar wizards.
- **Zero-Typing Local Agent Auto-Discovery (`Agent 中心`)**: Automatically detects locally installed **Claude Code**, **Codex**, **ChatGPT Desktop**, **Gemini / agy CLI**, and environment keys (e.g., `DEEPSEEK_API_KEY`) for **1-click Connect** or **1-click App Launch**, with manual API/Webhook configuration neatly collapsed under Advanced.
- **Auxiliary Modals**:
  - **3-Second First-Launch Taste Picker (`QuickWelcomeDialog`)**: Minimal 3-tap starter card (AI-chan + Standard/Chibi + primary focus) — straight into the core calendar.
  - **Settings Dialog** (Standard vs Q-Chibi toggle, all 10 ZipZipPipe AI-chans with front-layer `首页显示` switches, 6 click particle styles + `少 / 中 / 多` intensity, 4 workspace layout presets, custom PNG upload & focus rhythm)

| Hand-Drawn 7-Expression Lineup (10 AI-chans × Std & Chibi) | Main Window — DeepSeek-tan Shy Expression (`害羞`) |
|---|---|
| ![Hand-Drawn Expressions](docs/screenshots/19_expr_showcase_live_v6.png) | ![Main Shy Expression](docs/screenshots/20_main_window_shy_expr_v6.png) |

| Local AI Auto-Discovery (`Claude Code / Codex / ChatGPT / Gemini / DeepSeek`) | Main Window — Gemini-tan Q-Chibi Happy Expression (`开心`) |
|---|---|
| ![Local Agent Auto-Discovery](docs/screenshots/15_agent_auto_discover_v5.png) | ![Main Chibi Happy](docs/screenshots/21_main_window_chibi_happy_v6.png) |

| Settings: Particle Intensity (`少/中/多`) & Layout Presets | AI-chan on Left + Blush Expression + High FX Burst |
|---|---|
| ![Settings v5](docs/screenshots/16_settings_intensity_layout_v5.png) | ![AI-chan Left Blush](docs/screenshots/17_companion_left_blush_v5.png) |

| Compact 3-Column Wide Calendar + Lightbulb Tilt Expression | Minimal 3-Second First-Launch Card |
|---|---|
| ![Compact 3-Col Tilt](docs/screenshots/18_compact_3col_tilt_v5.png) | ![Welcome Clean](docs/screenshots/13_welcome_clean_v5.png) |

---

## Project Structure

```text
MotePlanner/
├── run_mote.py                 # Single-command launcher (starts FastAPI + PySide6 GUI)
├── launch_mote.ps1             # PowerShell 1-click launcher
├── launch_mote.bat             # Windows double-click launcher
├── requirements.txt            # Self-contained Python dependencies
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI REST endpoints
│   │   ├── db.py               # SQLite persistence + versioned Undo snapshots
│   │   ├── schemas.py          # Pydantic v2 contracts
│   │   ├── scheduler.py        # Deterministic DDL & disruption time-block solver
│   │   ├── intake.py           # Bilingual text / voice / image task extraction
│   │   ├── pet_engine.py       # Mote companion mood & affinity state machine
│   │   └── agent_framework/    # MACP v1.0 protocol, adapters, enforcer & benchmark
│   └── tests/
│       └── test_api.py         # End-to-end backend & MACP conformance tests
├── desktop/
│   ├── main_window.py          # PySide6 main controller & 2-page shell
│   ├── api_client.py           # Non-blocking QThread + httpx API workers
│   ├── voice_helper.py         # Native Windows voice dictation + offline fallback
│   └── ui/                     # Pure PySide6 widgets, 60fps motion & QPainter AI-chan (zero WebView)
│       ├── theme.py
│       ├── animations.py       # HoverPressMotion, ClickSparkleOverlay, slide transitions
│       ├── pet_widget.py       # 10 ZipZipPipe 2D AI-chans + detect_agent_persona()
│       ├── task_widgets.py     # Week calendar, center timetable, dual right rails
│       ├── chat_widgets.py     # Multimodal chat & MACP compliance diff cards
│       ├── settings_dialog.py  # 10 AI-chans selector, custom PNG & calendar layout prefs
│       ├── onboarding_dialog.py
│       └── agent_drawer.py     # 10-brand quick presets + MACP parity benchmark
└── docs/
    ├── API_CONTRACT.md         # Shared REST & JSON schema specification
    ├── UI_COMPONENT_SPEC.md    # Pure PySide6 widget architecture specification
    ├── AGENT_PROTOCOL.md       # Deep-dive into MACP v1.0 5-layer constraint framework
    └── WEEKLY_LOG.md           # Weekly design & engineering progress journal
```

---

## Quick Start (Windows)

### Option A: Standalone Windows Executable (No Python Setup Needed)
Run the prebuilt standalone `.exe` (after building via `build_exe.ps1`):
```powershell
.\dist\MotePlanner.exe
```
To rebuild the standalone single-file `.exe` (~40 MB, zero WebView):
```powershell
cd C:\Users\mmaso\MotePlanner
.\build_exe.ps1
```
*(In frozen `.exe` mode, SQLite data persists automatically at `%LOCALAPPDATA%\MotePlanner\mote_planner.db`.)*

### Option B: Run From Source

```powershell
cd C:\Users\mmaso\MotePlanner
.\launch_mote.ps1
```

Or run manually using the bundled `.venv`:

```powershell
.\.venv\Scripts\python.exe run_mote.py
```

### Run Automated Backend & MACP Conformance Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```

---

## Documentation & Portfolio Artifacts

- **Weekly Progress Journal**: [`docs/WEEKLY_LOG.md`](./docs/WEEKLY_LOG.md)
- **Multi-Agent Constraint Protocol (MACP v1.0)**: [`docs/AGENT_PROTOCOL.md`](./docs/AGENT_PROTOCOL.md)
- **API & Data Contract**: [`docs/API_CONTRACT.md`](./docs/API_CONTRACT.md)
- **Pure PySide6 UI Component Spec**: [`docs/UI_COMPONENT_SPEC.md`](./docs/UI_COMPONENT_SPEC.md)
