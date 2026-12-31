"""The calendar sidebar, event details and local search."""

from __future__ import annotations

from PySide6.QtCore import (
    QDate,
    QEvent,
    QSignalBlocker,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QCheckBox,
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .calendar_view import CALENDARS, MonthPicker, category, task_day
from .glass import GlassPanel, OverlayScrollArea, animate, tool_button
from .theme import (
    COLORS,
    MONO_STACK,
    ElidedLabel,
    ToggleSwitch,
    format_minutes,
    make_button,
    make_divider,
    make_icon,
    make_icon_button,
    make_label,
    now_local,
    parse_iso,
    pick,
    ui_font,
)


class _CalendarSwitch(QCheckBox):
    """Use the calendar key as the checkmark, with a full-row click target."""

    set_all = Signal(bool)

    def __init__(self, key, parent):
        super().__init__(parent)
        self.key = key
        self._batch = False
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setChecked(True)
        self.setFixedHeight(28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def mousePressEvent(self, event):
        self._batch = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self._batch = False

    def nextCheckState(self):
        if self._batch:
            self.set_all.emit(not self.isChecked())
        else:
            super().nextCheckState()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if self.underMouse() or self.isDown() or self.hasFocus():
            p.setBrush(QColor(0, 0, 0, 20 if self.isDown() else 10))
            if self.hasFocus():
                p.setPen(QPen(QColor("#A34837"), 1))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        compact = self.width() < 100
        if compact:
            p.translate(-5, 0)
        color = QColor(CALENDARS[self.key][2])
        p.setPen(QPen(color, 1.2))
        p.setBrush(color if self.isChecked() else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(8.5, 8, 11.5, 11.5), 3.4, 3.4)
        if self.isChecked():
            p.setPen(QPen(QColor("white"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(11.3, 14), QPointF(13.4, 16.3))
            p.drawLine(QPointF(13.4, 16.3), QPointF(17.5, 11.4))
        p.setFont(ui_font(13, 500))
        p.setPen(QColor(COLORS["ink"]))
        p.drawText(
            QRect(29, 0, self.width() - (24 if compact else 34), 28),
            Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        p.end()


def _row(icon, parent):
    btn = make_button("", "SideAction", icon=icon, icon_size=17, icon_color=COLORS["muted"], parent=parent)
    btn.setFixedHeight(31)
    btn.setStyleSheet("""
        QPushButton#SideAction { text-align:left; background:transparent; padding:0 4px;
            font-weight:500; border-radius:8px; font-size:13px; }
        QPushButton#SideAction[narrow="true"] {padding:0 2px; font-size:12px;}
        QPushButton#SideAction:hover {background:rgba(0,0,0,12);}
        QPushButton#SideAction:pressed {background:rgba(0,0,0,22);}
        QPushButton#SideAction:focus {border-color:#A34837;}
    """)
    return btn


class PlannerSidebar(GlassPanel):
    filters_changed = Signal()
    status_changed = Signal(str)
    inspect_requested = Signal()
    focus_requested = Signal()

    def __init__(self, parent):
        super().__init__(parent, radius=16)
        self.setFixedWidth(216)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 40, 8, 8)
        root.setSpacing(8)
        scroll = OverlayScrollArea(self)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("ScrollContent")
        scroll.setWidget(inner)
        root.addWidget(scroll, 1)
        rows = self._rows = QVBoxLayout(inner)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        self._docked = False
        self._tool_shape = None
        self.tools = QWidget(inner)
        self.tools.setObjectName("Transparent")
        self.tools.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._controls = QVBoxLayout(self.tools)
        self._controls.setContentsMargins(0, 0, 0, 0)
        self._controls.setSpacing(0)
        rows.addWidget(self.tools)
        self.captions = []

        def caption(target):
            heading = make_label("", "Caption")
            heading.setFixedHeight(27)
            heading.setContentsMargins(8, 2, 0, 0)
            self.captions.append(heading)
            target.addWidget(heading)

        caption(self._controls)
        self._calendar_grid = QGridLayout()
        self._calendar_grid.setSpacing(0)
        self._controls.addLayout(self._calendar_grid)
        self.calendars = {}
        for key in CALENDARS:
            c = _CalendarSwitch(key, self.tools)
            self.calendars[key] = c
            c.toggled.connect(self.filters_changed)
            c.set_all.connect(self._set_all)

        caption(self._controls)
        self._action_grid = QGridLayout()
        self._action_grid.setSpacing(0)
        self._controls.addLayout(self._action_grid)
        self.capture = _row("capture", self.tools)
        self.steps = _row("steps", self.tools)
        self.schedule = _row("calendar", self.tools)
        self.adjust = _row("refresh", self.tools)
        self._actions = (self.capture, self.steps, self.schedule, self.adjust)
        self._status = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self._status.setSpacing(0)
        self._controls.addLayout(self._status)
        caption(self._status)
        self.filter_buttons = {}
        group = QFrame(self.tools)
        group.setStyleSheet("""
            QFrame {background:rgba(38,30,24,11);border-radius:8px;}
            QPushButton {padding:0; border-radius:6px; font-size:12px; background:transparent;}
            QPushButton:hover {background:rgba(255,255,255,115);}
            QPushButton:checked {background:white; color:#302C28; font-weight:600;}
            QPushButton:focus {border:1px solid #A34837;}
        """)
        status = QHBoxLayout(group)
        status.setContentsMargins(2, 2, 2, 2)
        status.setSpacing(0)
        for key in ("all", "open", "done"):
            b = QPushButton(group)
            b.setCheckable(True)
            b.setFixedHeight(23)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda checked=False, k=key: self.status_changed.emit(k))
            self.filter_buttons[key] = b
            status.addWidget(b, 1)
        self._status.addWidget(group, 1)
        self._status.setContentsMargins(0, 7, 0, 2)
        rows.addSpacing(8)
        self.focus_panel = QWidget(inner)
        focus = QHBoxLayout(self.focus_panel)
        focus.setContentsMargins(0, 0, 0, 0)
        focus.setSpacing(4)
        self.clock = _row("clock", self.focus_panel)
        self.clock.setStyleSheet(
            self.clock.styleSheet() + f"QPushButton#SideAction {{font-family:{MONO_STACK};}}"
        )
        self.clock.clicked.connect(self.inspect_requested)
        self.play = tool_button("play", "开始专注", self.focus_panel, 16)
        self.play.clicked.connect(self.focus_requested)
        focus.addWidget(self.clock, 1)
        focus.addWidget(self.play)
        rows.addWidget(self.focus_panel)
        self.suggestion = QWidget(inner)
        self.suggestion.setObjectName("Transparent")
        advice = QVBoxLayout(self.suggestion)
        advice.setContentsMargins(0, 0, 0, 0)
        advice.setSpacing(1)
        self.next_title = ElidedLabel("", "Subtle", self.suggestion)
        self.next_detail = ElidedLabel("", "Subtle", self.suggestion)
        for label in (self.next_title, self.next_detail):
            advice.addWidget(label)
        rows.addWidget(self.suggestion)
        rows.addStretch(1)
        root.addWidget(make_divider())
        self.picker = MonthPicker(self)
        self.picker.setFixedHeight(181)
        root.addWidget(self.picker)
        self._lang = "zh"
        self.arrange_tools()

    def dock(self, overview):
        """Move the real controls between the calendar sidebar and the shared left column."""
        docked = overview is not None
        if self._docked == docked:
            return
        self._docked = docked
        if docked:
            overview.tools_slot.addWidget(self.tools)
            overview.advice_slot.addWidget(self.suggestion)
            overview.month_slot.addWidget(self.picker)
        else:
            self._rows.insertWidget(0, self.tools)
            self._rows.insertWidget(self._rows.count() - 1, self.suggestion)
            self.layout().addWidget(self.picker)
            self.picker.setFixedHeight(181 if self.height() < 750 else 202)
            self.arrange_tools()
        for item in (self.tools, self.suggestion, self.picker):
            item.show()

    def arrange_tools(self, width=0):
        docked = self._docked
        english = self._lang == "en"
        columns = 1
        if docked:
            if english:
                columns = 3 if width >= 310 else 2 if width >= 182 else 1
            else:
                columns = 5 if width >= 263 else 3 if width >= 170 else 2
        actions = 2 if docked and width >= (248 if english else 180) else 1
        inline = docked and width >= 238
        small = docked and width < 228
        shape = (docked, columns, actions, inline, small)
        if self._tool_shape == shape:
            return
        self._tool_shape = shape
        for grid, items, count in (
            (self._calendar_grid, self.calendars.values(), columns),
            (self._action_grid, self._actions, actions),
        ):
            for i, item in enumerate(items):
                grid.removeWidget(item)
                grid.addWidget(item, i // count, i % count)
            for i in range(grid.columnCount()):
                grid.setColumnStretch(i, int(i < count))
        self._status.setDirection(
            QBoxLayout.Direction.LeftToRight if inline else QBoxLayout.Direction.TopToBottom
        )
        self._status.setSpacing(10 if inline else 0)
        self._status.setContentsMargins(0, 7 if inline or not docked else 0, 0, 1)
        for i, label in enumerate(self.captions):
            label.setFixedHeight((24 if i == 0 else 28) if docked else (27 if i == 0 else 36))
            label.setContentsMargins(3 if docked else 8, 0 if i == 0 or (i == 2 and inline) else 5, 0, 0)
            label.setStyleSheet("font-size:13px; font-weight:600; color:#5A5753;" if docked else "")
        for label in (self.next_title, self.next_detail):
            label.setContentsMargins(2 if docked else 8, 0, 4, 0)
        self.next_title.setStyleSheet("font-size:13px; font-weight:600; color:#5A5753;" if docked else "")
        for action in self._actions:
            action.setProperty("narrow", small)
            action.style().unpolish(action)
            action.style().polish(action)
            action.setFixedHeight(32)
            action.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.tools.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._docked:
            self.picker.setFixedHeight(181 if self.height() < 750 else 202)

    def refresh(self, lang, selected, monday, marked, status, standard):
        self._lang = lang
        for label, zh, en in zip(
            self.captions, ("我的日历", "计划", "任务状态"), ("My Calendars", "Planning", "Status")
        ):
            label.setText(pick(lang, zh, en))
        for key, btn in self.calendars.items():
            btn.setText(pick(lang, *CALENDARS[key][:2]))
            btn.setToolTip(
                pick(lang, "按住 Ctrl 单击可全选或取消全选", "Ctrl-click to check or clear all calendars")
            )
        for (key, b), zh, en in zip(
            self.filter_buttons.items(), ("全部", "待办", "已完成"), ("All", "Open", "Done")
        ):
            b.setChecked(key == status)
            b.setText(pick(lang, zh, en))
        self.focus_panel.setVisible(standard)
        self.picker.set_month(selected, selected, lang, monday, marked)

    def _set_all(self, checked):
        for box in self.calendars.values():
            with QSignalBlocker(box):
                box.setChecked(checked)
        self.filters_changed.emit()

    def filter_tasks(self, tasks, status):
        return [
            t
            for t in tasks
            if self.calendars[category(t)].isChecked()
            and (status == "all" or (status == "done") == (t.get("status") == "done"))
        ]

    def show_timer(self, clock, running, label):
        self.clock.setText(pick(self._lang, "专注  ", "Focus  ") + clock)
        self.clock.setToolTip(pick(self._lang, "打开今日概览", "Open overview"))
        self.play.setIcon(make_icon("pause" if running else "play", COLORS["ink"], 16))
        self.play.setToolTip(label)
        self.play.setAccessibleName(label)


class Popover(GlassPanel):
    """In-window popup with outside-click dismissal and predictable focus return."""

    def __init__(self, parent):
        super().__init__(parent, radius=18, panel=False)
        self._animation = QVariantAnimation(self)
        self.hide()
        self._animation.valueChanged.connect(self._move)
        self._target = QPoint()
        self._previous = None

    def present(self, point, focus, *, top=52):
        host = self.parentWidget()
        self._previous = QApplication.focusWidget()
        self._target = QPoint(
            max(12, min(point.x(), host.width() - self.width() - 12)),
            max(top, min(point.y(), host.height() - self.height() - 12)),
        )
        if self.isVisible():
            self.hide()
        self.move(self._target)
        self.set_sample(host.grab(self.geometry()))
        self.show()
        self.raise_()
        QApplication.instance().installEventFilter(self)
        animate(self._animation, -8.0, 0.0, 165)
        focus.setFocus(Qt.FocusReason.PopupFocusReason)

    def _move(self, v):
        self.move(self._target + QPoint(0, round(v)))

    def dismiss(self, *, restore=True):
        if not self.isVisible():
            return
        self.hide()
        if restore and self._previous is not None:
            from shiboken6 import isValid

            if isValid(self._previous) and self._previous.isVisible():
                self._previous.setFocus(Qt.FocusReason.PopupFocusReason)

    def hideEvent(self, event):
        QApplication.instance().removeEventFilter(self)
        self._animation.stop()
        super().hideEvent(event)

    def eventFilter(self, obj, event):
        et = event.type()
        if et == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            return True
        if et in (QEvent.Type.MouseButtonPress, QEvent.Type.Wheel) and isinstance(obj, QWidget):
            if obj is not self and not self.isAncestorOf(obj):
                self.dismiss(restore=False)
        if (et == QEvent.Type.Resize and obj is self.parentWidget()) or (
            et == QEvent.Type.WindowDeactivate and obj is self.window()
        ):
            self.dismiss(restore=False)
        return False


class DatePopover(Popover):
    """Select a date using the keyboard or a compact month picker."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setFixedSize(270, 330)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(8)
        self.date = QDateEdit(self)
        self.date.setDisplayFormat("yyyy / MM / dd")
        self.date.setButtonSymbols(QDateEdit.ButtonSymbols.NoButtons)
        self.date.setDateRange(QDate(2, 1, 1), QDate(9998, 12, 31))
        self.date.dateChanged.connect(self._sync)
        root.addWidget(self.date)
        self.picker = MonthPicker(self)
        self.picker.picked.connect(self._go)
        self.picker.opened.connect(self._go)
        root.addWidget(self.picker, 1)
        self.go = make_button("", "PrimaryButton")
        self.go.clicked.connect(lambda: self._go(self.date.date().toPython()))
        root.addWidget(self.go)

    def start(self):
        self.date.setDate(QDate(self.page.selected_date()))
        self._sync()
        self.go.setText(pick(self.page._lang, "前往日期", "Go to date"))
        self.date.setAccessibleName(self.go.text())
        anchor = self.page.calendar.title
        # In the wide layout the title is a sibling of the calendar page.
        corner = anchor.mapToGlobal(QPoint(0, anchor.height() + 4))
        self.present(self.page.mapFromGlobal(corner), self.date, top=8)
        self.date.setCurrentSection(QDateEdit.Section.YearSection)

    def _sync(self):
        day = self.date.date().toPython()
        self.picker.set_month(
            day, day, self.page._lang, self.page.calendar.monday, self.page.sidebar.picker.marked
        )

    def _go(self, day):
        self.dismiss()
        self.page.select_date(day)

    def eventFilter(self, obj, event):
        if (
            obj is self.date
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        ):
            self.date.interpretText()
            self.go.click()
            return True
        return super().eventFilter(obj, event)


class EventDetails(Popover):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setFixedWidth(324)
        self.card = None
        QVBoxLayout(self).setContentsMargins(0, 0, 0, 0)

    def _build_card(self, card):
        root = QVBoxLayout(card)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(8)
        top = QHBoxLayout()
        self.label = make_label("", "Caption")
        self.close_btn = tool_button("close", "关闭", self, 15)
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.clicked.connect(lambda: self.dismiss())
        top.addWidget(self.label, 1)
        top.addWidget(self.close_btn)
        root.addLayout(top)
        self.title = make_label("", "H2", wrap=True)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setMaximumHeight(67)
        self.span = make_label("", "Body", wrap=True)
        self.due = make_label("", "Muted")
        self.notes = make_label("", "Muted", wrap=True)
        self.notes.setTextFormat(Qt.TextFormat.PlainText)
        self.notes.setMaximumHeight(74)
        for label in (self.title, self.span, self.due, self.notes):
            root.addWidget(label)
        root.addWidget(make_divider())
        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.done = make_button("", "PrimaryButton", icon="check")
        self.edit = make_button("", "SecondaryButton", icon="edit")
        lang = self.page._lang
        self.more = tool_button("more", "更多", card)
        delete = make_icon_button("trash", pick(lang, "删除", "Delete"), parent=card)
        actions.addWidget(self.done, 1)
        actions.addWidget(self.edit, 1)
        actions.addWidget(delete)
        actions.addWidget(self.more)
        root.addLayout(actions)
        self.done.clicked.connect(lambda: card.complete_clicked.emit(card.task_id()))
        self.edit.clicked.connect(lambda: card.edit_clicked.emit(card.task()))
        self.more.clicked.connect(card._more)
        delete.clicked.connect(lambda: card.delete_clicked.emit(card.task_id()))
        task = card.task()
        if task.get("status") not in ("todo", "in_progress") or task.get("locked"):
            return
        root.addWidget(make_divider())
        hint = pick(lang, "改期预览 · 确认后生效", "Preview a move · Confirm to apply")
        root.addWidget(make_label(hint, "Caption"))
        moves = QHBoxLayout()
        root.addLayout(moves)
        for caption, signal in (
            (pick(lang, "顺延一小时", "Move 1 hour"), card.push_later_clicked),
            (pick(lang, "直接顺延一天", "Move 1 day"), card.push_tomorrow_clicked),
        ):
            button = make_button(caption)
            button.setAccessibleName(f"{hint} · {caption}")
            button.setToolTip(hint)
            button.clicked.connect(lambda _checked=False, action=signal: action.emit(card.task_id()))
            moves.addWidget(button, 1)

    def open_task(self, task, anchor):
        if self.card is not None:
            self.card.hide()
            self.layout().removeWidget(self.card)
            self.card.deleteLater()
        self.card = self.page._task_card(task, self, build_content=self._build_card)
        self.layout().addWidget(self.card)
        lang = self.page._lang
        zh, en, accent, ink, fill = CALENDARS[category(task)]
        self.label.setText(pick(lang, zh, en) + "   ·   " + str(task.get("priority") or "P2"))
        self.label.setStyleSheet(f"color:{ink};")
        self.title.setText(task.get("title", ""))
        self.title.setToolTip(self.title.text())
        start, end = parse_iso(task.get("scheduled_start")), parse_iso(task.get("scheduled_end"))
        duration = format_minutes(task.get("estimated_minutes"), lang)
        when = pick(lang, "待定时间", "Unscheduled")
        if start:
            when = start.strftime("%m/%d   %H:%M")
            if end:
                when += "–" + (
                    end.strftime("%H:%M") if start.date() == end.date() else end.strftime("%m/%d %H:%M")
                )
        self.span.setText(
            when
            + "   ·   "
            + duration
            + ("   ·   " + pick(lang, "已锁定", "Locked") if task.get("locked") else "")
        )
        due = parse_iso(task.get("deadline"))
        self.due.setText(pick(lang, "截止  ", "Due  ") + due.strftime("%Y/%m/%d  %H:%M") if due else "")
        self.due.setVisible(bool(due))
        self.notes.setText((task.get("notes") or "").strip())
        self.notes.setVisible(bool(self.notes.text()))
        done = task.get("status") == "done"
        self.done.setText(pick(lang, "恢复待办", "Reopen") if done else pick(lang, "完成", "Done"))
        self.edit.setText(pick(lang, "编辑", "Edit"))
        for b, title in (
            (self.close_btn, pick(lang, "关闭", "Close")),
            (self.more, pick(lang, "更多操作", "More actions")),
        ):
            b.setToolTip(title)
            b.setAccessibleName(title)
        self.layout().activate()
        self.adjustSize()
        pos = anchor.mapTo(self.page, QPoint(anchor.width() + 8, 0))
        if pos.x() + self.width() + 12 > self.page.width():
            pos = anchor.mapTo(self.page, QPoint(-self.width() - 8, 0))
        if pos.x() < 0:
            pos = anchor.mapTo(self.page, QPoint(16, anchor.height() + 4))
        self.present(pos, self.edit)


class SearchPopover(Popover):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setFixedSize(360, 330)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)
        self.query = QLineEdit(self)
        self.query.setClearButtonEnabled(True)
        self.query.addAction(
            make_icon("search", COLORS["muted"], 16), QLineEdit.ActionPosition.LeadingPosition
        )
        self.query.textChanged.connect(self._render)
        self.query.returnPressed.connect(self._open)
        root.addWidget(self.query)
        self.results = QListWidget(self)
        self.results.setStyleSheet("""
            QListWidget {background:transparent; border:none; outline:none;}
            QListWidget::item {border-radius:9px; padding:6px; color:#212124;}
            QListWidget::item:hover {background:rgba(0,0,0,10);}
            QListWidget::item:selected {background:rgba(0,0,0,17);color:#212124;}
        """)
        self.results.itemClicked.connect(self._open)
        self.results.itemActivated.connect(self._open)
        root.addWidget(self.results, 1)
        self.empty = make_label("", "Muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.empty, 1)

    def start(self):
        self.query.setPlaceholderText(pick(self.page._lang, "搜索任务和备注", "Search tasks and notes"))
        self.query.setAccessibleName(self.query.placeholderText())
        self.query.clear()
        self._render()
        self.present(QPoint(self.page.width() - self.width() - 12, 48), self.query)

    def eventFilter(self, obj, event):
        if (
            obj is self.query
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)
        ):
            delta = 1 if event.key() == Qt.Key.Key_Down else -1
            self.results.setCurrentRow(
                max(0, min(self.results.count() - 1, self.results.currentRow() + delta))
            )
            return True
        return super().eventFilter(obj, event)

    def _render(self):
        query = self.query.text().casefold().strip()
        self.results.clear()
        today = now_local().date()
        for task in sorted(
            self.page._tasks,
            key=lambda t: (t.get("status") == "done", task_day(t, today), t.get("scheduled_start") or ""),
        ):
            if query and query not in (task["title"] + " " + (task.get("notes") or "")).casefold():
                continue
            day = task_day(task, today)
            s = parse_iso(task.get("scheduled_start"))
            when = day.strftime("%Y/%m/%d  ") + (
                s.strftime("%H:%M") if s else pick(self.page._lang, "待定", "To-do")
            )
            label = str(task["title"]).replace("\n", " ")
            item = QListWidgetItem(label + "\n" + when)
            item.setData(Qt.ItemDataRole.UserRole, task["id"])
            item.setIcon(
                make_icon(
                    "check" if task.get("status") == "done" else "calendar", CALENDARS[category(task)][2], 17
                )
            )
            self.results.addItem(item)
        self.results.setCurrentRow(0)
        self.results.setVisible(self.results.count() > 0)
        self.empty.setVisible(not self.results.count())
        self.empty.setText(
            pick(self.page._lang, "没有匹配的任务", "No matching tasks")
            if query
            else pick(self.page._lang, "还没有任务", "No tasks yet")
        )

    def _open(self):
        item = self.results.currentItem()
        if item and self.isVisible():
            task = next((t for t in self.page._tasks if t["id"] == item.data(Qt.ItemDataRole.UserRole)), None)
            self.dismiss(restore=False)
            if task:
                self.page.reveal_task(task)


class DayInspector(QWidget):
    """Persistent selection in Day view, above Mote's existing focus and planning tools."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.task = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 3)
        root.setSpacing(8)

        card = QFrame(self)
        card.setObjectName("SoftCard")
        summary = QVBoxLayout(card)
        summary.setContentsMargins(12, 10, 10, 11)
        summary.setSpacing(5)
        heading = QHBoxLayout()
        self.title = make_label("", "H1", wrap=True)
        self.title.setMaximumHeight(64)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.close_btn = tool_button("close", "", self, 15)
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.clicked.connect(page.clear_inspection)
        heading.addWidget(self.title, 1)
        heading.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)
        summary.addLayout(heading)
        self.notes = make_label("", "Muted", wrap=True)
        self.notes.setTextFormat(Qt.TextFormat.PlainText)
        self.notes.setMaximumHeight(62)
        summary.addWidget(self.notes)
        summary.addWidget(make_divider())
        self.category = make_label("", "Caption")
        summary.addWidget(self.category)
        root.addWidget(card)
        self.header = make_label("", "Caption")
        self.header.setContentsMargins(9, 3, 0, 0)
        root.addWidget(self.header)

        card = QFrame(self)
        card.setObjectName("SoftCard")
        fields = QVBoxLayout(card)
        fields.setContentsMargins(12, 9, 10, 9)
        fields.setSpacing(7)
        self.values = []
        for icon in ("calendar", "clock"):
            row = QHBoxLayout()
            marker = QLabel()
            marker.setPixmap(make_icon(icon, COLORS["muted"], 16).pixmap(16, 16))
            value = make_label("", "Body")
            row.addWidget(marker)
            row.addWidget(value, 1)
            fields.addLayout(row)
            fields.addWidget(make_divider())
            self.values.append(value)
        lock_row = QHBoxLayout()
        self.lock_text = make_label("", "Body")
        self.lock = ToggleSwitch(parent=card)
        self.lock.toggled.connect(self._lock_changed)
        lock_row.addWidget(self.lock_text, 1)
        lock_row.addWidget(self.lock)
        fields.addLayout(lock_row)
        root.addWidget(card)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.edit = make_button("", "SecondaryButton", icon="edit")
        self.edit.clicked.connect(lambda: page._open_edit_dialog(self.task))
        self.done = make_button("", "SecondaryButton", icon="check")
        self.done.clicked.connect(lambda: page.task_complete_clicked.emit(self.task["id"]))
        self.more = tool_button("more", "", self)
        self.more.clicked.connect(lambda: page._task_menu(self.task, self.more.mapToGlobal(QPoint(0, 32))))
        actions.addWidget(self.edit, 1)
        actions.addWidget(self.done, 1)
        actions.addWidget(self.more)
        root.addLayout(actions)
        self.hide()

    def _lock_changed(self, checked):
        if self.task and checked != bool(self.task.get("locked")):
            self.page.task_lock_clicked.emit(self.task["id"])

    def display(self, task):
        self.task = task
        if not task:
            self.hide()
            return
        lang = self.page._lang
        self.title.setText(task["title"])
        self.title.setToolTip(task["title"])
        self.notes.setText((task.get("notes") or "").strip())
        self.notes.setVisible(bool(self.notes.text()))
        zh, en, _, ink, _ = CALENDARS[category(task)]
        self.category.setStyleSheet(f"color: {ink};")
        self.category.setText(pick(lang, zh, en) + "  ·  " + task.get("priority", "P2"))
        self.header.setText(pick(lang, "日期与时间", "Date & Time"))
        start = parse_iso(task.get("scheduled_start"))
        end = parse_iso(task.get("scheduled_end"))
        due = parse_iso(task.get("deadline"))
        self.values[0].setText(
            pick(lang, "截止  ", "Due  ") + due.strftime("%Y/%m/%d  %H:%M")
            if due
            else task_day(task, now_local().date()).strftime("%Y/%m/%d")
        )
        when = pick(lang, "待定", "Unscheduled")
        if start:
            when = start.strftime("%H:%M")
            if end:
                when += "–" + end.strftime("%H:%M" if end.date() == start.date() else "%m/%d %H:%M")
        self.values[1].setText(when + "   ·   " + format_minutes(task.get("estimated_minutes"), lang))
        self.lock_text.setText(pick(lang, "锁定时段", "Lock time slot"))
        self.lock.setAccessibleName(self.lock_text.text())
        self.lock.set_checked_silent(bool(task.get("locked")))
        self.lock.setEnabled(bool(start) and task.get("status") != "done")
        done = task.get("status") == "done"
        self.done.setText(pick(lang, "恢复待办", "Reopen") if done else pick(lang, "完成", "Done"))
        self.edit.setText(pick(lang, "编辑", "Edit"))
        for b, title in (
            (self.more, pick(lang, "更多操作", "More actions")),
            (self.close_btn, pick(lang, "关闭详情", "Close details")),
        ):
            b.setToolTip(title)
            b.setAccessibleName(title)
        self.show()
