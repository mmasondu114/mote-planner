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

- **Page 1 — Task List (`任务列表`)**: Companion Mote banner, `<5s` Quick-Disruption bar, priority/deadline/schedule sorting & filtering, locked-slot protection toggles, and DDL risk indicators.
- **Page 2 — AI Chat (`AI 对话`)**: Multimodal composer (Text + Voice + Image/Clipboard Paste/Drag-Drop), live Mote presence bar, inline `ProposalDiffCard`s with **MACP Compliance Shields**, and 1-click Apply/Dismiss.
- **Auxiliary Modals**:
  - **1–3 Min Fast Setup Wizard** (with live elapsed timer)
  - **Multi-Agent Hub & MACP Parity Benchmark Dialog** (side-by-side Raw vs Constrained score comparison)

| Cute 2D Calendar (Vertical Sun–Sat + Today Timetable) | Settings: 6 Community 2D AI-chans & Layout Prefs |
|---|---|
| ![2D Calendar](docs/screenshots/v2_02_calendar_with_tasks_zh.png) | ![Avatar & Layout Settings](docs/screenshots/v2_04_settings_avatars.png) |

| Horizontal Timetable + Clean Empty Start | AI Chat + 2D AI-chan + MACP Compliance Shield |
|---|---|
| ![Horizontal Timetable](docs/screenshots/v2_03_horizontal_timetable.png) | ![AI Chat MACP](docs/screenshots/v2_06_chat_2d_macp.png) |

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
│   └── ui/                     # Pure PySide6 widgets & QPainter pet renderer (zero WebView)
│       ├── theme.py
│       ├── pet_widget.py
│       ├── task_widgets.py
│       ├── chat_widgets.py
│       ├── onboarding_dialog.py
│       └── agent_drawer.py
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
To rebuild the standalone single-file `.exe` (~37 MB, zero WebView):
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
