# Mote Planner — Weekly Design & Development Log

> Portfolio engineering journal documenting user research, interaction design, architecture decisions, and weekly development milestones for **Mote Planner** (Native PySide6 Adaptive DDL & Multi-Agent Companion App).

---

## Week 1 (2026-11-08 – 2026-11-15) — Problem Framing & Interaction Blueprint

### Core User Pain Points Identified
1. **Cold-Start Friction (First-Time Use):** Most deadline planners fail in the first 3 minutes because creating tasks manually requires filling 6+ form fields per item. Users abandon planning before their schedule even exists.
2. **Brittle Plans Under Real-Life Disruption:** Students and knowledge workers constantly face schedule drift (assignments take longer than expected, sudden urgent tasks arrive, energy drops after intense focus). Re-dragging 8 calendar blocks manually takes too much effort, so the calendar becomes stale.
3. **Emotional Coldness:** Standard to-do checklists trigger guilt (red overdue counters) without empathy or adaptive pacing.
4. **Fragmented AI Agent Quality:** Users increasingly bring their own AI Agents (GPT, Claude, DeepSeek, local Ollama, or custom workflows), yet different models exhibit wildly inconsistent reliability when mutating structured schedules.

### Design Decisions (Class Discussion & Spec Freeze)
- **Focused 2-Page Core Information Architecture:**
  - **Page 1 — Task List (`任务列表`)**: Scannable priority/deadline/schedule view + top companion banner + `<5s` Quick-Disruption action bar.
  - **Page 2 — AI Chat (`AI 对话`)**: Unified multimodal workspace (Text, Voice dictation, Photo/Syllabus capture) for both 1–3 minute onboarding and rapid mid-flight replanning, featuring inline Before→After `ProposalDiffCard`s.
- **Companion Pet (`Mote`)**: Inspired by the tactile ambient calm of **ChatGPT Dot** and the expressive warmth of **Muse**. Designed as a 6-mood reactive presence (`calm`, `focused`, `cheering`, `cozy_tired`, `alert`, `thinking`) directly coupled to real schedule health rather than decorative stickers.
- **Native Desktop Execution**: Committed to **pure PySide6 (Qt 6)** with custom `QPainter` rendering—explicitly avoiding WebView/Electron wrappers to ensure crisp native responsiveness, lightweight local packaging, and full custom animation control.

---

## Week 2 (2026-11-16 – 2026-11-22) — Architecture & Multi-Agent Constraint Protocol (MACP v1.0)

### System Architecture
- Decoupled the application into two clean tiers inside a single self-contained project folder:
  - **Embedded Local FastAPI + SQLite Engine (`backend/`)**: Owns persistent state, deterministic time-block scheduling, multimodal intake parsing, pet telemetry, transactional undo snapshots, and the Multi-AI Agent Constraint runtime.
  - **Pure Native PySide6 Client (`desktop/`)**: Launches the embedded FastAPI backend automatically on a background daemon thread (`127.0.0.1:8765`), communicates asynchronously via `QThread` + `httpx` workers, and renders all UI natively in Qt6.
- Defined a single shared contract in [`docs/API_CONTRACT.md`](./API_CONTRACT.md) and pure Qt component APIs in [`docs/UI_COMPONENT_SPEC.md`](./UI_COMPONENT_SPEC.md).

### Multi-Agent Constraint Framework (`MACP v1.0`)
Designed a 5-layer protocol ([`docs/AGENT_PROTOCOL.md`](./AGENT_PROTOCOL.md)) so heterogeneous user-connected agents achieve near-identical reliability:
1. Canonical Context Envelope (`AgentContextSnapshot`)
2. Strict Typed Action DSL (`AgentActionPlan`)
3. Deterministic `ConstraintEnforcer` (`SCHEMA_REPAIR`, `LOCKED_TASK_GUARD`, `DDL_PRESERVATION`, `NON_DESTRUCTIVE_GUARD`, `CAPACITY_GUARD`) + Repair/Fallback loop
4. Staged Proposal Diff Cards with 1-Click Apply & Atomic Undo Snapshots
5. Automated 5-Case Parity Benchmark (`Raw` vs `MACP-Constrained` score comparison)

---

## Week 3 (2026-11-23 – 2026-11-28) — Full MVP Implementation & End-to-End Verification

