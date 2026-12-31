# Mote Planner — Pure PySide6 UI Component Specification

## Hard Technical Constraints
1. **100% Pure PySide6 (Qt 6)**: Use ONLY `PySide6.QtWidgets`, `PySide6.QtCore`, `PySide6.QtGui`.
2. **NO WebView / NO WebEngine**: NEVER import `QtWebEngineWidgets`, `QWebEngineView`, `QtWebChannel`, or render HTML/JS webviews.
3. **Bilingual Ready (`lang: str = "zh"`)**: Accept a `lang` (`"zh"` or `"en"`) argument/setter (`set_language(lang: str)`) or clean label dict so all user-visible strings switch cleanly between Chinese and English.
4. **No Blocking I/O in UI Components**: UI components are pure presentation + interaction widgets emitting PySide6 `Signal`s. All HTTP calls and state mutations are handled by the controller layer (`desktop/main_window.py`).
5. **High-DPI & Layout Cleanliness**: Use proper Qt layouts (`QVBoxLayout`, `QHBoxLayout`, `QGridLayout`, `QScrollArea`), `QSizePolicy`, word wrapping on labels, and generous spacing so nothing clips or overlaps at `960x660` through `1440x900`.

## Visual Identity & Aesthetic Direction
- Inspired by serene editorial minimalism, tactile ambient orb companions (like Dot), and warm expressive companion presence (like Muse).
- **Palette**:
  - Canvas background: `#F4F7F5`
  - Elevated card surface: `#FFFFFF`
  - Soft tinted surface: `#EDF5F2`
  - Hairline border: `#E1EAE6`
  - Primary Ink: `#15201D`
  - Muted Ink: `#556761`
  - Subtle Ink: `#849690`
  - Brand Jade Teal: `#2B997F` (hover `#227F69`, pressed `#1B6654`, soft `#E9F7F3`)
  - Priority / Risk accents:
    - `P0` / `overdue` / `conflict`: `#E04F47` (soft `#FDECEB`)
    - `P1` / `tight`: `#D97706` (soft `#FEF4E4`)
    - `P2`: `#2B997F` (soft `#E9F7F3`)
    - `P3`: `#64748B` (soft `#F1F5F9`)
  - Pet Mood Gradients:
    - `calm`: `#4EC5A8` -> `#2B997F` (aura `#BFECE0`)
    - `focused`: `#56A8E8` -> `#2E7AC4` (aura `#C7E3FA`)
    - `cheering`: `#F7B955` -> `#EE8938` (aura `#FDE5BD`)
    - `cozy_tired`: `#A794E8` -> `#7A66C7` (aura `#DDD5FA`)
    - `alert`: `#F2846B` -> `#DE5645` (aura `#FAD3C9`)
    - `thinking`: `#54C4B6` -> `#4D8AE8` (aura `#CBEBE8`)

---

## Required Modules under `desktop/ui/`

### 1. `desktop/ui/theme.py`
Exports:
- `COLORS: dict[str, str]`
- `PRIORITY_STYLES: dict[str, dict[str, str]]`
- `MOOD_PALETTES: dict[str, dict[str, str]]`
- `APP_QSS: str` — Clean modern Qt stylesheet styling cards (`QFrame#Card`, `QFrame#SoftCard`, `QFrame#BannerCard`), buttons (`QPushButton#PrimaryButton`, `QPushButton#SecondaryButton`, `QPushButton#GhostButton`, `QPushButton#ChipButton`, `QPushButton#DangerButton`, `QPushButton#SegTab`), inputs (`QLineEdit`, `QPlainTextEdit`, `QComboBox`, `QSpinBox`), scrollbars (slim rounded modern scrollbars), and badges.
- `apply_shadow(widget: QWidget, blur: int = 24, y_offset: int = 6, alpha: int = 18) -> None`

### 2. `desktop/ui/pet_widget.py`
Exports `MotePetWidget(QWidget)`:
- Signals:
  - `clicked = Signal()`
- Constructor: `__init__(self, size_mode: str = "compact", parent=None)`
  - `size_mode="compact"` -> fixed size `78 x 78`
  - `size_mode="hero"` -> fixed size `118 x 118`
  - `size_mode="mini"` -> fixed size `34 x 34`
- Methods:
  - `set_mood(self, mood: str) -> None`
  - `trigger_bounce(self) -> None` (plays celebratory spring squash-and-stretch + subtle sparkle particles)
- Rendering:
  - Pure `QPainter` with `Antialiasing` + `SmoothPixmapTransform`, driven by a `QTimer(interval=16)` (~60fps).
  - Smoothly interpolates breathing scale, gentle vertical hover bob, organic soft blob/orb body with multi-stop radial gradient + specular top-left highlight, soft ambient aura halo, expressive minimalist eyes with periodic natural blink, cursor-tracking pupil offset on mouse move, mood-specific animations (sparkle dots on `cheering`, floating `z` on `cozy_tired`, pulsing halo ring on `alert`, orbiting luminous micro-dots on `thinking`, serene breathing glow on `calm`, steady focus ring on `focused`).
  - Cursor changes to `Qt.PointingHandCursor`; clicking emits `clicked` and calls `trigger_bounce()`.

