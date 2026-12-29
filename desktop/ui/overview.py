"""The left column of the shared calendar and conversation window."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .calendar_view import CALENDARS, category
from .glass import OverlayScrollArea, tool_button
from .pet_widget import (
    AVATAR_CATALOG,
    MoteOrbAvatar,
    MotePetWidget,
    active_avatar,
    active_ui_mode,
    avatar_display_name,
)
from .vendor_icons import vendor_icon
from .theme import (
    COLORS,
    MONO_STACK,
    MOOD_LABELS,
    ElidedLabel,
    clear_layout,
    format_countdown,
    make_divider,
    make_icon,
    make_label,
    now_local,
    parse_iso,
    pick,
)


class _DeskCat(QAbstractButton):
    """Local companion when there is no connected character."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(80, 80)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mood = "calm"
        self._pat = QTimer(self)
        self._pat.setSingleShot(True)
        self._pat.timeout.connect(self.update)
        self.clicked.connect(lambda: self._pat.start(950))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.width() / 40, self.height() / 40)
        happy = self._pat.isActive() or self.mood == "cheering"
        ink = QColor(COLORS["brand"] if happy or self.underMouse() else COLORS["muted"])
        if self.hasFocus():
            p.setPen(QPen(QColor(COLORS["brand"]), 1))
            p.drawRoundedRect(QRectF(1, 1, 38, 38), 8, 8)
        pen = QPen(ink, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        # A small pen drawing, without the sticker background.
        outline = QPainterPath(QPointF(6, 19))
        outline.lineTo(7, 8)
        outline.lineTo(15, 13)
        outline.quadTo(20, 12, 25, 13)
        outline.lineTo(33, 8)
        outline.lineTo(34, 19)
        outline.cubicTo(38, 36, 2, 36, 6, 19)
        p.drawPath(outline)
        for x in (14, 26):
            eye = QPainterPath(QPointF(x - 1.5, 21))
            if happy:
                eye.quadTo(x, 18, x + 1.5, 21)
            elif self.mood == "cozy_tired":
                eye.quadTo(x, 23, x + 1.5, 21)
            else:
                eye = QPainterPath(QPointF(x, 19.8))
                eye.lineTo(x, 21.6)
            p.drawPath(eye)
        p.drawLine(QPointF(19, 23), QPointF(21, 23))
        p.end()


class _RadarScroll(OverlayScrollArea):
    """Fit whole deadline rows in the space above the current suggestion."""

    ROW = 32

    def resizeEvent(self, event):
        remainder = self.height() % self.ROW if self.height() >= self.ROW else 0
        if self.viewportMargins().bottom() != remainder:
            self.setViewportMargins(0, 0, 0, remainder)
        super().resizeEvent(event)


class _Deadline(QPushButton):
    def __init__(self, task, due, lang, parent):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(_RadarScroll.ROW)
        self.setStyleSheet("""
            QPushButton {border:none; border-radius:10px; padding:0; background:transparent;}
            QPushButton:hover {background:rgba(255,255,255,175);}
            QPushButton:pressed {background:#EEE0D2;}
            QPushButton:focus {border:1px solid #B76B41;}
        """)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 2, 4, 2)
        row.setSpacing(8)
        dot = QFrame()
        dot.setFixedSize(6, 6)
        dot.setStyleSheet(f"border-radius:3px; background:{CALENDARS[category(task)][2]};")
        row.addWidget(dot)
        title = ElidedLabel(task["title"], "Body")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setStyleSheet("font-weight:500; font-size:13px;")
        row.addWidget(title, 1)
        self._detail = QLabel()
        self._detail.setObjectName("Subtle")
        self._detail.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        row.addWidget(self._detail)
        for w in self.findChildren(QWidget):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._due, self._lang, self._title = due, lang, task["title"]
        self.refresh_time(now_local())

    def refresh_time(self, now):
        lang, due = self._lang, self._due
        remaining, urgency = format_countdown(due, lang, now)
        delta = (due.date() - now.date()).days
        day = {
            -1: pick(lang, "昨天", "Yesterday"),
            0: pick(lang, "今天", "Today"),
            1: pick(lang, "明天", "Tomorrow"),
        }.get(delta, due.strftime("%m/%d"))
        when = f"{day} {due:%H:%M}"
        label = when if urgency == "normal" else f"{when}  ·  {remaining}"
        if self._detail.text() != when:
            self._detail.setText(when)
            color = COLORS["brand_text"] if delta <= 0 else COLORS["subtle"]
            self._detail.setStyleSheet(f"color:{color}; font-family:{MONO_STACK}; font-size:12px;")
        self.setAccessibleName(f"{self._title} {label}")
        self.setToolTip(self.accessibleName())


