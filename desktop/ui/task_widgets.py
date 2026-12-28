"""Cute 2D anime stationery Week Calendar, Giant Focal Day Timetable, Task Cards & Prominent Status Rail.

100% Pure PySide6 (QtWidgets / QtCore / QtGui). Zero WebView / WebEngine.
"""

from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QDateTime, QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .animations import install_motion, play_slide_transition
from .focus_card import FocusOverviewCard
from .pet_widget import (
    AVATAR_CATALOG,
    MoteOrbAvatar,
    MotePetWidget,
    active_avatar,
    active_avatar_style,
    active_ui_mode,
    avatar_call_name,
    avatar_display_name,
    persona_whisper_text,
)
from .theme import (
    COLORS,
    MOOD_LABELS,
    MOOD_PALETTES,
    PRIORITY_STYLES,
    RISK_STYLES,
    BusyIndicator,
    ElidedLabel,
    FlowLayout,
    PaperCanvas,
    ToggleSwitch,
    clear_layout,
    ensure_styled,
    format_countdown,
    format_minutes,
    icon_pixmap,
    local_tz,
    make_badge,
    make_button,
    make_icon,
    make_icon_button,
    make_label,
    normalize_lang,
    normalize_ui_mode,
    now_local,
    paint_dot_grid,
    parse_iso,
    preset_deadline,
    set_badge,
    set_prop,
    style_pill,
    to_iso,
)

_T: dict[str, tuple[str, str]] = {
    # Dialogs
    "dlg_new": ("新建任务", "New Task"),
    "dlg_edit": ("编辑任务", "Edit Task"),
    "dlg_sub_new": ("先记下待办，稍后点「AI 排期」安排时间。", "Save a task now and use AI Schedule later."),
    "dlg_sub_edit": ("修改后会自动重新检查时间冲突与截止风险。", "Adjust details; deadline risks are rechecked automatically."),
    "f_title": ("任务名称", "Task Title"),
    "f_title_ph": ("例如：写完统计实验报告 / 复习英语单词", "e.g. Finish statistics lab / Review vocab"),
    "f_priority": ("优先级", "Priority"),
    "f_schedule": ("指定时间段", "Set a time"),
    "f_deadline": ("截止时间（DDL）", "Deadline"),
    "pick_dl": ("选择日期和时间", "Choose date and time"),
    "more": ("更多选项 · 耗时、优先级、分类、备注", "More options · Duration, priority, category, notes"),
    "less": ("收起更多选项", "Hide options"),
    "add_todo": ("加入待办", "Add to to-do list"),
    "p_today": ("今天", "Today"),
    "p_tomorrow": ("明天", "Tomorrow"),
    "p_plus3": ("+3 天", "+3 days"),
    "p_none": ("不设", "None"),
    "f_duration": ("预计耗时", "Duration"),
    "min_suffix": (" 分钟", " min"),
    "f_energy": ("所需精力", "Energy"),
    "e_low": ("轻松", "Low"),
    "e_medium": ("适中", "Medium"),
    "e_high": ("烧脑", "High"),
    "f_category": ("分类", "Category"),
    "f_notes": ("备注", "Notes"),
    "f_notes_ph": ("要点、页码或拆分思路…", "Details, pages, or breakdown…"),
    "f_locked": ("锁定此时间段", "Lock time slot"),
    "f_locked_hint": ("开启后，AI 自动重排时绝不会移动它。", "AI replanning will never move a locked slot."),
    "cancel": ("取消", "Cancel"),
    "save": ("保存修改", "Save"),
    "create": ("添加到日历", "Add to Calendar"),
    "title_required": ("先写个任务名字吧～", "Please enter a task title first"),
    "urgent_title": ("紧急插入任务", "Urgent Drop-in"),
    "urgent_sub": ("自动腾出今天空档，同时保住你锁定的安排！", "Makes room right away while protecting locked slots!"),
    "urgent_what": ("突然加了什么事？", "What just came up?"),
    "urgent_ph": ("例如：老师临时布置的表格 / 突发小组讨论", "e.g. Urgent form due tonight"),
    "urgent_minutes": ("大约需要多久", "Estimated minutes"),
    "urgent_due": ("最晚什么时候交", "Deadline"),
    "u_in2h": ("2 小时内", "In 2 hours"),
    "u_tonight": ("今晚 21:00", "Tonight 9pm"),
    "u_tomorrow": ("明天", "Tomorrow"),
    "urgent_go": ("马上插入并重排", "Insert & Replan"),
    # Calendar & Timetable
    "today_tag": ("今天", "Today"),
    "back_today": ("回今天", "Today"),
    "prev_week": ("▲ 上一周", "▲ Prev"),
    "next_week": ("▼ 下一周", "▼ Next"),
    "prev_week_h": ("◀ 上周", "◀ Prev"),
    "next_week_h": ("下周 ▶", "Next ▶"),
    "week_fmt": ("{m}月 第{w}周", "{mon} · W{w}"),
    "add_task": ("新建任务", "New Task"),
    "auto_schedule": ("AI 排期", "AI Schedule"),
    "scheduling": ("排期中…", "Scheduling…"),
    "schedule_hint": ("为所有未指定时间的待办安排空档，保留已有日程。排期后可撤销。",
                      "Schedule all open tasks without a time. Existing appointments stay put. You can undo this."),
    "quick_import": ("1-3m 速建", "Quick Import"),
    "tt_vertical": ("竖排时间表", "Vertical"),
    "tt_horizontal": ("横排时间表", "Horizontal"),
    "f_all": ("全部", "All"),
    "f_open": ("待办", "Open"),
    "f_done": ("已完成", "Done"),
    "slot_morning": ("上午", "Morning"),
    "slot_afternoon": ("下午", "Afternoon"),
    "slot_evening": ("晚上", "Evening"),
    "slot_flex": ("待定时间", "Unscheduled"),
    "click_add_slot": ("＋ 点击空白处新建任务", "+ Click to add a task"),
    "empty_day_tip": ("这一天很清爽～ 直接点击上方任意空白时段新建任务，或在「新建任务」里用文字 / 语音 / 拍照速建！",
                      "Clean day! Click any blank time slot above to add a task, or use Quick-Add inside New Task."),
    "empty_day_tip_std": ("这一天暂无安排。点击上方任意时段新建任务，或在「新建任务」中通过文字、语音或截图快速添加。",
                          "No tasks scheduled for this day. Click any time slot above, or use New Task."),
    "dlg_tab_single": ("单个新建", "Single Task"),
    "dlg_tab_quick": ("文字 / 语音 / 拍照速建", "Quick-Add (Text/Voice/Photo)"),
    "dlg_quick_hint": ("粘贴任务清单或上传图片。先预览每项任务的时段，再一起加入日历。",
                       "Paste a task list or upload a photo. Review the time slots before adding the batch."),
    "dlg_quick_ph": ("例如：\n今晚十点前交统计实验报告 45分钟\n明天下午复习英语高频词 30分钟",
                     "e.g.\nFinish statistics report by tonight 10pm 45m\nReview vocab tomorrow afternoon 30m"),
    "dlg_quick_sample": ("填入示例语音", "Insert Voice Sample"),
    "dlg_quick_photo": ("拍照 / 传截图", "Upload Photo"),
    "dlg_quick_empty": ("先输入任务文字或上传一张图片吧～", "Enter some task text or attach a photo first"),
    "act_happy": ("开心", "Happy"),
    "act_shy": ("害羞", "Shy"),
    "act_wink": ("俏皮", "Wink"),
    "act_sleepy": ("犯困", "Sleepy"),
    "act_surprised": ("惊慌", "Shock"),
    # Per-task inline buttons
    "btn_early": ("提前完成", "Done Early"),
    "btn_tomorrow": ("直接顺延一天", "Move a day"),
    "btn_later": ("直接往后推", "Move later"),
    "locked_badge": ("已锁定", "Locked"),
    "del_title": ("删除任务", "Delete Task"),
    "del_msg": ("确定要删除「{title}」吗？", "Delete “{title}”?"),
    "delete": ("删除", "Delete"),
    # Companion & Prominent Status Buttons
    "change_avatar": ("设置", "Settings"),
    "pat_hint": ("点点我打气 ✨", "Click to pat ✨"),
    "status_heading": ("一键告诉 {name}", "Tell {name} Now"),
    "status_heading_std": ("快捷调整", "Quick Replan"),
    "status_sub": ("计划有变？马上帮你动态重排", "Plans shifted? Instant smart replan"),
    "btn_late": ("晚了 {m} 分钟", "Running {m}m Late"),
    "btn_tired": ("有点累了", "Feeling Tired"),
    "btn_tired_std": ("低精力重排", "Low Energy"),
    "btn_tired_on": ("轻松模式中 · 点我重排", "Low Energy · Replan"),
    "btn_tired_on_std": ("低精力中 · 重新排期", "Low Energy · Replan"),
    "btn_urgent": ("紧急插入", "Urgent Drop-in"),
    # Right Rail 2: Pinned ZipZipPipe AI-chans + DDL Radar
    "rail2_avatars": ("已解锁形象 · {n}", "Avatars · {n}"),
    "rail2_agents_std": ("AI 助手", "Assistants"),
    "rail2_auto_hint": ("点击切换到对应的 Agent", "Select an agent"),
    "rail2_radar": ("近期 DDL 雷达", "Upcoming DDLs"),
    "rail2_radar_std": ("近期截止", "Upcoming"),
    "rail2_radar_empty": ("暂无紧急 DDL\n按自己的节奏推进就行", "No urgent DDLs\nProceed at your own pace"),
    "rail2_agent_btn": ("切换接入 Agent", "Switch Agent"),
    "rail2_agent_btn_std": ("管理", "Manage"),
    "stat_open": ("待办", "Open"),
    "stat_due": ("24h急", "<24h"),
    "stat_done": ("今日完成", "Done"),
    "level": ("Lv.{n}", "Lv.{n}"),
    "streak": ("连胜 {n} 天", "{n}d streak"),
    "default_whisper": ("今天想先做哪件事？点击左边空白时间格就能记下来。",
                        "What do you want to start with? Click any blank slot to add a task."),
}

_WEEK_SUN_ZH = ("周日", "周一", "周二", "周三", "周四", "周五", "周六")
_WEEK_SUN_EN = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
_MONTH_EN = ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_CATEGORIES = (
    ("study", "学习", "Study"),
    ("project", "项目", "Project"),
    ("exam", "考试", "Exam"),
    ("life", "生活", "Life"),
    ("other", "其他", "Other"),
)


def _t(key: str, lang: str, **kw) -> str:
    zh, en = _T[key]
    txt = en if normalize_lang(lang) == "en" else zh
    return txt.format(**kw) if kw else txt


def _weekday_label(d: date, lang: str) -> str:
    idx = (d.weekday() + 1) % 7  # 0=Sun..6=Sat
    return _WEEK_SUN_EN[idx] if normalize_lang(lang) == "en" else _WEEK_SUN_ZH[idx]


def _task_day(task: dict, today: date) -> date:
    s = parse_iso(task.get("scheduled_start"))
    if s is not None:
        return s.astimezone(local_tz()).date()
    dl = parse_iso(task.get("deadline"))
    if dl is not None:
        return dl.astimezone(local_tz()).date()
    return today


def _task_period(task: dict) -> str:
    s = parse_iso(task.get("scheduled_start"))
    if s is None:
        return "flex"
    hr = s.astimezone(local_tz()).hour
    if hr < 12:
        return "morning"
    if hr < 18:
        return "afternoon"
    return "evening"


def _time_range_text(task: dict) -> str:
    s = parse_iso(task.get("scheduled_start"))
    e = parse_iso(task.get("scheduled_end"))
    if s is None:
        return ""
    sl = s.astimezone(local_tz())
    if e is not None:
        el = e.astimezone(local_tz())
        return f"{sl:%H:%M}–{el:%H:%M}"
    return f"{sl:%H:%M}"