### 3. `desktop/ui/task_widgets.py`
Exports:
- `TaskDialog(QDialog)`: Clean modal for creating or editing a single task (title, priority, deadline datetime string or quick presets Today/Tomorrow/+3d, estimated_minutes, energy_required, category, notes, locked checkbox). Method `get_payload() -> dict`.
- `UrgentDropInDialog(QDialog)`: Compact 2-field quick modal for "Urgent Drop-in" disruption (title, estimated_minutes, deadline preset) -> `get_payload() -> dict`.
- `PetCompanionBanner(QFrame)`:
  - Signals: `pet_patted = Signal()`, `suggested_action_clicked = Signal(dict)`
  - Methods: `update_pet(self, pet: dict, lang: str = "zh") -> None`, `set_language(self, lang: str) -> None`
  - Layout: Left `MotePetWidget("compact")`, Center Mote name + Lv/Streak badge + empathetic whisper text + stats row (`Open`, `Due <24h`, `Done Today`), Right contextual action CTA button.
- `QuickDisruptionBar(QFrame)`:
  - Signals: `signal_triggered = Signal(str, dict)` (emits `(signal_name, extra_payload)`)
  - Methods: `set_language(self, lang: str) -> None`, `set_energy_mode(self, mode: str) -> None`
  - Buttons for all 5 signals: `running_late` (+45m default or quick choice), `low_energy`, `urgent_dropin` (opens `UrgentDropInDialog`), `finished_early`, `push_tomorrow`.
- The current day and week views use `EventButton`. The event menu sends its task ID and requests a preview before either postponement action. The Delete key and the delete menu item open the same confirmation dialog with Cancel as the default.
- In the three-column view, quick actions are `QAction` entries under the chat composer's plus button. The sidebar's quick capture opens the review dialog.
- `TaskCardWidget(QFrame)`:
  - Signals: `complete_clicked = Signal(str)`, `lock_clicked = Signal(str)`, `edit_clicked = Signal(dict)`, `delete_clicked = Signal(str)`, `focus_clicked = Signal(str)`
  - Constructor: `__init__(self, task: dict, lang: str = "zh", parent=None)`
  - Clean card showing: completion check button, priority pill, title, notes preview (1 line), metadata chips (deadline countdown, scheduled block window, duration, energy level, risk flag badge if not `none`), lock toggle button (clearly indicating protected slot), focus button, edit & delete subtle icon buttons.
- `TaskListPage(QWidget)`:
  - Signals:
    - `pet_patted = Signal()`
    - `pet_action_clicked = Signal(dict)`
    - `quick_signal_triggered = Signal(str, dict)`
    - `task_complete_clicked = Signal(str)`
    - `task_lock_clicked = Signal(str)`
    - `task_create_requested = Signal(dict)`
    - `task_edit_requested = Signal(str, dict)`
    - `task_delete_requested = Signal(str)`
    - `task_focus_requested = Signal(str)`
    - `open_onboarding_requested = Signal()`
    - `filter_changed = Signal(str, str)` (`sort_by`, `status_filter`)
  - Methods:
    - `set_tasks(self, tasks: list[dict]) -> None`
    - `set_pet(self, pet: dict) -> None`
    - `set_energy_mode(self, mode: str) -> None`
    - `set_language(self, lang: str) -> None`
    - `set_busy(self, busy: bool) -> None`

### 4. `desktop/ui/chat_widgets.py`
Exports:
- `ProposalDiffCard(QFrame)`:
  - Signals: `apply_clicked = Signal(str)`, `dismiss_clicked = Signal(str)`, `undo_clicked = Signal(str)`, `refresh_clicked = Signal(str)`
  - Constructor: `__init__(self, proposal: dict, lang: str = "zh", parent=None)`
  - Shows the proposal state and affected tasks. Pending changes offer review and dismissal. Deletions name the affected task and use an explicit confirmation. A stale chat preview must be refreshed and confirmed again. Only the latest eligible card offers Undo. A newer task edit or reply takes precedence over an in-flight background reload.
- `ChatBubbleWidget(QFrame)`:
  - Signals: `proposal_apply_clicked = Signal(str)`, `proposal_dismiss_clicked = Signal(str)`, `proposal_undo_clicked = Signal(str)`, `proposal_refresh_clicked = Signal(str)`
  - Displays user (right-aligned soft teal bubble) or assistant (left-aligned crisp white card bubble) message, input-mode pill (`Text`, `Voice`, `Photo`, `Quick Signal`), optional image thumbnail preview (from base64 or path), and optional `ProposalDiffCard`.