### Multi-Model Collaborative Engineering Workflow
To maximize engineering quality across distinct domains, development followed a clear role split:
- **Backend & Constraint Runtime (`backend/`)** — Implemented with **GPT 6.2 Astra (High)**: FastAPI routes, SQLite persistence + undo snapshots, deterministic DDL scheduler, bilingual text/voice/image intake, Mote pet mood engine, MACP v1.0 adapters (`builtin_reference`, `mock_noisy_agent`, `openai_compatible`, `anthropic_compatible`, `webhook_macp`), 5-case benchmark, and full `pytest` suite.
- **Native PySide6 UI & Custom Pet Renderer (`desktop/ui/`)** — Designed and built with **Claude Opus 5.5 (High)**: Alabaster & jade-teal QSS design system, 60fps `QPainter` Mote companion orb with blinking cursor-tracking eyes and 6 mood animations, Task List cards, Quick-Disruption bar, AI Chat multimodal composer, 3-step 1–3 min Onboarding wizard with live elapsed timer, and Multi-Agent Hub / Parity Benchmark dialog.
- **Architecture, Frontend Integration, Backend Verification & QA** — Led by **Gemini 4 Neon (XHigh)**: Contract design, async `QThread` API client, native Windows voice capture helper, full `MainWindow` state wiring, bilingual (`中文 / EN`) switching, automated backend & live GUI verification, and private GitHub repository setup.

### Verification Summary (2026-11-28)
- **Backend Automated Test Suite (`pytest backend/tests`)**: **43 / 43 passed (0 failures)** across `test_api.py`, `test_framework.py`, `test_intake_pet.py`, and `test_scheduler.py` — covering all 30 REST endpoints, bilingual text/voice/image intake, all 5 rapid disruption signals, transactional Undo snapshots, persistent pet affinity/streak telemetry, external adapter wire formats, and MACP v1.0 guardrails.
- **Pure PySide6 Native GUI Verification (Windows Qt 6.8.1)**:
  - Static scan verified **0 WebView / WebEngine imports** across the entire repository.
  - Live embedded FastAPI + native `MoteMainWindow` integration test passed **11 / 11 end-to-end checks** (bootstrap, pet pat & mood transition, ZH/EN runtime switching, noisy-agent MACP compliance shield catching 6 violations & repairing malformed JSON, proposal apply + exact 1-click Undo rollback, urgent drop-in remapping, PNG image intake with embedded text, 3-step onboarding extraction, and 5-case parity benchmark).
  - Visual inspection of rendered Windows screenshots ([`docs/screenshots/`](./screenshots/)) caught and fixed 3 layout polish issues (header icon names, long diff row wrapping inside `ProposalDiffCard`, and right-edge score spacing in `AgentHubDialog`).
- **MACP v1.0 Cross-Agent Parity Benchmark (Live Result)**:
  - `Mote Reference Planner`: Raw `100` → Constrained `100`
  - `Unconstrained Noisy Agent (Demo)`: Raw `30` → MACP Constrained `100` (**`+70` parity gain**, 5/5 benchmark cases passing under strict guardrails).

- **Standalone Windows Executable (`MotePlanner.exe`)**:
  - Packaged via PyInstaller (`MotePlanner.spec` + `build_exe.ps1`) into a single **37.41 MB** `--onefile --windowed` executable (`dist\MotePlanner.exe`) with custom multi-resolution Mote orb icon (`assets/mote.ico`) and zero QtWebEngine/Quick/3D bloat.
  - Verified live launch of `dist\MotePlanner.exe`: native Windows GUI window created, embedded FastAPI `/api/health` & `/api/bootstrap` online, 5-case MACP benchmark `30 -> 100 (+70)`, and SQLite persistence confirmed across full close & restart (`%LOCALAPPDATA%\MotePlanner\mote_planner.db`).

