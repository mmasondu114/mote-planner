# Mote Planner — Pure PySide6 UI v2 Redesign Specification (Cute 2D Anime Stationery + Calendar)

## Hard Constraints
1. **100% Pure PySide6 (`QtWidgets`, `QtCore`, `QtGui`)**: ZERO `QWebEngineView` / `QtWebEngineWidgets` / WebView.
2. **NO Generic Corporate / AI-Slop Aesthetics**: Replace the old generic mint-gray SaaS look and glowing orb completely with a charming, crisp **2D Japanese Anime Stationery / Kawaii Paper-Craft** visual language.
3. **Zero Fake Example Tasks in UI**: Never inject sample/placeholder tasks into the calendar. An empty day must feel welcoming and clickable to create tasks directly.
4. **Runtime Language Switching**: Every widget exposes `set_language("zh" | "en")`.
5. **PyInstaller Frozen Path Safety**: Resolve bundled images via:
   `Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "assets" / "avatars"`

---

## Visual Language (`desktop/ui/theme.py`)
- **Canvas**: Warm cream notebook paper (`#FFFBF4`), soft card tint (`#FFF4E6`), pure sticker card white (`#FFFFFF`).
- **2D Crisp Ink Outlines**: Deep plum-espresso ink (`#2D2638`) borders (`1.5px–2px solid #2D2638`) with subtle 2D hard sticker bottom depth (`border-bottom: 3px solid #2D2638` on primary/prominent buttons, `border-bottom: 3px solid #E5D6C8` on cards) instead of blurry drop shadows.
- **Candy Pastel Accents**:
  - Brand Matcha Mint: `#2EB897` (hover `#239B7E`, soft `#E8FBF4`)
  - Strawberry Coral (P0 / Urgent / Late): `#FF5E7E` (hover `#E84768`, soft `#FFF0F3`)
  - Honey Peach (P1 / Push Tomorrow / Warm): `#FF9838` (hover `#E88222`, soft `#FFF4E4`)
  - Soda Sky (P3 / Push Later / Timeblocks): `#4B9EFF` (hover `#3286EB`, soft `#EDF6FF`)
  - Lavender Milk (Low Energy / Cozy): `#8B6EFF` (hover `#7354EB`, soft `#F3EEFF`)
  - Text Ink: `#2B2433`, Muted: `#6B5F75`, Subtle: `#9A8DA5`, Divider: `#EFE4D8`.

---

## 1. 2D Anime AI-chan Companion (`desktop/ui/pet_widget.py`)
Bundled transparent PNG illustrations under `assets/avatars/`:
- `"ai_mint"`: `assets/avatars/ai_mint.png` (Display: `"小莫 · 薄荷学园"` / `"Mint · Study"`)
- `"ai_peach"`: `assets/avatars/ai_peach.png` (Display: `"小柚 · 暖橘元气"` / `"Peach · Cozy"`)
- `"ai_star"`: `assets/avatars/ai_star.png` (Display: `"小星 · 星空夜猫"` / `"Star · Focus"`)
- `"custom"`: loads user-supplied `custom_avatar_path` (fallback to `ai_mint.png` if missing).

Export:
- `AVATAR_CATALOG`: list of dicts `[{id, name_zh, name_en, tag_zh, tag_en, accent, soft_bg, filename}, ...]`
- `resolve_avatar_pixmap(avatar_id: str, custom_path: str | None = None) -> QPixmap`
- `MotePetWidget(QWidget)`:
  - Signals: `clicked = Signal()`
  - Constructor: `__init__(self, size_mode: str = "stage", parent=None)`
    - `"stage"`: `210 x 210` (right companion panel on main calendar)
    - `"hero"`: `112 x 112` (AI Chat top presence)
    - `"compact"`: `84 x 84` (Onboarding header)
    - `"mini"`: `38 x 38` (Top nav badge — circular cropped cute anime face!)
  - Methods: `set_avatar(avatar_id: str, custom_path: str | None = None)`, `set_mood(mood: str)`, `trigger_bounce()`, `set_animated(bool)`
  - Pure `QPainter` rendering: pastel sticker backdrop circle/rounded badge matching current mood/character accent with crisp `#2D2638` 2px ink ring, smooth 60fps gentle floating bob & breathing micro-scale, rendered crisp transparent 2D anime character PNG, mood icon sticker in corner, and click-to-pat spring bounce + floating cute hearts & 4-point sparkles!
