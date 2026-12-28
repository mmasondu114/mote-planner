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
  - **Day timetable** shows morning, afternoon, evening and unscheduled tasks. New tasks start without a time. Turn on `指定时间段` to use the clicked slot, or choose `AI 排期` to schedule open tasks.
  - **Right Rail 1**: Large crisp HiDPI (`224px` on 1K / `248px` on 2K) **ZipZipPipe 2D AI-chan** companion stage supporting BOTH **Full-HD Standard Art (`目前立绘`)** and **Full-HD Q-Chibi (`Q版萌系`)**, with **120 hand-drawn pixel-locked anime facial expression variants** (`neutral`, `blink`, `happy`, `shy`, `sleepy`, `surprised`, `wink` across all 10 characters × both Standard & Chibi), smooth cross-fade transitions, natural periodic blinking, poised vertical breathing (zero cardboard sideways wobbling), a 1-line `开心 / 害羞 / 俏皮 / 犯困 / 惊慌` expression switcher strip, **community-lore persona voice lines**, and prominent **`一键告诉 {品牌}`** buttons (`晚了 45 分钟`, `有点累了`, `紧急插入`) that auto-switch when you connect an Agent.
  - **Right Rail 2**: User-customizable front-layer **ZipZipPipe AI-chan** quick-switch wall (pick which characters appear in Settings), **Upcoming DDL Radar**, and active Agent quick-switcher.
  - **4 Workspace Layout Presets**: Switch freely in Settings between **`经典四栏` (`balanced`)**, **`三栏精简` (`compact`)**, **`AI 娘在左侧` (`companion_left`)**, and **`顶栏周历宽屏` (`focus_wide`)**.
  - **Full Tactile Motion & Selectable Click Particles**: 60fps hover-lift + click squish-rebound (`HoverPressMotion`), **6 click particle styles × 3 intensity levels (`少 / 中 / 多`)** in Settings with instant live preview, and directional slide/fade transitions across every view switch.
- **Page 2 — AI Chat (`AI 对话`)**: Multimodal composer (Text + Voice + Image/Clipboard Paste/Drag-Drop), dynamic `{品牌} 助手` persona synced with the connected Agent, immediate outgoing messages and a reply indicator. Explicit new tasks go straight to the to-do list without moving existing appointments. A chat change to an existing task, including deletion, requires review of the entire batch. Undo the most recent change from its card or the toolbar.
- **Unified Normal Task Creation (`新建任务`)**: Merges **Single Task** and **Quick-Add (`文字 / 语音 / 拍照速建`)** inside the same regular task dialog — zero redundant top-bar wizards.
- **Agent Hub** shows detected tools and verified connections. ChatGPT and Codex share one entry. A successful CLI, API or MACP webhook probe unlocks the matching avatar. Desktop-only apps have an Open action.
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

### 运行架构与数据流

`run_mote.py` 在同一进程中启动 Qt 主窗口和监听 `127.0.0.1` 的 FastAPI 服务。日历、聊天和 Agent 中心共用一个后端。桌面版默认把数据库放在 `%LOCALAPPDATA%\MotePlanner\mote_planner.db`，源码版默认使用 `backend/data/mote_planner.db`。两种入口都可用 `MOTE_DB_PATH` 指定数据库。

```mermaid
flowchart LR
    UI[PySide6 日历 / 聊天 / Agent 中心] -->|Qt 信号| MW[main_window.py]
    MW -->|ApiWorker 后台 HTTP 请求| API[FastAPI]
    API -->|手动编辑任务| DB[(SQLite)]
    API -->|文本、语音转写、图片| Intake[intake.py 提取草稿]
    Intake -->|请求排期| MACP[Agent 适配与 MACP 校验]
    API -->|聊天、快速重排| MACP
    API -->|批量草稿及所选时段| Scheduler
    DB -->|重新排期时读取原提案和当前日程| API
    MACP <--> Providers[本地 CLI / 外部 API / Webhook]
    MACP <--> Scheduler[scheduler.py 排期与冲突检查]
    MACP -->|对话、待应用提案| DB
    API -->|应用或撤销提案| Scheduler
    Scheduler -->|任务与撤销快照同时提交| DB
```

