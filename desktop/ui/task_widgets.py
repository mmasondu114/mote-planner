"""Native Mote calendar, agenda, inspector and task forms."""
from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QDateTime, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QBoxLayout,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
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
from .calendar_view import CalendarView, CALENDARS, MonthPicker, category, task_day as _task_day, week_dates
from .planner_controls import PlannerSidebar, DatePopover, DayInspector, EventDetails, SearchPopover
from .glass import GlassMenu, GlassDialog, OverlayScrollArea, BAR, INSET, tool_button
from .theme import pick, reduced_transparency
from .focus_card import FocusOverviewCard
from .next_steps import ranked_tasks, next_action
from .pet_widget import (
    AVATAR_CATALOG,
    MoteOrbAvatar,
    MotePetWidget,
    active_avatar,
    active_avatar_style,
    active_ui_mode,
    avatar_display_name,
    persona_whisper_text,
)
from .theme import (
    COLORS,
    MOOD_LABELS,
    PRIORITY_STYLES,
    BusyIndicator,
    ElidedLabel,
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
    make_label,
    normalize_lang,
    normalize_ui_mode,
    now_local,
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
    "dlg_sub_new": ("可指定时段，也可以先加入待办。", "Save a task now and use AI Schedule later."),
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
    "title_required": ("请填写任务名称", "Please enter a task title first"),
    "urgent_title": ("紧急插入任务", "Urgent Drop-in"),
    "urgent_sub": ("预览可用时间，已锁定的安排会保留。", "Preview an available time. Locked tasks stay in place."),
    "urgent_what": ("突然加了什么事？", "What just came up?"),
    "urgent_ph": ("例如：老师临时布置的表格 / 突发小组讨论", "e.g. Urgent form due tonight"),
    "urgent_minutes": ("大约需要多久", "Estimated minutes"),
    "urgent_due": ("最晚什么时候交", "Deadline"),
    "u_in2h": ("2 小时内", "In 2 hours"),
    "u_tonight": ("今晚 21:00", "Tonight 9pm"),
    "u_tomorrow": ("明天", "Tomorrow"),
    "urgent_go": ("预览调整", "Preview changes"),
    # Calendar & Timetable
    "add_task": ("新建任务", "New Task"),
    "auto_schedule": ("AI 排期", "AI Schedule"),
    "scheduling": ("排期中…", "Scheduling…"),
    "schedule_hint": ("为所有未指定时间的待办安排空档，保留已有日程。排期后可撤销。",
                      "Schedule all open tasks without a time. Existing appointments stay put. You can undo this."),
    "quick_import": ("1-3m 速建", "Quick Import"),
    "tt_vertical": ("竖排时间表", "Vertical"),
    "tt_horizontal": ("横排时间表", "Horizontal"),
    "slot_morning": ("上午", "Morning"),
    "slot_afternoon": ("下午", "Afternoon"),
    "slot_evening": ("晚上", "Evening"),
    "slot_flex": ("待定时间", "Unscheduled"),
    "click_add_slot": ("添加任务", "Add task"),
    "dlg_tab_single": ("单个新建", "Single Task"),
    "dlg_tab_quick": ("文字 / 语音 / 拍照速建", "Quick-Add (Text/Voice/Photo)"),
    "dlg_quick_hint": ("粘贴任务清单或上传图片。先预览每项任务的时段，再一起加入日历。",
                       "Paste a task list or upload a photo. Review the time slots before adding the batch."),
    "dlg_quick_ph": ("例如：\n今晚十点前交统计实验报告 45分钟\n明天下午复习英语高频词 30分钟",
                     "e.g.\nFinish statistics report by tonight 10pm 45m\nReview vocab tomorrow afternoon 30m"),
    "dlg_quick_sample": ("填入示例语音", "Insert Voice Sample"),
    "dlg_quick_photo": ("拍照 / 传截图", "Upload Photo"),
    "dlg_quick_empty": ("请输入任务或添加图片", "Enter some task text or attach a photo first"),
    "act_happy": ("开心", "Happy"),
    "act_shy": ("害羞", "Shy"),
    "act_wink": ("俏皮", "Wink"),
    "act_sleepy": ("犯困", "Sleepy"),
    "act_surprised": ("惊慌", "Shock"),
    # Per-task inline buttons
    "btn_early": ("提前完成", "Done Early"),
    "btn_tomorrow": ("预览顺延一天", "Preview a day later"),
    "btn_later": ("预览往后推", "Preview a later slot"),
    "locked_badge": ("已锁定", "Locked"),
    "del_title": ("删除任务", "Delete Task"),
    "del_msg": ("确定要删除「{title}」吗？", "Delete “{title}”?"),
    "delete": ("删除", "Delete"),
    # Companion & Prominent Status Buttons
    "change_avatar": ("设置", "Settings"),
    "status_heading": ("一键告诉 {name}", "Tell {name} Now"),
    "status_heading_std": ("调整计划 · 预览后应用", "Replan · Preview first"),
    "status_sub": ("调整计划，确认后生效", "Preview changes before applying"),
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
    "rail2_agent_btn_std": ("管理", "Manage"),
    "stat_open": ("待办", "Open"),
    "stat_done": ("今日完成", "Done"),
    "level": ("Lv.{n}", "Lv.{n}"),
}

_WEEK_SUN_ZH = ("周日", "周一", "周二", "周三", "周四", "周五", "周六")
_WEEK_SUN_EN = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")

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
class TaskDialog(GlassDialog):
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

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(8)

        self._title_lbl = make_label("", "H1")
        self._sub_lbl = make_label("", "Muted", wrap=True)
        root.addWidget(self._title_lbl)
        root.addWidget(self._sub_lbl)

        # The fields can scroll on small screens. Keep save/cancel and any
        # validation error visible, even with all advanced fields expanded.
        self._fields = QScrollArea(self)
        self._fields.setFrameShape(QFrame.Shape.NoFrame)
        self._fields.setWidgetResizable(True)
        self._fields.setFixedHeight(1)
        self._fields.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("ScrollContent")
        self._fields.setWidget(body)
        fields = QVBoxLayout(body)
        fields.setContentsMargins(0, 0, 0, 0)
        fields.setSpacing(8)
        root.addWidget(self._fields, 1)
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
            form_lay = fields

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
            fields.addWidget(self._tabs, 1)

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

        for b in (*self._prio_btns.values(), *self._energy_btns.values()):
            b.setObjectName("Option")
            b.setAutoDefault(False)
        self._select_prio(cur_p)
        self._select_energy(cur_e)
        self.set_language(self._lang)
        if self._tabs is not None:
            self._tabs.currentChanged.connect(lambda _: self._update_submit_label())
        if start_quick_tab and self._quick_edit is not None:
            self._quick_edit.setFocus()
        else:
            self._title_edit.setFocus()
        self._fit_fields()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self, self._fit_fields)

    def _fit_fields(self) -> None:
        area = self.screen().availableGeometry()
        body = self._fields.widget()
        body.layout().activate()
        self.layout().activate()
        other = self.layout().minimumSize().height() - self._fields.minimumHeight()
        height = min(body.minimumSizeHint().height() + 4, max(160, area.height() - other - 40))
        self._fields.setFixedHeight(height)
        self.layout().activate()
        self.resize(self.width(), self.minimumSizeHint().height())
        if self.isVisible() and self.geometry().bottom() > area.bottom()-12:
            self.move(self.x(), max(area.y(), area.bottom()-self.height()-12))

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
        QTimer.singleShot(0, self, self._fit_fields)

    def _toggle_details(self, checked: bool) -> None:
        self._details.setVisible(checked)
        self._more_btn.setText(_t("less" if checked else "more", self._lang))
        QTimer.singleShot(0, self, self._fit_fields)
        if checked:
            QTimer.singleShot(0, self._fields, lambda: self._fields.ensureWidgetVisible(self._details, 0, 4))

    def _select_prio(self, key: str) -> None:
        for k, btn in self._prio_btns.items():
            on = k == key
            btn.setChecked(on)

    def _select_energy(self, key: str) -> None:
        for k, btn in self._energy_btns.items():
            btn.setChecked(k==key)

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
        self._sched_toggle.setAccessibleName(self._cap_sched.text())
        self._locked.setAccessibleName(_t("f_locked",self._lang))
        self._title_edit.setAccessibleName(self._cap_title.text())
        self._minutes.setAccessibleName(_t("f_duration",self._lang))
        self._deadline_edit.setAccessibleName(_t("f_deadline",self._lang))
        self._sched_edit.setAccessibleName(_t("f_schedule",self._lang))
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


