"""Task-centric widgets: dialogs, Mote companion banner, quick disruption bar, task cards and list page.

Pure presentation + interaction. Every mutation is surfaced as a PySide6 ``Signal`` for the
controller (``desktop/main_window.py``) to perform via the API.
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QDateTime, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDateTimeEdit,
    QDialog,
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
    QVBoxLayout,
    QWidget,
)

from .pet_widget import MoteOrbAvatar, MotePetWidget
from .theme import (
    BADGE_TONES,
    COLORS,
    MOOD_LABELS,
    MOOD_PALETTES,
    PRIORITY_STYLES,
    RISK_STYLES,
    BusyIndicator,
    ElidedLabel,
    FlowLayout,
    ToggleSwitch,
    apply_shadow,
    blend,
    clear_layout,
    ensure_styled,
    format_countdown,
    format_minutes,
    format_window,
    icon_pixmap,
    make_badge,
    make_button,
    make_icon,
    make_icon_button,
    make_label,
    normalize_lang,
    now_local,
    parse_iso,
    preset_deadline,
    set_badge,
    set_prop,
    style_pill,
    to_iso,
)

_T: dict[str, tuple[str, str]] = {
    # task dialog
    "dlg_new": ("新建任务", "New task"),
    "dlg_edit": ("编辑任务", "Edit task"),
    "dlg_sub_new": ("写下来就好，排期交给 Mote。", "Just jot it down — Mote will find it a slot."),
    "dlg_sub_edit": ("调整细节，Mote 会据此重新评估风险。", "Adjust the details; Mote will re-check the risk."),
    "f_title": ("任务名称", "Title"),
    "f_title_ph": ("例如：完成统计实验报告", "e.g. Finish the statistics lab report"),
    "f_priority": ("优先级", "Priority"),
    "f_deadline": ("截止时间", "Deadline"),
    "p_today": ("今天", "Today"),
    "p_tomorrow": ("明天", "Tomorrow"),
    "p_plus3": ("+3 天", "+3 days"),
    "p_none": ("不设截止", "No deadline"),
    "f_duration": ("预计用时", "Estimated time"),
    "min_suffix": (" 分钟", " min"),
    "f_energy": ("所需精力", "Energy needed"),
    "e_low": ("轻松", "Low"),
    "e_medium": ("适中", "Medium"),
    "e_high": ("高强度", "High"),
    "f_category": ("分类", "Category"),
    "f_notes": ("备注", "Notes"),
    "f_notes_ph": ("补充细节、链接，或者你打算怎么拆分…", "Details, links, or how you plan to break it down…"),
    "f_locked": ("锁定时间段", "Lock this time slot"),
    "f_locked_hint": ("锁定后，Mote 重排计划时不会移动它。", "Mote will never move a locked slot when replanning."),
    "cancel": ("取消", "Cancel"),
    "save": ("保存修改", "Save changes"),
    "create": ("创建任务", "Create task"),
    "title_required": ("先给任务起个名字吧", "Give the task a name first"),
    # urgent drop-in
    "urgent_title": ("紧急插入", "Urgent drop-in"),
    "urgent_sub": ("Mote 会腾出空间，且不碰你锁定的时段。", "Mote will make room without touching your locked slots."),
    "urgent_what": ("突然冒出来的事", "What just came up?"),
    "urgent_ph": ("例如：老师临时要交的表格", "e.g. Form the teacher needs today"),
    "urgent_minutes": ("大概要多久", "How long will it take?"),
    "urgent_due": ("什么时候要", "When is it due?"),
    "u_in2h": ("2 小时内", "Within 2h"),
    "u_tonight": ("今晚 21:00", "Tonight 9pm"),
    "u_tomorrow": ("明天", "Tomorrow"),
    "urgent_go": ("插入并重排", "Insert & replan"),
    # banner
    "level": ("Lv {n}", "Lv {n}"),
    "streak": ("连续 {n} 天", "{n}-day streak"),
    "stat_open": ("待完成", "Open"),
    "stat_due": ("24h 内到期", "Due <24h"),
    "stat_done": ("今日完成", "Done today"),
    "stat_overdue": ("逾期 {n}", "{n} overdue"),
    "pat_tip": ("摸摸 Mote", "Pat Mote"),
    "default_whisper": ("我在这儿陪你，一步一步来。", "I'm right here with you — one step at a time."),
    # quick bar
    "qb_caption": ("计划有变？一键重排", "Plans changed? One-tap replan"),
    "qb_late": ("晚了 {m} 分钟", "Running {m}m late"),
    "qb_late_tip": ("把接下来的弹性任务顺延，锁定时段保持不动", "Shift upcoming flexible tasks; locked slots stay put"),
    "qb_late_menu": ("选择延误时长", "Choose delay"),
    "qb_late_item": ("晚了 {m} 分钟", "{m} minutes late"),
    "qb_low": ("有点累了", "Low energy"),
    "qb_low_on": ("低能量模式中", "Low-energy mode on"),
    "qb_low_tip": ("切换到轻任务优先、更短的专注块", "Switch to lighter tasks and shorter focus blocks"),
    "qb_urgent": ("紧急插入", "Urgent drop-in"),
    "qb_urgent_tip": ("插入一件突发任务并自动腾出时间", "Insert a surprise task and make room automatically"),
    "qb_early": ("提前完成", "Finished early"),
    "qb_early_tip": ("把空出来的时间留给下一件重要的事", "Pull the next important task into the freed time"),
    "qb_tomorrow": ("推到明天", "Push to tomorrow"),
    "qb_tomorrow_tip": ("今天剩余的弹性任务挪到明天", "Move today's remaining flexible tasks to tomorrow"),
    # task card
    "complete": ("标记完成", "Mark complete"),
    "reopen": ("已完成", "Completed"),
    "lock": ("锁定时段", "Lock time slot"),
    "unlock": ("解除锁定", "Unlock time slot"),
    "focus": ("开始专注", "Start focus"),
    "edit": ("编辑", "Edit"),
    "delete": ("删除", "Delete"),
    "locked_chip": ("已锁定 · 受保护", "Locked · protected"),
    "energy_low": ("低精力", "Low energy"),
    "energy_medium": ("中精力", "Medium energy"),
    "energy_high": ("高精力", "High energy"),
    "in_progress": ("进行中", "In progress"),
    "deferred": ("已延后", "Deferred"),
    # list page
    "page_title": ("今日计划", "Today's plan"),
    "page_sub": ("{date} · {n} 项待办", "{date} · {n} open"),
    "intake": ("快速导入", "Quick intake"),
    "new_task": ("新建任务", "New task"),
    "section": ("任务", "Tasks"),
    "sort_priority": ("优先级", "Priority"),
    "sort_deadline": ("截止", "Deadline"),
    "sort_scheduled": ("日程", "Schedule"),
    "st_all": ("全部", "All"),
    "st_open": ("待办", "Open"),
    "st_done": ("已完成", "Done"),
    "completed_header": ("已完成 · {n}", "Completed · {n}"),
    "empty_title": ("一片清爽", "All clear"),
    "empty_body": ("把脑子里的事倒出来，Mote 帮你排成一份能完成的计划。",
                   "Brain-dump what's on your mind and Mote will shape it into a plan you can finish."),
    "empty_cta": ("开始 1 分钟导入", "Start 1-minute intake"),
    "empty_done_title": ("还没有完成的任务", "Nothing completed yet"),
    "empty_done_body": ("完成第一件事后，它会出现在这里。", "Finish your first task and it will show up here."),
    "confirm_delete_title": ("删除任务", "Delete task"),
    "confirm_delete": ("确定删除「{t}」吗？此操作可在计划中撤销。", "Delete “{t}”? You can undo this from the plan."),
    "busy": ("同步中…", "Syncing…"),
}

_CATEGORIES = [
    ("study", "学习", "Study"),
    ("work", "工作", "Work"),
    ("life", "生活", "Life"),
    ("health", "健康", "Health"),
    ("social", "社交", "Social"),
    ("other", "其他", "Other"),
]

_PRIORITY_TONE = {"P0": "danger", "P1": "warning", "P2": "", "P3": "slate"}
_ENERGIES = ("low", "medium", "high")
_LATE_CHOICES = (15, 30, 45, 60, 90)


def _t(key: str, lang: str, **kw) -> str:
    zh, en = _T[key]
    text = en if lang == "en" else zh
    return text.format(**kw) if kw else text


def _priority_label(priority: str, lang: str) -> str:
    style = PRIORITY_STYLES.get(priority, PRIORITY_STYLES["P2"])
    return style["label_en"] if lang == "en" else style["label_zh"]


def _category_label(key: str, lang: str) -> str:
    for k, zh, en in _CATEGORIES:
        if k == key:
            return en if lang == "en" else zh
    return key or ""


class IconChip(QFrame):
    """Compact metadata chip: small vector icon + text, tinted by tone."""

    def __init__(self, icon: str = "", text: str = "", tone: str = "plain", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("IconChip")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 2, 9, 2)
        lay.setSpacing(4)
        self._icon = QLabel(self)
        self._icon.setFixedSize(12, 12)
        self._text = QLabel(self)
        lay.addWidget(self._icon)
        lay.addWidget(self._text)
        self._icon_name = icon
        self.set_chip(icon, text, tone)

    def set_chip(self, icon: str, text: str, tone: str = "plain") -> None:
        if tone in BADGE_TONES:
            fg, bg = BADGE_TONES[tone]
            border = bg
        else:
            fg, bg, border = COLORS["muted"], COLORS["canvas"], COLORS["border"]
        self.setStyleSheet(
            f"QFrame#IconChip {{ background: {bg}; border: 1px solid {border}; border-radius: 10px; }}"
            f"QFrame#IconChip QLabel {{ color: {fg}; font-size: 11px; font-weight: 500; background: transparent; }}"
        )
        self._icon.setVisible(bool(icon))
        if icon:
            self._icon.setPixmap(icon_pixmap(icon, fg, 12))
        self._text.setText(text)


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------
class _DialogBase(QDialog):
    def __init__(self, lang: str, parent: QWidget | None):
        super().__init__(parent)
        self._lang = normalize_lang(lang)
        ensure_styled(self)
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

    @staticmethod
    def _field(caption: QLabel, widget: QWidget | QHBoxLayout) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(6)
        box.addWidget(caption)
        if isinstance(widget, QWidget):
            box.addWidget(widget)
        else:
            box.addLayout(widget)
        return box


class TaskDialog(_DialogBase):
    """Create / edit a single task. ``get_payload()`` returns the API body."""

    def __init__(self, task: dict | None = None, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(lang, parent)
        self._task = dict(task or {})
        self._editing = bool(self._task.get("id"))
        self._has_deadline = True
        self.setMinimumWidth(620)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 22)
        root.setSpacing(16)

        head = QHBoxLayout()
        head.setSpacing(12)
        self._orb = MoteOrbAvatar(36, "calm", self)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title_lbl = make_label("", "H1")
        self._sub_lbl = make_label("", "Muted", wrap=True)
        titles.addWidget(self._title_lbl)
        titles.addWidget(self._sub_lbl)
        head.addWidget(self._orb, 0, Qt.AlignmentFlag.AlignTop)
        head.addLayout(titles, 1)
        root.addLayout(head)

        # title
        self._cap_title = make_label("", "Caption")
        self._title_edit = QLineEdit(self)
        self._title_edit.textChanged.connect(self._validate)
        root.addLayout(self._field(self._cap_title, self._title_edit))

        # priority
        self._cap_priority = make_label("", "Caption")
        prow = QHBoxLayout()
        prow.setSpacing(8)
        self._prio_group = QButtonGroup(self)
        self._prio_btns: dict[str, QPushButton] = {}
        for key in ("P0", "P1", "P2", "P3"):
            btn = make_button("", "ChipButton")
            btn.setCheckable(True)
            if _PRIORITY_TONE[key]:
                btn.setProperty("tone", _PRIORITY_TONE[key])
            self._prio_group.addButton(btn)
            self._prio_btns[key] = btn
            prow.addWidget(btn)
        prow.addStretch(1)
        root.addLayout(self._field(self._cap_priority, prow))

        # deadline
        self._cap_deadline = make_label("", "Caption")
        drow = QHBoxLayout()
        drow.setSpacing(8)
        self._deadline_edit = QDateTimeEdit(self)
        self._deadline_edit.setCalendarPopup(True)
        self._deadline_edit.setDisplayFormat("yyyy-MM-dd  HH:mm")
        self._deadline_edit.setMinimumWidth(190)
        drow.addWidget(self._deadline_edit)
        self._preset_btns: dict[str, QPushButton] = {}
        for key in ("today", "tomorrow", "plus3", "none"):
            btn = make_button("", "ChipButton")
            btn.setCheckable(key == "none")
            btn.clicked.connect(lambda _=False, k=key: self._apply_preset(k))
            self._preset_btns[key] = btn
            drow.addWidget(btn)
        drow.addStretch(1)
        root.addLayout(self._field(self._cap_deadline, drow))

        # duration / category / energy
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self._cap_duration = make_label("", "Caption")
        self._minutes = QSpinBox(self)
        self._minutes.setRange(5, 720)
        self._minutes.setSingleStep(5)
        self._minutes.setMinimumWidth(120)
        self._cap_category = make_label("", "Caption")
        self._category = QComboBox(self)
        self._category.setMinimumWidth(130)
        self._cap_energy = make_label("", "Caption")
        seg = QFrame(self)
        seg.setObjectName("SegGroup")
        seg_lay = QHBoxLayout(seg)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(2)
        self._energy_group = QButtonGroup(self)
        self._energy_btns: dict[str, QPushButton] = {}
        for key in _ENERGIES:
            btn = make_button("", "SegTab")
            btn.setCheckable(True)
            self._energy_group.addButton(btn)
            self._energy_btns[key] = btn
            seg_lay.addWidget(btn)
        grid.addWidget(self._cap_duration, 0, 0)
        grid.addWidget(self._cap_category, 0, 1)
        grid.addWidget(self._cap_energy, 0, 2)
        grid.addWidget(self._minutes, 1, 0)
        grid.addWidget(self._category, 1, 1)
        grid.addWidget(seg, 1, 2)
        grid.setColumnStretch(3, 1)
        root.addLayout(grid)

        # notes
        self._cap_notes = make_label("", "Caption")
        self._notes = QPlainTextEdit(self)
        self._notes.setFixedHeight(76)
        root.addLayout(self._field(self._cap_notes, self._notes))

        # locked
        lock_card = QFrame(self)
        lock_card.setObjectName("SoftCard")
        lrow = QHBoxLayout(lock_card)
        lrow.setContentsMargins(14, 10, 14, 10)
        lrow.setSpacing(12)
        lock_icon = QLabel(lock_card)
        lock_icon.setPixmap(icon_pixmap("lock", COLORS["brand"], 18))
        ltxt = QVBoxLayout()
        ltxt.setSpacing(1)
        self._lock_title = make_label("", "H3")
        self._lock_hint = make_label("", "Subtle", wrap=True)
        ltxt.addWidget(self._lock_title)
        ltxt.addWidget(self._lock_hint)
        self._locked = ToggleSwitch(False, lock_card)
        lrow.addWidget(lock_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        lrow.addLayout(ltxt, 1)
        lrow.addWidget(self._locked, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(lock_card)
        root.addStretch(1)

        # footer
        self._error = make_label("", "ErrorText")
        foot = QHBoxLayout()
        foot.addWidget(self._error, 1)
        self._cancel_btn = make_button("", "GhostButton")
        self._cancel_btn.clicked.connect(self.reject)
        self._ok_btn = make_button("", "PrimaryButton", icon="check")
        self._ok_btn.setDefault(True)
        self._ok_btn.clicked.connect(self._on_accept)
        foot.addWidget(self._cancel_btn)
        foot.addWidget(self._ok_btn)
        root.addLayout(foot)

        self._load_task()
        self.set_language(self._lang)

    # -------------------------------------------------------------- data
    def _load_task(self) -> None:
        t = self._task
        self._title_edit.setText(str(t.get("title") or ""))
        prio = t.get("priority") if t.get("priority") in PRIORITY_STYLES else "P2"
        self._prio_btns[prio].setChecked(True)
        energy = t.get("energy_required") if t.get("energy_required") in _ENERGIES else "medium"
        self._energy_btns[energy].setChecked(True)
        self._minutes.setValue(int(t.get("estimated_minutes") or 45))
        self._notes.setPlainText(str(t.get("notes") or ""))
        self._locked.set_checked_silent(bool(t.get("locked")))
        dl = parse_iso(t.get("deadline"))
        if self._editing and dl is None:
            self._set_has_deadline(False)
            self._deadline_edit.setDateTime(QDateTime(preset_deadline("tomorrow")))
        else:
            self._deadline_edit.setDateTime(QDateTime(dl or preset_deadline("tomorrow")))
        self._category_value = str(t.get("category") or "study")

    def _set_has_deadline(self, has: bool) -> None:
        self._has_deadline = has
        self._deadline_edit.setEnabled(has)
        self._preset_btns["none"].setChecked(not has)

    def _apply_preset(self, key: str) -> None:
        if key == "none":
            self._set_has_deadline(not self._preset_btns["none"].isChecked())
            return
        self._set_has_deadline(True)
        self._deadline_edit.setDateTime(QDateTime(preset_deadline(key)))

    def _validate(self) -> bool:
        ok = bool(self._title_edit.text().strip())
        self._ok_btn.setEnabled(ok)
        if ok:
            self._error.setText("")
            set_prop(self._title_edit, "error", False)
        return ok

    def _on_accept(self) -> None:
        if not self._validate():
            self._error.setText(_t("title_required", self._lang))
            set_prop(self._title_edit, "error", True)
            self._title_edit.setFocus()
            return
        self.accept()

    def get_payload(self) -> dict:
        priority = next((k for k, b in self._prio_btns.items() if b.isChecked()), "P2")
        energy = next((k for k, b in self._energy_btns.items() if b.isChecked()), "medium")
        deadline = None
        if self._has_deadline:
            dt: datetime = self._deadline_edit.dateTime().toPython()
            deadline = to_iso(dt.replace(second=0, microsecond=0))
        category = self._category.currentData() or self._category.currentText().strip() or "other"
        return {
            "title": self._title_edit.text().strip(),
            "notes": self._notes.toPlainText().strip(),
            "category": category,
            "priority": priority,
            "deadline": deadline,
            "estimated_minutes": int(self._minutes.value()),
            "energy_required": energy,
            "locked": bool(self._locked.isChecked()),
        }

    # --------------------------------------------------------- language
    def set_language(self, lang: str) -> None:
        lang = self._lang = normalize_lang(lang)
        self.setWindowTitle(_t("dlg_edit" if self._editing else "dlg_new", lang))
        self._title_lbl.setText(_t("dlg_edit" if self._editing else "dlg_new", lang))
        self._sub_lbl.setText(_t("dlg_sub_edit" if self._editing else "dlg_sub_new", lang))
        self._cap_title.setText(_t("f_title", lang))
        self._title_edit.setPlaceholderText(_t("f_title_ph", lang))
        self._cap_priority.setText(_t("f_priority", lang))
        for key, btn in self._prio_btns.items():
            btn.setText(_priority_label(key, lang))
        self._cap_deadline.setText(_t("f_deadline", lang))
        for key, btn in self._preset_btns.items():
            btn.setText(_t({"today": "p_today", "tomorrow": "p_tomorrow", "plus3": "p_plus3", "none": "p_none"}[key], lang))
        self._cap_duration.setText(_t("f_duration", lang))
        self._minutes.setSuffix(_t("min_suffix", lang))
        self._cap_category.setText(_t("f_category", lang))
        current = self._category.currentData() if self._category.count() else self._category_value
        self._category.blockSignals(True)
        self._category.clear()
        for key, zh, en in _CATEGORIES:
            self._category.addItem(en if lang == "en" else zh, key)
        idx = self._category.findData(current)
        if idx < 0:
            self._category.addItem(str(current), current)
            idx = self._category.count() - 1
        self._category.setCurrentIndex(idx)
        self._category.blockSignals(False)
        self._cap_energy.setText(_t("f_energy", lang))
        for key, btn in self._energy_btns.items():
            btn.setText(_t(f"e_{key}", lang))
        self._cap_notes.setText(_t("f_notes", lang))
        self._notes.setPlaceholderText(_t("f_notes_ph", lang))
        self._lock_title.setText(_t("f_locked", lang))
        self._lock_hint.setText(_t("f_locked_hint", lang))
        self._cancel_btn.setText(_t("cancel", lang))
        self._ok_btn.setText(_t("save" if self._editing else "create", lang))
        if self._error.text():
            self._error.setText(_t("title_required", lang))
        self._validate()


class UrgentDropInDialog(_DialogBase):
    """Compact two-field modal for an urgent surprise task."""

    def __init__(self, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(lang, parent)
        self.setMinimumWidth(440)
        self._deadline_key = "in2h"

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(12)
        badge = QLabel(self)
        badge.setFixedSize(38, 38)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setPixmap(icon_pixmap("bolt", COLORS["warning"], 20))
        badge.setStyleSheet(f"background: {COLORS['warning_soft']}; border-radius: 12px;")
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title_lbl = make_label("", "H2")
        self._sub_lbl = make_label("", "Muted", wrap=True)
        titles.addWidget(self._title_lbl)
        titles.addWidget(self._sub_lbl)
        head.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        head.addLayout(titles, 1)
        root.addLayout(head)

        self._cap_what = make_label("", "Caption")
        self._title_edit = QLineEdit(self)
        self._title_edit.textChanged.connect(lambda txt: self._ok_btn.setEnabled(bool(txt.strip())))
        root.addLayout(self._field(self._cap_what, self._title_edit))

        self._cap_minutes = make_label("", "Caption")
        mrow = QHBoxLayout()
        mrow.setSpacing(6)
        self._minutes = QSpinBox(self)
        self._minutes.setRange(5, 480)
        self._minutes.setSingleStep(5)
        self._minutes.setValue(30)
        self._minutes.setFixedWidth(118)
        mrow.addWidget(self._minutes)
        for m in (15, 30, 60, 90):
            chip = make_button(f"{m}m", "ChipButton")
            chip.clicked.connect(lambda _=False, v=m: self._minutes.setValue(v))
            mrow.addWidget(chip)
        mrow.addStretch(1)
        root.addLayout(self._field(self._cap_minutes, mrow))

        self._cap_due = make_label("", "Caption")
        drow = QHBoxLayout()
        drow.setSpacing(6)
        self._due_group = QButtonGroup(self)
        self._due_btns: dict[str, QPushButton] = {}
        for key in ("in2h", "tonight", "tomorrow"):
            btn = make_button("", "ChipButton")
            btn.setCheckable(True)
            btn.setChecked(key == self._deadline_key)
            btn.clicked.connect(lambda _=False, k=key: setattr(self, "_deadline_key", k))
            self._due_group.addButton(btn)
            self._due_btns[key] = btn
            drow.addWidget(btn)
        drow.addStretch(1)
        root.addLayout(self._field(self._cap_due, drow))

        foot = QHBoxLayout()
        foot.addStretch(1)
        self._cancel_btn = make_button("", "GhostButton")
        self._cancel_btn.clicked.connect(self.reject)
        self._ok_btn = make_button("", "PrimaryButton", icon="bolt")
        self._ok_btn.setDefault(True)
        self._ok_btn.setEnabled(False)
        self._ok_btn.clicked.connect(self.accept)
        foot.addWidget(self._cancel_btn)
        foot.addWidget(self._ok_btn)
        root.addLayout(foot)
        self.set_language(self._lang)

    def get_payload(self) -> dict:
        return {
            "urgent_title": self._title_edit.text().strip(),
            "urgent_deadline": to_iso(preset_deadline(self._deadline_key)),
            "estimated_minutes": int(self._minutes.value()),
        }

    def set_language(self, lang: str) -> None:
        lang = self._lang = normalize_lang(lang)
        self.setWindowTitle(_t("urgent_title", lang))
        self._title_lbl.setText(_t("urgent_title", lang))
        self._sub_lbl.setText(_t("urgent_sub", lang))
        self._cap_what.setText(_t("urgent_what", lang))
        self._title_edit.setPlaceholderText(_t("urgent_ph", lang))
        self._cap_minutes.setText(_t("urgent_minutes", lang))
        self._minutes.setSuffix(_t("min_suffix", lang))
        self._cap_due.setText(_t("urgent_due", lang))
        for key, btn in self._due_btns.items():
            btn.setText(_t(f"u_{key}", lang))
        self._cancel_btn.setText(_t("cancel", lang))
        self._ok_btn.setText(_t("urgent_go", lang))


# ---------------------------------------------------------------------------
# Companion banner
# ---------------------------------------------------------------------------
class _Stat(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.value = make_label("0", "StatValue")
        self.label = make_label("", "StatLabel")
        lay.addWidget(self.value)
        lay.addWidget(self.label)

    def set(self, value: int, label: str, color: str | None = None) -> None:
        self.value.setText(str(value))
        self.value.setStyleSheet(f"color: {color};" if color else "")
        self.label.setText(label)


class PetCompanionBanner(QFrame):
    pet_patted = Signal()
    suggested_action_clicked = Signal(dict)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("BannerCard")
        self._lang = normalize_lang(lang)
        self._pet_state: dict = {}
        self._action: dict | None = None
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 14, 20, 14)
        lay.setSpacing(16)

        self.pet = MotePetWidget("compact", self)
        self.pet.clicked.connect(self.pet_patted)
        lay.addWidget(self.pet, 0, Qt.AlignmentFlag.AlignVCenter)

        center = QVBoxLayout()
        center.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(8)
        self._name = make_label("Mote", "H2")
        self._level = make_badge("", "solid")
        self._streak = make_badge("", "warning")
        self._mood = QLabel(self)
        top.addWidget(self._name)
        top.addWidget(self._level)
        top.addWidget(self._streak)
        top.addWidget(self._mood)
        top.addStretch(1)
        center.addLayout(top)

        self._whisper = make_label("", "Whisper", wrap=True)
        center.addWidget(self._whisper)

        stats = QHBoxLayout()
        stats.setSpacing(26)
        self._stat_open = _Stat(self)
        self._stat_due = _Stat(self)
        self._stat_done = _Stat(self)
        self._overdue = make_badge("", "danger")
        self._overdue.hide()
        stats.addWidget(self._stat_open)
        stats.addWidget(self._stat_due)
        stats.addWidget(self._stat_done)
        stats.addWidget(self._overdue, 0, Qt.AlignmentFlag.AlignVCenter)
        stats.addStretch(1)
        center.addLayout(stats)
        lay.addLayout(center, 1)

        self._cta = make_button("", "PrimaryButton", icon="play", icon_size=14)
        self._cta.clicked.connect(self._on_cta)
        self._cta.hide()
        lay.addWidget(self._cta, 0, Qt.AlignmentFlag.AlignVCenter)

        apply_shadow(self, blur=30, y_offset=8, alpha=14)
        self._apply_mood_style("calm")
        self._refresh()

    def _on_cta(self) -> None:
        if self._action:
            self.suggested_action_clicked.emit(dict(self._action))

    def _apply_mood_style(self, mood: str) -> None:
        pal = MOOD_PALETTES.get(mood, MOOD_PALETTES["calm"])
        tint = blend(pal["aura"], "#FFFFFF", 0.35).name()
        self.setStyleSheet(
            "QFrame#BannerCard { background: qlineargradient(x1:0, y1:0, x2:1, y2:0.6,"
            f" stop:0 {tint}, stop:0.42 #FFFFFF, stop:1 #FFFFFF);"
            f" border: 1px solid {COLORS['border']}; border-radius: 22px; }}"
        )
        style_pill(self._mood, blend(pal["end"], "#15201D", 0.25).name(), blend(pal["aura"], "#FFFFFF", 0.35).name())

    def update_pet(self, pet: dict, lang: str = "zh") -> None:
        self._pet_state = dict(pet or {})
        self._lang = normalize_lang(lang)
        mood = self._pet_state.get("mood") or "calm"
        self.pet.set_mood(mood)
        self._apply_mood_style(mood)
        self._refresh()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self._refresh()

    def _refresh(self) -> None:
        lang, pet = self._lang, self._pet_state
        self.pet.setToolTip(_t("pat_tip", lang))
        self._name.setText(str(pet.get("name") or "Mote"))
        self._level.setText(_t("level", lang, n=int(pet.get("level") or 1)))
        streak = int(pet.get("streak_days") or 0)
        self._streak.setText(_t("streak", lang, n=streak))
        self._streak.setVisible(streak > 0)
        mood = pet.get("mood") if pet.get("mood") in MOOD_LABELS else "calm"
        zh, en = MOOD_LABELS[mood]
        self._mood.setText(en if lang == "en" else zh)
        whisper = pet.get("whisper_en") if lang == "en" else pet.get("whisper")
        self._whisper.setText(str(whisper or pet.get("whisper") or _t("default_whisper", lang)))
        stats = pet.get("stats") or {}
        due = int(stats.get("due_within_24h") or 0)
        overdue = int(stats.get("overdue") or 0)
        self._stat_open.set(int(stats.get("total_open") or 0), _t("stat_open", lang))
        self._stat_due.set(due, _t("stat_due", lang), COLORS["warning"] if due else None)
        self._stat_done.set(int(stats.get("completed_today") or 0), _t("stat_done", lang), COLORS["brand"])
        self._overdue.setText(_t("stat_overdue", lang, n=overdue))
        self._overdue.setVisible(overdue > 0)
        action = pet.get("suggested_action") or None
        self._action = dict(action) if isinstance(action, dict) else None
        if self._action:
            label = self._action.get("label_en") if lang == "en" else self._action.get("label")
            self._cta.setText(str(label or self._action.get("label") or self._action.get("label_en") or ""))
            self._cta.show()
        else:
            self._cta.hide()


# ---------------------------------------------------------------------------
# Quick disruption bar
# ---------------------------------------------------------------------------
class QuickDisruptionBar(QFrame):
    signal_triggered = Signal(str, dict)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self._lang = normalize_lang(lang)
        self._late_minutes = 45
        self._energy_mode = "normal"

        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 0, 2, 0)
        lay.setSpacing(12)
        self._caption = make_label("", "Caption")
        lay.addWidget(self._caption, 0, Qt.AlignmentFlag.AlignVCenter)

        chips_host = QWidget(self)
        chips_host.setObjectName("Transparent")
        self._flow = FlowLayout(chips_host, 8, 8)
        lay.addWidget(chips_host, 1)

        # running late: main chip + quick-choice chevron
        late_box = QWidget(chips_host)
        late_box.setObjectName("Transparent")
        lb = QHBoxLayout(late_box)
        lb.setContentsMargins(0, 0, 0, 0)
        lb.setSpacing(2)
        self._late_btn = make_button("", "ChipButton", icon="clock", icon_color=COLORS["warning"], icon_size=14)
        self._late_btn.clicked.connect(lambda: self._emit_late(self._late_minutes))
        self._late_more = make_button("", "ChipButton", icon="chevron_down", icon_size=12)
        self._late_more.setFixedWidth(30)
        self._late_more.clicked.connect(self._show_late_menu)
        lb.addWidget(self._late_btn)
        lb.addWidget(self._late_more)
        self._flow.addWidget(late_box)

        self._low_btn = make_button("", "ChipButton", icon="battery", icon_color=COLORS["violet"], icon_size=14)
        self._low_btn.setCheckable(True)
        self._low_btn.setProperty("tone", "slate")
        self._low_btn.clicked.connect(self._on_low)
        self._urgent_btn = make_button("", "ChipButton", icon="bolt", icon_color=COLORS["danger"], icon_size=14)
        self._urgent_btn.clicked.connect(self._on_urgent)
        self._early_btn = make_button("", "ChipButton", icon="check", icon_color=COLORS["brand"], icon_size=14)
        self._early_btn.clicked.connect(lambda: self.signal_triggered.emit("finished_early", {}))
        self._tomorrow_btn = make_button("", "ChipButton", icon="moon", icon_color=COLORS["info"], icon_size=14)
        self._tomorrow_btn.clicked.connect(lambda: self.signal_triggered.emit("push_tomorrow", {}))
        for btn in (self._low_btn, self._urgent_btn, self._early_btn, self._tomorrow_btn):
            self._flow.addWidget(btn)
        self.set_language(self._lang)

    def _emit_late(self, minutes: int) -> None:
        self.signal_triggered.emit("running_late", {"minutes_delta": int(minutes)})

    def _show_late_menu(self) -> None:
        menu = QMenu(self)
        title = menu.addAction(_t("qb_late_menu", self._lang))
        title.setEnabled(False)
        menu.addSeparator()
        for m in _LATE_CHOICES:
            act = menu.addAction(make_icon("clock", COLORS["warning"], 14), _t("qb_late_item", self._lang, m=m))
            act.setData(m)
        chosen = menu.exec(self._late_more.mapToGlobal(QPoint(0, self._late_more.height() + 4)))
        if chosen is not None and chosen.data():
            self._late_minutes = int(chosen.data())
            self._late_btn.setText(_t("qb_late", self._lang, m=self._late_minutes))
            self._emit_late(self._late_minutes)

    def _on_low(self) -> None:
        self._low_btn.setChecked(self._energy_mode == "low_energy")  # state is controller-owned
        self.signal_triggered.emit("low_energy", {})

    def _on_urgent(self) -> None:
        dlg = UrgentDropInDialog(self._lang, self.window())
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.signal_triggered.emit("urgent_dropin", dlg.get_payload())

    def set_energy_mode(self, mode: str) -> None:
        self._energy_mode = mode or "normal"
        self._low_btn.setChecked(self._energy_mode == "low_energy")
        self._low_btn.setText(_t("qb_low_on" if self._energy_mode == "low_energy" else "qb_low", self._lang))

    def set_language(self, lang: str) -> None:
        lang = self._lang = normalize_lang(lang)
        self._caption.setText(_t("qb_caption", lang))
        self._late_btn.setText(_t("qb_late", lang, m=self._late_minutes))
        self._late_btn.setToolTip(_t("qb_late_tip", lang))
        self._late_more.setToolTip(_t("qb_late_menu", lang))
        self._low_btn.setToolTip(_t("qb_low_tip", lang))
        self._urgent_btn.setText(_t("qb_urgent", lang))
        self._urgent_btn.setToolTip(_t("qb_urgent_tip", lang))
        self._early_btn.setText(_t("qb_early", lang))
        self._early_btn.setToolTip(_t("qb_early_tip", lang))
        self._tomorrow_btn.setText(_t("qb_tomorrow", lang))
        self._tomorrow_btn.setToolTip(_t("qb_tomorrow_tip", lang))
        self.set_energy_mode(self._energy_mode)


# ---------------------------------------------------------------------------
# Task card
# ---------------------------------------------------------------------------
class TaskCardWidget(QFrame):
    complete_clicked = Signal(str)
    lock_clicked = Signal(str)
    edit_clicked = Signal(dict)
    delete_clicked = Signal(str)
    focus_clicked = Signal(str)

    def __init__(self, task: dict, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setProperty("hoverable", True)
        self._task = dict(task or {})
        self._lang = normalize_lang(lang)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 14, 0)
        outer.setSpacing(0)
        self._stripe = QFrame(self)
        self._stripe.setFixedWidth(4)
        outer.addWidget(self._stripe)
        outer.addSpacing(12)

        body = QVBoxLayout()
        body.setContentsMargins(0, 12, 0, 12)
        body.setSpacing(6)
        outer.addLayout(body, 1)

        row = QHBoxLayout()
        row.setSpacing(10)
        self._check = QPushButton(self)
        self._check.setObjectName("CheckCircle")
        self._check.setCheckable(True)
        self._check.setCursor(Qt.CursorShape.PointingHandCursor)
        self._check.setIconSize(QSize(12, 12))
        self._check.clicked.connect(self._on_complete)
        self._priority = QLabel(self)
        self._title = make_label("", "H3", wrap=True)
        self._title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row.addWidget(self._check, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self._priority, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self._title, 1)

        self._lock_btn = make_icon_button("unlock", size=16)
        self._lock_btn.setCheckable(True)
        self._lock_btn.clicked.connect(self._on_lock)
        self._focus_btn = make_icon_button("focus", color=COLORS["brand"], size=16)
        self._focus_btn.clicked.connect(lambda: self.focus_clicked.emit(self.task_id))
        self._edit_btn = make_icon_button("edit", size=16)
        self._edit_btn.clicked.connect(lambda: self.edit_clicked.emit(dict(self._task)))
        self._delete_btn = make_icon_button("trash", size=16)
        self._delete_btn.setProperty("tone", "danger")
        self._delete_btn.clicked.connect(lambda: self.delete_clicked.emit(self.task_id))
        for b in (self._lock_btn, self._focus_btn, self._edit_btn, self._delete_btn):
            row.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        body.addLayout(row)

        indent = 30
        self._notes = ElidedLabel("", "Subtle", self)
        notes_row = QHBoxLayout()
        notes_row.setContentsMargins(indent, 0, 0, 0)
        notes_row.addWidget(self._notes)
        body.addLayout(notes_row)

        chips_host = QWidget(self)
        chips_host.setObjectName("Transparent")
        self._chips = FlowLayout(chips_host, 6, 6)
        self._chips.setContentsMargins(indent, 2, 0, 0)
        body.addWidget(chips_host)

        apply_shadow(self, blur=18, y_offset=3, alpha=10)
        self._render()

    @property
    def task_id(self) -> str:
        return str(self._task.get("id") or "")

    def task(self) -> dict:
        return dict(self._task)

    def set_task(self, task: dict) -> None:
        self._task = dict(task or {})
        self._render()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self._render()

    def _on_complete(self) -> None:
        self._check.setChecked(self._task.get("status") == "done")  # controller owns the state
        self.complete_clicked.emit(self.task_id)

    def _on_lock(self) -> None:
        self._lock_btn.setChecked(bool(self._task.get("locked")))
        self.lock_clicked.emit(self.task_id)

    def _render(self) -> None:
        lang, t = self._lang, self._task
        done = t.get("status") == "done"
        locked = bool(t.get("locked"))
        prio = t.get("priority") if t.get("priority") in PRIORITY_STYLES else "P2"
        ps = PRIORITY_STYLES[prio]
        risk = t.get("risk_flag") or "none"

        set_prop(self, "state", "done" if done else "open")
        set_prop(self, "accent", "danger" if (risk in ("overdue", "conflict") and not done) else "")
        stripe_col = COLORS["border"] if done else ps["fg"]
        self._stripe.setStyleSheet(
            f"background: {stripe_col}; border: none; border-top-left-radius: 15px; border-bottom-left-radius: 15px;"
        )

        self._check.setChecked(done)
        self._check.setIcon(make_icon("check", "#FFFFFF", 12) if done else make_icon("check", "#00000000", 12))
        self._check.setToolTip(_t("reopen" if done else "complete", lang))

        self._priority.setText(prio)
        style_pill(self._priority, ps["fg"] if not done else COLORS["subtle"], ps["bg"] if not done else COLORS["canvas"])
        self._priority.setToolTip(_priority_label(prio, lang))

        self._title.setText(str(t.get("title") or ""))
        font = QFont(self._title.font())
        font.setStrikeOut(done)
        self._title.setFont(font)
        self._title.setStyleSheet(f"color: {COLORS['subtle']};" if done else "")

        notes = str(t.get("notes") or "").strip()
        self._notes.set_full_text(notes)
        self._notes.setVisible(bool(notes))

        self._lock_btn.setChecked(locked)
        self._lock_btn.setIcon(make_icon("lock" if locked else "unlock", COLORS["brand"] if locked else COLORS["subtle"], 16))
        self._lock_btn.setToolTip(_t("unlock" if locked else "lock", lang))
        self._focus_btn.setToolTip(_t("focus", lang))
        self._edit_btn.setToolTip(_t("edit", lang))
        self._delete_btn.setToolTip(_t("delete", lang))
        self._lock_btn.setVisible(not done)
        self._focus_btn.setVisible(not done)

        clear_layout(self._chips)
        host = self._chips.parentWidget()

        def chip(icon: str, text: str, tone: str = "plain", tip: str = "") -> None:
            c = IconChip(icon, text, tone, host)
            if tip:
                c.setToolTip(tip)
            self._chips.addWidget(c)

        status = t.get("status")
        if status == "in_progress":
            chip("play", _t("in_progress", lang), "info")
        elif status == "deferred":
            chip("moon", _t("deferred", lang), "slate")
        if t.get("deadline") or not done:
            text, urgency = format_countdown(t.get("deadline"), lang)
            tone = {"overdue": "danger", "urgent": "warning"}.get(urgency, "plain")
            chip("clock", text, "plain" if done else tone)
        if t.get("scheduled_start"):
            chip("calendar", format_window(t.get("scheduled_start"), t.get("scheduled_end"), lang))
        if t.get("estimated_minutes"):
            chip("wave", format_minutes(t.get("estimated_minutes"), lang))
        energy = t.get("energy_required")
        if energy in _ENERGIES:
            chip("bolt" if energy == "high" else ("leaf" if energy == "low" else "battery"), _t(f"energy_{energy}", lang))
        if t.get("category"):
            chip("", _category_label(str(t.get("category")), lang))
        if locked:
            chip("lock", _t("locked_chip", lang), "brand")
        if risk != "none" and risk in RISK_STYLES and not done:
            rs = RISK_STYLES[risk]
            chip("flag", rs["label_en"] if lang == "en" else rs["label_zh"],
                 "warning" if risk == "tight" else "danger", str(t.get("risk_reason") or ""))
        self._chips.parentWidget().updateGeometry()


# ---------------------------------------------------------------------------
# Task list page
# ---------------------------------------------------------------------------
class _SegmentedControl(QFrame):
    changed = Signal(str)

    def __init__(self, keys: list[str], current: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("SegGroup")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._btns: dict[str, QPushButton] = {}
        for key in keys:
            btn = make_button("", "SegTab")
            btn.setCheckable(True)
            btn.setChecked(key == current)
            btn.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self._group.addButton(btn)
            self._btns[key] = btn
            lay.addWidget(btn)

    def set_labels(self, labels: dict[str, str]) -> None:
        for key, text in labels.items():
            if key in self._btns:
                self._btns[key].setText(text)

    def set_current(self, key: str) -> None:
        if key in self._btns:
            self._btns[key].setChecked(True)

    def current(self) -> str:
        return next((k for k, b in self._btns.items() if b.isChecked()), "")


class TaskListPage(QWidget):
    pet_patted = Signal()
    pet_action_clicked = Signal(dict)
    quick_signal_triggered = Signal(str, dict)
    task_complete_clicked = Signal(str)
    task_lock_clicked = Signal(str)
    task_create_requested = Signal(dict)
    task_edit_requested = Signal(str, dict)
    task_delete_requested = Signal(str)
    task_focus_requested = Signal(str)
    open_onboarding_requested = Signal()
    filter_changed = Signal(str, str)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Canvas")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._lang = normalize_lang(lang)
        self._tasks: list[dict] = []
        self._pet: dict = {}
        self._sort = "priority"
        self._status = "all"
        self._cards: list[TaskCardWidget] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 12)
        root.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title = make_label("", "Display")
        self._subtitle = make_label("", "Muted")
        titles.addWidget(self._title)
        titles.addWidget(self._subtitle)
        header.addLayout(titles, 1)
        self._intake_btn = make_button("", "GhostButton", icon="sparkle", icon_color=COLORS["brand"])
        self._intake_btn.clicked.connect(self.open_onboarding_requested)
        self._new_btn = make_button("", "PrimaryButton", icon="plus")
        self._new_btn.clicked.connect(self._on_new_task)
        header.addWidget(self._intake_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._new_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        self.banner = PetCompanionBanner(self._lang, self)
        self.banner.pet_patted.connect(self.pet_patted)
        self.banner.suggested_action_clicked.connect(self.pet_action_clicked)
        root.addWidget(self.banner)

        self.quick_bar = QuickDisruptionBar(self._lang, self)
        self.quick_bar.signal_triggered.connect(self.quick_signal_triggered)
        root.addWidget(self.quick_bar)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        self._section = make_label("", "H2")
        self._count = make_badge("0", "neutral")
        toolbar.addWidget(self._section)
        toolbar.addWidget(self._count)
        toolbar.addStretch(1)
        self._sort_seg = _SegmentedControl(["priority", "deadline", "scheduled"], self._sort, self)
        self._sort_seg.changed.connect(self._on_sort)
        self._status_seg = _SegmentedControl(["all", "open", "done"], self._status, self)
        self._status_seg.changed.connect(self._on_status)
        toolbar.addWidget(self._sort_seg)
        toolbar.addWidget(self._status_seg)
        root.addLayout(toolbar)

        self._busy = BusyIndicator(self)
        root.addWidget(self._busy)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        self._list = QVBoxLayout(content)
        self._list.setContentsMargins(4, 2, 8, 16)
        self._list.setSpacing(10)
        self._scroll.setWidget(content)
        root.addWidget(self._scroll, 1)

        self._retranslate()
        self._rebuild()

    # ------------------------------------------------------------ public
    def set_tasks(self, tasks: list[dict]) -> None:
        self._tasks = [dict(t) for t in (tasks or [])]
        self._rebuild()
        self._update_header()

    def set_pet(self, pet: dict) -> None:
        self._pet = dict(pet or {})
        self.banner.update_pet(self._pet, self._lang)

    def set_energy_mode(self, mode: str) -> None:
        self.quick_bar.set_energy_mode(mode)

    def set_filters(self, sort_by: str, status_filter: str) -> None:
        """Silently sync the segmented filters (no ``filter_changed`` emission)."""
        self._sort, self._status = sort_by, status_filter
        self._sort_seg.set_current(sort_by)
        self._status_seg.set_current(status_filter)

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self.banner.update_pet(self._pet, self._lang)
        self.quick_bar.set_language(self._lang)
        self._retranslate()
        self._rebuild()

    def set_busy(self, busy: bool) -> None:
        self._busy.set_running(bool(busy))
        self.quick_bar.setEnabled(not busy)
        self._new_btn.setEnabled(not busy)

    # ----------------------------------------------------------- private
    def _on_sort(self, key: str) -> None:
        self._sort = key
        self.filter_changed.emit(self._sort, self._status)

    def _on_status(self, key: str) -> None:
        self._status = key
        self.filter_changed.emit(self._sort, self._status)

    def _on_new_task(self) -> None:
        dlg = TaskDialog(None, self._lang, self.window())
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.task_create_requested.emit(dlg.get_payload())

    def _on_edit(self, task: dict) -> None:
        dlg = TaskDialog(task, self._lang, self.window())
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.task_edit_requested.emit(str(task.get("id") or ""), dlg.get_payload())

    def _on_delete(self, task_id: str) -> None:
        title = next((str(t.get("title") or "") for t in self._tasks if str(t.get("id")) == task_id), "")
        box = QMessageBox(self.window())
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(_t("confirm_delete_title", self._lang))
        box.setText(_t("confirm_delete", self._lang, t=title))
        ok = box.addButton(_t("delete", self._lang), QMessageBox.ButtonRole.DestructiveRole)
        ok.setObjectName("DangerButton")
        cancel = box.addButton(_t("cancel", self._lang), QMessageBox.ButtonRole.RejectRole)
        cancel.setObjectName("GhostButton")
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is ok:
            self.task_delete_requested.emit(task_id)

    def _retranslate(self) -> None:
        lang = self._lang
        self._title.setText(_t("page_title", lang))
        self._intake_btn.setText(_t("intake", lang))
        self._new_btn.setText(_t("new_task", lang))
        self._section.setText(_t("section", lang))
        self._sort_seg.set_labels({k: _t(f"sort_{k}", lang) for k in ("priority", "deadline", "scheduled")})
        self._status_seg.set_labels({k: _t(f"st_{k}", lang) for k in ("all", "open", "done")})
        self._update_header()

    def _update_header(self) -> None:
        lang = self._lang
        now = now_local()
        weekday = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")[now.weekday()]
        date = f"{now.month}月{now.day}日 {weekday}" if lang == "zh" else now.strftime("%A, %b ") + str(now.day)
        open_n = sum(1 for t in self._tasks if t.get("status") != "done")
        self._subtitle.setText(_t("page_sub", lang, date=date, n=open_n))
        set_badge(self._count, str(len(self._tasks)))

    def _rebuild(self) -> None:
        clear_layout(self._list)
        self._cards = []
        lang = self._lang
        open_tasks = [t for t in self._tasks if t.get("status") != "done"]
        done_tasks = [t for t in self._tasks if t.get("status") == "done"]
        if not self._tasks:
            self._list.addWidget(self._empty_state())
        for t in open_tasks:
            self._list.addWidget(self._make_card(t))
        if done_tasks:
            if open_tasks:
                header = make_label(_t("completed_header", lang, n=len(done_tasks)), "Caption")
                header.setContentsMargins(4, 10, 0, 0)
                self._list.addWidget(header)
            for t in done_tasks:
                self._list.addWidget(self._make_card(t))
        self._list.addStretch(1)

    def _make_card(self, task: dict) -> TaskCardWidget:
        card = TaskCardWidget(task, self._lang)
        card.complete_clicked.connect(self.task_complete_clicked)
        card.lock_clicked.connect(self.task_lock_clicked)
        card.focus_clicked.connect(self.task_focus_requested)
        card.edit_clicked.connect(self._on_edit)
        card.delete_clicked.connect(self._on_delete)
        self._cards.append(card)
        return card

    def _empty_state(self) -> QWidget:
        lang = self._lang
        done_view = self._status == "done"
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(64, 30, 64, 30)
        lay.setSpacing(10)
        orb = MoteOrbAvatar(56, "cheering" if done_view else "calm", card)
        lay.addWidget(orb, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(6)
        title = make_label(_t("empty_done_title" if done_view else "empty_title", lang), "H2")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body = make_label(_t("empty_done_body" if done_view else "empty_body", lang), "Muted", wrap=True)
        body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        lay.addWidget(body)
        if not done_view:
            cta = make_button(_t("empty_cta", lang), "PrimaryButton", icon="sparkle")
            cta.clicked.connect(self.open_onboarding_requested)
            lay.addSpacing(4)
            lay.addWidget(cta, 0, Qt.AlignmentFlag.AlignHCenter)
        return card


__all__ = [
    "TaskDialog",
    "UrgentDropInDialog",
    "PetCompanionBanner",
    "QuickDisruptionBar",
    "TaskCardWidget",
    "TaskListPage",
    "IconChip",
]