# ---------------------------------------------------------------------------
# Dialogs: TaskDialog & UrgentDropInDialog
# ---------------------------------------------------------------------------
class TaskDialog(QDialog):
    """Create / Edit normal task dialog, with integrated Quick-Add (Text/Voice/Photo) tab on create."""

    def __init__(
        self,
        task: dict | None = None,
        lang: str = "zh",
        default_start: datetime | None = None,
        start_quick_tab: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._editing = task is not None
        self._task = dict(task or {})
        self._default_start = default_start
        self._quick_img_name = ""
        self._quick_img_bytes: bytes | None = None
        self.setModal(True)
        self.setMinimumWidth(540)
        self.resize(540, 420)
        self.setStyleSheet(f"QDialog {{ background: {COLORS['paper']}; }}")

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(10)

        self._title_lbl = make_label("", "H1")
        self._sub_lbl = make_label("", "Muted", wrap=True)
        root.addWidget(self._title_lbl)
        root.addWidget(self._sub_lbl)

        # Single-task form host (lives inside Tab 0 when creating, or directly in root when editing)
        self._tabs: QTabWidget | None = None
        if not self._editing:
            self._tabs = QTabWidget(self)
            self._tabs.setDocumentMode(True)
            single_page = QWidget(self._tabs)
            single_page.setObjectName("Transparent")
            form_lay = QVBoxLayout(single_page)
            form_lay.setContentsMargins(2, 8, 2, 4)
            form_lay.setSpacing(8)
        else:
            form_lay = root

        # Title
        self._cap_title = make_label("", "Caption")
        self._title_edit = QLineEdit(self)
        self._title_edit.setText(str(self._task.get("title") or ""))
        form_lay.addWidget(self._cap_title)
        form_lay.addWidget(self._title_edit)

        # Deadline
        self._cap_dl = make_label("", "Caption")
        form_lay.addWidget(self._cap_dl)
        dl_row = QHBoxLayout()
        dl_row.setSpacing(6)
        self._deadline_edit = QDateTimeEdit(self)
        self._deadline_edit.setCalendarPopup(True)
        self._deadline_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        existing_dl = parse_iso(self._task.get("deadline"))
        self._has_deadline = existing_dl is not None
        if existing_dl is not None:
            self._deadline_edit.setDateTime(QDateTime(existing_dl.astimezone(local_tz()).replace(tzinfo=None)))
        elif default_start is not None:
            end_of_day = default_start.replace(hour=23, minute=30, second=0, microsecond=0)
            self._deadline_edit.setDateTime(QDateTime(end_of_day.replace(tzinfo=None)))
        else:
            self._deadline_edit.setDateTime(QDateTime(preset_deadline("tomorrow").replace(tzinfo=None)))
        self._pick_dl = make_button("", "SecondaryButton", icon="calendar", icon_size=14)
        self._pick_dl.clicked.connect(lambda: self._apply_dl_preset("custom"))
        self._pick_dl.setVisible(not self._has_deadline)
        self._deadline_edit.setVisible(self._has_deadline)
        dl_row.addWidget(self._pick_dl, 1)
        dl_row.addWidget(self._deadline_edit, 1)

        self._preset_btns: dict[str, QPushButton] = {}
        for pk in ("today", "tomorrow", "plus3", "none"):
            b = make_button("", "ChipButton")
            b.clicked.connect(lambda _=False, k=pk: self._apply_dl_preset(k))
            self._preset_btns[pk] = b
            dl_row.addWidget(b)
        form_lay.addLayout(dl_row)

        self._cap_energy = make_label("", "Caption")
        e_row = QHBoxLayout()
        e_row.setSpacing(6)
        self._energy_btns: dict[str, QPushButton] = {}
        cur_e = str(self._task.get("energy_required") or "medium")
        for ek in ("low", "medium", "high"):
            eb = QPushButton(ek, self)
            eb.setCheckable(True)
            eb.setCursor(Qt.CursorShape.PointingHandCursor)
            eb.clicked.connect(lambda _=False, k=ek: self._select_energy(k))
            self._energy_btns[ek] = eb
            e_row.addWidget(eb)

        form_lay.addWidget(self._cap_energy)
        form_lay.addLayout(e_row)

        # A calendar click only suggests a time if the user opts in.
        existing_start = parse_iso(self._task.get("scheduled_start"))
        self._has_sched = existing_start is not None
        self._cap_sched = make_label("", "Caption")
        self._sched_toggle = ToggleSwitch(self._has_sched, self)
        self._sched_edit = QDateTimeEdit(self)
        self._sched_edit.setCalendarPopup(True)
        self._sched_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        suggested = existing_start or default_start or (now_local().replace(minute=0, second=0, microsecond=0)
                                                       + timedelta(hours=1))
        self._sched_edit.setDateTime(QDateTime(suggested.astimezone(local_tz()).replace(tzinfo=None)))
        self._sched_edit.setVisible(self._has_sched)
        self._sched_toggle.toggled.connect(self._on_sched_toggled)
        sched_row = QHBoxLayout()
        sched_row.addWidget(self._sched_toggle)
        sched_row.addWidget(self._cap_sched)
        sched_row.addStretch(1)
        sched_row.addWidget(self._sched_edit)
        form_lay.addLayout(sched_row)

        lock_box = QFrame(self)
        lock_box.setObjectName("SoftCard")
        ll = QHBoxLayout(lock_box)
        ll.setContentsMargins(12, 8, 12, 8)
        self._lock_title = make_label("", "H3")
        self._lock_hint = make_label("", "Subtle")
        lt = QVBoxLayout()
        lt.setSpacing(1)
        lt.addWidget(self._lock_title)
        lt.addWidget(self._lock_hint)
        self._locked = ToggleSwitch(bool(self._task.get("locked", False)), lock_box)
        ll.addLayout(lt, 1)
        ll.addWidget(self._locked)
        self._lock_box = lock_box
        lock_box.setVisible(self._has_sched)
        form_lay.addWidget(lock_box)

        self._more_btn = make_button("", "GhostButton")
        self._more_btn.setCheckable(True)
        self._more_btn.setChecked(self._editing)
        form_lay.addWidget(self._more_btn)
        self._details = QWidget(self)
        self._details.setVisible(self._editing)
        form_lay.addWidget(self._details)
        self._more_btn.toggled.connect(self._toggle_details)
        details = QVBoxLayout(self._details)
        details.setContentsMargins(0, 0, 0, 0)

        # Duration / Category
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self._cap_dur = make_label("", "Caption")
        self._minutes = QSpinBox(self)
        existing_minutes = int(self._task.get("estimated_minutes") or 45)
        self._minutes.setRange(min(5, existing_minutes), max(480, existing_minutes))
        self._minutes.setSingleStep(15)
        self._minutes.setValue(existing_minutes)

        self._cap_cat = make_label("", "Caption")
        self._category = QComboBox(self)
        cur_cat = str(self._task.get("category") or "study")
        for cid, zh, en in _CATEGORIES:
            self._category.addItem(en if self._lang == "en" else zh, cid)
        if self._category.findData(cur_cat) < 0:
            self._category.addItem(cur_cat, cur_cat)
        self._category.setCurrentIndex(self._category.findData(cur_cat))

        grid.addWidget(self._cap_dur, 0, 0)
        grid.addWidget(self._cap_cat, 0, 1)
        grid.addWidget(self._minutes, 1, 0)
        grid.addWidget(self._category, 1, 1)
        details.addLayout(grid)

        # Priority
        self._cap_prio = make_label("", "Caption")
        details.addWidget(self._cap_prio)
        prio_row = QHBoxLayout()
        prio_row.setSpacing(6)
        self._prio_btns: dict[str, QPushButton] = {}
        cur_p = str(self._task.get("priority") or "P2")
        for key in ("P0", "P1", "P2", "P3"):
            btn = QPushButton(key, self)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._select_prio(k))
            self._prio_btns[key] = btn
            prio_row.addWidget(btn)
        prio_row.addStretch(1)
        details.addLayout(prio_row)

        # Notes
        self._cap_notes = make_label("", "Caption")
        self._notes = QPlainTextEdit(self)
        self._notes.setFixedHeight(56)
        self._notes.setPlainText(str(self._task.get("notes") or ""))
        details.addWidget(self._cap_notes)
        details.addWidget(self._notes)

        # Integrated Tab 1: Quick-Add (Text / Voice / Photo) as normal tasks!
        self._quick_edit: QPlainTextEdit | None = None
        self._quick_hint_lbl: QLabel | None = None
        self._quick_sample_btn: QPushButton | None = None
        self._quick_photo_btn: QPushButton | None = None
        self._quick_photo_lbl: QLabel | None = None
        if self._tabs is not None:
            quick_page = QWidget(self._tabs)
            quick_page.setObjectName("Transparent")
            ql = QVBoxLayout(quick_page)
            ql.setContentsMargins(4, 10, 4, 6)
            ql.setSpacing(10)

            self._quick_hint_lbl = make_label("", "Muted", wrap=True)
            ql.addWidget(self._quick_hint_lbl)

            self._quick_edit = QPlainTextEdit(quick_page)
            self._quick_edit.setMinimumHeight(170)
            ql.addWidget(self._quick_edit, 1)

            qrow = QHBoxLayout()
            qrow.setSpacing(8)
            self._quick_sample_btn = make_button("", "ChipButton", icon="wave", icon_color=COLORS["info"], icon_size=13)
            self._quick_sample_btn.clicked.connect(self._fill_voice_sample)
            self._quick_photo_btn = make_button("", "SecondaryButton", icon="image", icon_color=COLORS["brand"], icon_size=14)
            self._quick_photo_btn.clicked.connect(self._pick_quick_photo)
            self._quick_photo_lbl = make_label("", "Subtle")
            qrow.addWidget(self._quick_sample_btn)
            qrow.addWidget(self._quick_photo_btn)
            qrow.addWidget(self._quick_photo_lbl, 1)
            ql.addLayout(qrow)

            self._tabs.addTab(single_page, "")
            self._tabs.addTab(quick_page, "")
            if start_quick_tab:
                self._tabs.setCurrentIndex(1)
            root.addWidget(self._tabs, 1)

        # Footer
        self._error = make_label("", "ErrorText")
        foot = QHBoxLayout()
        foot.addWidget(self._error, 1)
        self._cancel_btn = make_button("", "GhostButton")
        self._cancel_btn.clicked.connect(self.reject)
        self._ok_btn = make_button("", "PrimaryButton", icon="check", icon_size=15)
        self._ok_btn.setDefault(True)
        self._ok_btn.clicked.connect(self._on_accept)
        foot.addWidget(self._cancel_btn)
        foot.addWidget(self._ok_btn)
        root.addLayout(foot)

        self._select_prio(cur_p)
        self._select_energy(cur_e)
        self.set_language(self._lang)
        if self._tabs is not None:
            self._tabs.currentChanged.connect(lambda _: self._update_submit_label())
        if start_quick_tab and self._quick_edit is not None:
            self._quick_edit.setFocus()
        else:
            self._title_edit.setFocus()

    def _fill_voice_sample(self) -> None:
        if self._quick_edit is None:
            return
        sample = (
            "Finish AP Statistics report tonight 9pm 45m; Review English vocab tomorrow afternoon 30m"
            if self._lang == "en"
            else "今晚九点前写完统计实验报告 45分钟；明天下午复习英语高频词 30分钟"
        )
        self._quick_edit.setPlainText(sample)

    def _pick_quick_photo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            _t("dlg_quick_photo", self._lang),
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if path and os.path.isfile(path):
            try:
                with open(path, "rb") as fh:
                    self._quick_img_bytes = fh.read()
                self._quick_img_name = os.path.basename(path)
                if self._quick_photo_lbl is not None:
                    self._quick_photo_lbl.setText(f"✓ {self._quick_img_name}")
            except OSError:
                pass

    def _on_sched_toggled(self, checked: bool) -> None:
        self._has_sched = checked
        self._sched_edit.setVisible(checked)
        self._lock_box.setVisible(checked)
        self._update_submit_label()
        self.adjustSize()

    def _toggle_details(self, checked: bool) -> None:
        self._details.setVisible(checked)
        self._more_btn.setText(_t("less" if checked else "more", self._lang))
        self.adjustSize()

    def _select_prio(self, key: str) -> None:
        for k, btn in self._prio_btns.items():
            on = k == key
            btn.setChecked(on)
            st = PRIORITY_STYLES[k]
            if on:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {st['fg']}; color: #FFFFFF; border: 2px solid {COLORS['line']};"
                    f" border-bottom: 3px solid {COLORS['line']}; border-radius: 10px; padding: 5px 11px; font-weight: 800; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {st['bg']}; color: {st['text']}; border: 1.5px solid {st['border']};"
                    f" border-radius: 10px; padding: 5px 11px; font-weight: 700; }}"
                )

    def _select_energy(self, key: str) -> None:
        for k, btn in self._energy_btns.items():
            on = k == key
            btn.setChecked(on)
            if on:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {COLORS['lavender']}; color: #FFFFFF; border: 2px solid {COLORS['line']};"
                    f" border-radius: 10px; padding: 5px 12px; font-weight: 800; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {COLORS['surface']}; color: {COLORS['ink']}; border: 1.5px solid #DCCEC2;"
                    f" border-radius: 10px; padding: 5px 12px; font-weight: 700; }}"
                )

    def _apply_dl_preset(self, key: str) -> None:
        self._has_deadline = key != "none"
        self._pick_dl.setVisible(not self._has_deadline)
        self._deadline_edit.setVisible(self._has_deadline)
        if key == "none":
            return
        if key == "custom":
            self._deadline_edit.setFocus()
            self._deadline_edit.setCurrentSection(QDateTimeEdit.Section.DaySection)
            return
        dt = preset_deadline(key)
        self._deadline_edit.setDateTime(QDateTime(dt.astimezone(local_tz()).replace(tzinfo=None)))

    def _on_accept(self) -> None:
        if self._tabs is not None and self._tabs.currentIndex() == 1:
            txt = self._quick_edit.toPlainText().strip() if self._quick_edit is not None else ""
            if not txt and not self._quick_img_bytes:
                self._error.setText(_t("dlg_quick_empty", self._lang))
                return
            self.accept()
            return
        if not self._title_edit.text().strip():
            self._error.setText(_t("title_required", self._lang))
            set_prop(self._title_edit, "error", True)
            self._title_edit.setFocus()
            return
        self.accept()

    def get_payload(self) -> dict:
        if self._tabs is not None and self._tabs.currentIndex() == 1:
            return {
                "_quick_batch": True,
                "text": self._quick_edit.toPlainText().strip() if self._quick_edit is not None else "",
                "image_filename": self._quick_img_name,
                "image_bytes": self._quick_img_bytes,
                "default_start": to_iso(self._default_start) if self._default_start is not None else None,
            }
        priority = next((k for k, b in self._prio_btns.items() if b.isChecked()), "P2")
        energy = next((k for k, b in self._energy_btns.items() if b.isChecked()), "medium")
        sched = None
        if self._has_sched:
            dt: datetime = self._sched_edit.dateTime().toPython()
            sched = to_iso(dt.replace(second=0, microsecond=0))
        deadline = None
        if self._has_deadline:
            dt2: datetime = self._deadline_edit.dateTime().toPython()
            deadline = to_iso(dt2.replace(second=0, microsecond=0))
        category = self._category.currentData() or "study"
        return {
            "title": self._title_edit.text().strip(),
            "notes": self._notes.toPlainText().strip(),
            "category": category,
            "priority": priority,
            "scheduled_start": sched,
            "deadline": deadline,
            "estimated_minutes": int(self._minutes.value()),
            "energy_required": energy,
            "locked": self._has_sched and self._locked.isChecked(),
        }

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self.setWindowTitle(_t("dlg_edit" if self._editing else "dlg_new", self._lang))
        self._title_lbl.setText(_t("dlg_edit" if self._editing else "dlg_new", self._lang))
        self._sub_lbl.setText(_t("dlg_sub_edit" if self._editing else "dlg_sub_new", self._lang))
        self._cap_title.setText(_t("f_title", self._lang))
        self._title_edit.setPlaceholderText(_t("f_title_ph", self._lang))
        self._cap_prio.setText(_t("f_priority", self._lang))
        for k, btn in self._prio_btns.items():
            btn.setText(PRIORITY_STYLES[k]["label_en" if self._lang == "en" else "label_zh"])
        self._cap_sched.setText(_t("f_schedule", self._lang))
        self._cap_dl.setText(_t("f_deadline", self._lang))
        self._pick_dl.setText(_t("pick_dl", self._lang))
        self._more_btn.setText(_t("less" if self._more_btn.isChecked() else "more", self._lang))
        for k, btn in self._preset_btns.items():
            btn.setText(_t({"today": "p_today", "tomorrow": "p_tomorrow", "plus3": "p_plus3", "none": "p_none"}[k], self._lang))
        self._cap_dur.setText(_t("f_duration", self._lang))
        self._minutes.setSuffix(_t("min_suffix", self._lang))
        self._cap_cat.setText(_t("f_category", self._lang))
        for idx, (_cid, zh, en) in enumerate(_CATEGORIES):
            self._category.setItemText(idx, en if self._lang == "en" else zh)
        self._cap_energy.setText(_t("f_energy", self._lang))
        for ek, btn in self._energy_btns.items():
            btn.setText(_t(f"e_{ek}", self._lang))
        self._cap_notes.setText(_t("f_notes", self._lang))
        self._notes.setPlaceholderText(_t("f_notes_ph", self._lang))
        self._lock_title.setText(_t("f_locked", self._lang))
        self._lock_hint.setText(_t("f_locked_hint", self._lang))
        self._cancel_btn.setText(_t("cancel", self._lang))
        self._update_submit_label()
        if self._tabs is not None:
            self._tabs.setTabText(0, _t("dlg_tab_single", self._lang))
            self._tabs.setTabText(1, _t("dlg_tab_quick", self._lang))
            if self._quick_hint_lbl is not None:
                self._quick_hint_lbl.setText(_t("dlg_quick_hint", self._lang))
            if self._quick_edit is not None:
                self._quick_edit.setPlaceholderText(_t("dlg_quick_ph", self._lang))
            if self._quick_sample_btn is not None:
                self._quick_sample_btn.setText(_t("dlg_quick_sample", self._lang))
            if self._quick_photo_btn is not None:
                self._quick_photo_btn.setText(_t("dlg_quick_photo", self._lang))


    def _update_submit_label(self) -> None:
        if self._tabs is not None and self._tabs.currentIndex() == 1:
            self._ok_btn.setText("Preview schedule" if self._lang == "en" else "预览排期")
        else:
            action = "save" if self._editing else ("create" if self._has_sched else "add_todo")
            self._ok_btn.setText(_t(action, self._lang))