class UrgentDropInDialog(GlassDialog):
    """Compact 2D modal for inserting a surprise urgent task."""

    def __init__(self, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._deadline_key = "in2h"
        self.setModal(True)
        self.resize(440, 310)
        self.setWindowTitle(_t("urgent_title", self._lang))

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(8)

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
            b.setObjectName("Option")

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
# Agenda task. Secondary actions are shared with the day/week inspector.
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

    def __init__(
        self, task: dict, lang: str = "zh", compact: bool = False, parent: QWidget | None = None,
        *, build_content=None,
    ) -> None:
        super().__init__(parent)
        self._task = dict(task)
        self._lang = normalize_lang(lang)
        self._compact = compact
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        if build_content is None:
            self._build()
        else:
            build_content(self)

    def task_id(self) -> str:
        return str(self._task.get("id") or "")

    def task(self) -> dict:
        return dict(self._task)

    def _build(self) -> None:
        task = self._task
        lang = self._lang
        done = task.get("status") == "done"
        zh, en, accent, fg, bg = CALENDARS[category(task)]
        self.setObjectName("AgendaItem")
        self.setStyleSheet("""
            QFrame#AgendaItem { background:#F7F7F8; border-radius:12px; }
            QFrame#AgendaItem:hover { background:#F1F1F3; }
        """)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(8)
        check = make_button(
            "", "CheckCircle", icon="check" if done else None, icon_color="white", icon_size=13
        )
        check.setCheckable(True)
        check.setChecked(done)
        check.setAccessibleName(pick(lang, "恢复待办", "Reopen") if done else pick(lang, "完成", "Complete"))
        check.setToolTip(check.accessibleName())
        check.clicked.connect(lambda: self.complete_clicked.emit(self.task_id()))
        row.addWidget(check)
        info = QVBoxLayout()
        info.setSpacing(2)
        title = ElidedLabel(str(task.get("title") or ""), "H3")
        if done:
            title.setStyleSheet("color:#68686E;text-decoration:line-through;")
        info.addWidget(title)
        deadline, risk = format_countdown(task.get("deadline"), lang)
        prio = task.get("priority") or "P2"
        row.addWidget(make_badge(prio, {"P0": "danger", "P1": "warning"}.get(prio, "neutral")))
        meta = [
            pick(lang, zh, en),
            _time_range_text(task),
            format_minutes(task.get("estimated_minutes"), lang),
            deadline if task.get("deadline") else "",
        ]
        if task.get("locked"):
            meta.append(_t("locked_badge", lang))
        details = ElidedLabel("  ·  ".join(filter(None, meta)), "Subtle")
        if not done and risk in ("overdue", "urgent"):
            details.setStyleSheet(f"color:{COLORS['danger']};")
        info.addWidget(details)
        row.addLayout(info, 1)
        for name, caption, fn in (
            ("edit", _t("dlg_edit", lang), lambda: self.edit_clicked.emit(self.task())),
            ("more", pick(lang, "更多操作", "More actions"), self._more),
        ):
            button = tool_button(name, caption, self, 16)
            button.clicked.connect(fn)
            if not self._compact or name == "more":
                row.addWidget(button)
            else:
                button.hide()

    def _more(self):
        self.more_requested.emit(self.task(), self.mapToGlobal(QPoint(self.width() - 24, self.height())))

    more_requested = Signal(dict, object)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.edit_clicked.emit(self.task())

    def contextMenuEvent(self, event):
        self.more_requested.emit(self.task(), event.globalPos())

    def mouseReleaseEvent(self, event):
        event.accept()


class _AgendaGrid(QWidget):
    """Keep each horizontal time group readable as the inspector opens and closes."""

    def __init__(self, horizontal, parent):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._horizontal = horizontal
        self._columns = 0
        self.zones = []
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)

    def reflow(self):
        count = len(self.zones)
        columns = min(count, max(1, (self.width() + 10) // 232)) if self._horizontal else 1
        if count == 4 and columns == 3:
            columns = 2
        if columns == self._columns:
            return
        for i in range(max(self._columns, columns)):
            self.grid.setColumnStretch(i, int(i < columns))
        self._columns = columns
        for i, zone in enumerate(self.zones):
            self.grid.addWidget(zone, i // columns, i % columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()


class _ClickableSlotZone(QFrame):
    blank_clicked = Signal(int)

    def __init__(
        self,
        title,
        time_range,
        accent=None,
        soft_bg=None,
        default_hour=9,
        empty_hint="",
        horizontal=False,
        parent=None,
    ):
        super().__init__(parent)
        self._hour = default_hour
        root = QVBoxLayout(self)
        root.setSpacing(8)
        root.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        head.addWidget(make_label(title, "H3"))
        head.addWidget(make_label(time_range, "Subtle"), 1)
        plus = tool_button("plus", empty_hint, self, 16)
        plus.setFixedSize(24, 24)
        plus.clicked.connect(lambda: self.blank_clicked.emit(self._hour))
        head.addWidget(plus)
        root.addLayout(head)
        self._hint = make_button(empty_hint, "GhostButton", icon="plus", icon_size=13)
        self._hint.clicked.connect(lambda: self.blank_clicked.emit(self._hour))
        self._hint.setFixedHeight(44)
        self._hint.setStyleSheet(
            "QPushButton {background:#F7F7F8; color:#67676D; font-size:12px;}"
            "QPushButton:hover {background:#EEEEF0;}"
        )
        root.addWidget(self._hint)
        self.cards_lay = QVBoxLayout()
        self.cards_lay.setSpacing(6)
        root.addLayout(self.cards_lay)
        if horizontal:
            root.addStretch(1)

    def add_card(self, card):
        self._hint.hide()
        self.cards_lay.addWidget(card)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.blank_clicked.emit(self._hour)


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
            self.setStyleSheet(
                f"QFrame#QuickAvatarTile {{ background: {bg}; border:none;"
                f" border-radius: 12px; }}"
                f"QFrame#QuickAvatarTile:hover {{ background: {soft_bg}; border:none; }}"
                "QLabel { border: none; background: transparent; }"
            )
            lay = QHBoxLayout(self)
            lay.setContentsMargins(8, 4, 8, 4)
            lay.setSpacing(6)
            orb = MoteOrbAvatar(22, "calm", avatar_id=self._avatar_id, parent=self)
            lay.addWidget(orb, 0, Qt.AlignmentFlag.AlignVCenter)
            lbl = ElidedLabel(call_txt, "Body", self)
            lbl.setStyleSheet(
                f"color: {accent if active else COLORS['ink']}; font-size: 12px;"
                f" font-weight: {'900' if active else '800'};"
            )
            lay.addWidget(lbl, 1)
            install_motion(
                self, rest_y=1.0, hover_y=3.8, press_y=0.0, shadow_color=accent if active else COLORS["depth"]
            )
            return

        self.setFixedHeight(tile_height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(f"{full_name}\n{tag}" if tag else full_name)

        bg = soft_bg if active else COLORS["surface"]
        self.setStyleSheet(
            f"QFrame#QuickAvatarTile {{ background: {bg}; border:none;"
            f" border-radius: 12px; }}"
            f"QFrame#QuickAvatarTile:hover {{ background: {soft_bg}; border:none; }}"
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
            f"QFrame#DdlRadarItem {{ background: {COLORS['surface']}; border:none;"
            f" border-radius: 10px; }}"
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
            " padding: 0px 4px; font-size: 11px; font-weight: 600;"
        )
        title = ElidedLabel(str(task.get("title") or ""), "Body", self)
        title.setStyleSheet(f"color: {COLORS['ink']}; font-size: 11px; font-weight: 600;")
        top.addWidget(p_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(title, 1)
        lay.addLayout(top)

        meta_txt = ""
        if task.get("deadline"):
            cd, _urg = format_countdown(task["deadline"], lang)
            meta_txt = cd or ""
        due = parse_iso(task.get("deadline"))
        day_lbl = f"{due:%m/%d %H:%M}" if due else ("No deadline" if lang == "en" else "无截止时间")
        sub = QLabel(f"{day_lbl} · {meta_txt}" if meta_txt else day_lbl, self)
        sub.setStyleSheet(f"color: {COLORS['muted']}; font-size: 11px; font-weight: 500;")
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
    tasks_changed = Signal()
    view_changed = Signal()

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
    task_delete_requested = Signal(str, str)
    task_focus_requested = Signal(str)
    open_onboarding_requested = Signal()
    next_steps_requested = Signal()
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

        self._embedded = False
        self._view_mode = "week"
        self._sidebar_visible = True
        self._inspector_open = self._ui_mode != "standard"
        self._before_day = None
        self._shell_lay = QHBoxLayout(self)
        self._shell_lay.setContentsMargins(0, 0, 0, 0)
        self._shell_lay.setSpacing(0)
        self._build_layout_shell()
        self._refresh_all()

    # ------------------------------------------------------------------ Public API
    def selected_date(self) -> date:
        return self._selected_date

    def select_date(self, target: date) -> None:
        self._open_view(target, self._view_mode)

    def _open_view(self, target, mode):
        if not 1 < target.year < 9999:
            return
        previous = self._selected_date
        old = self._view_mode
        self.clear_inspection()
        if previous == target and old == mode:
            return
        self._selected_date = target
        self._view_mode = mode
        self.details.dismiss(restore=False)
        if mode == "day" and old != "day" and self._ui_mode == "standard":
            self._before_day = self._sidebar_visible, self._inspector_open
            self._sidebar_visible = False
            self._inspector_open = self._layout_preset != "focus_wide"
        elif old == "day" and mode != "day" and self._before_day is not None:
            self._sidebar_visible, self._inspector_open = self._before_day
            self._before_day = None
        self._apply_current_scale_dims()
        self._render_week_strip()
        animate = (
            old != mode
            or (mode == "week" and target not in self.calendar.days)
            or (mode in ("day", "agenda") and target != previous)
            or (mode == "month" and target.month != previous.month)
            or (mode == "year" and target.year != previous.year)
        )
        self._render_center_timetable(animate=animate)
        self.view_changed.emit()

    def set_view(self, mode):
        if mode in ("day", "week", "month", "year", "agenda") and mode != self._view_mode:
            self._open_view(self._selected_date, mode)

    def _inspect_task(self, task, anchor):
        if self._day_header.isHidden():
            self.details.open_task(task, anchor)
            return
        self.calendar.inspected = task["id"]
        self._day_details.display(task)
        self._main_scroll.verticalScrollBar().setValue(0)
        self.calendar.hourly.update()

    def clear_inspection(self):
        if self.calendar.inspected is not None:
            self.calendar.inspected = None
            self._day_details.display(None)
            self.calendar.hourly.update()

    def go_to_date(self):
        self.search.dismiss(restore=False)
        self.details.dismiss(restore=False)
        self.date_picker.start()

    def toggle_sidebar(self):
        self._sidebar_visible = self.sidebar.isHidden()
        if self._sidebar_visible and self.width() < 960:
            self._inspector_open = False
        self._apply_current_scale_dims()
        self.view_changed.emit()

    def toggle_inspector(self):
        self._inspector_open = not self._inspector_open
        self._apply_current_scale_dims()
        self.view_changed.emit()

    def _refresh_filters(self):
        self._render_week_strip()
        self._render_center_timetable()

    def set_tasks(self, tasks: list[dict]) -> None:
        self._tasks = list(tasks or [])
        self.details.dismiss(restore=False)
        if self.search.isVisible():
            self.search._render()
        self._render_week_strip()
        self._render_center_timetable()
        self._render_focus_card()
        self._render_right_rail2()
        self.tasks_changed.emit()

    def reveal_task(self, task: dict, *, inspect=False) -> None:
        if (self._status_filter == "done" and task.get("status") != "done") or (
            self._status_filter == "open" and task.get("status") == "done"
        ):
            self._set_status_filter("all")
        self.sidebar.calendars[category(task)].setChecked(True)
        self.select_date(_task_day(task, now_local().date()))
        self.calendar.reveal(task, inspect=inspect)
        for card in self._tt_body.findChildren(TaskCardWidget):
            if card.task_id() == task["id"]:
                QTimer.singleShot(0, card, lambda: self._tt_scroll.ensureWidgetVisible(card, 0, 16))
                break

    def _task_card(self, task: dict, zone: QWidget, *, build_content=None) -> TaskCardWidget:
        card = TaskCardWidget(task, lang=self._lang, compact=self._tt_orient == "horizontal",
                              parent=zone, build_content=build_content)
        card.complete_clicked.connect(self.task_complete_clicked.emit)
        card.early_complete_clicked.connect(self.task_early_complete_clicked.emit)
        card.push_tomorrow_clicked.connect(self.task_push_tomorrow_clicked.emit)
        card.push_later_clicked.connect(self.task_push_later_clicked.emit)
        card.lock_clicked.connect(self.task_lock_clicked.emit)
        card.edit_clicked.connect(self._open_edit_dialog)
        card.delete_clicked.connect(lambda _tid: self._delete_task(task))
        card.focus_clicked.connect(self.task_focus_requested.emit)
        card.more_requested.connect(self._task_menu)
        return card

    def update_task(self, task: dict) -> None:
        self.details.dismiss(restore=False)
        index = next(i for i, old in enumerate(self._tasks) if old["id"] == task["id"])
        old = self._tasks[index]
        self._tasks[index] = task
        self.tasks_changed.emit()
        today = now_local().date()
        days = (_task_day(old, today), _task_day(task, today))
        group_changed = days[0] != days[1] or any(
            old.get(k) != task.get(k) for k in ("priority", "status", "category")
        )
        if group_changed:
            self._render_week_strip()
        rebuild = self._selected_date in days and (
            group_changed or old.get("scheduled_start") != task.get("scheduled_start")
        )
        if self._selected_date in days:
            if rebuild:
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
        if not rebuild:
            self._refresh_grid()
        if self.search.isVisible():
            self.search._render()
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
        if self._before_day is not None:
            self._sidebar_visible = self._before_day[0]
            self._before_day = None
        self._inspector_open = um == "companion"
        self._rail2_sig = None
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
        need_rebuild = (
            (new_co != self._cal_orient) or (new_lp != self._layout_preset) or (new_um != self._ui_mode)
        )
        week_changed = need_rebuild or (new_ws != self._week_start)
        tt_changed = need_rebuild or (new_to != self._tt_orient)
        pins_changed = need_rebuild or (new_pins != self._pinned_avatars)
        rhythm_changed = (
            need_rebuild or (new_df != self._daily_focus_minutes) or (new_mb != self._max_block_minutes)
        )
        self._week_start = new_ws
        self._cal_orient = new_co
        self._tt_orient = new_to
        self._layout_preset = new_lp
        self._ui_mode = new_um
        self._daily_focus_minutes = new_df
        self._max_block_minutes = new_mb
        self._pinned_avatars = new_pins
        if need_rebuild:
            self._inspector_open = new_lp != "focus_wide" and (
                new_um == "companion" or new_lp == "companion_left" or self._view_mode == "day"
            )
            if self._before_day and self._view_mode == "day":
                self._before_day = self._before_day[0], new_lp == "companion_left"
            self._apply_current_scale_dims()
            self.view_changed.emit()
        if week_changed:
            self.tasks_changed.emit()
            self._render_week_strip()
        if tt_changed or week_changed:
            self._render_center_timetable()
        if rhythm_changed:
            self._render_focus_card()
        if need_rebuild:
            self._render_companion_panel()
            self._sync_status_buttons()
        if pins_changed:
            self._render_right_rail2()

    def open_quick_add(self) -> None:
        self.open_onboarding_requested.emit()

    def apply_screen_scale(self, win_width: int, _win_height: int = 900) -> None:
        self._available_width = win_width
        self._screen_tier = "2k" if win_width >= 1660 else ("1k" if win_width >= 1320 else "compact")
        self._apply_current_scale_dims()

    def _is_horiz_cal(self) -> bool:
        if self._ui_mode == "standard":
            return self._layout_preset != "compact"
        return self._cal_orient == "horizontal" or self._layout_preset == "focus_wide"

    def set_embedded(self, embedded: bool):
        if self._embedded == embedded:
            return
        self._embedded = embedded
        self._apply_current_scale_dims()
        if self._view_mode == "agenda":
            self._render_week_strip()

    def _apply_current_scale_dims(self):
        std = self._ui_mode == "standard"
        w = getattr(self, "_available_width", 1280)
        left = self._layout_preset == "companion_left"
        side = not self._embedded and self._sidebar_visible and not (self._inspector_open and w < 960)
        extra = (
            not self._embedded
            and not std
            and self._layout_preset in ("balanced", "companion_left")
            and w >= 1280
        )
        day = not self._embedded and self._view_mode == "day" and std and self._inspector_open
        self._right_col.setFixedWidth((338 if day else 304) if std else (300 if w >= 1440 else 280))
        showing_day = not self._day_header.isHidden()
        if showing_day != day:
            self._day_header.setVisible(day)
            controls = self.calendar.date_controls
            if day:
                self._day_header.layout().addWidget(controls, 0, Qt.AlignmentFlag.AlignTop)
            else:
                self.calendar._navigation.addWidget(controls)
                self.clear_inspection()
            controls.show()
            self._right_col.setStyleSheet("QFrame#Inspector {border-left: 1px solid #E9E9EC;}" if day else "")
        self._secondary_host.setFixedWidth(248)
        self.sidebar.setFixedWidth(232 if w >= 1440 else (216 if w >= 1100 else 190))
        self.sidebar.setVisible(side)
        self._shell_lay.setContentsMargins(INSET if side else 0, INSET, 0, INSET)
        self._calendar_host.layout().setContentsMargins(0, (56 if self._embedded else BAR) - INSET, 0, 0)
        self._focus_card.setVisible(std)
        self._pet_card.setVisible(not std)
        self._status_sub.setVisible(not std)
        self._right_col.setVisible(not self._embedded and self._inspector_open)
        self._secondary_host.setVisible(self._inspector_open and extra)
        # A compact companion window keeps the second rail in the first
        # inspector's scroll area instead of cutting off one of its panels.
        owner = self._secondary_layout if extra else self._rail_layout
        if owner.indexOf(self._right_rail2) < 0:
            owner.addWidget(self._right_rail2)
        self._right_rail2.setVisible(not std)
        order = 1 if left else 2
        if self._shell_lay.indexOf(self._right_col) != order:
            self._shell_lay.removeWidget(self._right_col)
            self._shell_lay.insertWidget(order, self._right_col)
        size = 248 if w >= 1440 else (224 if w >= 1100 else 204)
        self._pet_widget.setFixedSize(size, size)
        rail = self._rail_layout if std else self._extra_layout
        if rail.indexOf(self._avatar_wall_card) < 0:
            for card in (self._avatar_wall_card, self._radar_card):
                rail.addWidget(card)
                card.show()
        self._center_card.layout().setDirection(
            QBoxLayout.Direction.TopToBottom if self._is_horiz_cal() else QBoxLayout.Direction.LeftToRight
        )
        self._week_row.setDirection(
            QBoxLayout.Direction.LeftToRight if self._is_horiz_cal() else QBoxLayout.Direction.TopToBottom
        )
        if self._is_horiz_cal():
            self._week_frame.setMaximumWidth(16777215)
            self._week_frame.setFixedHeight(50)
        else:
            self._week_frame.setMaximumHeight(16777215)
            self._week_frame.setFixedWidth(100)
        self._schedule_sample()

    def set_filters(self, _sort_by: str, status_filter: str) -> None:
        self._status_filter = status_filter
        self._refresh_filters()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self._refresh_all()

    def set_busy(self, busy: bool) -> None:
        self._is_busy = bool(busy)
        self._busy.set_running(self._is_busy)
        if self._is_busy:
            self.details.dismiss(restore=False)
        self.calendar.stack.setEnabled(not busy)
        self._sync_timer_controls(self._focus_card._running)
        self._day_details.setEnabled(not busy)
        if not busy and self._day_details.task:
            self._day_details.lock.set_checked_silent(bool(self._day_details.task.get("locked")))
        for w in (
            self._capture_btn,
            self._steps_btn,
            self._replan_btn,
            self._schedule_btn,
            self._add_btn,
            self._late_btn,
            self._late_menu_btn,
            self._tired_btn,
            self._urgent_btn,
            self._pet_cta_btn,
            self._tt_body,
            self._avatar_grid_host,
            self._rail2_agent_btn,
        ):
            w.setEnabled(not self._is_busy)

    def set_scheduling(self, scheduling: bool) -> None:
        self._scheduling = scheduling
        self._schedule_btn.setText(_t("scheduling" if scheduling else "auto_schedule", self._lang))

    # ------------------------------------------------------------------ Adaptive Shell
    def _build_layout_shell(self):
        self.sidebar = PlannerSidebar(self)
        self._capture_btn = self.sidebar.capture
        self._steps_btn = self.sidebar.steps
        self._schedule_btn = self.sidebar.schedule
        self._replan_btn = self.sidebar.adjust
        self._filter_btns = self.sidebar.filter_buttons
        self._next_title = self.sidebar.next_title
        self._next_detail = self.sidebar.next_detail
        self._capture_btn.clicked.connect(self.open_quick_add)
        self._steps_btn.clicked.connect(self.next_steps_requested.emit)
        self._replan_btn.clicked.connect(self._show_replan_menu)
        self._schedule_btn.clicked.connect(self.auto_schedule_requested.emit)
        self.sidebar.filters_changed.connect(self._refresh_filters)
        self.sidebar.status_changed.connect(self._set_status_filter)
        self.sidebar.inspect_requested.connect(self.toggle_inspector)
        self.sidebar.focus_requested.connect(lambda: self._focus_card._toggle_btn.click())
        self.sidebar.picker.picked.connect(self.select_date)
        self.sidebar.picker.opened.connect(lambda d: self._open_view(d, "month"))

        self._center_card = QWidget(self)
        self._center_card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        cc = QVBoxLayout(self._center_card)
        cc.setContentsMargins(0, 0, 0, 0)
        cc.setSpacing(8)
        self._week_frame = QFrame(self._center_card)
        self._week_frame.setObjectName("SoftCard")
        self._week_row = QHBoxLayout(self._week_frame)
        self._week_row.setContentsMargins(4, 4, 4, 4)
        self._week_row.setSpacing(4)
        self._tt_host = QWidget(self._center_card)
        layout = QVBoxLayout(self._tt_host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self._tt_toggle_btn = make_button("", "ChipButton", icon="agenda", icon_size=15)
        self._tt_toggle_btn.clicked.connect(self._toggle_timetable_orientation)
        self._add_btn = make_button("", "SecondaryButton", icon="plus", icon_size=15)
        self._add_btn.clicked.connect(lambda: self._open_create_dialog(None))
        actions.addWidget(self._tt_toggle_btn)
        actions.addStretch(1)
        actions.addWidget(self._add_btn)
        layout.addLayout(actions)
        self._tt_scroll = OverlayScrollArea(self._tt_host)
        self._tt_scroll.setWidgetResizable(True)
        self._tt_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._tt_body = QWidget()
        self._tt_body.setObjectName("Transparent")
        self._tt_body_lay = QVBoxLayout(self._tt_body)
        self._tt_body_lay.setContentsMargins(0, 0, 8, 8)
        self._tt_body_lay.setSpacing(8)
        self._tt_scroll.setWidget(self._tt_body)
        layout.addWidget(self._tt_scroll, 1)
        cc.setContentsMargins(16, 4, 16, 8)
        cc.addWidget(self._week_frame)
        cc.addWidget(self._tt_host, 1)

        self._calendar_host = QWidget(self)
        self._calendar_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        center = QVBoxLayout(self._calendar_host)
        center.setContentsMargins(0, BAR - 2, 0, 0)
        center.setSpacing(0)
        self._busy = BusyIndicator(self._calendar_host, height=2)
        center.addWidget(self._busy)
        self.calendar = CalendarView(self._center_card, self._calendar_host)
        center.addWidget(self.calendar, 1)
        self.details = EventDetails(self)
        self.search = SearchPopover(self)
        self.date_picker = DatePopover(self)
        self.calendar.title.clicked.connect(self.go_to_date)
        self.calendar.select.connect(self.select_date)
        self.calendar.drill.connect(self._open_view)
        self.calendar.day_changed.connect(self._refresh_all)
        self.calendar.inspection_closed.connect(self.clear_inspection)
        self.calendar.create.connect(self._create_interval)
        self.calendar.change.connect(self.task_edit_requested.emit)
        self.calendar.inspect.connect(self._inspect_task)
        self.calendar.menu.connect(self._task_menu)
        self.calendar.remove.connect(self._delete_task)
        self.calendar.edit.connect(self._open_edit_dialog)
        self._sample_timer = QTimer(self)
        self._sample_timer.setSingleShot(True)
        self._sample_timer.timeout.connect(self._sample_sidebar)
        self.calendar.backdrop_changed.connect(self._schedule_sample)

        self._right_col, self._rail_layout = self._inspector()
        self._main_scroll = self._right_col.findChild(OverlayScrollArea)
        self._day_header = QWidget(self._right_col)
        self._day_header.setFixedHeight(129)
        self._day_header.hide()
        day_row = QHBoxLayout(self._day_header)
        day_row.setContentsMargins(0, 4, 6, 6)
        self._day_picker = MonthPicker(self._day_header, inline=True)
        self._day_picker.setFixedSize(174, 119)
        self._day_picker.picked.connect(self.select_date)
        day_row.addWidget(self._day_picker)
        day_row.addStretch(1)
        self._right_col.layout().insertWidget(0, self._day_header)
        self._day_details = DayInspector(self)
        self._rail_layout.addWidget(self._day_details)
        self._secondary_host, self._secondary_layout = self._inspector()
        self._right_rail2 = QWidget(self._secondary_host)
        self._extra_layout = QVBoxLayout(self._right_rail2)
        self._extra_layout.setContentsMargins(0, 0, 0, 0)
        self._extra_layout.setSpacing(8)
        self._secondary_layout.addWidget(self._right_rail2)
        self._focus_card = FocusOverviewCard(lang=self._lang, parent=self._right_col)
        self._focus_card.focus_started.connect(self._on_focus_timer_started)
        self._focus_card.focus_completed.connect(self._on_focus_timer_completed)
        self._focus_card.clock_changed.connect(self.sidebar.show_timer)
        self._focus_card.clock_changed.connect(lambda _, running, label: self._sync_timer_controls(running))
        self._rail_layout.addWidget(self._focus_card)

        self._pet_card = QFrame(self._right_col)
        self._pet_card.setObjectName("SoftCard")
        pc = QVBoxLayout(self._pet_card)
        pc.setContentsMargins(12, 12, 12, 12)
        pc.setSpacing(8)
        head = QHBoxLayout()
        self._pet_name_lbl = make_label("", "H3")
        self._switch_avatar_btn = make_button("", "ChipButton")
        self._switch_avatar_btn.clicked.connect(self.open_settings_requested.emit)
        head.addWidget(self._pet_name_lbl, 1)
        head.addWidget(self._switch_avatar_btn)
        pc.addLayout(head)
        self._pet_widget = MotePetWidget("stage", self._pet_card)
        self._pet_widget.clicked.connect(self.pet_patted.emit)
        pc.addWidget(self._pet_widget, 0, Qt.AlignmentFlag.AlignHCenter)
        self._pet_action_btns = {}
        self._pet_expr_meta = (
            ("happy", "act_happy"),
            ("shy", "act_shy"),
            ("wink", "act_wink"),
            ("sleepy", "act_sleepy"),
            ("surprised", "act_surprised"),
        )
        expressions = QHBoxLayout()
        expressions.setSpacing(2)
        for key, _ in self._pet_expr_meta:
            b = make_button("", "ChipButton")
            b.setCheckable(True)
            b.setStyleSheet("QPushButton#ChipButton {padding:4px 1px; font-size:11px;}")
            b.clicked.connect(lambda checked=False, k=key: self._trigger_pet_expr(k))
            self._pet_action_btns[key] = b
            expressions.addWidget(b, 1)
        self._pet_widget.expression_changed.connect(self._sync_pet_expr_buttons)
        pc.addLayout(expressions)
        self._whisper_lbl = make_label("", "Muted", wrap=True)
        pc.addWidget(self._whisper_lbl)
        stats = QHBoxLayout()
        self._lvl_badge = make_badge("Lv.1")
        self._mood_badge = make_badge("")
        self._stats_lbl = make_label("", "Subtle")
        stats.addWidget(self._lvl_badge)
        stats.addWidget(self._mood_badge)
        stats.addStretch(1)
        stats.addWidget(self._stats_lbl)
        pc.addLayout(stats)
        self._pet_cta_btn = make_button("", "SecondaryButton", icon="play", icon_size=14)
        self._pet_cta_btn.clicked.connect(self._on_pet_cta)
        pc.addWidget(self._pet_cta_btn)
        self._rail_layout.addWidget(self._pet_card)

        self._status_card = QFrame(self._right_col)
        self._status_card.setObjectName("SoftCard")
        status = QVBoxLayout(self._status_card)
        status.setContentsMargins(16, 12, 16, 12)
        status.setSpacing(4)
        self._status_head = make_label("", "H3")
        self._status_sub = make_label("", "Subtle")
        status.addWidget(self._status_head)
        status.addWidget(self._status_sub)
        late = QHBoxLayout()
        late.setSpacing(2)
        self._late_btn = make_button("", "GhostButton", icon="clock")
        self._late_btn.clicked.connect(
            lambda: self.quick_signal_triggered.emit("running_late", {"minutes_delta": self._late_minutes})
        )
        self._late_menu_btn = tool_button("chevron_down", "选择延误时长", self._status_card, 16)
        self._late_menu_btn.clicked.connect(self._show_late_menu)
        late.addWidget(self._late_btn, 1)
        late.addWidget(self._late_menu_btn)
        status.addLayout(late)
        self._tired_btn = make_button("", "GhostButton", icon="moon")
        self._tired_btn.clicked.connect(lambda: self.quick_signal_triggered.emit("low_energy", {}))
        self._urgent_btn = make_button("", "GhostButton", icon="bolt")
        self._urgent_btn.clicked.connect(self._open_urgent_dialog)
        for b in (self._late_btn, self._tired_btn, self._urgent_btn):
            b.setStyleSheet("QPushButton {text-align:left; padding:0px 4px;}")
            b.setFixedHeight(32)
        status.addWidget(self._tired_btn)
        status.addWidget(self._urgent_btn)
        self._rail_layout.addWidget(self._status_card)

        self._avatar_wall_card = QFrame(self._right_col)
        self._avatar_wall_card.setObjectName("SoftCard")
        avatars = QVBoxLayout(self._avatar_wall_card)
        avatars.setContentsMargins(12, 12, 12, 12)
        avatars.setSpacing(8)
        head = QHBoxLayout()
        self._rail2_av_title = make_label("", "H3")
        self._rail2_av_hint = make_label("", "Subtle")
        self._rail2_agent_lbl = ElidedLabel("", "Subtle")
        self._rail2_agent_btn = make_button("", "LinkButton")
        self._rail2_agent_btn.clicked.connect(self.open_agents_requested.emit)
        head.addWidget(self._rail2_av_title)
        head.addWidget(self._rail2_agent_lbl, 1)
        head.addWidget(self._rail2_agent_btn)
        avatars.addLayout(head)
        avatars.addWidget(self._rail2_av_hint)
        self._avatar_grid_host = QWidget()
        self._avatar_grid = QGridLayout(self._avatar_grid_host)
        self._avatar_grid.setContentsMargins(0, 0, 0, 0)
        self._avatar_grid.setSpacing(6)
        avatars.addWidget(self._avatar_grid_host)

        self._radar_card = QFrame(self._right_col)
        self._radar_card.setObjectName("SoftCard")
        radar = QVBoxLayout(self._radar_card)
        radar.setContentsMargins(12, 12, 12, 12)
        radar.setSpacing(8)
        head = QHBoxLayout()
        self._rail2_radar_title = make_label("", "H3")
        self._rail2_radar_badge = make_badge("0")
        head.addWidget(self._rail2_radar_title, 1)
        head.addWidget(self._rail2_radar_badge)
        radar.addLayout(head)
        self._radar_list_host = QWidget()
        self._radar_list_lay = QVBoxLayout(self._radar_list_host)
        self._radar_list_lay.setContentsMargins(0, 0, 0, 0)
        self._radar_list_lay.setSpacing(4)
        radar.addWidget(self._radar_list_host)
        self._shell_lay.addWidget(self.sidebar)
        self._shell_lay.addWidget(self._calendar_host, 1)
        self._shell_lay.addWidget(self._right_col)
        self._shell_lay.addWidget(self._secondary_host)
        self.sidebar.raise_()
        self._apply_current_scale_dims()

    def _inspector(self):
        outer = QFrame(self)
        outer.setObjectName("Inspector")
        lay = QVBoxLayout(outer)
        lay.setContentsMargins(8, BAR, 8, 8)
        scroll = OverlayScrollArea(outer)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        items = QVBoxLayout(content)
        items.setContentsMargins(0, 4, 4, 8)
        items.setSpacing(8)
        items.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(content)
        lay.addWidget(scroll)
        return outer, items

    def _schedule_sample(self):
        if not self._sample_timer.isActive() and self.isVisible() and self.sidebar.isVisible():
            self._sample_timer.start(32)

    def _sample_sidebar(self):
        # Extend the content edge underneath the sidebar without capturing
        # this panel or asking the window system for desktop pixels.
        if not self.sidebar.isVisible() or reduced_transparency():
            return
        content = self.calendar.stack.currentWidget()
        if content.width() < 32 or content.height() < 32:
            return
        origin = self.calendar.gutter if content is self.calendar.hourly else 0
        width = min(content.width() - origin, self.sidebar.width())
        sample = content.grab(QRect(origin, 0, width, content.height()))
        self.sidebar.set_sample(QPixmap.fromImage(sample.toImage().mirrored(True, False)))

    def showEvent(self, event):
        super().showEvent(event)
        self._schedule_sample()

    def _create_interval(self, day, minute, duration):
        if self._is_busy:
            return
        self.select_date(day)
        self._open_create_dialog(None, minute=minute, duration=duration)

    def _delete_task(self, task):
        if self._is_busy:
            return
        # Freeze the version behind this dialog, including across its nested Qt event loop.
        task_id, version = task["id"], task.get("updated_at")
        if not version:
            return
        box = QMessageBox(self)
        box.setWindowTitle(_t("del_title", self._lang))
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(_t("del_msg", self._lang, title=task["title"]))
        box.setInformativeText(pick(self._lang, "手动删除会清空排期撤销记录，删除后无法撤销。",
                                    "Manual deletion clears scheduling undo history and cannot be undone."))
        ok = box.addButton(_t("delete", self._lang), QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(_t("cancel", self._lang), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is ok:
            self.task_delete_requested.emit(task_id, version)

    def _task_menu(self, task, pos):
        if self._is_busy:
            return
        menu = GlassMenu(self)
        tid = task["id"]
        lang = self._lang
        done = task.get("status") == "done"

        def action(icon, name, fn):
            menu.addAction(make_icon(icon, COLORS["ink"], 16), name, fn)

        action("edit", _t("dlg_edit", lang), lambda: self._open_edit_dialog(task))
        action(
            "check",
            pick(lang, "恢复待办", "Reopen") if done else pick(lang, "完成", "Complete"),
            lambda: self.task_complete_clicked.emit(tid),
        )
        if not done:
            action("play", pick(lang, "开始专注", "Start Focus"), lambda: self.task_focus_requested.emit(tid))
            action("clock", _t("btn_early", lang), lambda: self.task_early_complete_clicked.emit(tid))
            if task.get("scheduled_start"):
                lock = task.get("locked")
                action(
                    "unlock" if lock else "lock",
                    pick(lang, "解锁时段", "Unlock") if lock else pick(lang, "锁定时段", "Lock"),
                    lambda: self.task_lock_clicked.emit(tid),
                )
            if not task.get("locked"):
                action("arrow_right", _t("btn_later", lang), lambda: self.task_push_later_clicked.emit(tid))
                action(
                    "calendar", _t("btn_tomorrow", lang), lambda: self.task_push_tomorrow_clicked.emit(tid)
                )
        calendars = menu.submenu(pick(lang, "移至日历", "Move to calendar"))
        for key, (zh, en, color, _, _) in CALENDARS.items():
            current = category(task) == key
            entry = calendars.addAction(
                make_icon("check" if current else "calendar", color, 16), pick(lang, zh, en)
            )
            entry.setEnabled(not current)
            entry.triggered.connect(
                lambda checked=False, k=key: self.task_edit_requested.emit(tid, {"category": k})
            )
        menu.addSeparator()
        action("trash", _t("delete", lang), lambda: self._delete_task(task))
        menu.exec(pos)
        menu.deleteLater()

    # ------------------------------------------------------------------ Rendering
    def _refresh_all(self) -> None:
        self._render_week_strip()
        self._render_center_timetable()
        self._render_focus_card()
        self._render_companion_panel()
        self._render_right_rail2()
        self._sync_status_buttons()

    def _render_actions(self) -> None:
        en = self._lang == "en"
        ranked = ranked_tasks(self._tasks)
        self._capture_btn.setText("Quick capture" if en else "快速录入")
        self._capture_btn.setToolTip(
            "Paste a list, dictate or import an image" if en else "粘贴通知、口述或导入截图，核对后再排期"
        )
        self._steps_btn.setText("Plan steps" if en else "拆解与排序")
        self._steps_btn.setToolTip(
            "Choose what to do first and edit steps" if en else "按优先顺序选任务，调整每一步的内容和时长"
        )
        self._replan_btn.setText("Replan" if en else "调整计划")
        if ranked:
            task = ranked[0]
            step = next_action(task, self._lang)
            title = ("Up next · " if en else "建议先做 · ") + task["title"]
            if step:
                detail = (f"{step['minutes']} min · " if en else f"{step['minutes']} 分钟 · ") + step["title"]
            else:
                detail = (
                    "All steps checked. Review and finish."
                    if en
                    else "步骤已全部勾选，可在「拆解与排序」中确认完成。"
                )
        else:
            title = "Capture an assignment" if en else "把作业通知贴进来"
            detail = (
                "Review text, voice or images before scheduling."
                if en
                else "支持文字、语音和截图，核对截止时间后再排期。"
            )
        self._next_title.set_full_text(title)
        self._next_detail.set_full_text(detail)

    def _render_focus_card(self) -> None:
        self._render_actions()
        if hasattr(self, "_focus_card"):
            self._focus_card.set_state(
                self._tasks,
                self._pet,
                daily_focus_minutes=self._daily_focus_minutes,
                max_block_minutes=self._max_block_minutes,
                lang=self._lang,
            )

    def _sync_timer_controls(self, running):
        # Pausing the clock is local and must remain available during a request.
        enabled = running or not self._is_busy
        self.sidebar.play.setEnabled(enabled)
        self._focus_card._toggle_btn.setEnabled(enabled)

    def _on_focus_timer_started(self, task_id: str) -> None:
        if task_id:
            self.pet_action_clicked.emit(
                {"action_type": "focus_next", "payload": {"task_id": task_id, "_from_timer": True}}
            )
        else:
            self.pet_action_clicked.emit({"action_type": "focus_next", "payload": {"_from_timer": True}})

    def _on_focus_timer_completed(self, _task_id: str) -> None:
        self.pet_action_clicked.emit({"action_type": "focus_end", "payload": {}})

    def _week_days(self):
        return week_dates(self._selected_date, self._week_start == "monday")

    def _shift_week(self, delta_days):
        self.select_date(self._selected_date + timedelta(days=delta_days))

    def _render_week_strip(self):
        today = now_local().date()
        tasks = self.sidebar.filter_tasks(self._tasks, self._status_filter)
        marked = {_task_day(t, today) for t in tasks}
        self.sidebar.refresh(
            self._lang,
            self._selected_date,
            self._week_start == "monday",
            marked,
            self._status_filter,
            self._ui_mode == "standard",
        )
        if self._view_mode == "day":
            self._day_picker.set_month(
                self._selected_date, self._selected_date, self._lang, self._week_start == "monday", marked
            )
        if self._view_mode != "agenda":
            return
        clear_layout(self._week_row)
        for delta in (-7, 7):
            btn = tool_button(
                "chevron_left" if delta < 0 else "chevron_right",
                pick(self._lang, "上一周", "Previous week")
                if delta < 0
                else pick(self._lang, "下一周", "Next week"),
                self._week_frame,
                16,
            )
            btn.setFixedSize(22, 22)
            btn.clicked.connect(lambda checked=False, n=delta: self._shift_week(n))
            self._week_row.addWidget(btn, 0, Qt.AlignmentFlag.AlignCenter)
            if delta < 0:
                for day in self._week_days():
                    separator = "\n" if self._embedded and self._is_horiz_cal() else "  "
                    b = make_button(f"{_weekday_label(day, self._lang)}{separator}{day.day}", "ChipButton")
                    b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
                    b.setCheckable(True)
                    b.setChecked(day == self._selected_date)
                    b.clicked.connect(lambda checked=False, d=day: self.select_date(d))
                    b.setStyleSheet("""
                        QPushButton#ChipButton {padding:0 2px;background:transparent;}
                        QPushButton#ChipButton:hover {background:rgba(0,0,0,10);}
                        QPushButton#ChipButton:checked {background:white;color:#9F441E;}
                    """)
                    self._week_row.addWidget(b, 1)

    def _refresh_grid(self, animate=False):
        tasks = self.sidebar.filter_tasks(self._tasks, self._status_filter)
        self.calendar.refresh(
            self._selected_date,
            self._view_mode,
            self._lang,
            self._week_start == "monday",
            tasks,
            animate=animate,
        )
        if self.calendar.inspected is not None:
            selected = next((task for task in tasks if task["id"] == self.calendar.inspected), None)
            if selected is None or not self.calendar.has_event(self.calendar.inspected):
                self.clear_inspection()
            else:
                self._day_details.display(selected)
        return tasks

    def _render_center_timetable(self, *, animate=False):
        lang = self._lang
        today = now_local().date()
        sel = self._selected_date
        self._tt_toggle_btn.setText(
            _t("tt_horizontal" if self._tt_orient == "vertical" else "tt_vertical", lang)
        )
        self._add_btn.setText(_t("add_task", lang))
        self.set_scheduling(self._scheduling)
        self._schedule_btn.setToolTip(_t("schedule_hint", lang))
        visible = self._refresh_grid(animate)
        day_tasks = [t for t in visible if _task_day(t, today) == sel]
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
            ("morning", "08:00 – 12:00", 9),
            ("afternoon", "12:00 – 18:00", 14),
            ("evening", "18:00 – 23:00", 19),
        ]
        if buckets["flex"]:
            slots_meta.append(("flex", "", 15))

        horiz_tt = self._tt_orient == "horizontal"
        container = _AgendaGrid(horiz_tt, self._tt_body)
        for key, rng, def_hr in slots_meta:
            title = _t("slot_" + key, lang)
            zone = _ClickableSlotZone(
                title=title,
                time_range=rng,
                default_hour=def_hr,
                empty_hint=_t("click_add_slot", lang, slot=title),
                horizontal=horiz_tt,
                parent=container,
            )
            zone.blank_clicked.connect(self._open_create_dialog)
            for t in buckets[key]:
                zone.add_card(self._task_card(t, zone))
            container.zones.append(zone)
        container.reflow()
        self._tt_body_lay.addWidget(container)

        if not day_tasks:
            if self._status_filter != "all":
                message = (
                    "No matching tasks. Select All to see the whole day."
                    if lang == "en"
                    else "当前筛选下没有任务。选择「全部」可查看这一天的完整安排。"
                )
            else:
                message = (
                    "Click a time slot to add one task, or use Quick capture to paste a list."
                    if lang == "en"
                    else "点击空白时段可新建单项任务。多条作业通知可以一起粘贴到「快速录入」。"
                )
            tip = QLabel(message, self._tt_body)
            tip.setWordWrap(True)
            tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tip.setStyleSheet(f"color: {COLORS['muted']}; padding: 10px 14px; font-size: 12px;")
            self._tt_body_lay.addWidget(tip)

        self._tt_body_lay.addStretch(1)

    def _render_companion_panel(self) -> None:
        lang = self._lang
        pet = self._pet or {}
        mood = str(pet.get("mood") or "calm")
        self._pet_widget.set_mood(mood)

        aid, _ = active_avatar()
        for widget in (
            self._pet_widget,
            self._switch_avatar_btn,
            self._lvl_badge,
            self._mood_badge,
            *self._pet_action_btns.values(),
        ):
            widget.setVisible(aid != "none")
        self._pet_name_lbl.setText(avatar_display_name(aid, lang))
        self._switch_avatar_btn.setText(_t("change_avatar", lang))
        for expr_key, lbl_key in self._pet_expr_meta:
            btn = self._pet_action_btns.get(expr_key)
            if btn is not None:
                btn.setText(_t(lbl_key, lang))
        self._sync_pet_expr_buttons(self._pet_widget.expression())

        # Prefer server persona whisper (includes pat/completed reactions); fallback to local persona table
        whisper = pet.get("whisper_en") if lang == "en" else pet.get("whisper")
        if aid == "none":
            whisper = (
                "Connect an agent to unlock an avatar."
                if lang == "en"
                else "在 Agent 中心接入后，形象会出现在这里。"
            )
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
        return (
            self._lang,
            self._ui_mode,
            active_avatar(),
            active_avatar_style(),
            tuple(self._pinned_avatars),
            ag_name,
        )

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
                ("Connect an assistant" if lang == "en" else "接入 AI 助手")
                if std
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
            self._rail2_agent_lbl.set_full_text(ag_name)
        else:
            self._rail2_agent_lbl.set_full_text(
                ("Not connected" if lang == "en" else "未接入")
                if std
                else ("No agent connected" if lang == "en" else "未接入 Agent")
            )
        self._rail2_agent_btn.setText(_t("rail2_agent_btn_std", lang))

    def _render_radar(self) -> None:
        lang = self._lang
        std = self._ui_mode == "standard"
        self._rail2_radar_title.setText(_t("rail2_radar_std" if std else "rail2_radar", lang))
        today = now_local().date()
        open_tasks = [
            t
            for t in self._tasks
            if t.get("status") in ("todo", "in_progress") and parse_iso(t.get("deadline"))
        ]
        open_tasks.sort(key=lambda t: (parse_iso(t["deadline"]), t.get("priority") or "P2"))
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
                item.clicked.connect(lambda _, task=t: self.reveal_task(task))
                self._radar_list_lay.addWidget(item)
            self._radar_list_lay.addStretch(1)
        else:
            empty = QLabel(_t("rail2_radar_empty", lang), self._radar_list_host)
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setObjectName("Muted")
            self._radar_list_lay.addWidget(empty)
            self._radar_list_lay.addStretch(1)

    def _sync_status_buttons(self) -> None:
        lang = self._lang
        std = self._ui_mode == "standard"
        persona = self._persona_en if lang == "en" else self._persona_zh
        self._status_head.setText(
            _t("status_heading_std", lang) if std else _t("status_heading", lang, name=persona)
        )
        self._status_sub.setText(_t("status_sub", lang))
        self._late_menu_btn.setAccessibleName("Choose a delay" if lang == "en" else "选择延误时长")
        self._late_menu_btn.setToolTip(
            "Select minutes to preview" if lang == "en" else "按实际晚到的分钟数预览调整"
        )
        self._late_btn.setText(_t("btn_late", lang, m=self._late_minutes))
        self._urgent_btn.setText(_t("btn_urgent", lang))

        low = self._energy_mode == "low_energy"
        if std:
            self._tired_btn.setText(_t("btn_tired_on_std" if low else "btn_tired_std", lang))
        else:
            self._tired_btn.setText(_t("btn_tired_on" if low else "btn_tired", lang))
        self._tired_btn.setCheckable(low)
        self._tired_btn.setChecked(low)

    # ------------------------------------------------------------------ Interactions
    def _set_status_filter(self, key: str) -> None:
        same = key == self._status_filter
        self._status_filter = key
        self._render_week_strip()
        if not same:
            self._render_center_timetable()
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

    def _open_create_dialog(
        self,
        hour: int | None,
        start_quick_tab: bool = False,
        *,
        minute: int | None = None,
        duration: int = 45,
    ) -> None:
        if self._is_busy:
            return
        sel = self._selected_date
        if hour is None:
            now = now_local()
            hr = min(22, max(8, now.hour + 1)) if sel == now.date() else 14
        else:
            hr = hour
        default_start = datetime.combine(sel, time(hr, 0), tzinfo=local_tz())
        if minute is not None and minute >= 0:
            default_start = datetime.combine(sel, time(), tzinfo=local_tz()) + timedelta(minutes=minute)
        dlg = TaskDialog(
            task=None,
            lang=self._lang,
            default_start=default_start,
            start_quick_tab=start_quick_tab,
            parent=self,
        )
        if minute is not None and minute >= 0:
            dlg._minutes.setMaximum(max(duration, dlg._minutes.maximum()))
            dlg._minutes.setValue(duration)
            dlg._sched_toggle.setChecked(True)
        elif minute == -1:
            dlg._apply_dl_preset("custom")
            dlg._title_edit.setFocus()
        if dlg.exec() == QDialog.DialogCode.Accepted:
            payload = dlg.get_payload()
            if payload.get("_quick_batch"):
                self.task_quick_batch_requested.emit({**payload, "_review": True})
            else:
                self.task_create_requested.emit(payload)

    def _open_edit_dialog(self, task: dict) -> None:
        self.details.dismiss(restore=False)
        if self._is_busy:
            return
        version = task.get("updated_at")
        dlg = TaskDialog(task=task, lang=self._lang, parent=self)
        initial = dlg.get_payload()
        if dlg.exec() == QDialog.DialogCode.Accepted:
            changes = {key: value for key, value in dlg.get_payload().items() if value != initial[key]}
            if changes:
                if version:
                    # The dialog can outlive a background refresh of the host window.
                    changes["_expected_updated_at"] = version
                self.task_edit_requested.emit(str(task["id"]), changes)

    def _open_urgent_dialog(self) -> None:
        dlg = UrgentDropInDialog(lang=self._lang, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.quick_signal_triggered.emit("urgent_dropin", dlg.get_payload())

    def _show_replan_menu(self) -> None:
        menu = GlassMenu(self)
        self._delay_choices(menu.submenu("Running late" if self._lang == "en" else "进度晚了"))
        menu.addAction(_t("btn_tired_std", self._lang), self._tired_btn.click)
        menu.addAction(_t("btn_urgent", self._lang), self._open_urgent_dialog)
        menu.exec(self._replan_btn.mapToGlobal(QPoint(0, self._replan_btn.height() + 4)))
        menu.deleteLater()

    def _delay_choices(self, menu) -> None:
        for mins in (5, 10, 15, 30, 45, 60, 90):
            act = menu.addAction(f"+{mins} min" if self._lang == "en" else f"晚了 {mins} 分钟")
            act.triggered.connect(lambda _=False, m=mins: self._set_late_minutes(m))

    def _show_late_menu(self) -> None:
        menu = GlassMenu(self)
        self._delay_choices(menu)
        menu.exec(self._late_menu_btn.mapToGlobal(QPoint(0, self._late_menu_btn.height() + 4)))
        menu.deleteLater()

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
            f"QLabel {{ color: {fg}; font-size: 11px; font-weight: 500; background: transparent; border: none; }}"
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