- **新建任务**默认不指定时段。填好名称、截止时间和所需精力后点“加入待办”。耗时默认 45 分钟，可在“更多选项”里调整。未排期的待办显示在截止日的“待定时间”下，没有截止时间的显示在今天。
- **AI 排期**会在主日历上为所有未锁定、未指定时间的待办寻找空档，保留已有日程。接入了模型时，应用会请求它建议开始时间，再按截止时间、精力、专注时段和休息间隔校验。没有接入模型或建议不可用时，应用会提示使用本地排期。结果直接写入日历，点“撤销”可恢复。
- **手动编辑**只提交用户改过的字段。后端重新计算受影响的时间与风险。手动修改会清除旧排期快照，防止撤销旧提案时覆盖新编辑。
- **Agent 排期**先基于当前任务和偏好生成提案。应用时后端再次核对状态，在同一笔 SQLite 事务里保存快照、写入任务并标记提案已应用。同一提案重复应用只生效一次。日历任务卡上的直接顺延只在单项改期且没有风险时自动应用。遇到冲突会切到聊天预览。聊天栏里的快捷按钮仍先预览。
- **Agent 接入**时，中心只列出本机识别的工具和验证通过的连接。ChatGPT 与 Codex 共用一个入口。仅检测到桌面应用时可以直接打开，CLI、环境变量里的 API Key 和手动填写的 API 或 MACP Webhook 会先发送测试请求。接入成功后解锁对应形象。旧版未验证的配置需在本机发现页重新接入。
- **选择轻量模型**可以在 Agent 中心首次接入时选，也可以在聊天页右上角切换。闪电图标标记 Sol、Flash、Mini 和低推理档。Codex 从本机 `models_cache.json` 读取可见型号，Sol 在本应用内使用低推理档。已有默认模型保持不变。
- **Gemini** 合并 `agy models` 和 `gemini --list-models` 返回的选项，列表缓存 5 分钟。下拉框注明调用来源，两套 CLI 需要分别登录。切换时先验证所选模型，失败会保留原来的模型和调用来源。
- **聊天新增**支持文字和语音转写。明确新增且不影响已有任务时直接写入，例如“添加明天上午九点到十点开会”。新时段被占用时保留待办，不挪动已有日程。
- **修改与删除**先核对任务和变更。只要涉及已有任务，整条消息一起预览，包括同时新增的项目。点“应用方案”或“确认删除”才生效。选择“暂不需要”不写任务或快照。目标不清时请按提示补充任务名或 ID。日历变化后，点“重新预览”并再次确认。
- **撤销**可通过顶部按钮逐批回退，也可以在最近一批结果卡上点“撤销本次”。手动新增、删除或实际修改任务会清空原有的排期快照。日历垃圾桶属于手动删除，确认后不能用排期撤销恢复。参见[聊天确认与撤销流程图](docs/chat-review-flow.svg)。
- **批量速建与首次引导**共用本地排期预览。已有日程和指定的固定时段优先保留。其余任务从所选开始时间之后找空档，优先排 P0，优先级相同的按录入顺序排。当天排满后按专注偏好继续跨日安排。引导中的节奏设置随任务一起提交，撤销时保留之后另行修改的设置。
- **连接测试**只发送固定的测试文本，不携带任务和聊天历史。切换模型或密钥时先验证再保存。本地 CLI 用于聊天和生成计划，快捷信号与批量预览由本地排程器处理。
- **单项编辑**由同一笔请求返回任务、伙伴状态与撤销状态。普通改名只替换该任务卡并更新截止日期列表。改变日期或排序时会重排相应视图，聊天草稿和聊天历史无需重新加载。

### 在卡片里试排

批量速建和首次引导支持直接修改预览。在“AI 对话”里点任务旁的“编辑”或“处理冲突”，可以同时调整多项任务的时长、优先级、截止时间和固定开始时间。停下输入后，卡片会显示受影响的时段。点“还原”只撤回这一行的修改，“取消修改”则退出本轮试排。

点“更新预览”会保留一份新版供核对。点“应用方案”才会写入日历。连续试排不会新增聊天记录，也不会请求外部 Agent。

输入“明天上午 9 点到 10 点开会”会预留完整的一小时。应用后该任务会锁定，自动重排会绕开它。固定时段重叠时，先录入的任务保留原位。可以给冲突项另选开始时间，或取消“固定开始”让程序找空档。未解决的冲突在应用后会保留为未排期的待办。

如果当天还有足够长的空档，点冲突项下面的“试排”就能带入建议时间。建议时段会避开已有日程和本次预览的其他安排，预留休息时间，并遵守截止时间。

| 发现冲突 | 点建议时段后 |
| --- | --- |
| ![会议重叠，建议 10 点 15 分开始](docs/screenshots/preview_conflict_offer.png) | ![第二场改到 10 点 15 分后可排入](docs/screenshots/preview_fixed_slot.png) |

### 日历变化后重新排期

批量速建和首次引导的预览保存在对话中。任务或专注节奏发生变化后，预览会显示“日历已变化”。如果在其他窗口修改了日历，当前窗口会在刷新或尝试应用时发现变化并阻止旧方案写入。

1. 在原卡片点“重新排期”。应用沿用确认过的任务、截止时间和所选开始时间。首次引导还会保留当时选定的专注节奏。这一步在本地完成，无需重新识别图片或请求 Agent。
2. 查看新版卡片。时段变化的任务会分别列出“原时段”和“新时段”，拆分的任务按原任务汇总。没有排进去的部分会显示剩余分钟数。重复点击同一张旧卡片只产生一个新版。
3. 点“应用方案”才会写入日历。撤销会恢复应用前的日程，保留重新排期前新增的会议等安排。

旧版速建提案没有记录所选开始时间时，会沿用旧预览的首个时段。如果旧预览没有可用时段，则按当前专注节奏安排。新版会在对话中说明使用了哪种方式。

### 项目文件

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
.\.venv\Scripts\python.exe -m pytest backend/tests desktop/tests -v
```

---

## Documentation & Portfolio Artifacts

- **Weekly Progress Journal**: [`docs/WEEKLY_LOG.md`](./docs/WEEKLY_LOG.md)
- **Multi-Agent Constraint Protocol (MACP v1.0)**: [`docs/AGENT_PROTOCOL.md`](./docs/AGENT_PROTOCOL.md)
- **API & Data Contract**: [`docs/API_CONTRACT.md`](./docs/API_CONTRACT.md)
- **Pure PySide6 UI Component Spec**: [`docs/UI_COMPONENT_SPEC.md`](./docs/UI_COMPONENT_SPEC.md)