- `MoteOrbAvatar(QWidget)`:
  - Circular 2D AI-chan face portrait avatar (`__init__(size=38, mood="calm", avatar_id="ai_mint", custom_path=None, parent=None)`) with `set_avatar(...)` and `set_mood(...)` so chat bubbles & modals display the active 2D anime AI-chan!

---

## 2. Redesigned Page 1 — 2D Week Calendar + Giant Focal Day Timetable (`desktop/ui/task_widgets.py`)
Keep exported classes: `TaskDialog`, `UrgentDropInDialog`, `TaskCardWidget`, `TaskListPage` (plus keep `PetCompanionBanner`, `QuickDisruptionBar` exported if needed for backwards compatibility).

### `TaskDialog(QDialog)`
- Constructor: `__init__(self, task: dict | None = None, lang: str = "zh", default_start: datetime | None = None, parent=None)`
- When creating a new task from clicking a blank time slot in the calendar, `default_start` pre-fills a scheduled time field (`scheduled_start`) AND defaults the deadline nicely!
- `get_payload() -> dict` includes `"scheduled_start"` (ISO string or None) alongside `title`, `notes`, `category`, `priority`, `deadline`, `estimated_minutes`, `energy_required`, `locked`.

### `TaskCardWidget(QFrame)` — Cute 2D Sticker Task Card
- Signals:
  - `complete_clicked = Signal(str)`
  - `early_complete_clicked = Signal(str)`
  - `push_tomorrow_clicked = Signal(str)`
  - `push_later_clicked = Signal(str)`
  - `lock_clicked = Signal(str)`
  - `edit_clicked = Signal(dict)`
  - `delete_clicked = Signal(str)`
  - `focus_clicked = Signal(str)`
- Visual Design:
  - Cute 2D stationery card with crisp `1.5px solid #2D2638` border, left candy-colored priority strip, rounded custom checkbox, bold title, compact time-range & duration & priority/energy/risk sticker chips.
  - **AT THE RIGHT / BACK OF EVERY OPEN TASK CARD**: clear cute inline 2D mini-buttons:
    - `提前完成` / `Done Early` (mint sticker pill -> `early_complete_clicked(task_id)`)
    - `推到明天` / `Tomorrow` (peach sticker pill -> `push_tomorrow_clicked(task_id)`)
    - `推到后面` / `Later` (sky sticker pill -> `push_later_clicked(task_id)`)
    - Plus neat compact icon buttons for Lock, Edit, Delete!

### `TaskListPage(QWidget)` — Main Calendar Workspace
- Signals:
  - `pet_patted = Signal()`
  - `pet_action_clicked = Signal(dict)`
  - `quick_signal_triggered = Signal(str, dict)`
  - `task_complete_clicked = Signal(str)`
  - `task_early_complete_clicked = Signal(str)`
  - `task_push_tomorrow_clicked = Signal(str)`
  - `task_push_later_clicked = Signal(str)`
  - `task_lock_clicked = Signal(str)`
  - `task_create_requested = Signal(dict)`
  - `task_edit_requested = Signal(str, dict)`
  - `task_delete_requested = Signal(str)`
  - `task_focus_requested = Signal(str)`
  - `open_onboarding_requested = Signal()`
  - `open_settings_requested = Signal()`
  - `timetable_orientation_toggled = Signal(str)` (`"vertical" | "horizontal"`)
  - `filter_changed = Signal(str, str)`
- Methods:
  - `set_tasks(self, tasks: list[dict]) -> None`
  - `set_pet(self, pet: dict) -> None`
  - `set_energy_mode(self, mode: str) -> None`
  - `set_preferences(self, prefs: dict) -> None` (applies `week_start`, `calendar_orientation`, `timetable_orientation`, `avatar_id`, `custom_avatar_path`)
  - `set_filters(self, sort_by: str, status_filter: str) -> None`
  - `set_language(self, lang: str) -> None`
  - `set_busy(self, busy: bool) -> None`
  - `selected_date(self) -> date`
  - `select_date(self, target: date) -> None`