- `MultimodalInputBar(QFrame)`:
  - Signals:
    - `send_text = Signal(str)`
    - `voice_record_toggled = Signal(bool)`
    - `voice_sample_requested = Signal()`
    - `image_attached = Signal(str, bytes, str)` (`filename`, `raw_bytes`, `hint_text`)
    - `quick_signal_clicked = Signal(str, dict)`
  - Features:
    - Quick-action prompt/disruption strip above composer
    - Image attachment preview chip (removable) when an image is selected/pasted/dropped
    - `QPlainTextEdit` accepting drag-and-drop image files AND `Ctrl+V` clipboard image paste, `Enter` sends (`Shift+Enter` newline)
    - Mic button (toggles active pulsing recording state via `set_recording(bool)`), Photo picker button (`QFileDialog` for PNG/JPG/WEBP), Send button.
  - Methods: `set_language(self, lang: str) -> None`, `set_recording(self, recording: bool, status_text: str = "") -> None`, `set_busy(self, busy: bool) -> None`, `prefill_text(self, text: str) -> None`.
- `AIChatPage(QWidget)`:
  - Signals:
    - `send_text = Signal(str)`
    - `voice_record_toggled = Signal(bool)`
    - `voice_sample_requested = Signal()`
    - `image_attached = Signal(str, bytes, str)`
    - `quick_signal_clicked = Signal(str, dict)`
    - `proposal_apply_clicked = Signal(str)`
    - `proposal_dismiss_clicked = Signal(str)`
    - `open_agents_requested = Signal()`
    - `clear_chat_requested = Signal()`
  - Methods:
    - `set_messages(self, messages: list[dict]) -> None`
    - `set_pet(self, pet: dict) -> None`
    - `set_active_agent(self, agent: dict | None) -> None`
    - `set_language(self, lang: str) -> None`
    - `set_recording(self, recording: bool, status_text: str = "") -> None`
    - `set_busy(self, busy: bool) -> None`

### 5. `desktop/ui/onboarding_dialog.py`
Exports `OnboardingDialog(QDialog)`:
- Signals:
  - `intake_text_requested = Signal(str)`
  - `intake_voice_requested = Signal(str)`
  - `intake_image_requested = Signal(str, bytes, str)`
  - `onboarding_finished = Signal(dict)` (`{daily_focus_minutes, preferred_window, max_block_minutes, break_minutes, elapsed_seconds, confirmed_drafts}`)
- Live 1–3 minute elapsed timer displayed in top-right pill (`00:18`).
- Clean 3-step stacked wizard (`QStackedWidget`):
  - Step 1 (Capture): 3 input mode cards/tabs (Text brain-dump with 3 one-click starter templates, Voice input with record/sample helper, Photo/Syllabus image upload). Clicking "Extract Tasks" emits the matching intake signal and shows loading indicator until `set_extracted_drafts(drafts: list[dict], extracted_note: str = "")` is called by controller.
  - Step 2 (10-Second Rhythm): Quick pill buttons for daily focus hours, preferred peak window, focus block length, break length.
  - Step 3 (Review & Launch): Editable list of parsed `TaskDraft` rows (checkbox to include, title, priority dropdown, duration spinbox, deadline display, confidence pill) + primary CTA `Launch My DDL Plan`.
- Methods: `set_extracted_drafts(self, drafts: list[dict], extracted_note: str = "") -> None`, `set_busy(self, busy: bool) -> None`, `set_language(self, lang: str) -> None`.

### 6. `desktop/ui/agent_drawer.py`
Exports `AgentHubDialog(QDialog)`:
- Signals:
  - `agent_activate_requested = Signal(str)`
  - `agent_toggle_strict_requested = Signal(str, bool)`
  - `agent_benchmark_requested = Signal(str)`
  - `agent_create_requested = Signal(dict)`
  - `agent_delete_requested = Signal(str)`
- Features 3 clean tabs inside the dialog (`QTabWidget`):
  1. **Connected Agents & Parity Benchmark**:
     - Agent cards showing provider badge, model name, active badge, strict MACP toggle checkbox, `Activate` button, `Run 5-Case Benchmark` button, and delete button (for custom agents).
     - Live Benchmark Result Panel: side-by-side visual progress bars comparing **Raw Agent Score** vs **MACP-Constrained Score**, bold `+Delta` parity gain badge, and a table/list of the 5 test cases with violations caught & details.
  2. **Connect Custom Agent**:
     - Form to register an external agent (`openai_compatible`, `anthropic_compatible`, `webhook_macp`) with Name, Endpoint URL, Model Name, API Key (password field), Description, and Strict Constraints toggle.
  3. **MACP v1.0 Protocol Spec**:
     - Clean native visual breakdown of the 5 Constraint Layers (Context Envelope, Typed Action DSL, Guardrail Validator & Repair Loop, Transactional Diff + Undo, Parity Benchmark).
- Methods:
  - `set_agents(self, agents: list[dict]) -> None`
  - `set_benchmark_result(self, result: dict) -> None`
  - `set_protocol_spec(self, spec: dict) -> None`
  - `set_busy(self, busy: bool) -> None`
  - `set_language(self, lang: str) -> None`