### v2 Aesthetic & Interaction Overhaul (2026-11-28 Evening)
- **Eliminated Generic AI-App Aesthetics**: Replaced the corporate mint-gray look and glowing orb with a warm-cream 2D Japanese stationery visual language (`#FFFBF4` dot-grid paper, crisp `#2D2638` ink borders, hard 2D sticker depth, candy pastel accents).
- **Community 2D AI-chan Companions (`assets/avatars/`)**: Integrated 6 real community-drawn 2D AI-chan portraits (`DeepSeek 娘`, `Claude 娘`, `ChatGPT 娘`, `Gemini 娘` unified chibi lineup + full illustrations by `yingchuishiting` & `ioniccrystal`, plus custom PNG import) switchable live inside **Settings** with attribution recorded in `assets/avatars/CREDITS.md`.
- **Interactive Week Calendar & Giant Center Day Timetable**:
  - Desktop default vertical small day cells (`Sun → Sat`, configurable to `Mon → Sun` or horizontal strip in Settings); clicking any mini day cell immediately switches the giant center timetable to that day.
  - Giant center focal day card splits the day into clear time segments (`Morning`, `Afternoon`, `Evening`), switchable between **Vertical** and **Horizontal** timetable views; clicking **any blank time slot** opens `TaskDialog` pre-filled with that exact date & hour.
  - Defaults to a **clean empty calendar (0 fake example tasks)** on first launch.
  - Moved **`提前完成` / `推到明天` / `推到后面`** directly to the back of every task card (backed by atomic Undo), while upgrading **`晚了 45 分钟` / `有点累了` / `紧急插入`** into high-contrast, chunky 2D quick-signal buttons under AI-chan.
- **Verification**: `44 / 44` backend pytest passed, `9 / 9` v2 native Windows GUI E2E checks passed (0 WebView references), and standalone `dist\MotePlanner.exe` rebuilt and live-tested.

### v3 BV1jQ4M69EKZ Adaptation: 10 ZipZipPipe AI-chans, Dynamic Agent Persona, Dual Right Rails & Full Motion (2026-11-28 Night)
- **Full 10-Character ZipZipPipe 2D AI-chan Lineup (ref: Bilibili `BV1jQ4M69EKZ`)**: Replaced earlier mixed art with the complete unified 10-character ZipZipPipe community chibi set (`DeepSeek 娘`, `Claude 娘`, `ChatGPT 娘`, `Gemini 娘`, `Grok 娘`, `Kimi 娘`, `GLM 娘`, `千问 娘`, `豆包 娘`, `MiniMax 娘`), cut out to clean transparent PNGs with full author attribution in [`assets/avatars/CREDITS.md`](../assets/avatars/CREDITS.md) and custom whale-maid app icon (`assets/mote.ico`).
- **Dynamic Agent-Linked Persona (`一键告诉 DeepSeek / Claude / ChatGPT ...`)**:
  - Replaced static `"一键告诉 AI 娘"` with brand-aware dynamic text (`一键告诉 {品牌}`) across Page 1 and Page 2 (`{品牌} 助手`).
  - Activating any connected Agent (`anthropic_compatible`, `openai_compatible`, or any brand-named Agent from the 10-brand 1-click presets in Agent Hub) **automatically switches** both the live 2D AI-chan avatar and the disruption prompt heading via `detect_agent_persona(...)`.
- **Balanced Dual Right-Rail Architecture**:
  - Kept the Left Rail (vertical `Sun → Sat` week cells) and Giant Center Dot-Grid Timetable (`上午 / 下午 / 晚上`, vertical ↔ horizontal toggle), paired with **Right Rail 1** (ZipZipPipe 2D companion stage + prominent `一键告诉 {品牌}` buttons) and **NEW Right Rail 2** (2×5 quick-switch wall for all 10 AI-chans + clickable **Upcoming DDL Radar** + active Agent card).
- **Tactile 60fps Pure-Qt Motion System (`desktop/ui/animations.py`)**:
  - Added `HoverPressMotion` (smooth 60fps hover-lift + press squish + `OutBack` spring release) across all buttons, day cells, avatar tiles, and DDL radar cards.
  - Added `ClickSparkleOverlay` (click-through 2D pastel comic ring + 5 anime `✦` sparkles bursting on every click across the window, Settings, and Agent Hub).
  - Added `AnimatedStackedWidget` & `play_slide_transition` (directional slide/fade transitions for Page 1 ↔ Page 2, day switching, week shifting, timetable orientation flips, and avatar swaps).