class OverviewPane(QFrame):
    open_task = Signal(str)
    new_task = Signal()
    select_avatar = Signal(str)
    connect_agent = Signal()
    pat = Signal()
    toggle_focus = Signal()
    reset_focus = Signal()
    focus_overview = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("OverviewPane")
        self.setStyleSheet(
            f"QFrame#OverviewPane {{background:{COLORS['sidebar']};border-right:1px solid {COLORS['hairline']};}}"
        )
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._lang = "zh"
        self._busy = False
        self._running = False
        self._tasks = []
        self._pet = {}
        self._unlocked = []
        self._profile_key = None
        self._planner = None
        frame = self._root = QVBoxLayout(self)
        frame.setContentsMargins(14, 52, 14, 10)
        frame.setSpacing(6)
        self.scroll = OverlayScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sections = QWidget()
        sections.setObjectName("ScrollContent")
        self.scroll.setWidget(sections)
        frame.addWidget(self.scroll, 1)
        root = self._sections = QVBoxLayout(sections)
        root.setContentsMargins(0, 1, 0, 0)
        root.setSpacing(6)
        self.month_slot = QVBoxLayout()
        self._month_group = QVBoxLayout()
        self._month_group.setSpacing(8)
        self._month_group.addLayout(self.month_slot)
        self._month_group.addWidget(make_divider())
        root.addLayout(self._month_group)
        self.tools_slot = QVBoxLayout()
        root.addLayout(self.tools_slot)
        root.addWidget(make_divider())
        row = QHBoxLayout()
        row.setSpacing(7)
        self.radar_title = make_label("", "H3")
        self.radar_title.setStyleSheet("font-weight:500; font-size:13px;")
        self.count = make_label("0", "Subtle")
        self.count.setStyleSheet("font-size:13px;font-weight:500;color:#706862;")
        row.addWidget(self.radar_title)
        row.addWidget(self.count)
        row.addStretch(1)
        self.add = tool_button("plus", "", self, 17)
        self.add.setFixedSize(26, 26)
        self.add.clicked.connect(self.new_task)
        row.addWidget(self.add)
        root.addLayout(row)
        self.radar = _RadarScroll(self)
        self.radar.setWidgetResizable(True)
        self.radar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.radar.setFrameShape(QFrame.Shape.NoFrame)
        self.radar.setMinimumHeight(52)
        self.radar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        body = QWidget()
        body.setObjectName("ScrollContent")
        self._list = QVBoxLayout(body)
        self._list.setContentsMargins(0, 0, 4, 0)
        self._list.setSpacing(0)
        self._countdown = QTimer(self)
        self._countdown.timeout.connect(self._refresh_deadlines)
        self._countdown.start(60_000)
        self.radar.setWidget(body)
        root.addWidget(self.radar, 1)
        self.advice_slot = QVBoxLayout()
        root.addLayout(self.advice_slot)
        root.addWidget(make_divider())
        profile = QHBoxLayout()
        profile.setSpacing(8)
        self.cat = _DeskCat(self)
        self.cat.clicked.connect(self.pat)
        self.character = MotePetWidget("compact", self)
        self.character.clicked.connect(self.pat)
        profile.addWidget(self.cat)
        profile.addWidget(self.character)
        about = QVBoxLayout()
        about.setSpacing(0)
        self.name = ElidedLabel("Mote", "H3")
        self.name.setStyleSheet("font-size:13px; font-weight:600;")
        self.mood = ElidedLabel("", "Subtle")
        self.stats = ElidedLabel("", "Subtle")
        identity = QHBoxLayout()
        identity.setSpacing(8)
        identity.addWidget(self.name, 1)
        identity.addWidget(self.mood, 2)
        about.addLayout(identity)
        about.addWidget(self.stats)
        profile.addLayout(about, 1)
        root.addLayout(profile)

        row = self._avatar_row = QGridLayout()
        row.setSpacing(4)
        self.avatar_title = make_label("", "Subtle")
        row.addWidget(self.avatar_title, 0, 0)
        self.manage = tool_button("plus", "", self, 17)
        self.manage.setFixedSize(26, 26)
        self.manage.clicked.connect(self.connect_agent)
        row.addWidget(self.manage, 0, 2)
        row.setColumnStretch(1, 1)
        root.addLayout(row)
        self.avatars = QWidget(self)
        self.avatars.setObjectName("Transparent")
        self._grid = QGridLayout(self.avatars)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(4)
        self._grid.setVerticalSpacing(5)
        row.addWidget(self.avatars, 0, 1)
        frame.addWidget(make_divider())
        focus = QHBoxLayout()
        focus.setSpacing(6)
        self.timer_title = make_label("", "H3")
        self.clock = QPushButton("45:00")
        self.clock.setStyleSheet(
            f"QPushButton {{font-family: {MONO_STACK};}}"
            + """
            QPushButton {color:#322F2B; background:transparent; border:none; padding:0;
                font-size:19px; font-weight:600; text-align:left;}
            QPushButton:hover, QPushButton:focus {color:#98493A;}
        """
        )
        self.clock.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clock.clicked.connect(self.focus_overview)
        self.play = tool_button("play", "", self, 17)
        self.play.setFixedSize(32, 32)
        self.play.setStyleSheet("""
            QPushButton#Flat {border-radius:8px; background:#EDE3DB; border:1px solid transparent;}
            QPushButton#Flat:hover {background:#E7DAD0;} QPushButton#Flat:focus {border-color:#994737;}
        """)
        self.play.clicked.connect(self.toggle_focus)
        self.reset = tool_button("refresh", "", self, 16)
        self.reset.setFixedSize(28, 28)
        self.reset.clicked.connect(self.reset_focus)
        focus.addWidget(self.timer_title)
        focus.addWidget(self.clock)
        focus.addStretch(1)
        focus.addWidget(self.reset)
        focus.addWidget(self.play)
        frame.addLayout(focus)
        self.set_language("zh")

    def set_language(self, lang):
        self._lang = lang
        self.avatar_title.setText(pick(lang, "已解锁形象", "Unlocked avatars"))
        self.radar_title.setText(pick(lang, "DDL 雷达", "Deadlines"))
        self.timer_title.setText(pick(lang, "专注", "Focus"))
        for btn, zh, en in (
            (self.add, "新建任务", "New task"),
            (self.manage, "管理助手和形象", "Manage assistants and avatars"),
            (self.reset, "重置计时", "Reset timer"),
            (self.clock, "打开今日概览", "Open overview"),
            (self.cat, "摸摸 Mote", "Pat Mote"),
            (self.character, "摸摸伙伴", "Pat companion"),
        ):
            btn.setToolTip(pick(lang, zh, en))
            btn.setAccessibleName(btn.toolTip())
        self.set_pet(self._pet, self._unlocked)
        self.set_tasks(self._tasks)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_profile()

    def set_planner(self, planner):
        if self._planner is planner:
            return
        if self._planner:
            self._planner.dock(None)
        self._planner = planner
        if planner:
            planner.dock(self)
            self._layout_profile()

    def _layout_profile(self):
        small = self.width() < 255
        short = self.height() < (880 if small or self._lang == "en" else 820)
        pad = 8 if small else 16
        self._root.setContentsMargins(pad, 64 if short else 68, pad, 8 if short else 12)
        self._root.setSpacing(4 if short else 8)
        self._sections.setSpacing(2 if small and short else 4 if short else 8)
        size = 36 if small or short else 40
        self.cat.setFixedSize(size, size)
        self.character.setFixedSize(size, size)
        self.timer_title.setVisible(not (small and self._lang == "en"))
        if self._planner:
            self._planner.arrange_tools(self.width() - 2 * pad - 1)
            self._planner.picker.setFixedHeight(181 if short else 193 if self.height() < 900 else 210)
        self._render_avatars()
        # Keep the filters and deadlines first if the profile would be cut
        # in half. Measure the actual controls, including translated labels.
        available = (
            self.height() - self._root.minimumSize().height() + self._root.itemAt(0).minimumSize().height()
        )
        needed = self._sections.minimumSize().height() + 2 * _RadarScroll.ROW - self.radar.minimumHeight()
        at_top = self._sections.itemAt(0).layout() is self._month_group
        if at_top != (needed <= available):
            self._sections.removeItem(self._month_group)
            self._sections.insertLayout(-1 if at_top else 0, self._month_group)

    def set_pet(self, pet, unlocked):
        self._pet = pet or {}
        self._unlocked = list(unlocked or [])
        aid, _ = active_avatar()
        connected = aid != "none" and active_ui_mode() == "companion"
        self.character.setVisible(connected)
        self.cat.setVisible(not connected)
        mood = self._pet.get("mood") or "calm"
        self.cat.mood = mood
        self.cat.update()
        self.character.set_mood(mood)
        self.name.set_full_text(avatar_display_name(aid, self._lang) if connected else "Mote")
        self.name.setMaximumWidth(
            max(48, self.name.fontMetrics().horizontalAdvance(self.name.full_text()) + 8)
        )
        zh, en = MOOD_LABELS.get(mood, ("平静", "Calm"))
        self.mood.set_full_text(f"Lv. {self._pet.get('level', 1)}   ·   {pick(self._lang, zh, en)}")
        stats = self._pet.get("stats") or {}
        done = stats.get("completed_today", 0)
        todo = stats.get("total_open", 0)
        self.stats.set_full_text(
            pick(self._lang, f"待办 {todo}   ·   已完成 {done}", f"{todo} open   ·   {done} done")
        )
        self._layout_profile()

    def _render_avatars(self):
        side = self._root.contentsMargins().left()
        size = 28 if self.width() < 295 else 30
        available = self.width() - side * 2 - 2
        label_width = self.avatar_title.sizeHint().width()
        space = available - label_width - 36
        inline = space >= (
            min(4, len(self._unlocked)) * (size + 4) - 4
            if self._unlocked
            else (130 if self._lang == "en" else 102)
        )
        per_row = max(1, min(7, ((space if inline else available) + 4) // (size + 4)))
        active = active_avatar()[0]
        key = (tuple(self._unlocked), active, active_ui_mode(), self._lang, per_row, size, inline)
        if self._profile_key == key:
            return
        self._profile_key = key
        self._avatar_row.removeWidget(self.avatars)
        if inline:
            self._avatar_row.addWidget(self.avatars, 0, 1)
        else:
            self._avatar_row.addWidget(self.avatars, 1, 0, 1, 3)
        clear_layout(self._grid)
        visible = [a for a in AVATAR_CATALOG if a["id"] in self._unlocked]
        if not visible:
            btn = QPushButton(pick(self._lang, "连接助手解锁形象", "Connect an assistant"))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.setStyleSheet("""
                QPushButton { background:transparent; color:#8E4236; border-radius:6px;
                              border:none; padding:0 4px; font-size:12px; }
                QPushButton:hover, QPushButton:focus {background:#EAE6E0;}
            """)
            btn.clicked.connect(self.connect_agent)
            self._grid.addWidget(btn, 0, 0, 1, per_row)
        for i, meta in enumerate(visible):
            aid = meta["id"]
            btn = QPushButton(self.avatars)
            btn.setFixedSize(size, size)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setCheckable(True)
            btn.setChecked(active == aid)
            btn.setToolTip(avatar_display_name(aid, self._lang))
            btn.setAccessibleName(btn.toolTip())
            btn.setStyleSheet(f"""
                QPushButton {{padding:0; border:1px solid transparent; border-radius:{size // 2}px; background:transparent;}}
                QPushButton:checked {{border:1px solid #AC6554; background:#FFFCF9;}}
                QPushButton:hover, QPushButton:focus {{border-color:#9C5546;}}
            """)
            if active_ui_mode() == "companion":
                portrait = MoteOrbAvatar(size - 6, "calm", avatar_id=aid, parent=btn, force_companion=True)
                portrait.move(3, 3)
                portrait.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            else:
                btn.setIcon(vendor_icon(aid, 16))
                btn.setIconSize(QSize(16, 16))
            btn.clicked.connect(lambda _, a=aid, b=btn: self._choose(b, a))
            self._grid.addWidget(btn, i // per_row, i % per_row, Qt.AlignmentFlag.AlignLeft)
        for i in range(7):
            self._grid.setColumnStretch(i, 1 if i < per_row else 0)
        self.avatars.setEnabled(not self._busy)

    def _choose(self, btn, aid):
        btn.setChecked(active_avatar()[0] == aid)
        self.select_avatar.emit(aid)

    def _refresh_deadlines(self):
        now = now_local()
        for i in range(self._list.count()):
            row = self._list.itemAt(i).widget()
            if isinstance(row, _Deadline):
                row.refresh_time(now)

    def set_tasks(self, tasks):
        self._tasks = list(tasks)
        entries = []
        for task in tasks:
            due = parse_iso(task.get("deadline"))
            if due and task.get("status") in ("todo", "in_progress"):
                entries.append((due, task))
        entries.sort(key=lambda pair: (pair[0], pair[1].get("priority") or "P2"))
        self.count.setText(str(len(entries)))
        self.radar.setMinimumHeight(max(1, min(2, len(entries))) * _RadarScroll.ROW)
        clear_layout(self._list)
        for due, task in entries:
            button = _Deadline(task, due, self._lang, self.radar.widget())
            button.clicked.connect(lambda _, key=task["id"]: self.open_task.emit(key))
            self._list.addWidget(button)
        if not entries:
            empty = make_label(
                pick(self._lang, "暂无即将截止的任务", "No upcoming deadlines"), "Muted", wrap=True
            )
            empty.setContentsMargins(0, 5, 0, 0)
            self._list.addWidget(empty)
        self._list.addStretch(1)

    def set_busy(self, busy):
        self._busy = busy
        for widget in (self.add, self.avatars, self.manage, self.clock, self.reset):
            widget.setEnabled(not busy)
        self.play.setEnabled(self._running or not busy)

    def set_timer(self, text, running, label):
        self.clock.setText(text)
        self._running = running
        self.play.setIcon(make_icon("pause" if running else "play", "#8F4625", 17))
        self.play.setToolTip(label)
        self.play.setAccessibleName(label)
        self.play.setEnabled(running or not self._busy)