class UrgentDropInDialog(QDialog):
    """Compact 2D modal for inserting a surprise urgent task."""

    def __init__(self, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._deadline_key = "in2h"
        self.setModal(True)
        self.resize(440, 310)
        self.setStyleSheet(f"QDialog {{ background: {COLORS['paper']}; }}")
        self.setWindowTitle(_t("urgent_title", self._lang))

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(10)

        root.addWidget(make_label(_t("urgent_title", self._lang), "H1"))
        root.addWidget(make_label(_t("urgent_sub", self._lang), "Muted", wrap=True))

        root.addWidget(make_label(_t("urgent_what", self._lang), "Caption"))
        self._title_edit = QLineEdit(self)
        self._title_edit.setPlaceholderText(_t("urgent_ph", self._lang))
        root.addWidget(self._title_edit)

        row = QHBoxLayout()
        row.setSpacing(10)
        c1 = QVBoxLayout()
        c1.addWidget(make_label(_t("urgent_minutes", self._lang), "Caption"))
        self._minutes = QSpinBox(self)
        self._minutes.setRange(10, 240)
        self._minutes.setSingleStep(10)
        self._minutes.setValue(30)
        self._minutes.setSuffix(_t("min_suffix", self._lang))
        c1.addWidget(self._minutes)

        c2 = QVBoxLayout()
        c2.addWidget(make_label(_t("urgent_due", self._lang), "Caption"))
        pr = QHBoxLayout()
        pr.setSpacing(6)
        self._dl_btns: dict[str, QPushButton] = {}
        for k, tk in (("in2h", "u_in2h"), ("tonight", "u_tonight"), ("tomorrow", "u_tomorrow")):
            b = QPushButton(_t(tk, self._lang), self)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, key=k: self._select_dl(key))
            self._dl_btns[k] = b
            pr.addWidget(b)
        c2.addLayout(pr)
        row.addLayout(c1)
        row.addLayout(c2, 1)
        root.addLayout(row)

        self._err = make_label("", "ErrorText")
        foot = QHBoxLayout()
        foot.addWidget(self._err, 1)
        cancel = make_button(_t("cancel", self._lang), "GhostButton")
        cancel.clicked.connect(self.reject)
        go = make_button(_t("urgent_go", self._lang), "PrimaryButton", icon="bolt", icon_size=15)
        go.clicked.connect(self._accept)
        foot.addWidget(cancel)
        foot.addWidget(go)
        root.addLayout(foot)

        self._select_dl("in2h")
        self._title_edit.setFocus()

    def _select_dl(self, key: str) -> None:
        self._deadline_key = key
        for k, b in self._dl_btns.items():
            on = k == key
            b.setChecked(on)
            b.setStyleSheet(
                f"QPushButton {{ background: {COLORS['coral'] if on else COLORS['surface']};"
                f" color: {'#FFFFFF' if on else COLORS['ink']};"
                f" border: {'2px' if on else '1.5px'} solid {COLORS['line'] if on else '#DCCEC2'};"
                f" border-radius: 10px; padding: 5px 10px; font-weight: 700; }}"
            )

    def _accept(self) -> None:
        if not self._title_edit.text().strip():
            self._err.setText(_t("title_required", self._lang))
            return
        self.accept()

    def get_payload(self) -> dict:
        if self._deadline_key == "in2h":
            dl = now_local() + timedelta(hours=2)
        elif self._deadline_key == "tonight":
            dl = now_local().replace(hour=21, minute=0, second=0, microsecond=0)
            if dl <= now_local():
                dl = now_local() + timedelta(hours=2)
        else:
            dl = preset_deadline("tomorrow")
        return {
            "urgent_title": self._title_edit.text().strip(),
            "urgent_deadline": to_iso(dl),
            "minutes_delta": int(self._minutes.value()),
        }