- **Verification**:
  - `44 / 44` backend pytest passed (`0` WebView imports confirmed).
  - `5 / 5` native Windows Qt v3 E2E suites passed (empty dual-rail start, DDL radar, Claude Agent auto-switch to ZipZipPipe Claude-tan + `一键告诉 Claude` + `Claude 助手`, ChatGPT/Gemini quick-switch, hover/press motion & click sparkle overlay, 10-avatar Settings & 10-brand Agent Hub presets), visually audited across all 8 screenshots.
  - Rebuilt & live-verified standalone **`dist\MotePlanner.exe` (`40.05 MB`)**: child Qt `HWND` created, embedded `/api/health` OK, `/api/bootstrap` confirmed `tasks=0`, `avatar_id=ai_deepseek`.

### v4 HD Art Polish, Dual Style (立绘 / Q版), Community Personas, 10/80/10 Week Rail & 1K/2K Adaptation (2026-11-28 Late Night)
- **Full-HD Standard & Q-Chibi Dual Art Packs (`avatar_style: "standard" | "chibi"`)**:
  - Re-extracted all 10 standard ZipZipPipe artworks at full native HD resolution (`~630×1150`, over 2× sharper than v3) and bundled all 10 unified ZipZipPipe 2-head Q-chibis (`assets/avatars/chibi/ai_*.png`), eliminating blurriness on HiDPI screens.
  - Enlarged companion stage to **`224×224` on 1K** and **`248×248` on 2K**, with ahoge-aware face centering for crisp circular portraits.
- **10 Authentic Community-Lore AI-chan Personas (`backend/app/pet_engine.py`)**: Wrote distinct bilingual voice lines across all 6 moods + pat + completion for every character (DeepSeek whale maid / R1 deep thinking, Claude polite literary scholar, ChatGPT white-dragon senior, Gemini million-token catgirl, Grok tsundere axe twin-tails, Kimi moonlit long-doc maid, GLM gothic lady, Qwen porcelain-fan scholar, Doubao energetic buddy, MiniMax shell director).
- **10% / 80% / 10% Left Calendar Rail (`_WeekEdgeZone`)**: Centered the 7 day cells in the middle **80%** of the rail, turning the clean **10% top blank space** into a 1-click **Previous Week** trigger and the **10% bottom blank space** into a 1-click **Next Week** trigger with directional slide animations.
- **Customizable Front-Layer AI-chans & 6 Click Particle Effects**:
  - Added `pinned_avatars` toggles (`✓ 首页显示` + `全部显示` / `精选 4 款` presets) in Settings so users choose exactly which AI-chans appear on the main screen's Right Rail 2.
  - Added 6 selectable 2D click particle effects (`sparkle`, `hearts`, `petals`, `bubbles`, `confetti`, `none`) in `ClickSparkleOverlay` with instant live preview inside Settings.
- **3-Second Minimal First-Launch Card (`QuickWelcomeDialog`) & 1K/2K Auto-Sizing**:
  - Added a frictionless 3-choice taste card on very first launch (AI-chan + Standard/Chibi + primary focus, with instant Skip) so users touch core scheduling immediately without lengthy guides.
  - Window opens spaciously sized and centered for both **1K (1080p)** and **2K (1440p)** displays and adapts dynamically on resize.
- **Verification**: `45 / 45` backend pytest passed (`0` WebView imports), all v4 GUI E2E assertions passed & visually verified across 1K (`1520×920`) and 2K (`1800×1020`) screenshots, and standalone `dist\MotePlanner.exe` rebuilt and live-verified.

### v5 Local AI Auto-Discovery, Differential Expressions, Layout Presets & Unified Quick-Add (2026-11-28)
- **Zero-Typing Local AI Auto-Discovery & Launch (`backend/app/agent_framework/discovery.py`)**:
  - Added `GET /api/agents/discover`, `POST /api/agents/quick-connect`, `POST /api/agents/launch`, and `local_cli` provider.
  - Automatically detects locally installed **Claude Code**, **Codex CLI**, **ChatGPT Desktop**, **Gemini / agy CLI**, and environment keys (e.g., `DEEPSEEK_API_KEY`, resolved securely via `env:` reference without storing raw keys), presenting 1-click **「一键接入」** + **「打开 / 跳转」** cards in `AgentHubDialog` while collapsing manual API entry behind an Advanced toggle.
- **60fps 2D Differential Expressions & Body Actions (`desktop/ui/pet_widget.py`)**:
  - Added layered manga facial expression overlays (`///` pink cheek blush, blue sweatdrop, `(( ))` alert vibration arcs, bouncing `♪ ♫` notes, curious `💡` lightbulb) and distinct body choreography (`shy_blush`, `happy_hop`, `cheer_wiggle`, `head_tilt`, `sleepy_nod`, `shock_shake` + natural idle micro-actions), plus an interactive 1-line `摸头 / 打气 / 歪头 / 犯困` play strip right below the AI-chan.
