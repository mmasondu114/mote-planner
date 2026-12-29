"""Small read-through of the planner alongside voice conversations."""

from __future__ import annotations

import calendar
from datetime import time, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .calendar_view import CALENDARS, DAYS, category, task_day, week_dates
from .glass import OverlayScrollArea, tool_button
from .theme import (
    COLORS,
    MONO_STACK,
    ElidedLabel,
    clear_layout,
    format_minutes,
    make_divider,
    make_icon,
    make_label,
    now_local,
    parse_iso,
    pick,
)


class _ScheduleEntry(QPushButton):
    """One clickable row with a time range and a plain-text task name."""

    def __init__(self, task, day, lang, parent):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(61)
        self.setStyleSheet("""
            QPushButton {border:1px solid transparent; border-radius:10px; padding:0; background:transparent;}
            QPushButton:hover {background:white;}
            QPushButton:pressed {background:#ECE8E4;}
            QPushButton:focus {border-color:#A34837;}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 6, 6)
        layout.setSpacing(11)
        active = task.get("status") != "done"
        stripe = QFrame()
        stripe.setFixedSize(3, 35)
        stripe.setStyleSheet(
            "border-radius:1px;background:"
            + (CALENDARS[category(task)][2] if active else COLORS["border_strong"])
            + ";"
        )
        layout.addWidget(stripe)
        text = QVBoxLayout()
        text.setSpacing(2)
        title = ElidedLabel(task["title"], "Body")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setStyleSheet(
            "font-weight:600;font-size:14px;"
            + ("" if active else "text-decoration:line-through;color:#696560;")
        )
        text.addWidget(title)
        start = parse_iso(task.get("scheduled_start"))
        due = parse_iso(task.get("deadline"))
        if start:
            end = parse_iso(task.get("scheduled_end")) or start + timedelta(
                minutes=int(task.get("estimated_minutes") or 45)
            )
            lead = start.strftime("%H:%M") if day == start.date() else "00:00"
            tail = end.strftime("%H:%M") if day == end.date() else "24:00"
            when = f"{lead} – {tail}"
        elif due:
            when = pick(lang, "截止 ", "Due ") + due.strftime("%H:%M")
        else:
            when = pick(lang, "时间待定", "Unscheduled")
        duration = format_minutes(task.get("estimated_minutes") or 0, lang)
        label = ElidedLabel(f"{when}   ·   {duration}", "Muted")
        label.setStyleSheet(f"color:{COLORS['subtle']};font-size:12px;")
        text.addWidget(label)
        layout.addLayout(text, 1)
        if not active or task.get("locked"):
            icon = QLabel()
            icon.setPixmap(make_icon("check" if not active else "lock", COLORS["subtle"], 15).pixmap(15, 15))
            layout.addWidget(icon)
        for child in self.findChildren(QWidget):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName(task["title"] + " " + when)
        self.setToolTip(self.accessibleName())


class TodayPanel(QFrame):
    open_task = Signal(str)
    open_day = Signal(object)
    add_requested = Signal(object)
    focus_toggled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TodayPanel")
        self.setStyleSheet(f"QFrame#TodayPanel {{background:{COLORS['sidebar']};border-radius:14px;}}")
        self.setFixedWidth(293)
        self._lang = "zh"
        self._today = self._date = now_local().date()
        self._tasks = []
        self._monday = False
        self._running = self._busy = False
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 18, 16, 15)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(3)
        self.date_btn = QPushButton()
        self.date_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.date_btn.setStyleSheet(
            f"QPushButton {{font-family:{MONO_STACK};}}"
            + """
            QPushButton {background:transparent; font-size:18px; font-weight:600; border:none;padding:0 4px;text-align:left;}
            QPushButton:hover, QPushButton:focus {color:#913E30;}
        """
        )
        self.date_btn.clicked.connect(self._reset_date)
        head.addWidget(self.date_btn)
        head.addStretch()
        self.back = tool_button("chevron_left", "", self, 16)
        self.forward = tool_button("chevron_right", "", self, 16)
        for btn, step in ((self.back, -7), (self.forward, 7)):
            btn.setFixedSize(26, 26)
            btn.clicked.connect(lambda _, n=step: self.select(self._date + timedelta(days=n)))
            head.addWidget(btn)
        root.addLayout(head)
        self.days = []
        self.dates = []
        weekdays = QHBoxLayout()
        weekdays.setSpacing(1)
        for i in range(7):
            item = QVBoxLayout()
            item.setSpacing(4)
            label = make_label("", "Caption")
            label.setStyleSheet(f"color:{COLORS['subtle']};font-size:12px;font-weight:500;")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            btn = QPushButton()
            btn.setFixedSize(30, 30)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"QPushButton {{font-family:{MONO_STACK};}}"
                + """
                QPushButton {font-size:13px; border-radius:15px; border:1px solid transparent; padding:0; background:transparent;}
                QPushButton:hover {background:#E9E6E1;}
                QPushButton:focus {border-color:#913E30;}
                QPushButton:checked {color:white; background:#AF4C39; font-weight:600;}
            """
            )
            btn.clicked.connect(lambda _, i=i: self.select(self.dates[i]))
            item.addWidget(label)
            item.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
            weekdays.addLayout(item, 1)
            self.days.append((label, btn))
        root.addLayout(weekdays)
        root.addWidget(make_divider())
        row = QHBoxLayout()
        row.setContentsMargins(4, 0, 0, 0)
        self.heading = make_label("", "H3")
        row.addWidget(self.heading, 1)
        self.add = tool_button("plus", "", self, 18)
        self.add.setFixedSize(26, 26)
        self.add.clicked.connect(lambda: self.add_requested.emit(self._date))
        row.addWidget(self.add)
        root.addLayout(row)
        self.scroll = OverlayScrollArea(self)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        self.rows = QVBoxLayout(content)
        self.rows.setContentsMargins(0, 0, 4, 0)
        self.rows.setSpacing(2)
        self.scroll.setWidget(content)
        root.addWidget(self.scroll, 1)
        self.calendar_btn = QPushButton()
        self.calendar_btn.setIcon(make_icon("calendar", COLORS["brand_text"], 16))
        self.calendar_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.calendar_btn.setStyleSheet("""
            QPushButton {color:#913E30;background:transparent;border:none;font-weight:500;padding:6px;border-radius:10px;}
            QPushButton:hover, QPushButton:focus {background:#EDE5DE;}
        """)
        self.calendar_btn.clicked.connect(lambda: self.open_day.emit(self._date))
        root.addWidget(self.calendar_btn)
        root.addWidget(make_divider())
        focus = QHBoxLayout()
        focus.setContentsMargins(5, 6, 3, 2)
        self.focus_label = make_label("", "Body")
        focus.addWidget(self.focus_label)
        self.clock = make_label("45:00", "H3")
        self.clock.setStyleSheet(f"font-family:{MONO_STACK};font-size:18px;font-weight:600;")
        focus.addWidget(self.clock, 1)
        self.play = tool_button("play", "", self, 18)
        self.play.setFixedSize(36, 36)
        self.play.setStyleSheet("""
            QPushButton#Flat {background:white;border-radius:8px;border:1px solid #E3DFD8;padding:0;}
            QPushButton#Flat:hover, QPushButton#Flat:focus {background:#F2E7DF;}
        """)
        self.play.clicked.connect(self.focus_toggled)
        focus.addWidget(self.play)
        root.addLayout(focus)
        self.set_language("zh")

    def set_language(self, lang):
        self._lang = lang
        for btn, zh, en in (
            (self.add, "新建日程", "New task"),
            (self.back, "上一周", "Previous week"),
            (self.forward, "下一周", "Next week"),
            (self.date_btn, "回到今天", "Go to today"),
        ):
            btn.setToolTip(pick(lang, zh, en))
            btn.setAccessibleName(btn.toolTip())
        self.calendar_btn.setText(pick(lang, "打开日历", "Open calendar"))
        self.focus_label.setText(pick(lang, "专注", "Focus"))
        self.set_timer(
            self.clock.text(),
            self._running,
            pick(lang, "暂停", "Pause") if self._running else pick(lang, "开始专注", "Start focus"),
        )
        self.select(self._date)

    def set_tasks(self, tasks, monday):
        self._tasks = list(tasks)
        self._monday = monday
        self.select(self._date)

    def set_timer(self, text, running, label):
        self.clock.setText(text)
        if self._running != running or not self.play.toolTip():
            self.play.setIcon(make_icon("pause" if running else "play", COLORS["brand_text"], 17))
        self._running = running
        self.play.setToolTip(label)
        self.play.setAccessibleName(label)
        self.play.setEnabled(running or not self._busy)

    def set_busy(self, busy):
        self._busy = busy
        self.play.setEnabled(self._running or not busy)
        self.add.setEnabled(not busy)

    def _reset_date(self):
        self.select(now_local().date())

    def update_today(self):
        old = self._today
        self._today = now_local().date()
        self.select(self._today if old == self._date else self._date)

    def select(self, day):
        if day != self._date:
            self.scroll.verticalScrollBar().setValue(0)
        self._date = day
        lang = self._lang
        self.dates = week_dates(day, self._monday)
        self.date_btn.setText(
            pick(lang, f"{day.month}月{day.day}日", f"{calendar.month_name[day.month]} {day.day}")
        )
        for date, (label, btn) in zip(self.dates, self.days):
            label.setText(pick(lang, DAYS[date.weekday()], calendar.day_abbr[date.weekday()][:2]))
            btn.setText(str(date.day))
            btn.setAccessibleName(date.isoformat())
            btn.setChecked(date == day)
        items = []
        for task in self._tasks:
            task_date = task_day(task, self._today)
            end = parse_iso(task.get("scheduled_end"))
            if task_date == day or (
                task_date < day and end and end.date() >= day and (end.date() != day or end.time() != time())
            ):
                items.append(task)
        items.sort(
            key=lambda t: (
                t.get("status") == "done",
                not t.get("scheduled_start"),
                t.get("scheduled_start") or t.get("deadline") or "",
            )
        )
        header = pick(lang, "今日安排", "Today") if day == self._today else pick(lang, "当天安排", "Schedule")
        self.heading.setText(header)
        clear_layout(self.rows)
        for task in items:
            row = _ScheduleEntry(task, day, lang, self.scroll.widget())
            row.clicked.connect(lambda _, key=task["id"]: self.open_task.emit(key))
            self.rows.addWidget(row)
        if not items:
            label = make_label(pick(lang, "暂无安排", "No plans yet"), "Muted")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setContentsMargins(0, 19, 0, 0)
            self.rows.addWidget(label)
        self.rows.addStretch(1)