# ---------------------------------------------------------------------------
# Cute 2D Task Card (with inline '提前完成' / '推到明天' / '推到后面' at back)
# ---------------------------------------------------------------------------
class TaskCardWidget(QFrame):
    complete_clicked = Signal(str)
    early_complete_clicked = Signal(str)
    push_tomorrow_clicked = Signal(str)
    push_later_clicked = Signal(str)
    lock_clicked = Signal(str)
    edit_clicked = Signal(dict)
    delete_clicked = Signal(str)
    focus_clicked = Signal(str)

    def __init__(self, task: dict, lang: str = "zh", compact: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._task = dict(task)
        self._lang = normalize_lang(lang)
        self._compact = compact
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._build()

    def task_id(self) -> str:
        return str(self._task.get("id") or "")

    def task(self) -> dict:
        return dict(self._task)

    def _build(self) -> None:
        task = self._task
        lang = self._lang
        done = task.get("status") == "done"
        prio = str(task.get("priority") or "P2")
        pst = PRIORITY_STYLES.get(prio, PRIORITY_STYLES["P2"])
        locked = bool(task.get("locked"))

        bg = "#FAF6F1" if done else COLORS["surface"]
        border = "#C9BEB5" if done else COLORS["line"]
        depth = "#E5D6C8" if done else pst["fg"]
        self.setStyleSheet(
            f"QFrame#CuteTaskCard {{ background: {bg}; border: 1.8px solid {border};"
            f" border-left: 6px solid {pst['fg']}; border-bottom: 3px solid {depth}; border-radius: 13px; }}"
            f"QFrame#CuteTaskCard:hover {{ background: #FFFDF8; border-color: {COLORS['line']}; }}"
            "QLabel { border: none; background: transparent; }"
        )
        self.setObjectName("CuteTaskCard")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8 if self._compact else 11, 8 if self._compact else 9, 8 if self._compact else 11, 8 if self._compact else 9)
        outer.setSpacing(5 if self._compact else 6)

        # Row 1: Check + Title + Per-task Quick Actions at the Back
        top = QHBoxLayout()
        top.setSpacing(8)

        check = QPushButton("✓" if done else "", self)
        check.setFixedSize(24, 24)
        check.setCursor(Qt.CursorShape.PointingHandCursor)
        check.setStyleSheet(
            f"QPushButton {{ background: {COLORS['brand'] if done else '#FFFFFF'}; color: #FFFFFF;"
            f" border: 2px solid {COLORS['line']}; border-radius: 12px; font-weight: 900; font-size: 12px; padding: 0; }}"
            f"QPushButton:hover {{ background: {COLORS['brand_soft'] if not done else COLORS['brand_hover']}; }}"
        )
        check.clicked.connect(lambda: self.complete_clicked.emit(self.task_id()))
        install_motion(check, rest_y=1.0, hover_y=3.5, press_y=0.0)
        top.addWidget(check, 0, Qt.AlignmentFlag.AlignVCenter)

        # Priority cute pill
        p_lbl = QLabel(prio, self)
        style_pill(p_lbl, pst["text"], pst["bg"], bold=True, border=pst["border"])
        top.addWidget(p_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        # Title
        title_txt = str(task.get("title") or "")
        if self._compact:
            title_lbl = QLabel(title_txt, self)
            title_lbl.setWordWrap(True)
        else:
            title_lbl = ElidedLabel(title_txt, "H3", self)
        if done:
            title_lbl.setStyleSheet(f"color: {COLORS['subtle']}; text-decoration: line-through; font-weight: 600;")
        else:
            title_lbl.setStyleSheet(f"color: {COLORS['ink']}; font-size: 13px; font-weight: 800;")
        top.addWidget(title_lbl, 1)

        # Per-Task Action Buttons RIGHT AT THE BACK OF EACH TASK (when open & not compact horizontal column)
        if not done and not self._compact:
            for lbl_key, bg_c, fg_c, sig in (
                ("btn_early", COLORS["mint_soft"], COLORS["brand_text"], self.early_complete_clicked),
                ("btn_tomorrow", COLORS["peach_soft"], COLORS["peach_text"], self.push_tomorrow_clicked),
                ("btn_later", COLORS["sky_soft"], COLORS["sky_text"], self.push_later_clicked),
            ):
                b = QPushButton(_t(lbl_key, lang), self)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setStyleSheet(
                    f"QPushButton {{ background: {bg_c}; color: {fg_c}; border: 1.5px solid {COLORS['line']};"
                    f" border-bottom: 2.5px solid {COLORS['line']}; border-radius: 9px; padding: 3px 8px; font-size: 11px; font-weight: 800; }}"
                    f"QPushButton:hover {{ background: {COLORS['lemon_soft']}; }}"
                )
                b.clicked.connect(lambda _=False, s=sig: s.emit(self.task_id()))
                install_motion(b, rest_y=1.0, hover_y=4.0, press_y=0.0)
                top.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)

        # Compact icons: lock, edit, delete (on Row 1 for vertical, on bottom row for compact horizontal)
        lock_btn = make_icon_button(
            "lock" if locked else "unlock",
            _t("locked_badge", lang),
            COLORS["brand"] if locked else COLORS["subtle"],
            14,
            self,
        )
        lock_btn.setVisible(locked or bool(task.get("scheduled_start")))
        lock_btn.clicked.connect(lambda: self.lock_clicked.emit(self.task_id()))
        install_motion(lock_btn, rest_y=0.5, hover_y=3.0, press_y=0.0)
        edit_btn = make_icon_button("edit", _t("dlg_edit", lang), COLORS["muted"], 14, self)
        edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self.task()))
        install_motion(edit_btn, rest_y=0.5, hover_y=3.0, press_y=0.0)
        del_btn = make_icon_button("trash", _t("delete", lang), COLORS["coral"], 14, self)
        del_btn.clicked.connect(self._confirm_delete)
        install_motion(del_btn, rest_y=0.5, hover_y=3.0, press_y=0.0)
        if not self._compact:
            top.addWidget(lock_btn)
            top.addWidget(edit_btn)
            top.addWidget(del_btn)
        outer.addLayout(top)

        energy_chip = QLabel(_t(f"e_{task.get('energy_required') or 'medium'}", lang), self)
        style_pill(energy_chip, COLORS["brand_text"], COLORS["brand_soft"], bold=False)

        # Row 2: Metadata chips (deterministic rows in compact 3-column horizontal timetable; FlowLayout in vertical)
        if self._compact:
            r1 = QHBoxLayout()
            r1.setContentsMargins(2, 0, 0, 0)
            r1.setSpacing(4)
            tr = _time_range_text(task)
            if tr:
                chip = QLabel(f"🕒 {tr}", self)
                style_pill(chip, COLORS["sky_text"], COLORS["sky_soft"], bold=True, border="#C4DEFF")
                r1.addWidget(chip)
            dur = int(task.get("estimated_minutes") or 0)
            if dur:
                dchip = QLabel(format_minutes(dur, lang), self)
                style_pill(dchip, COLORS["muted"], COLORS["soft"], bold=False)
                r1.addWidget(dchip)
            r1.addWidget(energy_chip)
            r1.addStretch(1)
            if r1.count() > 1:
                outer.addLayout(r1)

            r2 = QHBoxLayout()
            r2.setContentsMargins(2, 0, 0, 0)
            r2.setSpacing(4)
            dl = task.get("deadline")
            if dl:
                cd_text, _urgent = format_countdown(dl, lang)
                if cd_text:
                    dl_chip = QLabel(cd_text, self)
                    style_pill(dl_chip, COLORS["peach_text"], COLORS["peach_soft"], bold=True)
                    r2.addWidget(dl_chip)
            risk = str(task.get("risk_flag") or "none")
            if risk != "none" and risk in RISK_STYLES:
                rst = RISK_STYLES[risk]
                r_chip = QLabel(rst["label_en" if lang == "en" else "label_zh"], self)
                style_pill(r_chip, rst["fg"], rst["bg"], bold=True)
                if task.get("risk_reason"):
                    r_chip.setToolTip(str(task["risk_reason"]))
                r2.addWidget(r_chip)
            if locked:
                l_chip = QLabel(f"🔒", self)
                l_chip.setToolTip(_t("locked_badge", lang))
                style_pill(l_chip, COLORS["brand_text"], COLORS["brand_soft"], bold=True)
                r2.addWidget(l_chip)
            r2.addStretch(1)
            if r2.count() > 1:
                outer.addLayout(r2)

            if not done:
                act1 = QHBoxLayout()
                act1.setContentsMargins(2, 2, 0, 0)
                act1.setSpacing(4)
                for lbl_key, bg_c, fg_c, sig in (
                    ("btn_early", COLORS["mint_soft"], COLORS["brand_text"], self.early_complete_clicked),
                    ("btn_tomorrow", COLORS["peach_soft"], COLORS["peach_text"], self.push_tomorrow_clicked),
                    ("btn_later", COLORS["sky_soft"], COLORS["sky_text"], self.push_later_clicked),
                ):
                    b = QPushButton(_t(lbl_key, lang), self)
                    b.setCursor(Qt.CursorShape.PointingHandCursor)
                    b.setStyleSheet(
                        f"QPushButton {{ background: {bg_c}; color: {fg_c}; border: 1.4px solid {COLORS['line']};"
                        f" border-radius: 7px; padding: 2px 5px; font-size: 10px; font-weight: 800; }}"
                        f"QPushButton:hover {{ background: {COLORS['lemon_soft']}; }}"
                    )
                    b.clicked.connect(lambda _=False, s=sig: s.emit(self.task_id()))
                    install_motion(b, rest_y=0.8, hover_y=3.2, press_y=0.0)
                    act1.addWidget(b)
                act1.addStretch(1)
                outer.addLayout(act1)

            act2 = QHBoxLayout()
            act2.setContentsMargins(2, 0, 0, 0)
            act2.setSpacing(4)
            act2.addStretch(1)
            act2.addWidget(lock_btn)
            act2.addWidget(edit_btn)
            act2.addWidget(del_btn)
            outer.addLayout(act2)
        else:
            meta_wrap = QWidget(self)
            meta_wrap.setObjectName("Transparent")
            meta_row = FlowLayout(meta_wrap, h_spacing=5, v_spacing=4)
            meta_row.setContentsMargins(32, 0, 0, 0)

            tr = _time_range_text(task)
            if tr:
                chip = QLabel(f"🕒 {tr}", meta_wrap)
                style_pill(chip, COLORS["sky_text"], COLORS["sky_soft"], bold=True, border="#C4DEFF")
                meta_row.addWidget(chip)

            dur = int(task.get("estimated_minutes") or 0)
            if dur:
                dchip = QLabel(format_minutes(dur, lang), meta_wrap)
                style_pill(dchip, COLORS["muted"], COLORS["soft"], bold=False)
                meta_row.addWidget(dchip)
            meta_row.addWidget(energy_chip)

            dl = task.get("deadline")
            if dl:
                cd_text, _urgent = format_countdown(dl, lang)
                if cd_text:
                    dl_chip = QLabel(cd_text, meta_wrap)
                    style_pill(dl_chip, COLORS["peach_text"], COLORS["peach_soft"], bold=True)
                    meta_row.addWidget(dl_chip)

            risk = str(task.get("risk_flag") or "none")
            if risk != "none" and risk in RISK_STYLES:
                rst = RISK_STYLES[risk]
                r_chip = QLabel(rst["label_en" if lang == "en" else "label_zh"], meta_wrap)
                style_pill(r_chip, rst["fg"], rst["bg"], bold=True)
                if task.get("risk_reason"):
                    r_chip.setToolTip(str(task["risk_reason"]))
                meta_row.addWidget(r_chip)

            if locked:
                l_chip = QLabel(f"🔒 {_t('locked_badge', lang)}", meta_wrap)
                style_pill(l_chip, COLORS["brand_text"], COLORS["brand_soft"], bold=True)
                meta_row.addWidget(l_chip)

            outer.addWidget(meta_wrap)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        # Keep clicks on card text/chips from bubbling into the blank slot zone behind it.
        event.accept()

    def _confirm_delete(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(_t("del_title", self._lang))
        box.setText(_t("del_msg", self._lang, title=self._task.get("title", "")))
        box.setInformativeText("This clears scheduling undo history. You cannot undo this deletion."
                               if self._lang == "en" else "手动删除会清空排期撤销记录，删除后无法撤销。")
        ok = box.addButton(_t("delete", self._lang), QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(_t("cancel", self._lang), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is ok:
            self.delete_clicked.emit(self.task_id())


# ---------------------------------------------------------------------------
# Small Calendar Day Cell (Sun -> Sat)
# ---------------------------------------------------------------------------
class _MiniDayCell(QFrame):
    clicked = Signal(object)  # datetime.date

    def __init__(
        self,
        day: date,
        *,
        is_today: bool,
        is_selected: bool,
        task_priorities: list[str],
        lang: str,
        horizontal: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.day = day
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if horizontal:
            self.setMinimumHeight(60)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.setMinimumHeight(54)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        if is_selected:
            bg = COLORS["lemon_soft"]
            border = COLORS["line"]
            depth = COLORS["line"]
            bw = 2
            db = 4
        elif is_today:
            bg = COLORS["brand_soft"]
            border = COLORS["brand"]
            depth = COLORS["brand"]
            bw = 2
            db = 3
        else:
            bg = COLORS["surface"]
            border = "#D8C8BC"
            depth = "#E5D6C8"
            bw = 1.5
            db = 2.5

        self.setStyleSheet(
            f"QFrame#MiniDay {{ background: {bg}; border: {bw}px solid {border};"
            f" border-bottom: {db}px solid {depth}; border-radius: 13px; }}"
            f"QFrame#MiniDay:hover {{ background: {COLORS['soft'] if not is_selected else COLORS['lemon_soft']}; border-color: {COLORS['line']}; }}"
            "QLabel { border: none; background: transparent; }"
        )
        self.setObjectName("MiniDay")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(9, 6, 9, 6)
        lay.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(4)
        wk = QLabel(_weekday_label(day, lang), self)
        wk.setStyleSheet(f"color: {COLORS['ink'] if is_selected else COLORS['muted']}; font-size: 11px; font-weight: 800;")
        top.addWidget(wk)
        top.addStretch(1)
        if is_today:
            tg = QLabel(_t("today_tag", lang), self)
            style_pill(tg, "#FFFFFF", COLORS["brand"], bold=True)
            tg.setStyleSheet(
                f"QLabel {{ color: #FFFFFF; background: {COLORS['brand']}; border-radius: 7px;"
                " padding: 1px 5px; font-size: 9.5px; font-weight: 800; }"
            )
            top.addWidget(tg)
        lay.addLayout(top)

        bot = QHBoxLayout()
        bot.setSpacing(5)
        num = QLabel(str(day.day), self)
        num.setStyleSheet(f"color: {COLORS['ink']}; font-size: 18px; font-weight: 900;")
        bot.addWidget(num)
        bot.addStretch(1)

        # Cute colored dots representing tasks on this day
        if task_priorities:
            dot_box = QHBoxLayout()
            dot_box.setSpacing(3)
            for p in task_priorities[:4]:
                dot = QLabel(self)
                dot.setFixedSize(7, 7)
                c = PRIORITY_STYLES.get(p, PRIORITY_STYLES["P2"])["fg"]
                dot.setStyleSheet(f"background: {c}; border-radius: 3.5px;")
                dot_box.addWidget(dot)
            if len(task_priorities) > 4:
                more = QLabel(f"+{len(task_priorities)-4}", self)
                more.setStyleSheet(f"color: {COLORS['muted']}; font-size: 10px; font-weight: 800;")
                dot_box.addWidget(more)
            bot.addLayout(dot_box)
        lay.addLayout(bot)
        install_motion(
            self,
            rest_y=1.5,
            hover_y=5.0,
            press_y=0.0,
            shadow_color=COLORS["brand"] if is_today and not is_selected else COLORS["depth"],
        )

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.day)
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# Clickable Blank Time-Slot Band inside the Giant Center Day Cell
# ---------------------------------------------------------------------------
class _ClickableSlotZone(QFrame):
    """A time-segmented timetable lane whose blank space creates a new task at that slot."""

    blank_clicked = Signal(int)  # default start hour

    def __init__(
        self,
        *,
        title: str,
        time_range: str,
        accent: str,
        soft_bg: str,
        default_hour: int,
        empty_hint: str,
        horizontal: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._default_hour = default_hour
        self._horizontal = horizontal
        self.setObjectName("SlotZone")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QFrame#SlotZone {{ background: rgba(255, 255, 255, 0.88); border: 1.5px dashed #D6C4B4;"
            f" border-radius: 14px; }}"
            f"QFrame#SlotZone:hover {{ background: {soft_bg}; border: 1.8px solid {accent}; }}"
            "QLabel { border: none; background: transparent; }"
        )

        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(8 if horizontal else 12, 9 if horizontal else 10, 8 if horizontal else 12, 9 if horizontal else 10)
        self.root.setSpacing(7 if horizontal else 8)

        head = QHBoxLayout()
        head.setSpacing(8)
        dot = QLabel(self)
        dot.setFixedSize(10, 10)
        dot.setStyleSheet(f"background: {accent}; border: 1.5px solid {COLORS['line']}; border-radius: 5px;")
        lbl = QLabel(title, self)
        lbl.setStyleSheet(f"color: {COLORS['ink']}; font-size: 13px; font-weight: 900;")
        rng = QLabel(time_range, self)
        rng.setStyleSheet(f"color: {COLORS['muted']}; font-size: 11px; font-weight: 700;")
        head.addWidget(dot)
        head.addWidget(lbl)
        head.addWidget(rng)
        head.addStretch(1)
        plus = QLabel("＋", self)
        plus.setStyleSheet(f"color: {accent}; font-size: 15px; font-weight: 900;")
        head.addWidget(plus)
        self.root.addLayout(head)

        self.cards_lay = QVBoxLayout()
        self.cards_lay.setSpacing(7)
        self.root.addLayout(self.cards_lay)

        self._hint = QLabel(empty_hint, self)
        self._hint.setWordWrap(True)
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setStyleSheet(
            f"color: {COLORS['subtle']}; font-size: 11.5px; font-weight: 700; padding: 10px 6px;"
        )
        self.root.addWidget(self._hint)
        if horizontal:
            self.root.addStretch(1)

    def add_card(self, card: QWidget) -> None:
        self._hint.setStyleSheet(
            f"color: {COLORS['subtle']}; font-size: 10.5px; font-weight: 700; padding: 3px 4px;"
        )
        self.cards_lay.addWidget(card)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            # Only trigger when clicking blank zone (not bubbling from an interactive child button)
            child = self.childAt(event.position().toPoint())
            if child is None or child is self._hint or isinstance(child, QLabel):
                self.blank_clicked.emit(self._default_hour)
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# Giant Center Notebook Frame (subtle dot-grid paper inside crisp 2px ink border)
# ---------------------------------------------------------------------------
class _NotebookCenterCard(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("NotebookCenter")
        self.setStyleSheet(
            f"QFrame#NotebookCenter {{ background: transparent; border: 2.2px solid {COLORS['line']};"
            f" border-bottom: 5px solid {COLORS['line']}; border-radius: 20px; }}"
        )

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        inner = QRectF(self.rect()).adjusted(2, 2, -2, -5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFDF9"))
        p.drawRoundedRect(inner, 18, 18)
        paint_dot_grid(p, inner.adjusted(8, 8, -8, -8), spacing=20.0, color="#EFE2D2", radius=1.15)
        p.end()
        super().paintEvent(event)


class _WeekEdgeZone(QFrame):
    """Minimal clickable zone to jump prev/next week."""

    clicked = Signal()

    def __init__(self, hint: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("WeekEdgeZone")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet(
            f"QFrame#WeekEdgeZone {{ background: rgba(255, 253, 248, 0.35); border: 1.5px dashed transparent;"
            f" border-radius: 12px; }}"
            f"QFrame#WeekEdgeZone:hover {{ background: {COLORS['lemon_soft']}; border: 1.5px dashed {COLORS['line']}; }}"
            "QLabel { border: none; background: transparent; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl = QLabel(hint, self)
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl.setStyleSheet(f"color: {COLORS['subtle']}; font-size: 10.5px; font-weight: 800;")
        lay.addWidget(self._lbl)
        install_motion(self, rest_y=0.0, hover_y=3.0, press_y=0.0, shadow_color=COLORS["depth"])

    def set_hint(self, text: str) -> None:
        self._lbl.setText(text)
        self.setToolTip(text)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._lbl.setStyleSheet(f"color: {COLORS['ink']}; font-size: 11px; font-weight: 900;")
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._lbl.setStyleSheet(f"color: {COLORS['subtle']}; font-size: 10.5px; font-weight: 800;")
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# Right Rail 2 Cards: Pinned ZipZipPipe AI-chan Quick Tiles & Upcoming DDL Radar
# ---------------------------------------------------------------------------
class _QuickAvatarTile(QFrame):
    """Compact 2D sticker tile for one of the ZipZipPipe AI-chans."""

    clicked = Signal(str)

    def __init__(
        self,
        meta: dict,
        *,
        active: bool,
        lang: str,
        tile_height: int = 54,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._avatar_id = str(meta["id"])
        accent = str(meta.get("accent") or COLORS["brand"])
        soft_bg = str(meta.get("soft_bg") or COLORS["soft"])
        call_txt = str(meta.get("call_en" if lang == "en" else "call_zh") or meta["id"])
        full_name = str(meta.get("name_en" if lang == "en" else "name_zh") or call_txt)
        tag = str(meta.get("tag_en" if lang == "en" else "tag_zh") or "")

        self.setObjectName("QuickAvatarTile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if active_ui_mode() == "standard":
            self.setFixedHeight(38)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.setToolTip(full_name)
            bg = soft_bg if active else COLORS["surface"]
            border = COLORS["line"] if active else "#DFCFC2"
            depth = accent if active else "#E5D6C8"
            bw = "2px" if active else "1.5px"
            db = "3px" if active else "2px"
            self.setStyleSheet(
                f"QFrame#QuickAvatarTile {{ background: {bg}; border: {bw} solid {border};"
                f" border-bottom: {db} solid {depth}; border-radius: 12px; }}"
                f"QFrame#QuickAvatarTile:hover {{ background: {soft_bg}; border: 1.8px solid {COLORS['line']}; }}"
                "QLabel { border: none; background: transparent; }"
            )
            lay = QHBoxLayout(self)
            lay.setContentsMargins(8, 4, 8, 4)
            lay.setSpacing(6)
            orb = MoteOrbAvatar(22, "calm", avatar_id=self._avatar_id, parent=self)
            lay.addWidget(orb, 0, Qt.AlignmentFlag.AlignVCenter)
            lbl = ElidedLabel(call_txt, "Body", self)
            lbl.setStyleSheet(
                f"color: {accent if active else COLORS['ink']}; font-size: 11.5px;"
                f" font-weight: {'900' if active else '800'};"
            )
            lay.addWidget(lbl, 1)
            install_motion(self, rest_y=1.0, hover_y=3.8, press_y=0.0, shadow_color=accent if active else COLORS["depth"])
            return

        self.setFixedHeight(tile_height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(f"{full_name}\n{tag}" if tag else full_name)

        bg = soft_bg if active else COLORS["surface"]
        border = COLORS["line"] if active else "#DFCFC2"
        depth = accent if active else "#E5D6C8"
        bw = "2px" if active else "1.4px"
        db = "3.5px" if active else "2px"
        self.setStyleSheet(
            f"QFrame#QuickAvatarTile {{ background: {bg}; border: {bw} solid {border};"
            f" border-bottom: {db} solid {depth}; border-radius: 12px; }}"
            f"QFrame#QuickAvatarTile:hover {{ background: {soft_bg}; border: 1.8px solid {COLORS['line']}; }}"
            "QLabel { border: none; background: transparent; }"
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 3)
        lay.setSpacing(2)

        orb_sz = 34 if tile_height >= 60 else 30
        orb = MoteOrbAvatar(orb_sz, "cheering" if active else "calm", avatar_id=self._avatar_id, parent=self)
        lay.addWidget(orb, 0, Qt.AlignmentFlag.AlignHCenter)

        lbl = QLabel(call_txt, self)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet(
            f"color: {accent if active else COLORS['ink']}; font-size: {'10.5px' if tile_height >= 60 else '10px'};"
            f" font-weight: {'900' if active else '800'};"
        )
        lay.addWidget(lbl)

        install_motion(
            self,
            rest_y=1.2,
            hover_y=4.5,
            press_y=0.0,
            shadow_color=accent if active else COLORS["depth"],
        )

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._avatar_id)
        super().mouseReleaseEvent(event)


class _DdlRadarCard(QFrame):
    """Clickable upcoming DDL card in Right Rail 2 that jumps smoothly to that day."""

    clicked = Signal(object)  # datetime.date

    def __init__(
        self,
        task: dict,
        target_day: date,
        lang: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._day = target_day
        prio = str(task.get("priority") or "P2")
        pst = PRIORITY_STYLES.get(prio, PRIORITY_STYLES["P2"])
        self.setObjectName("DdlRadarItem")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QFrame#DdlRadarItem {{ background: {COLORS['surface']}; border: 1.4px solid #DFCFC2;"
            f" border-left: 4px solid {pst['fg']}; border-radius: 10px; }}"
            f"QFrame#DdlRadarItem:hover {{ background: {COLORS['lemon_soft']}; border-color: {COLORS['line']}; }}"
            "QLabel { border: none; background: transparent; }"
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(5)
        p_lbl = QLabel(prio, self)
        p_lbl.setStyleSheet(
            f"background: {pst['bg']}; color: {pst['text']}; border-radius: 5px;"
            " padding: 0px 4px; font-size: 9.5px; font-weight: 900;"
        )
        title = ElidedLabel(str(task.get("title") or ""), "Body", self)
        title.setStyleSheet(f"color: {COLORS['ink']}; font-size: 11px; font-weight: 800;")
        top.addWidget(p_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(title, 1)
        lay.addLayout(top)

        meta_txt = ""
        if task.get("deadline"):
            cd, _urg = format_countdown(task["deadline"], lang)
            meta_txt = cd or ""
        day_lbl = f"{target_day.month}/{target_day.day}"
        sub = QLabel(f"{day_lbl} · {meta_txt}" if meta_txt else day_lbl, self)
        sub.setStyleSheet(f"color: {COLORS['muted']}; font-size: 10px; font-weight: 700;")
        lay.addWidget(sub)

        install_motion(self, rest_y=1.0, hover_y=3.8, press_y=0.0, shadow_color=COLORS["depth"])

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._day)
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# Main Page 1: TaskListPage (Week Calendar + Giant Center Timetable + Dual Right Rails)
# ---------------------------------------------------------------------------
class TaskListPage(PaperCanvas):
    auto_schedule_requested = Signal()
    pet_patted = Signal()
    pet_action_clicked = Signal(dict)
    quick_signal_triggered = Signal(str, dict)
    task_complete_clicked = Signal(str)
    task_early_complete_clicked = Signal(str)
    task_push_tomorrow_clicked = Signal(str)
    task_push_later_clicked = Signal(str)
    task_lock_clicked = Signal(str)
    task_create_requested = Signal(dict)
    task_quick_batch_requested = Signal(dict)
    task_edit_requested = Signal(str, dict)
    task_delete_requested = Signal(str)
    task_focus_requested = Signal(str)
    open_onboarding_requested = Signal()
    open_settings_requested = Signal()
    open_agents_requested = Signal()
    avatar_quick_selected = Signal(str)
    timetable_orientation_toggled = Signal(str)
    filter_changed = Signal(str, str)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent, spacing=24.0, fill=COLORS["paper"])
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._tasks: list[dict] = []
        self._pet: dict = {}
        self._energy_mode = "normal"
        self._is_busy = False
        self._scheduling = False
        self._late_minutes = 45
        self._status_filter = "all"
        self._persona_zh = "Mote"
        self._persona_en = "Mote"
        self._active_agent: dict | None = None
        self._pinned_avatars: list[str] = []
        self._rail2_sig: tuple | None = None
        self._screen_tier = "1k"

        self._week_start = "sunday"
        self._cal_orient = "vertical"
        self._tt_orient = "vertical"
        self._layout_preset = "balanced"
        self._ui_mode = active_ui_mode()
        self._daily_focus_minutes = 240
        self._max_block_minutes = 45
        self._selected_date: date = now_local().date()

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(14, 10, 14, 12)
        self._root.setSpacing(8)

        self._busy = BusyIndicator(self, height=3)
        self._root.addWidget(self._busy)

        self._shell_host = QWidget(self)
        self._shell_host.setObjectName("Transparent")
        self._shell_lay = QVBoxLayout(self._shell_host)
        self._shell_lay.setContentsMargins(0, 0, 0, 0)
        self._shell_lay.setSpacing(10)
        self._root.addWidget(self._shell_host, 1)

        self._build_layout_shell()
        self._refresh_all()

    # ------------------------------------------------------------------ Public API
    def selected_date(self) -> date:
        return self._selected_date

    def select_date(self, target: date) -> None:
        prev = self._selected_date
        if target == prev:
            return
        animate = self._center_card.isVisible() and self._center_card.width() > 40
        before_pm = self._center_card.grab() if animate else None
        self._selected_date = target
        self._render_week_strip()
        self._render_center_timetable()
        if animate and before_pm is not None:
            direction = "up" if target > prev else "down"
            play_slide_transition(self._center_card, before_pm, direction=direction, duration_ms=210)

    def set_tasks(self, tasks: list[dict]) -> None:
        self._tasks = list(tasks or [])
        self._render_week_strip()
        self._render_center_timetable()
        self._render_focus_card()
        self._render_right_rail2()

    def reveal_task(self, task: dict) -> None:
        if self._status_filter == "done":
            self._set_status_filter("all")
        self.select_date(_task_day(task, now_local().date()))
        for card in self._tt_body.findChildren(TaskCardWidget):
            if card.task_id() == task["id"]:
                QTimer.singleShot(0, card, lambda: self._tt_scroll.ensureWidgetVisible(card, 0, 16))
                break

    def _task_card(self, task: dict, zone: QWidget) -> TaskCardWidget:
        card = TaskCardWidget(task, lang=self._lang, compact=self._tt_orient == "horizontal", parent=zone)
        card.complete_clicked.connect(self.task_complete_clicked.emit)
        card.early_complete_clicked.connect(self.task_early_complete_clicked.emit)
        card.push_tomorrow_clicked.connect(self.task_push_tomorrow_clicked.emit)
        card.push_later_clicked.connect(self.task_push_later_clicked.emit)
        card.lock_clicked.connect(self.task_lock_clicked.emit)
        card.edit_clicked.connect(self._open_edit_dialog)
        card.delete_clicked.connect(self.task_delete_requested.emit)
        card.focus_clicked.connect(self.task_focus_requested.emit)
        return card

    def update_task(self, task: dict) -> None:
        index = next(i for i, old in enumerate(self._tasks) if old["id"] == task["id"])
        old = self._tasks[index]
        self._tasks[index] = task
        today = now_local().date()
        days = (_task_day(old, today), _task_day(task, today))
        if days[0] != days[1] or any(old.get(k) != task.get(k) for k in ("priority", "status")):
            self._render_week_strip()
        if self._selected_date in days:
            if days[0] != days[1] or any(old.get(k) != task.get(k) for k in ("scheduled_start", "priority", "status")):
                self._render_center_timetable()
            else:
                for card in self._tt_body.findChildren(TaskCardWidget):
                    if card.task_id() == task["id"]:
                        zone = card.parentWidget()
                        zone.cards_lay.replaceWidget(card, self._task_card(task, zone))
                        card.hide()
                        card.setParent(None)
                        card.deleteLater()
                        break
        self._render_focus_card()
        self._render_radar()

    def set_pet(self, pet: dict) -> None:
        self._pet = dict(pet or {})
        self._render_focus_card()
        self._render_companion_panel()

    def set_persona_name(self, call_zh: str, call_en: str) -> None:
        zh = str(call_zh or "Mote")
        en = str(call_en or zh)
        if (zh, en) == (self._persona_zh, self._persona_en):
            return
        self._persona_zh, self._persona_en = zh, en
        self._sync_status_buttons()
        self._render_companion_panel()

    def set_active_agent(self, agent: dict | None, *, refresh: bool = True) -> None:
        self._active_agent = dict(agent) if isinstance(agent, dict) else None
        if refresh and self._rail2_key() != self._rail2_sig:
            self._render_right_rail2()

    def trigger_avatar_switch_anim(self, before_pm=None) -> None:
        if self._ui_mode == "standard":
            if self._rail2_key() != self._rail2_sig:
                self._render_right_rail2()
            self._sync_status_buttons()
            return
        animate = self._pet_card.isVisible() and self._pet_card.width() > 40
        if animate and before_pm is None:
            before_pm = self._pet_card.grab()
        self._render_companion_panel()
        if self._rail2_key() != self._rail2_sig:
            self._render_right_rail2()
        self._sync_status_buttons()
        if animate and before_pm is not None:
            play_slide_transition(self._pet_card, before_pm, direction="up", duration_ms=220)
        self._pet_widget.trigger_bounce()

    def focus_card(self) -> FocusOverviewCard:
        return self._focus_card

    def set_ui_mode(self, mode: str | None) -> None:
        um = normalize_ui_mode(mode)
        if um == self._ui_mode:
            return
        self._ui_mode = um
        self._build_layout_shell()
        self._apply_current_scale_dims()
        self._refresh_all()
        self.update()

    def set_energy_mode(self, mode: str) -> None:
        self._energy_mode = str(mode or "normal")
        self._sync_status_buttons()

    def set_preferences(self, prefs: dict) -> None:
        ws = str(prefs.get("week_start") or "sunday")
        co = str(prefs.get("calendar_orientation") or "vertical")
        to = str(prefs.get("timetable_orientation") or "vertical")
        lp = str(prefs.get("layout_preset") or "balanced")
        new_ws = ws if ws in ("sunday", "monday") else "sunday"
        new_co = co if co in ("vertical", "horizontal") else "vertical"
        new_to = to if to in ("vertical", "horizontal") else "vertical"
        new_lp = lp if lp in ("balanced", "compact", "companion_left", "focus_wide") else "balanced"
        new_um = normalize_ui_mode(prefs.get("ui_mode"))
        new_df = int(prefs.get("daily_focus_minutes") or self._daily_focus_minutes)
        new_mb = int(prefs.get("max_block_minutes") or self._max_block_minutes)
        new_pins = list(prefs.get("pinned_avatars") or [])
        need_rebuild = (new_co != self._cal_orient) or (new_lp != self._layout_preset) or (new_um != self._ui_mode)
        week_changed = need_rebuild or (new_ws != self._week_start)
        tt_changed = need_rebuild or (new_to != self._tt_orient)
        pins_changed = need_rebuild or (new_pins != self._pinned_avatars)
        rhythm_changed = need_rebuild or (new_df != self._daily_focus_minutes) or (new_mb != self._max_block_minutes)
        self._week_start = new_ws
        self._cal_orient = new_co
        self._tt_orient = new_to
        self._layout_preset = new_lp
        self._ui_mode = new_um
        self._daily_focus_minutes = new_df
        self._max_block_minutes = new_mb
        self._pinned_avatars = new_pins
        if need_rebuild:
            self._build_layout_shell()
            self._apply_current_scale_dims()
        if week_changed:
            self._render_week_strip()
        if tt_changed:
            self._render_center_timetable()
        if rhythm_changed:
            self._render_focus_card()
        if need_rebuild:
            self._render_companion_panel()
            self._sync_status_buttons()
        if pins_changed:
            self._render_right_rail2()

    def open_quick_add(self) -> None:
        self._open_create_dialog(None, start_quick_tab=True)

    def apply_screen_scale(self, win_width: int, _win_height: int = 900) -> None:
        """Responsively enlarge companion stage & rails for 1K (1080p) and 2K (1440p) monitors."""
        tier = "2k" if win_width >= 1660 else ("1k" if win_width >= 1380 else "compact")
        if tier == self._screen_tier:
            return
        self._screen_tier = tier
        self._apply_current_scale_dims()

    def _is_horiz_cal(self) -> bool:
        if self._ui_mode == "standard":
            return self._layout_preset != "compact"
        return (self._cal_orient == "horizontal") or (self._layout_preset == "focus_wide")

    def _apply_current_scale_dims(self) -> None:
        if self._ui_mode == "standard":
            wk_w, rc1_w = (158, 336) if self._screen_tier == "2k" else ((148, 316) if self._screen_tier == "1k" else (140, 296))
            if not self._is_horiz_cal():
                self._week_frame.setFixedWidth(wk_w)
            self._right_col.setFixedWidth(rc1_w)
            return
        if self._screen_tier == "2k":
            wk_w, rc1_w, pet_sz, rc2_w = 168, 296, 248, 240
        elif self._screen_tier == "1k":
            wk_w, rc1_w, pet_sz, rc2_w = 154, 272, 224, 224
        else:
            wk_w, rc1_w, pet_sz, rc2_w = 144, 252, 204, 210
        if not self._is_horiz_cal():
            self._week_frame.setFixedWidth(wk_w)
        self._right_col.setFixedWidth(rc1_w)
        self._pet_widget.setFixedSize(pet_sz, pet_sz)
        self._right_rail2.setFixedWidth(rc2_w)

    def set_filters(self, _sort_by: str, status_filter: str) -> None:
        self._status_filter = status_filter
        self._render_center_timetable()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self._refresh_all()

    def set_busy(self, busy: bool) -> None:
        self._is_busy = bool(busy)
        self._busy.set_running(self._is_busy)
        for w in (self._schedule_btn, self._add_btn, self._late_btn, self._late_menu_btn,
                  self._tired_btn, self._urgent_btn, self._pet_cta_btn, self._tt_body,
                  self._avatar_grid_host, self._rail2_agent_btn):
            w.setEnabled(not self._is_busy)

    def set_scheduling(self, scheduling: bool) -> None:
        self._scheduling = scheduling
        self._schedule_btn.setText(_t("scheduling" if scheduling else "auto_schedule", self._lang))

    # ------------------------------------------------------------------ Adaptive Shell
    def _build_layout_shell(self) -> None:
        clear_layout(self._shell_lay)
        std = self._ui_mode == "standard"
        horiz_cal = self._is_horiz_cal()

        # 1. Week strip container
        self._week_frame = QFrame(self._shell_host)
        self._week_frame.setObjectName("WeekStrip")
        self._week_frame.setStyleSheet(
            f"QFrame#WeekStrip {{ background: rgba(255, 244, 230, 0.72); border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['depth']}; border-radius: 18px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        wf_lay: QHBoxLayout | QVBoxLayout = QHBoxLayout(self._week_frame) if horiz_cal else QVBoxLayout(self._week_frame)
        wf_lay.setContentsMargins(8, 6, 8, 6)
        wf_lay.setSpacing(6 if std else 5)

        self._prev_wk_zone = _WeekEdgeZone("", self._week_frame)
        self._prev_wk_zone.clicked.connect(lambda: self._shift_week(-7))

        self._mid_week_box = QWidget(self._week_frame)
        self._mid_week_box.setObjectName("Transparent")
        mid_lay: QHBoxLayout | QVBoxLayout = QHBoxLayout(self._mid_week_box) if (std and horiz_cal) else QVBoxLayout(self._mid_week_box)
        mid_lay.setContentsMargins(0, 0, 0, 0)
        mid_lay.setSpacing(8 if (std and horiz_cal) else 5)

        wk_head = QVBoxLayout() if (std and horiz_cal) else QHBoxLayout()
        wk_head.setSpacing(2 if (std and horiz_cal) else 4)
        self._wk_title = QLabel("", self._mid_week_box)
        self._wk_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._wk_title.setStyleSheet(f"color: {COLORS['ink']}; font-size: 11.5px; font-weight: 900;")
        self._today_jump_btn = QPushButton("", self._mid_week_box)
        self._today_jump_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._today_jump_btn.setStyleSheet(
            f"QPushButton {{ background: {COLORS['brand_soft']}; color: {COLORS['brand_text']};"
            f" border: 1.5px solid {COLORS['line']}; border-radius: 8px; padding: 1px 6px; font-size: 10px; font-weight: 800; }}"
            f"QPushButton:hover {{ background: {COLORS['lemon_soft']}; }}"
        )
        self._today_jump_btn.clicked.connect(lambda: self.select_date(now_local().date()))
        install_motion(self._today_jump_btn, rest_y=1.0, hover_y=3.5, press_y=0.0)
        if std and horiz_cal:
            wk_meta = QWidget(self._mid_week_box)
            wk_meta.setObjectName("Transparent")
            wk_meta.setFixedWidth(98)
            wk_head.setContentsMargins(0, 0, 0, 0)
            wk_head.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter)
            wk_head.addWidget(self._wk_title)
            wk_head.addWidget(self._today_jump_btn, 0, Qt.AlignmentFlag.AlignHCenter)
            wk_meta.setLayout(wk_head)
            mid_lay.addWidget(wk_meta)
        else:
            wk_head.addWidget(self._wk_title, 1)
            wk_head.addWidget(self._today_jump_btn)
            mid_lay.addLayout(wk_head)

        self._days_host = QWidget(self._mid_week_box)
        self._days_host.setObjectName("Transparent")
        if horiz_cal:
            self._days_lay: QHBoxLayout | QVBoxLayout = QHBoxLayout(self._days_host)
            self._days_lay.setSpacing(6 if std else 7)
            self._week_frame.setMinimumWidth(0)
            self._week_frame.setMaximumWidth(16777215)
            self._week_frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self._days_lay = QVBoxLayout(self._days_host)
            self._days_lay.setSpacing(5 if std else 6)
            self._week_frame.setFixedWidth(148 if std else 154)
            self._week_frame.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self._days_lay.setContentsMargins(0, 0, 0, 0)
        mid_lay.addWidget(self._days_host, 1)

        self._next_wk_zone = _WeekEdgeZone("", self._week_frame)
        self._next_wk_zone.clicked.connect(lambda: self._shift_week(7))

        if std and horiz_cal:
            self._prev_wk_zone.setFixedWidth(34)
            self._next_wk_zone.setFixedWidth(34)
            wf_lay.addWidget(self._prev_wk_zone)
            wf_lay.addWidget(self._mid_week_box, 1)
            wf_lay.addWidget(self._next_wk_zone)
        elif std:
            self._prev_wk_zone.setFixedHeight(28)
            self._next_wk_zone.setFixedHeight(28)
            wf_lay.addWidget(self._prev_wk_zone)
            wf_lay.addWidget(self._mid_week_box, 1)
            wf_lay.addWidget(self._next_wk_zone)
        else:
            # Exact 10% / 80% / 10% stretch ratio in Companion mode
            wf_lay.addWidget(self._prev_wk_zone, 1)
            wf_lay.addWidget(self._mid_week_box, 8)
            wf_lay.addWidget(self._next_wk_zone, 1)

        # 2. Center Focal Day Timetable Card
        self._center_card = _NotebookCenterCard(self._shell_host)
        self._center_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        cc_lay = QVBoxLayout(self._center_card)
        cc_lay.setContentsMargins(16, 14, 16, 14)
        cc_lay.setSpacing(10)

        ch1 = QHBoxLayout()
        ch1.setSpacing(8)
        self._center_date_lbl = QLabel("", self._center_card)
        self._center_date_lbl.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        self._center_date_lbl.setStyleSheet(f"color: {COLORS['ink']}; font-size: 19px; font-weight: 900;")
        self._center_today_pill = make_badge("", "solid")
        ch1.addWidget(self._center_date_lbl)
        ch1.addWidget(self._center_today_pill)
        ch1.addStretch(1)

        self._tt_toggle_btn = make_button("", "ChipButton", icon="calendar", icon_size=14)
        self._tt_toggle_btn.clicked.connect(self._toggle_timetable_orientation)
        install_motion(self._tt_toggle_btn, rest_y=1.2, hover_y=4.0, press_y=0.0)

        self._filter_btns: dict[str, QPushButton] = {}
        for fk in ("all", "open", "done"):
            fb = QPushButton("", self._center_card)
            fb.setCheckable(True)
            fb.setCursor(Qt.CursorShape.PointingHandCursor)
            fb.clicked.connect(lambda _=False, k=fk: self._set_status_filter(k))
            install_motion(fb, rest_y=1.0, hover_y=3.5, press_y=0.0)
            self._filter_btns[fk] = fb

        self._schedule_btn = make_button("", "SecondaryButton", icon="sparkle", icon_color=COLORS["brand"], icon_size=15)
        self._schedule_btn.clicked.connect(lambda: self.auto_schedule_requested.emit())
        install_motion(self._schedule_btn, rest_y=1.5, hover_y=4.8, press_y=0.0, shadow_color=COLORS["line"])
        self._add_btn = make_button("", "PrimaryButton", icon="plus", icon_size=14)
        self._add_btn.clicked.connect(lambda: self._open_create_dialog(None))
        install_motion(self._add_btn, rest_y=1.5, hover_y=4.8, press_y=0.0, shadow_color=COLORS["line"])

        if std:
            for fk in ("all", "open", "done"):
                ch1.addWidget(self._filter_btns[fk])
            ch1.addWidget(self._tt_toggle_btn)
            ch1.addWidget(self._schedule_btn)
            ch1.addWidget(self._add_btn)
            cc_lay.addLayout(ch1)
        else:
            ch1.addWidget(self._schedule_btn)
            ch1.addWidget(self._add_btn)
            cc_lay.addLayout(ch1)
            ch2 = QHBoxLayout()
            ch2.setSpacing(6)
            ch2.addWidget(self._tt_toggle_btn)
            ch2.addStretch(1)
            for fk in ("all", "open", "done"):
                ch2.addWidget(self._filter_btns[fk])
            cc_lay.addLayout(ch2)

        # Scrollable Timetable Body
        self._tt_scroll = QScrollArea(self._center_card)
        self._tt_scroll.setWidgetResizable(True)
        self._tt_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._tt_scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self._tt_body = QWidget()
        self._tt_body.setObjectName("Transparent")
        self._tt_body.setStyleSheet("background: transparent;")
        self._tt_body_lay = QVBoxLayout(self._tt_body)
        self._tt_body_lay.setContentsMargins(2, 2, 6, 6)
        self._tt_body_lay.setSpacing(10)
        self._tt_scroll.setWidget(self._tt_body)
        cc_lay.addWidget(self._tt_scroll, 1)

        # 3. Right Sidebar (Standard: unified Overview/Focus + Quick Replan + Upcoming + Assistants; Companion: AI-chan stage)
        self._right_col = QWidget(self._shell_host)
        self._right_col.setObjectName("Transparent")
        self._right_col.setFixedWidth(316 if std else 272)
        if std:
            outer_rc = QVBoxLayout(self._right_col)
            outer_rc.setContentsMargins(0, 0, 0, 0)
            outer_rc.setSpacing(0)
            rc_scroll = QScrollArea(self._right_col)
            rc_scroll.setWidgetResizable(True)
            rc_scroll.setFrameShape(QFrame.Shape.NoFrame)
            rc_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            rc_inner = QWidget()
            rc_inner.setObjectName("ScrollContent")
            rc_lay = QVBoxLayout(rc_inner)
            rc_lay.setContentsMargins(0, 0, 2, 0)
            rc_lay.setSpacing(10)
            rc_scroll.setWidget(rc_inner)
            outer_rc.addWidget(rc_scroll)
        else:
            rc_lay = QVBoxLayout(self._right_col)
            rc_lay.setContentsMargins(0, 0, 0, 0)
            rc_lay.setSpacing(10)

        self._focus_card = FocusOverviewCard(lang=self._lang, parent=self._right_col)
        self._focus_card.focus_started.connect(self._on_focus_timer_started)
        self._focus_card.focus_completed.connect(self._on_focus_timer_completed)
        self._focus_card.setVisible(std)
        if std:
            rc_lay.addWidget(self._focus_card)

        # Top Companion Card
        self._pet_card = QFrame(self._right_col)
        self._pet_card.setObjectName("PetStageCard")
        self._pet_card.setStyleSheet(
            f"QFrame#PetStageCard {{ background: {COLORS['surface']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['depth']}; border-radius: 18px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        pc_lay = QVBoxLayout(self._pet_card)
        pc_lay.setContentsMargins(11, 9, 11, 10)
        pc_lay.setSpacing(6)

        pet_top = QHBoxLayout()
        self._pet_name_lbl = QLabel("", self._pet_card)
        self._pet_name_lbl.setStyleSheet(f"color: {COLORS['ink']}; font-size: 13px; font-weight: 900;")
        self._switch_avatar_btn = QPushButton("", self._pet_card)
        self._switch_avatar_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._switch_avatar_btn.setStyleSheet(
            f"QPushButton {{ background: {COLORS['soft']}; color: {COLORS['ink']}; border: 1.5px solid {COLORS['line']};"
            f" border-radius: 9px; padding: 2px 8px; font-size: 10.5px; font-weight: 800; }}"
            f"QPushButton:hover {{ background: {COLORS['lemon_soft']}; }}"
        )
        self._switch_avatar_btn.clicked.connect(self.open_settings_requested.emit)
        install_motion(self._switch_avatar_btn, rest_y=1.0, hover_y=3.5, press_y=0.0)
        pet_top.addWidget(self._pet_name_lbl, 1)
        pet_top.addWidget(self._switch_avatar_btn)
        pc_lay.addLayout(pet_top)

        self._pet_widget = MotePetWidget("stage", self._pet_card)
        self._pet_widget.setFixedSize(224, 224)
        self._pet_widget.clicked.connect(self.pet_patted.emit)
        pc_lay.addWidget(self._pet_widget, 0, Qt.AlignmentFlag.AlignHCenter)

        # Real hand-drawn 表情差分 switcher strip (click to lock expression, click again for default + auto-blink)
        act_row = QHBoxLayout()
        act_row.setSpacing(3)
        self._pet_action_btns: dict[str, QPushButton] = {}
        self._pet_expr_meta = (
            ("happy", "act_happy", COLORS["mint_soft"]),
            ("shy", "act_shy", COLORS["coral_soft"]),
            ("wink", "act_wink", COLORS["lemon_soft"]),
            ("sleepy", "act_sleepy", COLORS["lavender_soft"]),
            ("surprised", "act_surprised", COLORS["peach_soft"]),
        )
        for expr_key, lbl_key, tint in self._pet_expr_meta:
            ab = QPushButton("", self._pet_card)
            ab.setCheckable(True)
            ab.setCursor(Qt.CursorShape.PointingHandCursor)
            ab.setStyleSheet(
                f"QPushButton {{ background: {tint}; color: {COLORS['ink']}; border: 1.3px solid {COLORS['line']};"
                f" border-bottom: 2px solid {COLORS['line']}; border-radius: 8px; padding: 2px 3px; font-size: 10px; font-weight: 800; }}"
                f"QPushButton:hover {{ background: {COLORS['surface']}; }}"
                f"QPushButton:checked {{ background: {COLORS['brand']}; color: #FFFFFF; border-color: {COLORS['line']}; }}"
            )
            ab.clicked.connect(lambda _=False, e=expr_key: self._trigger_pet_expr(e))
            install_motion(ab, rest_y=0.8, hover_y=3.0, press_y=0.0)
            self._pet_action_btns[expr_key] = ab
            act_row.addWidget(ab, 1)
        self._pet_widget.expression_changed.connect(self._sync_pet_expr_buttons)
        pc_lay.addLayout(act_row)

        # Comic speech bubble
        self._speech = QFrame(self._pet_card)
        self._speech.setStyleSheet(
            f"QFrame {{ background: {COLORS['soft']}; border: 1.5px solid {COLORS['line']}; border-radius: 12px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        sp_lay = QVBoxLayout(self._speech)
        sp_lay.setContentsMargins(9, 7, 9, 7)
        sp_lay.setSpacing(4)
        self._whisper_lbl = QLabel("", self._speech)
        self._whisper_lbl.setWordWrap(True)
        self._whisper_lbl.setStyleSheet(f"color: {COLORS['ink']}; font-size: 11px; font-weight: 700; line-height: 1.35;")
        sp_lay.addWidget(self._whisper_lbl)

        stat_row = QHBoxLayout()
        stat_row.setSpacing(5)
        self._lvl_badge = make_badge("Lv.1", "mint")
        self._mood_badge = make_badge("", "peach")
        self._stats_lbl = QLabel("", self._speech)
        self._stats_lbl.setStyleSheet(f"color: {COLORS['muted']}; font-size: 10px; font-weight: 700;")
        stat_row.addWidget(self._lvl_badge)
        stat_row.addWidget(self._mood_badge)
        stat_row.addStretch(1)
        stat_row.addWidget(self._stats_lbl)
        sp_lay.addLayout(stat_row)
        pc_lay.addWidget(self._speech)

        self._pet_cta_btn = make_button("", "SecondaryButton", icon="play", icon_size=14)
        self._pet_cta_btn.clicked.connect(self._on_pet_cta)
        install_motion(self._pet_cta_btn, rest_y=1.2, hover_y=4.0, press_y=0.0)
        pc_lay.addWidget(self._pet_cta_btn)

        self._pet_card.setVisible(not std)
        if not std:
            rc_lay.addWidget(self._pet_card)

        # Status / Quick Replan Card
        self._status_card = QFrame(self._right_col)
        self._status_card.setObjectName("ProminentStatusCard")
        self._status_card.setStyleSheet(
            f"QFrame#ProminentStatusCard {{ background: {COLORS['surface']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['line']}; border-radius: 18px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        sc_lay = QVBoxLayout(self._status_card)
        sc_lay.setContentsMargins(12 if std else 11, 11, 12 if std else 11, 11)
        sc_lay.setSpacing(7 if std else 8)

        self._status_head = QLabel("", self._status_card)
        self._status_head.setStyleSheet(f"color: {COLORS['ink']}; font-size: 13.5px; font-weight: 900;")
        self._status_sub = QLabel("", self._status_card)
        self._status_sub.setStyleSheet(f"color: {COLORS['muted']}; font-size: 10.5px; font-weight: 700;")
        sc_lay.addWidget(self._status_head)
        if not std:
            sc_lay.addWidget(self._status_sub)
        else:
            self._status_sub.hide()

        btn_h = 40 if std else 46
        late_row = QHBoxLayout()
        late_row.setSpacing(5)
        self._late_btn = QPushButton("", self._status_card)
        self._late_btn.setFixedHeight(btn_h)
        self._late_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._late_btn.setIcon(make_icon("clock", "#FFFFFF", 16 if std else 17))
        self._late_btn.setIconSize(QSize(16 if std else 17, 16 if std else 17))
        self._late_btn.setStyleSheet(
            f"QPushButton {{ background: {COLORS['late']}; color: #FFFFFF; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['line']}; border-radius: 13px; font-size: 13px; font-weight: 900; padding: 0 8px; }}"
            f"QPushButton:hover {{ background: {COLORS['late_hover']}; }}"
        )
        self._late_btn.clicked.connect(
            lambda: self.quick_signal_triggered.emit("running_late", {"minutes_delta": self._late_minutes})
        )
        install_motion(self._late_btn, rest_y=2.0, hover_y=5.5, press_y=0.0, shadow_color=COLORS["line"])
        self._late_menu_btn = QPushButton("▾", self._status_card)
        self._late_menu_btn.setFixedSize(32, btn_h)
        self._late_menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._late_menu_btn.setStyleSheet(
            f"QPushButton {{ background: {COLORS['late_soft']}; color: {COLORS['ink']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['line']}; border-radius: 12px; font-size: 14px; font-weight: 900; }}"
            f"QPushButton:hover {{ background: {COLORS['lemon_soft']}; }}"
        )
        self._late_menu_btn.clicked.connect(self._show_late_menu)
        install_motion(self._late_menu_btn, rest_y=1.5, hover_y=4.5, press_y=0.0, shadow_color=COLORS["line"])
        late_row.addWidget(self._late_btn, 1)
        late_row.addWidget(self._late_menu_btn)
        sc_lay.addLayout(late_row)

        self._tired_btn = QPushButton("", self._status_card)
        self._tired_btn.setFixedHeight(btn_h)
        self._tired_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._tired_btn.setIcon(make_icon("moon", "#FFFFFF", 16 if std else 17))
        self._tired_btn.setIconSize(QSize(16 if std else 17, 16 if std else 17))
        self._tired_btn.clicked.connect(lambda: self.quick_signal_triggered.emit("low_energy", {}))
        install_motion(self._tired_btn, rest_y=2.0, hover_y=5.5, press_y=0.0, shadow_color=COLORS["line"])
        sc_lay.addWidget(self._tired_btn)

        self._urgent_btn = QPushButton("", self._status_card)
        self._urgent_btn.setFixedHeight(40 if std else 44)
        self._urgent_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._urgent_btn.setIcon(make_icon("bolt", "#FFFFFF", 16 if std else 17))
        self._urgent_btn.setIconSize(QSize(16 if std else 17, 16 if std else 17))
        self._urgent_btn.setStyleSheet(
            f"QPushButton {{ background: {COLORS['coral']}; color: #FFFFFF; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['line']}; border-radius: 13px; font-size: 13px; font-weight: 900; }}"
            f"QPushButton:hover {{ background: {COLORS['coral_hover']}; }}"
        )
        self._urgent_btn.clicked.connect(self._open_urgent_dialog)
        install_motion(self._urgent_btn, rest_y=2.0, hover_y=5.5, press_y=0.0, shadow_color=COLORS["line"])
        sc_lay.addWidget(self._urgent_btn)

        rc_lay.addWidget(self._status_card)
        if not std:
            rc_lay.addStretch(1)

        # 4. Right Rail 2 (Companion mode: separate column; Standard mode: hidden, cards live inside unified sidebar)
        self._right_rail2 = QWidget(self._shell_host)
        self._right_rail2.setObjectName("Transparent")
        self._right_rail2.setFixedWidth(224)
        r2_lay = QVBoxLayout(self._right_rail2)
        r2_lay.setContentsMargins(0, 0, 0, 0)
        r2_lay.setSpacing(10)

        card_parent = self._right_col if std else self._right_rail2
        self._avatar_wall_card = QFrame(card_parent)
        self._avatar_wall_card.setObjectName("AvatarWallCard")
        self._avatar_wall_card.setStyleSheet(
            f"QFrame#AvatarWallCard {{ background: {COLORS['surface']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['depth']}; border-radius: 18px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        aw_lay = QVBoxLayout(self._avatar_wall_card)
        aw_lay.setContentsMargins(12 if std else 10, 10 if std else 9, 12 if std else 10, 11 if std else 10)
        aw_lay.setSpacing(6 if std else 5)

        self._rail2_av_title = QLabel("", self._avatar_wall_card)
        self._rail2_av_title.setStyleSheet(f"color: {COLORS['ink']}; font-size: 12.5px; font-weight: 900;")
        self._rail2_av_hint = QLabel("", self._avatar_wall_card)
        self._rail2_av_hint.setStyleSheet(f"color: {COLORS['muted']}; font-size: 10px; font-weight: 700;")

        self._rail2_agent_lbl = ElidedLabel("", "Subtle", self._avatar_wall_card if std else None)
        self._rail2_agent_lbl.setStyleSheet(f"color: {COLORS['brand_text']}; font-size: 10.5px; font-weight: 800;")
        self._rail2_agent_btn = make_button(
            "", "ChipButton",
            icon=None if std else "shield",
            icon_color=None if std else COLORS["brand"],
            icon_size=13,
        )
        self._rail2_agent_btn.clicked.connect(self.open_agents_requested.emit)
        install_motion(self._rail2_agent_btn, rest_y=1.2, hover_y=4.2, press_y=0.0)

        if std:
            aw_head = QHBoxLayout()
            aw_head.setSpacing(6)
            aw_head.addWidget(self._rail2_av_title)
            aw_head.addWidget(self._rail2_agent_lbl, 1)
            aw_head.addWidget(self._rail2_agent_btn)
            aw_lay.addLayout(aw_head)
            self._rail2_av_hint.hide()
        else:
            aw_lay.addWidget(self._rail2_av_title)
            aw_lay.addWidget(self._rail2_av_hint)

        self._avatar_grid_host = QWidget(self._avatar_wall_card)
        self._avatar_grid_host.setObjectName("Transparent")
        self._avatar_grid = QGridLayout(self._avatar_grid_host)
        self._avatar_grid.setContentsMargins(0, 2, 0, 0)
        self._avatar_grid.setHorizontalSpacing(6)
        self._avatar_grid.setVerticalSpacing(6 if std else 5)
        aw_lay.addWidget(self._avatar_grid_host)

        self._radar_card = QFrame(card_parent)
        self._radar_card.setObjectName("DdlRadarCard")
        self._radar_card.setStyleSheet(
            f"QFrame#DdlRadarCard {{ background: {COLORS['surface']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['depth']}; border-radius: 18px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        rd_lay = QVBoxLayout(self._radar_card)
        rd_lay.setContentsMargins(12 if std else 10, 10 if std else 9, 12 if std else 10, 11 if std else 10)
        rd_lay.setSpacing(6)

        rd_head = QHBoxLayout()
        rd_head.setSpacing(5)
        self._rail2_radar_title = QLabel("", self._radar_card)
        self._rail2_radar_title.setStyleSheet(f"color: {COLORS['ink']}; font-size: 12.5px; font-weight: 900;")
        self._rail2_radar_badge = make_badge("0", "peach")
        rd_head.addWidget(self._rail2_radar_title, 1)
        rd_head.addWidget(self._rail2_radar_badge)
        rd_lay.addLayout(rd_head)

        self._radar_list_host = QWidget(self._radar_card)
        self._radar_list_host.setObjectName("Transparent")
        self._radar_list_lay = QVBoxLayout(self._radar_list_host)
        self._radar_list_lay.setContentsMargins(0, 0, 0, 0)
        self._radar_list_lay.setSpacing(5)
        rd_lay.addWidget(self._radar_list_host, 1)

        if std:
            rc_lay.addWidget(self._avatar_wall_card)
            rc_lay.addWidget(self._radar_card)
            rc_lay.addStretch(1)
        else:
            sep = QFrame(self._radar_card)
            sep.setFixedHeight(1)
            sep.setStyleSheet("background: #E8D9CB;")
            rd_lay.addWidget(sep)
            rd_lay.addWidget(self._rail2_agent_lbl)
            rd_lay.addWidget(self._rail2_agent_btn)
            r2_lay.addWidget(self._avatar_wall_card)
            r2_lay.addWidget(self._radar_card, 1)

        # Assemble according to ui_mode & layout_preset
        if std:
            show_sidebar = self._layout_preset != "focus_wide"
            self._right_col.setVisible(show_sidebar)
            self._right_rail2.setVisible(False)
            if horiz_cal:
                self._shell_lay.addWidget(self._week_frame)
                body = QHBoxLayout()
                body.setSpacing(12)
                if self._layout_preset == "companion_left":
                    body.addWidget(self._right_col)
                    body.addWidget(self._center_card, 1)
                else:
                    body.addWidget(self._center_card, 1)
                    if show_sidebar:
                        body.addWidget(self._right_col)
                self._shell_lay.addLayout(body, 1)
            else:
                body = QHBoxLayout()
                body.setSpacing(12)
                body.addWidget(self._week_frame)
                body.addWidget(self._center_card, 1)
                body.addWidget(self._right_col)
                self._shell_lay.addLayout(body, 1)
        else:
            show_rail2 = self._layout_preset in ("balanced", "companion_left")
            self._right_rail2.setVisible(show_rail2)
            if horiz_cal:
                self._shell_lay.addWidget(self._week_frame)
                bottom_row = QHBoxLayout()
                bottom_row.setSpacing(10)
                if self._layout_preset == "companion_left":
                    bottom_row.addWidget(self._right_col)
                    bottom_row.addWidget(self._center_card, 1)
                    if show_rail2:
                        bottom_row.addWidget(self._right_rail2)
                else:
                    bottom_row.addWidget(self._center_card, 1)
                    bottom_row.addWidget(self._right_col)
                    if show_rail2:
                        bottom_row.addWidget(self._right_rail2)
                self._shell_lay.addLayout(bottom_row, 1)
            else:
                main_row = QHBoxLayout()
                main_row.setSpacing(10)
                if self._layout_preset == "companion_left":
                    main_row.addWidget(self._right_col)
                    main_row.addWidget(self._center_card, 1)
                    main_row.addWidget(self._week_frame)
                    if show_rail2:
                        main_row.addWidget(self._right_rail2)
                elif self._layout_preset == "compact":
                    main_row.addWidget(self._week_frame)
                    main_row.addWidget(self._center_card, 1)
                    main_row.addWidget(self._right_col)
                else:
                    main_row.addWidget(self._week_frame)
                    main_row.addWidget(self._center_card, 1)
                    main_row.addWidget(self._right_col)
                    main_row.addWidget(self._right_rail2)
                self._shell_lay.addLayout(main_row, 1)
        if self._is_busy:
            self.set_busy(True)

    # ------------------------------------------------------------------ Rendering
    def _refresh_all(self) -> None:
        self._render_week_strip()
        self._render_center_timetable()
        self._render_focus_card()
        self._render_companion_panel()
        self._render_right_rail2()
        self._sync_status_buttons()

    def _render_focus_card(self) -> None:
        if hasattr(self, "_focus_card"):
            self._focus_card.set_state(
                self._tasks,
                self._pet,
                daily_focus_minutes=self._daily_focus_minutes,
                max_block_minutes=self._max_block_minutes,
                lang=self._lang,
            )

    def _on_focus_timer_started(self, task_id: str) -> None:
        if task_id:
            self.pet_action_clicked.emit({"action_type": "focus_next", "payload": {"task_id": task_id, "_from_timer": True}})
        else:
            self.pet_action_clicked.emit({"action_type": "focus_next", "payload": {"_from_timer": True}})

    def _on_focus_timer_completed(self, _task_id: str) -> None:
        self.pet_action_clicked.emit({"action_type": "focus_end", "payload": {}})

    def _week_days(self) -> list[date]:
        d = self._selected_date
        if self._week_start == "sunday":
            offset = (d.weekday() + 1) % 7  # Sun=0..Sat=6
        else:
            offset = d.weekday()  # Mon=0..Sun=6
        start = d - timedelta(days=offset)
        return [start + timedelta(days=i) for i in range(7)]

    def _shift_week(self, delta_days: int) -> None:
        animate = self._center_card.isVisible() and self._center_card.width() > 40
        wk_pm = self._week_frame.grab() if animate else None
        cc_pm = self._center_card.grab() if animate else None
        self._selected_date = self._selected_date + timedelta(days=delta_days)
        self._render_week_strip()
        self._render_center_timetable()
        if animate and wk_pm is not None and cc_pm is not None:
            d_wk = ("left" if delta_days > 0 else "right") if self._cal_orient == "horizontal" else ("up" if delta_days > 0 else "down")
            play_slide_transition(self._week_frame, wk_pm, direction=d_wk, duration_ms=210)
            play_slide_transition(self._center_card, cc_pm, direction="left" if delta_days > 0 else "right", duration_ms=210)

    def _render_week_strip(self) -> None:
        lang = self._lang
        today = now_local().date()
        days = self._week_days()
        mid = days[3]
        week_num = (mid.day - 1) // 7 + 1
        horiz = self._is_horiz_cal()
        std = self._ui_mode == "standard"
        if std and horiz:
            self._prev_wk_zone.set_hint("‹")
            self._next_wk_zone.set_hint("›")
        else:
            self._prev_wk_zone.set_hint(_t("prev_week_h" if horiz else "prev_week", lang))
            self._next_wk_zone.set_hint(_t("next_week_h" if horiz else "next_week", lang))
        self._wk_title.setText(
            _t("week_fmt", lang, m=mid.month, mon=_MONTH_EN[mid.month], w=week_num)
        )
        self._today_jump_btn.setText(_t("back_today", lang))
        self._today_jump_btn.setVisible(self._selected_date != today)

        # Bucket open task priorities per day
        by_day: dict[date, list[str]] = {}
        for t in self._tasks:
            if t.get("status") == "done":
                continue
            td = _task_day(t, today)
            by_day.setdefault(td, []).append(str(t.get("priority") or "P2"))

        clear_layout(self._days_lay)
        for day in days:
            cell = _MiniDayCell(
                day,
                is_today=(day == today),
                is_selected=(day == self._selected_date),
                task_priorities=by_day.get(day, []),
                lang=lang,
                horizontal=horiz,
                parent=self._days_host,
            )
            cell.clicked.connect(self.select_date)
            self._days_lay.addWidget(cell, 1)

    def _render_center_timetable(self) -> None:
        lang = self._lang
        today = now_local().date()
        sel = self._selected_date
        if lang == "en":
            date_txt = f"{_MONTH_EN[sel.month]} {sel.day} · {_weekday_label(sel, lang)}"
        else:
            date_txt = f"{sel.month}月{sel.day}日 · {_weekday_label(sel, lang)}"
        self._center_date_lbl.setText(date_txt)
        set_badge(self._center_today_pill, _t("today_tag", lang), "solid")
        self._center_today_pill.setVisible(sel == today)

        self._tt_toggle_btn.setText(_t("tt_horizontal" if self._tt_orient == "vertical" else "tt_vertical", lang))
        self._add_btn.setText(_t("add_task", lang))
        self.set_scheduling(self._scheduling)
        self._schedule_btn.setToolTip(_t("schedule_hint", lang))

        std = self._ui_mode == "standard"
        for fk, fb in self._filter_btns.items():
            on = fk == self._status_filter
            fb.setChecked(on)
            fb.setText(_t(f"f_{fk}", lang))
            fb.setStyleSheet(
                f"QPushButton {{ background: {COLORS['ink'] if on else COLORS['surface']};"
                f" color: {'#FFFFFF' if on else COLORS['muted']};"
                f" border: 1.5px solid {COLORS['line'] if on else '#DCCEC2'};"
                f" border-radius: 9px; padding: 4px 9px; font-size: 11px; font-weight: 800; }}"
            )

        # Filter tasks for selected day
        day_tasks = []
        for t in self._tasks:
            if _task_day(t, today) != sel:
                continue
            st = t.get("status")
            if self._status_filter == "open" and st not in ("todo", "in_progress"):
                continue
            if self._status_filter == "done" and st != "done":
                continue
            day_tasks.append(t)

        day_tasks.sort(
            key=lambda t: (
                t.get("status") == "done",
                t.get("scheduled_start") is None,
                t.get("scheduled_start") or "",
                t.get("priority") or "P2",
            )
        )

        buckets: dict[str, list[dict]] = {"morning": [], "afternoon": [], "evening": [], "flex": []}
        for t in day_tasks:
            buckets[_task_period(t)].append(t)

        clear_layout(self._tt_body_lay)

        slots_meta = [
            ("morning", _t("slot_morning", lang), "08:00 – 12:00", COLORS["peach"], COLORS["peach_soft"], 9),
            ("afternoon", _t("slot_afternoon", lang), "12:00 – 18:00", COLORS["mint"], COLORS["mint_soft"], 14),
            ("evening", _t("slot_evening", lang), "18:00 – 23:00", COLORS["lavender"], COLORS["lavender_soft"], 19),
        ]
        if buckets["flex"]:
            slots_meta.append(("flex", _t("slot_flex", lang), "", COLORS["sky"], COLORS["sky_soft"], 15))

        horiz_tt = self._tt_orient == "horizontal"
        container = QWidget(self._tt_body)
        container.setObjectName("Transparent")
        container.setStyleSheet("background: transparent;")
        cl: QHBoxLayout | QVBoxLayout = QHBoxLayout(container) if horiz_tt else QVBoxLayout(container)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(10)

        for key, title, rng, accent, soft_bg, def_hr in slots_meta:
            zone = _ClickableSlotZone(
                title=title,
                time_range=rng,
                accent=accent,
                soft_bg=soft_bg,
                default_hour=def_hr,
                empty_hint=_t("click_add_slot", lang, slot=title),
                horizontal=horiz_tt,
                parent=container,
            )
            zone.blank_clicked.connect(self._open_create_dialog)
            for t in buckets[key]:
                zone.add_card(self._task_card(t, zone))
            cl.addWidget(zone, 1 if horiz_tt else 0)

        self._tt_body_lay.addWidget(container, 1 if horiz_tt else 0)

        if not day_tasks:
            tip = QLabel(_t("empty_day_tip_std" if std else "empty_day_tip", lang), self._tt_body)
            tip.setWordWrap(True)
            tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tip.setStyleSheet(
                f"color: {COLORS['muted']}; background: rgba(255, 248, 217, 0.7);"
                f" border: 1.5px dashed #E0C579; border-radius: 12px; padding: 10px 14px; font-size: 12px; font-weight: 700;"
            )
            self._tt_body_lay.addWidget(tip)

        if not horiz_tt:
            self._tt_body_lay.addStretch(1)

    def _render_companion_panel(self) -> None:
        lang = self._lang
        pet = self._pet or {}
        mood = str(pet.get("mood") or "calm")
        self._pet_widget.set_mood(mood)

        aid, _ = active_avatar()
        for widget in (self._pet_widget, self._switch_avatar_btn, self._lvl_badge, self._mood_badge,
                       *self._pet_action_btns.values()):
            widget.setVisible(aid != "none")
        self._pet_name_lbl.setText(avatar_display_name(aid, lang))
        self._switch_avatar_btn.setText(_t("change_avatar", lang))
        for expr_key, lbl_key, _tint in self._pet_expr_meta:
            btn = self._pet_action_btns.get(expr_key)
            if btn is not None:
                btn.setText(_t(lbl_key, lang))
        self._sync_pet_expr_buttons(self._pet_widget.expression())

        # Prefer server persona whisper (includes pat/completed reactions); fallback to local persona table
        whisper = pet.get("whisper_en") if lang == "en" else pet.get("whisper")
        if aid == "none":
            whisper = "Connect an agent to unlock an avatar." if lang == "en" else "在 Agent 中心接入后，形象会出现在这里。"
        self._whisper_lbl.setText(str(whisper or persona_whisper_text(aid, mood, lang)))

        lvl = int(pet.get("level") or 1)
        set_badge(self._lvl_badge, _t("level", lang, n=lvl), "mint")
        m_zh, m_en = MOOD_LABELS.get(mood, ("平静", "Calm"))
        set_badge(self._mood_badge, m_en if lang == "en" else m_zh, "peach")

        stats = pet.get("stats") or {}
        open_n = int(stats.get("total_open") or 0)
        done_n = int(stats.get("completed_today") or 0)
        self._stats_lbl.setText(f"{_t('stat_open', lang)} {open_n} · {_t('stat_done', lang)} {done_n}")

        act = pet.get("suggested_action")
        if isinstance(act, dict):
            lbl = act.get("label_en") if lang == "en" else act.get("label")
            self._pet_cta_btn.setText(str(lbl or _t("quick_import", lang)))
            self._pet_cta_btn.setVisible(True)
        else:
            self._pet_cta_btn.setVisible(False)

    def _rail2_key(self) -> tuple:
        ag_name = str(self._active_agent.get("name") or "") if isinstance(self._active_agent, dict) else ""
        return (self._lang, self._ui_mode, active_avatar(), active_avatar_style(), tuple(self._pinned_avatars), ag_name)

    def _render_right_rail2(self) -> None:
        lang = self._lang
        std = self._ui_mode == "standard"
        cur_aid, _ = active_avatar()
        self._rail2_sig = self._rail2_key()

        pinned_set = set(self._pinned_avatars)
        visible_catalog = [m for m in AVATAR_CATALOG if m["id"] in pinned_set]
        tile_h = 62 if len(visible_catalog) <= 6 else 54

        self._rail2_av_title.setText(
            _t("rail2_agents_std", lang) if std else _t("rail2_avatars", lang, n=len(visible_catalog))
        )
        self._rail2_av_hint.setText(_t("rail2_auto_hint", lang))
        clear_layout(self._avatar_grid)
        self._rail2_av_hint.setVisible((not std) and bool(visible_catalog))
        if not visible_catalog:
            connect = make_button(
                ("Connect an assistant" if lang == "en" else "接入 AI 助手") if std
                else ("Connect an agent" if lang == "en" else "接入 Agent 解锁形象"),
                "SecondaryButton",
            )
            connect.clicked.connect(self.open_agents_requested.emit)
            self._avatar_grid.addWidget(connect, 0, 0, 1, 2)
        for idx, meta in enumerate(visible_catalog):
            tile = _QuickAvatarTile(
                meta,
                active=(meta["id"] == cur_aid),
                lang=lang,
                tile_height=tile_h,
                parent=self._avatar_grid_host,
            )
            tile.clicked.connect(self.avatar_quick_selected.emit)
            self._avatar_grid.addWidget(tile, idx // 2, idx % 2)

        self._render_radar()

        ag = self._active_agent
        ag_name = str(ag.get("name") or "") if isinstance(ag, dict) else ""
        if ag_name:
            self._rail2_agent_lbl.set_full_text(f"● {ag_name}")
        else:
            self._rail2_agent_lbl.set_full_text(
                ("Not connected" if lang == "en" else "未接入") if std
                else ("No agent connected" if lang == "en" else "未接入 Agent")
            )
        self._rail2_agent_btn.setText(_t("rail2_agent_btn_std" if std else "rail2_agent_btn", lang))

    def _render_radar(self) -> None:
        lang = self._lang
        std = self._ui_mode == "standard"
        self._rail2_radar_title.setText(_t("rail2_radar_std" if std else "rail2_radar", lang))
        today = now_local().date()
        open_tasks = [t for t in self._tasks if t.get("status") in ("todo", "in_progress")]
        open_tasks.sort(
            key=lambda t: (
                t.get("deadline") is None,
                t.get("deadline") or t.get("scheduled_start") or "9999",
                t.get("priority") or "P2",
            )
        )
        set_badge(self._rail2_radar_badge, str(len(open_tasks)), "peach" if open_tasks else "mint")
        if std:
            style_pill(
                self._rail2_radar_badge,
                "#B9600F" if open_tasks else "#0F6E57",
                "#FFF4E4" if open_tasks else "#E8F7F3",
                bold=True,
            )

        clear_layout(self._radar_list_lay)
        max_items = 4 if std else (2 if self._cal_orient == "horizontal" else 4)
        if open_tasks:
            for t in open_tasks[:max_items]:
                td = _task_day(t, today)
                item = _DdlRadarCard(t, td, lang=lang, parent=self._radar_list_host)
                item.clicked.connect(self.select_date)
                self._radar_list_lay.addWidget(item)
            self._radar_list_lay.addStretch(1)
        else:
            empty = QLabel(_t("rail2_radar_empty", lang), self._radar_list_host)
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(
                f"color: {COLORS['muted']}; background: {COLORS['soft']}; border: 1.4px dashed #DCC7B6;"
                " border-radius: 11px; padding: 12px 8px; font-size: 11px; font-weight: 700;"
            )
            self._radar_list_lay.addWidget(empty)
            self._radar_list_lay.addStretch(1)

    def _sync_status_buttons(self) -> None:
        lang = self._lang
        std = self._ui_mode == "standard"
        persona = self._persona_en if lang == "en" else self._persona_zh
        self._status_head.setText(_t("status_heading_std", lang) if std else _t("status_heading", lang, name=persona))
        self._status_sub.setText(_t("status_sub", lang))
        self._late_btn.setText(_t("btn_late", lang, m=self._late_minutes))
        self._urgent_btn.setText(_t("btn_urgent", lang))

        low = self._energy_mode == "low_energy"
        if std:
            self._tired_btn.setText(_t("btn_tired_on_std" if low else "btn_tired_std", lang))
        else:
            self._tired_btn.setText(_t("btn_tired_on" if low else "btn_tired", lang))
        bg = "#6C4CE6" if low else COLORS["lavender"]
        self._tired_btn.setStyleSheet(
            f"QPushButton {{ background: {bg}; color: #FFFFFF; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['line']}; border-radius: 13px; font-size: 13px; font-weight: 900; }}"
            f"QPushButton:hover {{ background: {COLORS['lavender_hover']}; }}"
        )

    # ------------------------------------------------------------------ Interactions
    def _set_status_filter(self, key: str) -> None:
        if key == self._status_filter:
            return
        animate = self._tt_scroll.isVisible() and self._tt_scroll.width() > 40
        before_pm = self._tt_scroll.grab() if animate else None
        self._status_filter = key
        self._render_center_timetable()
        if animate and before_pm is not None:
            play_slide_transition(self._tt_scroll, before_pm, direction="fade", duration_ms=170)
        self.filter_changed.emit("scheduled", key)

    def _toggle_timetable_orientation(self) -> None:
        animate = self._tt_scroll.isVisible() and self._tt_scroll.width() > 40
        before_pm = self._tt_scroll.grab() if animate else None
        self._tt_orient = "horizontal" if self._tt_orient == "vertical" else "vertical"
        self._render_center_timetable()
        if animate and before_pm is not None:
            play_slide_transition(self._tt_scroll, before_pm, direction="fade", duration_ms=220)
        self.timetable_orientation_toggled.emit(self._tt_orient)

    def set_pet_expression(self, expr: str | None, *, hold_seconds: float | None = 3.8) -> None:
        """Drive the AI-chan's real hand-drawn facial expression from app events or user clicks."""
        if self._ui_mode == "standard":
            return
        self._pet_widget.set_expression(expr, hold_seconds=hold_seconds, animate=True)
        self._sync_pet_expr_buttons(self._pet_widget.expression())

    def _sync_pet_expr_buttons(self, active_expr: str) -> None:
        locked = self._pet_widget.locked_expression()
        shown = locked or (active_expr if active_expr not in ("neutral", "blink") else "")
        for expr_key, btn in self._pet_action_btns.items():
            btn.blockSignals(True)
            btn.setChecked(expr_key == shown)
            btn.blockSignals(False)

    def _trigger_pet_expr(self, expr: str) -> None:
        if self._pet_widget.locked_expression() == expr:
            self._pet_widget.set_expression(None, animate=False)
        else:
            self._pet_widget.set_expression(expr, hold_seconds=None, animate=True)
            if expr == "shy":
                self.pet_patted.emit()
        self._sync_pet_expr_buttons(self._pet_widget.expression())

    def _open_create_dialog(self, hour: int | None, start_quick_tab: bool = False) -> None:
        sel = self._selected_date
        if hour is None:
            now = now_local()
            hr = min(22, max(8, now.hour + 1)) if sel == now.date() else 14
        else:
            hr = hour
        default_start = datetime.combine(sel, time(hr, 0), tzinfo=local_tz())
        dlg = TaskDialog(
            task=None,
            lang=self._lang,
            default_start=default_start,
            start_quick_tab=start_quick_tab,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            payload = dlg.get_payload()
            if payload.get("_quick_batch"):
                self.task_quick_batch_requested.emit(payload)
            else:
                self.task_create_requested.emit(payload)

    def _open_edit_dialog(self, task: dict) -> None:
        dlg = TaskDialog(task=task, lang=self._lang, parent=self)
        initial = dlg.get_payload()
        if dlg.exec() == QDialog.DialogCode.Accepted:
            changes = {key: value for key, value in dlg.get_payload().items() if value != initial[key]}
            if changes:
                self.task_edit_requested.emit(str(task["id"]), changes)

    def _open_urgent_dialog(self) -> None:
        dlg = UrgentDropInDialog(lang=self._lang, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.quick_signal_triggered.emit("urgent_dropin", dlg.get_payload())

    def _show_late_menu(self) -> None:
        menu = QMenu(self)
        for mins in (15, 30, 45, 60, 90):
            act = menu.addAction(f"+{mins} min" if self._lang == "en" else f"晚了 {mins} 分钟")
            act.triggered.connect(lambda _=False, m=mins: self._set_late_minutes(m))
        menu.exec(self._late_menu_btn.mapToGlobal(QPoint(0, self._late_menu_btn.height() + 4)))

    def _set_late_minutes(self, mins: int) -> None:
        self._late_minutes = mins
        self._sync_status_buttons()
        self.quick_signal_triggered.emit("running_late", {"minutes_delta": mins})

    def _on_pet_cta(self) -> None:
        act = (self._pet or {}).get("suggested_action")
        if isinstance(act, dict):
            self.pet_action_clicked.emit(act)


# Backwards-compatible helpers / aliases used by onboarding_dialog & external imports
def _category_label(cat: str | None, lang: str = "zh") -> str:
    key = str(cat or "other").strip().lower()
    for cid, zh, en in _CATEGORIES:
        if cid == key:
            return en if normalize_lang(lang) == "en" else zh
    return str(cat or ("Other" if normalize_lang(lang) == "en" else "其他"))


class IconChip(QFrame):
    """Compact icon + text pill chip used in onboarding drafts and metadata."""

    def __init__(self, icon: str, text: str = "", tone: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(7, 2, 7, 2)
        self._lay.setSpacing(4)
        self._ic = QLabel(self)
        self._lbl = QLabel(self)
        self._lay.addWidget(self._ic)
        self._lay.addWidget(self._lbl)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_chip(icon, text, tone)

    def set_chip(self, icon: str, text: str, tone: str = "neutral") -> None:
        from .theme import BADGE_TONES

        fg, bg = BADGE_TONES.get(tone, BADGE_TONES["neutral"])
        self.setStyleSheet(
            f"QFrame {{ background: {bg}; border-radius: 9px; border: none; }}"
            f"QLabel {{ color: {fg}; font-size: 11px; font-weight: 700; background: transparent; border: none; }}"
        )
        self._ic.setPixmap(icon_pixmap(icon, fg, 12))
        self._lbl.setText(text)


class PetCompanionBanner(QFrame):
    pass


class QuickDisruptionBar(QFrame):
    pass


__all__ = [
    "IconChip",
    "_category_label",
    "TaskDialog",
    "UrgentDropInDialog",
    "PetCompanionBanner",
    "QuickDisruptionBar",
    "TaskCardWidget",
    "TaskListPage",
]