- **Unified Quick-Add & Streamlined Welcome**:
  - Removed the redundant quote bubble from `QuickWelcomeDialog` and eliminated standalone `1-3m 速建` buttons from the TopNav and calendar header, merging **Text / Voice / Photo Quick-Add** directly as Tab 2 of the normal `TaskDialog` (`新建任务`).
- **Workspace Layout Presets & Click Particle Intensity**:
  - Added 4 selectable main-screen layouts (`balanced` 经典四栏 / `compact` 三栏精简 / `companion_left` AI娘在左侧 / `focus_wide` 顶栏周历宽屏) and 3 click particle densities (`low` 少 / `medium` 中 / `high` 多) in Settings with live preview.
- **Scheduler Hardening**: Fixed post-18:00 edge cases in `push_tomorrow` and `push_later` so both signals always produce valid forward moves at any hour of the day.
- **Verification**: `46 / 46` backend pytest passed (`0` WebView imports), all v5 GUI E2E suites passed & visually audited across 6 screenshots, and standalone `dist\MotePlanner.exe` rebuilt and live-verified.

### v6 Hand-Drawn 2D Facial Expression Variants (表情差分) & Poised Animation Overhaul (2026-11-28)
- **120 Hand-Drawn Pixel-Locked Facial Expression Patches (`assets/avatars/expressions/`)**:
  - Replaced vector face stickers with real hand-drawn cel-shaded anime facial expression sheets across **all 10 ZipZipPipe AI-chans × both Standard & Q-Chibi styles** (`6` drawn variants + original `neutral` = **7 expressions per character**: `neutral`, `blink`, `happy`, `shy`, `sleepy`, `surprised`, `wink`), preserving exact eye colors (including Gemini-tan's heterochromia, Grok-tan's fang, and Kimi-tan's glass prism) and exact original transparent PNG silhouettes (`manifest.json` tight feathered RGBA patches, `20.0 MB` total).
- **Poised Natural Motion (Zero Sideways Cardboard Wobbling)**:
  - Removed continuous left-right tilt rocking and random idle wiggle triggers in `MotePetWidget`, keeping the character upright with gentle vertical breathing (`1.5px` bob), realistic periodic eye-blinking (`blink` sprite every `3.0–5.6s` with occasional double-blink), silky `110ms` expression cross-fading, and outer-halo heart/sparkle particles that never block the face.
  - Upgraded the companion strip to 5 toggleable expression chips (`开心` · `害羞` · `俏皮` · `犯困` · `惊慌`) and linked real app events (task completion → `happy`, `有点累了` → `sleepy`, `晚了 45 分钟` / `紧急插入` → `surprised`).
- **Verification**: `46 / 46` backend pytest passed (`0` WebView imports), `20 / 20` expression packs (`120 / 120` patches) verified distinct & pixel-locked in live PySide6 GUI E2E, visually audited across all 126 face QA contact sheets and 3 live GUI screenshots, and standalone `dist\MotePlanner.exe` rebuilt with full expression assets and live-verified.

### v6.1 Natural Conversational AI Chat & Relaxed Companion Prompting (2026-11-28)
- **Natural Casual Chat Without Rigid Scheduling Enforcement**:
  - Updated `build_system_prompt(preferences)` in `backend/app/agent_framework/protocol.py` so connected LLMs wear the active AI-chan's warm planning-helper identity naturally — answering everyday chat, venting, jokes, and general questions directly like a friend without forcing tasks.
  - Updated `ConstraintEnforcer.run()` (`enforcer.py`) so pure natural plain-text replies on casual chat (`kind == "chat"` with no required schedule operations) pass cleanly with `0` violations, `0` retries, and `score = 100`, while retaining full 5-layer MACP v1.0 guardrails whenever actual task mutations / quick signals / intakes occur.
  - Added multi-turn recent conversation history (`last 8 messages`) forwarding in `/api/chat/send` and external LLM adapters (`OpenAICompatibleAdapter` / `AnthropicCompatibleAdapter`).
  - Added warm persona-aware `_natural_chat_reply()` for offline built-in & local CLI chat (greetings, feelings/venting, food/rest, jokes, study/coding, compliments, farewells) and softened chat UI copy in `desktop/ui/chat_widgets.py`.
- **Verification**: `49 / 49` backend pytest passed (`0` WebView imports), standalone `dist\MotePlanner.exe` rebuilt and live-verified.

### v6.2 Chat UX Polish, Strict Avatar-to-API Routing & Impersonation Indicator (2026-11-28)
- **Auto-Scroll to Latest Message**: Entering the AI Chat page (`switch_page(1)` / `showEvent`) now reliably scrolls straight to the bottom (`914/914` verified on overflowing message history).
- **Chinese IME Pre-Edit Placeholder Fix (`_ComposerEdit`)**: Overrode `inputMethodEvent()` and `keyPressEvent()` so typing Chinese pinyin pre-edit immediately hides placeholder text ("小白字") without overlap and prevents premature Enter submit while composing.
- **Strict Avatar ↔ Connected API/Quota Routing & Startup Persistence (`MoteMainWindow`)**:
  - **1 connected external/local agent** (e.g., Gemini): launches directly as that brand (`Gemini 娘` + Gemini API) instead of defaulting to DeepSeek.
  - **2+ connected agents**: preserves the user's last selected avatar & model across restarts.
  - **Clicking any avatar**: strictly activates that brand's connected API & quota when connected; if unconnected, keeps the last selected model active and appends **`(由{model}假扮)`** directly to the AI Chat header title (e.g., `ChatGPT 助手 (由gemini-2.5-flash假扮)`).
- **Verification**: `49 / 49` backend pytest passed, `6 / 6` v6.2 native Qt GUI E2E checks passed & visually audited (`22_chat_impersonation_label_v62.png`), standalone `dist\MotePlanner.exe` rebuilt and live-verified.

### v7 Real Local Subscription CLI Execution, Live Model Picker & De-AI-Slop Copy Overhaul (2026-11-28)
- **Second-Opinion Consultation (`GPT 6.2 Astra / Codex`)**: Consulted Codex on non-interactive Windows CLI guardrails and de-AI-slop dialogue design, incorporating all 5 copywriting rules and Windows subprocess isolation patterns.
- **Real Subscription Execution (`LocalCLIAdapter` + `discovery.py`)**:
  - Upgraded `LocalCLIAdapter` to invoke installed local subscription CLIs (`codex exec --sandbox read-only --model ...`, `agy -p --model ... --output-format text`, `claude -p --model ...`, `gemini -p -m ...`) using `CREATE_NO_WINDOW`, isolated temp `cwd`, UTF-8 stdin piping, and clean error reporting.
  - Added `GET /api/agents/models` merging live `agy models` + `~/.codex/config.toml` default model (`gpt-6.2-astra`) + curated brand models.
- **Live Editable Model Picker (AI Chat Header & Agent Hub Cards)**:
  - Added editable `QComboBox` model pickers in both `AIChatPage` header and every connected `_AgentCard`, persisting via `PATCH /api/agents/{id}` and live-updating `(由{model}假扮)`.
- **Zero `"XX娘"` Self-Reference & De-AI-Slop Tone**:
  - Rewrote system prompt (`protocol.py`), all 10 character whispers (`pet_engine.py`), offline fallback replies (`adapters.py`), and UI labels (`pet_widget.py`, `chat_widgets.py`, `task_widgets.py`, `welcome_dialog.py`) to use calm, concise, natural first-person 「我」 with zero `"XX娘"` self-naming or forced AI-slop tics.
- **Verification**: `50 / 50` backend pytest passed, v7 GUI E2E + live model picker + real local subscription CLI smoke check passed, standalone `dist\MotePlanner.exe` rebuilt and live-verified.

---

## Week 4 Plan (Upcoming)
- [ ] Integrate optional local Whisper / PaddleOCR plugin for offline multi-language voice & handwriting recognition.
- [ ] Conduct 5-user usability test measuring real first-time onboarding completion time (target: `< 120 seconds`) and mid-flight replan satisfaction.
- [x] Package standalone Windows executable (`dist/MotePlanner.exe`) via PyInstaller for zero-setup portfolio distribution.
- [ ] Add ICS calendar export & Apple/Google Calendar one-way busy-slot import (`locked=True`).