- **Exact Calendar Layout Behavior**:
  1. **Small Week Day Cells (7 days)**:
     - Ordered `Sun -> Sat` when `week_start == "sunday"` (default), or `Mon -> Sun` when `week_start == "monday"`.
     - Arranged **vertically on the left** when `calendar_orientation == "vertical"` (desktop default, ~150px wide), or **horizontally across the top** when `calendar_orientation == "horizontal"`.
     - Includes compact week nav (`<` Prev Week, `本周 / Today`, `>` Next Week).
     - Each small cell shows weekday name, day number, `今天` sticker if today, and tiny pastel task dots/count for tasks scheduled or due on that day.
     - **Clicking ANY small day cell switches the giant center focal card immediately to that day!**
  2. **Giant Center Focal Cell (Selected Day Timetable)**:
     - Occupies the main center area (~60%+ width), framed in a bold cute 2D notebook card (`2px solid #2D2638`, warm cream dot-grid background).
     - Header shows big date (`11月28日 周六` + `今天` pill), quick toggle button (`竖排时间表` / `横排时间表`), status filter (`全部 / 待办 / 已完成`), and `+ 新建任务` button.
     - **Time-Segmented Timetable** dividing the day into clear segments:
       - `上午 Morning (08:00–12:00)`
       - `下午 Afternoon (12:00–18:00)`
       - `晚上 Evening (18:00–23:00)`
       - (Plus `未定时间 Flexible / Unscheduled` band if there are tasks on that day with no `scheduled_start`).
     - Supports BOTH:
       - `timetable_orientation == "vertical"`: time segments stacked vertically like a crisp Japanese daily schedule sheet, with hourly/segment markers (`08:00`, `10:00`, `12:00`, `14:00`, `16:00`, `18:00`, `20:00`, `22:00`)!
       - `timetable_orientation == "horizontal"`: time segments arranged horizontally side-by-side (`Morning | Afternoon | Evening`) in parallel timetable columns!
     - **Click Blank Area to Create Task**: Every time segment's empty area (and the whole empty canvas of the giant center cell!) is clickable with a pointer cursor & subtle hover highlight (`+ 点击空白处在此时间段新建任务` / `+ Click blank space to add task here`). Clicking it opens `TaskDialog(default_start=selected_date_at_slot_hour)` and emits `task_create_requested` on accept!
  3. **Right Companion & Prominent Quick-Signal Rail (~256px wide)**:
     - Top: **2D AI-chan Companion Card** featuring `MotePetWidget("stage")`, comic speech bubble with live whisper, level/streak/stats chips, `换形象/设置` mini-button (`open_settings_requested`), and contextual pet CTA button (`pet_action_clicked`).
     - Bottom: **SUPER PROMINENT Mid-Flight Action Buttons** (big, bold, high-contrast 2D sticker blocks with thick ink borders, height ~48–54px):
       - **`晚了 45 分钟`** (vivid coral-orange block button + quick 15/30/45/60m picker)
       - **`有点累了`** (vivid lavender-purple block button — clearly highlighted when `low_energy` is active!)
       - **`紧急插入`** (vivid strawberry-pink block button — opens `UrgentDropInDialog`!)

---

## 3. New `SettingsDialog` (`desktop/ui/settings_dialog.py`)
Exports `SettingsDialog(QDialog)`:
- Constructor: `__init__(self, preferences: dict, lang: str = "zh", parent=None)`
- Signal: `settings_saved = Signal(dict)` (emits partial `PreferencesPatch` dict matching `backend/app/schemas.py`)
- Sections:
  1. **AI 娘虚拟形象 (2D Avatar Selector)**: 3 clickable visual character cards (`ai_mint`, `ai_peach`, `ai_star`) showing real 2D character thumbnails + names + personality tags, PLUS a `自定义 2D 图片` button (`QFileDialog` PNG/JPG/WEBP) showing custom preview!
  2. **日历与时间表布局 (Calendar Preferences)**:
     - Week start: `周日 → 周六 (Sun–Sat)` / `周一 → 周日 (Mon–Sun)`
     - Calendar layout: `竖排周历（电脑端推荐）` / `横排周历`
     - Today timetable layout: `竖排时间表` / `横排时间表`
  3. **专注节奏设置 (Focus Rhythm)**:
     - Daily focus minutes (`120 / 180 / 240 / 300 / 360`), preferred window (`morning / afternoon / evening / flexible`), max block (`25 / 45 / 60 / 90`), break (`5 / 10 / 15 / 20`).

---

## 4. Restyle `chat_widgets.py`, `onboarding_dialog.py`, `agent_drawer.py`
- Update all three to use the warm cream 2D anime stationery theme (`theme.py`) and the active 2D anime AI-chan (`set_avatar(avatar_id, custom_path)` on `AIChatPage` and `OnboardingDialog`) so the entire app looks 100% unified, cute, vibrant, and free of corporate AI-cliché aesthetics!
- Keep all existing signals on `AIChatPage`, `OnboardingDialog`, and `AgentHubDialog` intact!
