"""Calendar views for the native planner. All geometry is in logical points."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .animations import play_slide_transition
from .glass import OverlayScrollArea, tool_button
from .theme import (
    COLORS,
    blend,
    icon_pixmap,
    local_tz,
    now_local,
    parse_iso,
    pick,
    reduced_motion,
    to_iso,
    ui_font,
)

# Category colors have stable meanings across the sidebar and all zoom levels.
# Foreground text is kept darker than the calendar key on the translucent fill.
CALENDARS = {
    "study": ("学习", "Study", "#587583", "#29434E", "#E9EFF0"),
    "project": ("项目", "Projects", "#A65B48", "#603830", "#F6EAE4"),
    "life": ("生活", "Personal", "#708060", "#3B5137", "#EDF0E8"),
    "exam": ("考试", "Exams", "#957039", "#5C431E", "#F6F0E2"),
    "other": ("其他", "Other", "#7D6B7B", "#524250", "#F0EBEF"),
}
DAYS = ("一", "二", "三", "四", "五", "六", "日")
GUTTER = 60
HOUR = 64
HEAD = 60
ROW = 19
LINE = "#EDEBE8"
WEEKEND = "#FAF9F7"
TODAY = COLORS["today"]
CENTER = Qt.AlignmentFlag.AlignCenter
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def category(task):
    key = task.get("category") or "study"
    return key if key in CALENDARS else "other"


def task_day(task, today):
    dt = parse_iso(task.get("scheduled_start")) or parse_iso(task.get("deadline"))
    return dt.date() if dt else today


def week_dates(day, monday=False):
    start = day - timedelta(days=(day.weekday() + (0 if monday else 1)) % 7)
    return [start + timedelta(days=i) for i in range(7)]


def shift_month(day, count):
    year, month = divmod(day.year * 12 + day.month - 1 + count, 12)
    if not 1 < year < 9999:
        return day
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def month_dates(day, monday=False):
    first = week_dates(day.replace(day=1), monday)[0]
    return [first + timedelta(days=i) for i in range(42)]


def _day_text(day, lang):
    return calendar.day_abbr[day.weekday()] if lang == "en" else "周" + DAYS[day.weekday()]


def _month_text(day, lang):
    return f"{calendar.month_name[day.month]} {day.year}" if lang == "en" else f"{day.year}年{day.month}月"


def _fill(p, rect, color, radius):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(rect), radius, radius)


def _disc(p, center, radius, color):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(center), radius, radius)


def _text(p, rect, text, color, align=CENTER):
    p.setPen(QColor(color))
    p.drawText(QRectF(rect), align, text)


class MonthPicker(QWidget):
    """The sidebar date picker is also used for each of the twelve year tiles."""

    picked = Signal(object)
    opened = Signal(object)

    def __init__(self, parent=None, *, tile=False, inline=False):
        super().__init__(parent)
        self.tile = tile
        self.inline = inline
        self._heading = 0 if inline else 30
        self.month = self.selected = now_local().date()
        self.monday = False
        self.lang = "zh"
        self.hover = None
        self.marked = set()
        self._cursor = self.selected
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(142, 116 if inline else (158 if tile else 181))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        if not (tile or inline):
            self.prev = tool_button("chevron_left", "上月", self, 16)
            self.next = tool_button("chevron_right", "下月", self, 16)
            for b, n in ((self.prev, -1), (self.next, 1)):
                b.setFixedSize(24, 24)
                b.clicked.connect(lambda _=False, d=n: self.browse(d))

    def browse(self, delta):
        self.month = shift_month(self.month, delta)
        self._cursor = self.month
        self._sync()

    def set_month(self, month, selected, lang, monday, marked):
        self.month, self.selected, self.lang, self.monday = month, selected, lang, monday
        self.marked = marked
        self._cursor = selected if selected.month == month.month else month
        self._sync()

    def _sync(self):
        self.setAccessibleName(_month_text(self.month, self.lang))
        if not (self.tile or self.inline):
            for b, zh, en in ((self.prev, "上月", "Previous month"), (self.next, "下月", "Next month")):
                b.setToolTip(pick(self.lang, zh, en))
                b.setAccessibleName(b.toolTip())
        self.update()

    def resizeEvent(self, event):
        if not (self.tile or self.inline):
            self.prev.move(0, 3)
            self.next.move(self.width() - 24, 3)

    def cell_rect(self, index):
        w, h = self.width() / 7, (self.height() - self._heading) / 7
        row, col = divmod(index, 7)
        return QRectF(w * col, self._heading + (row + 1) * h, w, h)

    def _at(self, pt):
        row = int((pt.y() - self._heading) // ((self.height() - self._heading) / 7)) - 1
        col = int(pt.x() * 7 // self.width())
        if not (0 <= row < 6 and 0 <= col < 7):
            return None
        day = month_dates(self.month, self.monday)[row * 7 + col]
        return None if self.tile and day.month != self.month.month else day

    def mouseMoveEvent(self, event):
        self.hover = self._at(event.position())
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if self.hover or event.position().y() < self._heading
            else Qt.CursorShape.ArrowCursor
        )
        self.update()

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pt = event.position()
        if pt.y() < self._heading:
            self.opened.emit(self.month)
        elif day := self._at(pt):
            self.picked.emit(day)

    def keyPressEvent(self, event):
        offsets = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -7, Qt.Key.Key_Down: 7}
        if event.key() in offsets:
            target = self._cursor + timedelta(days=offsets[event.key()])
            if 1 < target.year < 9999 and (not self.tile or target.month == self.month.month):
                self._cursor = target
                self.month = target
                self._sync()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.picked.emit(self._cursor)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        today = now_local().date()
        en = self.lang == "en"
        p.setFont(ui_font(17 if self.tile else 14, 600, tabular=True))
        if self.tile:
            label = calendar.month_name[self.month.month] if en else f"{self.month.month}月"
            _text(p, QRectF(6, 0, self.width() - 12, 28), label, COLORS["brand_text"], LEFT)
        elif not self.inline:
            _text(p, QRectF(22, 0, self.width() - 44, 30), _month_text(self.month, self.lang), COLORS["ink"])
        days = month_dates(self.month, self.monday)
        p.setFont(ui_font(11, 500))
        for i, day in enumerate(days[:7]):
            cell = self.cell_rect(i - 7)
            _text(
                p, cell, calendar.day_abbr[day.weekday()][0] if en else DAYS[day.weekday()], COLORS["subtle"]
            )
        p.setFont(ui_font(13 if self.height() > 190 else 12, 400, tabular=True))
        for i, day in enumerate(days):
            other = self.month.month != day.month
            if other and self.tile:
                continue
            cell = self.cell_rect(i)
            r = min(cell.height() / 2 - 0.5, 10.0)
            c = cell.center()
            color = "#928F89" if other else (COLORS["muted"] if day.weekday() > 4 else COLORS["ink"])
            if day == today:
                _disc(p, c, r, TODAY)
                color = "#FFFFFF"
            elif day == self.selected or day == self.hover:
                _disc(p, c, r, "#DCDCE0" if day == self.selected else "#E6E6EA")
            if self.hasFocus() and self._cursor == day:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(COLORS["brand"]), 1.4))
                p.drawEllipse(c, r, r)
            _text(p, cell, str(day.day), color)
            if not self.inline and day in self.marked and day != today and not other:
                _disc(p, QPointF(c.x(), c.y() + r - 1), 1.25, COLORS["subtle"])
        p.end()


@dataclass
class Slot:
    task: dict
    day: date
    start: int
    end: int
    lane: int = 0
    count: int = 1


def day_slots(tasks, days, hour_height=HOUR):
    """Clip midnight crossings and pack only intersecting groups side by side."""
    result = {day: [] for day in days}
    for task in tasks:
        start = parse_iso(task.get("scheduled_start"))
        if not start:
            continue
        end = parse_iso(task.get("scheduled_end")) or start + timedelta(
            minutes=int(task.get("estimated_minutes") or 45)
        )
        if end <= start or start.date() > days[-1] or end.date() < days[0]:
            continue
        for day in days:
            if start.date() <= day <= end.date():
                midnight = datetime.combine(day, time(), tzinfo=local_tz())
                a = max(0, int((start - midnight).total_seconds() // 60))
                b = min(1440, int((end - midnight).total_seconds() // 60))
                if a < b:
                    result[day].append(Slot(task, day, a, b))
    for slots in result.values():
        slots.sort(key=lambda s: (s.start, -s.end, s.task["id"]))
        ends, group = [], []
        for s in slots:
            # Very short tasks still have a 20 px hit target, shifted
            # upward at the bottom of the day. Pack using the same bounds.
            visible_start = min(s.start, 1440 - 20 * 60 / hour_height)
            if ends and max(ends) <= visible_start:
                for item in group:
                    item.count = len(ends)
                ends, group = [], []
            s.lane = next((i for i, t in enumerate(ends) if t <= visible_start), len(ends))
            if s.lane == len(ends):
                ends.append(0)
            ends[s.lane] = max(s.end, visible_start + 20 * 60 / hour_height)
            group.append(s)
        for item in group:
            item.count = len(ends)
    return result


def clock(minute):
    return f"{minute // 60:02d}:{minute % 60:02d}"


def draw_event(p, rect, task, subtitle="", *, hover=False, selected=False, compact=False):
    _, _, accent, ink, fill = CALENDARS[category(task)]
    done = task.get("status") == "done"
    if done:
        fill, ink, accent = "#EFEFF1", "#66666C", "#93939A"
    if selected:
        fill = blend(fill, accent, 0.28)
    elif hover:
        fill = blend(fill, accent, 0.12)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setClipRect(rect)
    _fill(p, rect, fill, 5)
    narrow = rect.width() < 48
    edge = 1.6 if narrow else 2.2
    _fill(p, QRectF(rect.x() + 1, rect.y() + 2, edge, max(1, rect.height() - 4)), accent, 1)
    if selected:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(accent), 1.4))
        p.drawRoundedRect(QRectF(rect).adjusted(0.8, 0.8, -0.8, -0.8), 5, 5)
    left = rect.x() + (6 if narrow else 9)
    width = rect.width() - (8 if narrow else 13)
    if task.get("locked") and width > 48:
        p.drawPixmap(QPointF(rect.right() - 16, rect.top() + 3), icon_pixmap("lock", ink, 13))
        width -= 14
    size = 11 if narrow else (12 if compact or rect.width() < 81 else 13)
    font = ui_font(size, 600)
    font.setStrikeOut(done)
    p.setFont(font)
    has_detail = subtitle and rect.height() >= (43 if rect.width() < 104 else 37) and not compact
    title = str(task.get("title") or "")
    text = QFontMetrics(font).elidedText(title, Qt.TextElideMode.ElideRight, max(1, int(width)))
    if narrow and text in ("", "…") and width >= size:
        text = title[:1]
    y = (
        rect.y() + (4 if rect.height() >= 46 else 2)
        if has_detail
        else rect.y() + min(3, max(0, (rect.height() - 23) / 2))
    )
    _text(p, QRectF(left, y, width, 17 if has_detail else min(23, rect.height())), text, ink, LEFT)
    if has_detail and width > 36:
        p.setFont(ui_font(11 if width < 104 else 12, 400, tabular=True))
        space = rect.width() - 12
        text = subtitle if p.fontMetrics().horizontalAdvance(subtitle) <= space else subtitle.split("–")[0]
        _text(p, QRectF(left, y + 18, space, 16), text, ink, LEFT)
    p.restore()


class EventButton(QAbstractButton):
    """A real Qt button for each visible event, including keyboard activation."""

    def __init__(self, owner, task, slot=None, compact=False):
        super().__init__(owner)
        self.owner = owner
        self.compact = compact
        self._press = None
        self._resize = False
        self._dragged = False
        self._double = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bind(task, slot)
        self.clicked.connect(self.inspect)
        self.show()

    def bind(self, task, slot):
        self.task, self.slot = task, slot
        self.detail = f"{clock(slot.start)}–{clock(slot.end)}" if slot else ""
        self.setAccessibleName((task["title"] + " " + self.detail).strip())
        self.setToolTip(self.accessibleName() + ("\n" + task["notes"][:150] if task.get("notes") else ""))
        self.update()

    def inspect(self):
        if not self._double:
            self.owner.view.inspect.emit(self.task, self)
        self._double = False

    def _can_move(self):
        if self.task.get("locked") or self.task.get("status") == "done":
            return False
        # A dateless entry in the month view has no date to move.
        return self.owner is not self.owner.view.month or bool(
            self.task.get("scheduled_start") or self.task.get("deadline")
        )

    def _can_resize(self, pt):
        return (
            self.slot is not None
            and self._can_move()
            and self.slot.end < 1440
            and pt.y() >= self.height() - 5
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._resize = self._can_resize(event.position())
            self._dragged = self._double = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is not None and self._can_move():
            if not self._dragged and (event.globalPosition().toPoint() - self._press).manhattanLength() >= 6:
                self._dragged = True
                self._target = self.owner
                if self.slot:
                    self.owner.begin_drag(self.slot, self._press, self._resize)
                elif self.owner is self.owner.view.head:
                    self._target = self.owner.view.timeline
                    self._target.begin_unscheduled(self.task, self._press)
                else:
                    self.owner.begin_drag(self, self._press)
            if self._dragged:
                self._target.drag(event.globalPosition().toPoint())
                return
        self.setCursor(
            Qt.CursorShape.SizeVerCursor
            if self._can_resize(event.position())
            else Qt.CursorShape.PointingHandCursor
        )
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._press = None
        if self._dragged:
            self._dragged = False
            self.setDown(False)
            self._target.drop(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._double = True
            self._press = None
            self.owner.view.edit.emit(self.task)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._press = None
            self._dragged = False
            self.setDown(False)
            self.owner.view.cancel()
            self.owner.view.inspection_closed.emit()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.inspect()
        elif event.key() == Qt.Key.Key_Delete:
            self.owner.view.remove.emit(self.task)
        elif event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.owner.view.focus_adjacent(self, event.key())
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        self.owner.view.menu.emit(self.task, event.globalPos())

    def paintEvent(self, event):
        p = QPainter(self)
        draw_event(
            p,
            QRectF(self.rect()),
            self.task,
            self.detail,
            hover=self.underMouse(),
            selected=self.hasFocus() or self.isDown() or self.task["id"] == self.owner.view.inspected,
            compact=self.compact,
        )
        p.end()


class WeekHeader(QWidget):
    """Column headings and the floating, unscheduled task shelf."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self._buttons = []
        self._hover = -1
        self.setMouseTracking(True)
        self.setFixedHeight(HEAD + ROW + 5)

    def refresh(self):
        for b, _, _ in self._buttons:
            b.hide()
            b.deleteLater()
        self._buttons.clear()
        today = now_local().date()
        view = self.view
        items = {d: [] for d in view.days}
        for task in view.tasks:
            if not task.get("scheduled_start"):
                d = task_day(task, today)
                if d in items:
                    items[d].append(task)
        max_rows = 3
        for i, day in enumerate(view.days):
            for j, task in enumerate(items[day][:max_rows]):
                if j == max_rows - 1 and len(items[day]) > max_rows:
                    count = len(items[day]) - j
                    b = QPushButton(pick(view.lang, f"另有 {count} 项", f"{count} more"), self)
                    b.setObjectName("Flat")
                    b.clicked.connect(lambda checked=False, d=day: view.drill.emit(d, "agenda"))
                    b.show()
                else:
                    b = EventButton(self, task, compact=True)
                self._buttons.append((b, i, j))
        rows = min(max_rows, max(1, max(map(len, items.values()), default=0)))
        self.setFixedHeight(HEAD + rows * ROW + 4)
        self.reflow()
        self.update()

    def reflow(self):
        for b, i, row in self._buttons:
            x1, x2 = self.view.bounds(i)
            b.setGeometry(x1 + 2, HEAD + 2 + row * ROW, max(1, x2 - x1 - 4), ROW - 2)

    def _index(self, x):
        return next(
            (i for i in range(len(self.view.days)) if self.view.bounds(i)[0] <= x < self.view.bounds(i)[1]),
            -1,
        )

    def mouseMoveEvent(self, event):
        i = self._index(event.position().x())
        self._hover = i if event.position().y() < HEAD else -1
        self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
        self.update()

    def leaveEvent(self, event):
        self._hover = -1
        self.update()

    def mouseReleaseEvent(self, event):
        i = self._index(event.position().x())
        if i < 0 or event.button() != Qt.MouseButton.LeftButton:
            return
        d = self.view.days[i]
        if event.position().y() < HEAD:
            self.view.select.emit(d)
        else:
            self.view.create.emit(d, -1, 45)

    def mouseDoubleClickEvent(self, event):
        i = self._index(event.position().x())
        if i >= 0 and event.position().y() < HEAD:
            self.view.drill.emit(self.view.days[i], "day")

    def paintEvent(self, event):
        p = QPainter(self)
        v, today = self.view, now_local().date()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(0, HEAD, self.width(), 1, QColor(LINE))
        p.fillRect(0, self.height() - 1, self.width(), 1, QColor(COLORS["line"]))
        p.setFont(ui_font(11, 500))
        _text(
            p, QRectF(1, HEAD + 1, v.gutter - 6, ROW), pick(v.lang, "待定", "To-do"), COLORS["muted"], RIGHT
        )
        for i, d in enumerate(v.days):
            x1, x2 = v.bounds(i)
            p.fillRect(x1, HEAD, 1, self.height() - HEAD - 1, QColor(LINE))
            if v.mode == "day":
                p.setFont(ui_font(17))
                _text(
                    p,
                    QRectF(16, 0, self.width() - 32, HEAD),
                    calendar.day_name[d.weekday()] if v.lang == "en" else "星期" + DAYS[d.weekday()],
                    COLORS["ink"],
                    LEFT,
                )
                continue
            w = x2 - x1
            p.setFont(ui_font(12, 500, tabular=True))
            label_color = COLORS["brand_text"] if d == today else COLORS["subtle"]
            _text(p, QRectF(x1, 4, w, 19), _day_text(d, v.lang), label_color)
            center = QPointF((x1 + x2) / 2, 39)
            col = COLORS["muted"] if d.weekday() > 4 else COLORS["ink"]
            if d == today or d == v.selected or self._hover == i:
                if d == today:
                    _disc(p, center, 15, TODAY)
                    col = COLORS["surface"]
                else:
                    _disc(p, center, 15, COLORS["brand_tint"] if d == v.selected else COLORS["soft"])
            p.setFont(ui_font(19, 600 if d == today else 500, tabular=True))
            _text(p, QRectF(x1, 23, w, 30), str(d.day), col)
        p.end()


class _TimelineOverlay(QWidget):
    """Paint the time marker and drag preview above events, without hiding their buttons."""

    def __init__(self, timeline):
        super().__init__(timeline)
        self.timeline = timeline
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def paintEvent(self, event):
        t = self.timeline
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = now_local()
        if now.date() in t.view.days:
            x, end = t.view.bounds(t.view.days.index(now.date()))
            y = (now.hour * 60 + now.minute) * t.hour / 60
            p.fillRect(
                QRectF(t.view.gutter - 8, y - 0.5, t.width() - t.view.gutter + 8, 1), QColor(169, 74, 57, 56)
            )
            p.fillRect(QRectF(x, y - 0.75, end - x, 1.5), QColor(TODAY))
            _disc(p, QPointF(x, y), 4.5, "white")
            _disc(p, QPointF(x, y), 3.25, TODAY)
            top = min(max(0, y - 8), t.height() - 16)
            badge = QRectF(10, top, t.view.gutter - 14, 16)
            _fill(p, badge, TODAY, 4)
            p.setFont(ui_font(11, 600, tabular=True))
            _text(p, badge, now.strftime("%H:%M"), "white")
        if t.preview:
            d, a, b = t.preview
            x, end = t.view.bounds(t.view.days.index(d))
            y = max(0, a * t.hour / 60)
            h = (min(1440, b) - max(0, a)) * t.hour / 60
            r = QRectF(x + 2, y, end - x - 4, max(20, h))
            p.setOpacity(0.93)
            # Show the destination time during every drag, even at the
            # smallest zoom level. Taller previews also keep the title.
            interval = clock(a % 1440) + "–" + clock(b % 1440)
            task = t._moving.task if t._moving else {}
            if not task or r.height() < 43:
                task = {**task, "title": interval}
                interval = ""
            draw_event(p, r, task, interval, selected=True)
        p.end()


class Timeline(QWidget):
    """A time-proportional, 15-minute snapping surface. No data changes until release."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.hour = HOUR
        self.setFixedHeight(24 * self.hour)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.buttons = []
        self.overlay = _TimelineOverlay(self)
        self.preview = self._origin = self._moving = None
        self._resize = False
        self._hover = None
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(32)
        self._scroll_timer.timeout.connect(self._autoscroll)

    def refresh(self):
        self.cancel()
        # A task crossing midnight has one button per day. Reuse those
        # buttons on sync and zoom to keep keyboard focus and tab order.
        previous = {(b.task["id"], b.slot.day): b for b in self.buttons}
        self.buttons = []
        for slots in day_slots(self.view.tasks, self.view.days, self.hour).values():
            for slot in slots:
                button = previous.pop((slot.task["id"], slot.day), None)
                if button is None:
                    button = EventButton(self, slot.task, slot)
                else:
                    button.bind(slot.task, slot)
                self.buttons.append(button)
        for button in previous.values():
            button.hide()
            button.deleteLater()
        self.reflow()
        self.overlay.raise_()
        self.update()

    def reflow(self):
        if self.view.mode not in ("day", "week"):
            return
        self.overlay.setGeometry(self.rect())
        for b in self.buttons:
            slot = b.slot
            # A stacked view can be resized between changing dates and
            # binding its new data. These old widgets will be retired.
            if slot.day not in self.view.days:
                continue
            x1, x2 = self.view.bounds(self.view.days.index(slot.day))
            w = (x2 - x1 - 2) / slot.count
            start = min(self.height() - 20, round(slot.start * self.hour / 60))
            end = round(slot.end * self.hour / 60)
            b.setGeometry(
                round(x1 + 2 + w * slot.lane), start + 1, max(1, int(w) - 2), max(19, end - start - 2)
            )

    def resizeEvent(self, event):
        self.reflow()
        self.view.head.reflow()
        self.view.head.update()

    def paintEvent(self, event):
        p = QPainter(self)
        v = self.view
        p.fillRect(event.rect(), Qt.GlobalColor.white)
        for i, d in enumerate(v.days):
            x1, x2 = v.bounds(i)
            if d.weekday() >= 5:
                p.fillRect(x1, 0, x2 - x1, self.height(), QColor(WEEKEND))
            elif d == v.selected and d != now_local().date() and len(v.days) > 1:
                p.fillRect(x1, 0, x2 - x1, self.height(), QColor("#FCF8F4"))
            p.fillRect(x1, 0, 1, self.height(), QColor(LINE))
        p.setFont(ui_font(12, 500, tabular=True))
        now = now_local()
        for hour in range(1, 24):
            y = hour * self.hour
            if not event.rect().adjusted(0, -12, 0, 12).contains(event.rect().center().x(), y):
                continue
            p.fillRect(v.gutter - 4, y, self.width() - v.gutter + 4, 1, QColor(LINE))
            if now.date() in v.days and abs(y - (now.hour + now.minute / 60) * self.hour) < 13:
                continue
            label = f"{hour:02d}:00"
            if v.lang == "en":
                label = "Noon" if hour == 12 else f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"
            _text(p, QRectF(0, y - 10, v.gutter - 6, 20), label, COLORS["muted"], RIGHT)
        if self._hover and not self.preview:
            d, a = self._hover
            if d in v.days:
                x1, x2 = v.bounds(v.days.index(d))
                _fill(
                    p, QRectF(x1 + 2, a * self.hour / 60, x2 - x1 - 4, self.hour / 4), QColor(0, 0, 0, 8), 4
                )
        p.end()

    def _point(self, pos, *, nearest=False):
        i = next(
            (j for j in range(len(self.view.days)) if self.view.bounds(j)[1] > pos.x()),
            len(self.view.days) - 1,
        )
        q = pos.y() * 4 / self.hour
        a = max(0, min(1440, (round(q) if nearest else int(q)) * 15))
        return self.view.days[i], a

    def begin_drag(self, slot, global_pos, resize):
        self._moving, self._origin, self._resize = slot, self.mapFromGlobal(global_pos), resize

    def begin_unscheduled(self, task, global_pos):
        start = task_day(task, now_local().date())
        slot = Slot(task, start, 0, int(task.get("estimated_minutes") or 45))
        self.begin_drag(slot, global_pos, False)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().x() >= self.view.gutter:
            self.begin_drag(None, event.globalPosition().toPoint(), False)
            self.setFocus(Qt.FocusReason.MouseFocusReason)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().x() >= self.view.gutter:
            d, a = self._point(event.position())
            self.cancel()
            self.view.create.emit(d, min(a, 1425), 45)

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            self.drag(event.globalPosition().toPoint())
        else:
            self._hover = self._point(event.position()) if event.position().x() >= self.view.gutter else None
            self.update()

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def _autoscroll(self):
        pos = self.view.scroll.viewport().mapFromGlobal(self._last_global)
        delta = -10 if pos.y() < 24 else (10 if pos.y() > self.view.scroll.viewport().height() - 24 else 0)
        if delta:
            bar = self.view.scroll.verticalScrollBar()
            bar.setValue(bar.value() + delta)
            self.drag(self._last_global)

    def drag(self, global_pos):
        if self._origin is None:
            return
        self._last_global = global_pos
        pt = self.mapFromGlobal(global_pos)
        if (pt - self._origin).manhattanLength() < 5 and not self.preview:
            return
        if not self._scroll_timer.isActive():
            self._scroll_timer.start()
        d, a = self._point(pt, nearest=True)
        if self._moving:
            slot = self._moving
            if not slot.task.get("scheduled_start"):
                start = min(1425, a)
                self.preview = d, start, start + slot.end
            elif self._resize:
                self.preview = slot.day, slot.start, max(slot.start + 15, a)
            else:
                delta = round((pt.y() - self._origin.y()) * 4 / self.hour) * 15
                start = max(0, min(1425, slot.start + delta))
                self.preview = d, start, start + slot.end - slot.start
        else:
            d0, a0 = self._point(self._origin)
            a0 = min(1425, a0)
            self.preview = d0, min(a0, a), max(a0, a) if a != a0 else a0 + 15
        self.overlay.update()

    def mouseReleaseEvent(self, event):
        if self._origin is not None and event.button() == Qt.MouseButton.LeftButton:
            if not self.preview:
                d, _ = self._point(event.position())
                self.cancel()
                self.view.select.emit(d)
                return
            self.drop(event.globalPosition().toPoint())

    def cancel(self):
        self._scroll_timer.stop()
        self.preview = self._origin = self._moving = None
        self.overlay.update()

    def drop(self, global_pos):
        slot, preview = self._moving, self.preview
        self.cancel()
        vp = self.view.scroll.viewport()
        if not preview or not vp.rect().contains(vp.mapFromGlobal(global_pos)):
            return
        if self.mapFromGlobal(global_pos).x() < self.view.gutter:
            return
        d, a, b = preview
        if not slot:
            self.view.create.emit(d, a, b - a)
            return
        task = slot.task
        if not task.get("scheduled_start"):
            start = datetime.combine(d, time(), tzinfo=local_tz()) + timedelta(minutes=a)
            change = {"scheduled_start": to_iso(start)}
        elif self._resize:
            start = parse_iso(task["scheduled_start"])
            end = datetime.combine(d, time(), tzinfo=local_tz()) + timedelta(minutes=b)
            change = {"estimated_minutes": int((end - start).total_seconds() // 60)}
        else:
            delta = timedelta(days=(d - slot.day).days, minutes=a - slot.start)
            if not delta:
                return
            change = {"scheduled_start": to_iso(parse_iso(task["scheduled_start"]) + delta)}
        if any(task.get(k) != v for k, v in change.items()):
            self.view.change.emit(task["id"], change)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()
        else:
            super().keyPressEvent(event)


class MonthCanvas(QWidget):
    """A month keeps overflow navigable instead of shrinking labels to fit."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setMouseTracking(True)
        self.cells = {}
        self.buttons = []
        self.rows = 6
        self._last_capacity = -1
        self.hover = None
        self._moving = None
        self._ghost = QLabel(self)
        self._ghost.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._ghost.hide()

    def cell_rect(self, i):
        col, row = i % 7, i // 7
        w, h = self.width() / 7, (self.height() - 30) / self.rows
        return QRectF(col * w, 30 + row * h, w, h)

    def refresh(self):
        self.cancel()
        view = self.view
        first = view.selected.replace(day=1)
        dates = month_dates(first, view.monday)
        self.rows = 5 if dates[35].month != first.month else 6
        self.cells = {d: [] for d in dates[: 7 * self.rows]}
        today = now_local().date()
        for t in sorted(view.tasks, key=lambda t: t.get("scheduled_start") or ""):
            day = task_day(t, today)
            if day in self.cells:
                self.cells[day].append(t)
            end = parse_iso(t.get("scheduled_end"))
            if end and end.date() > day:
                for other in self.cells:
                    if day < other and datetime.combine(other, time(), tzinfo=local_tz()) < end:
                        self.cells[other].append(t)
        self.reflow(rebuild=True)
        self.update()

    def reflow(self, rebuild=False):
        room = max(1, int((self.cell_rect(0).height() - 28) // ROW))
        if rebuild or room != self._last_capacity:
            self._last_capacity = room
            for b, _, _ in self.buttons:
                b.hide()
                b.deleteLater()
            self.buttons.clear()
            for i, (d, tasks) in enumerate(self.cells.items()):
                for j, task in enumerate(tasks[:room]):
                    if j == room - 1 and len(tasks) > room:
                        n = len(tasks) - j
                        b = QPushButton(pick(self.view.lang, f"另有 {n} 项", f"{n} more"), self)
                        b.setObjectName("Flat")
                        b.setCursor(Qt.CursorShape.PointingHandCursor)
                        b.clicked.connect(lambda checked=False, day=d: self.view.drill.emit(day, "day"))
                        b.show()
                    else:
                        b = EventButton(self, task, compact=True)
                    self.buttons.append((b, i, j))
        for b, i, j in self.buttons:
            cell = self.cell_rect(i)
            b.setGeometry(
                round(cell.x()) + 3, round(cell.y()) + 27 + j * ROW, max(1, int(cell.width()) - 6), ROW - 2
            )

    def resizeEvent(self, event):
        self.reflow()

    def begin_drag(self, button, global_pos):
        self._moving = button.task
        self._origin = self._at(self.mapFromGlobal(global_pos))
        self._offset = button.mapFromGlobal(global_pos)
        self._ghost.resize(button.size())
        self._ghost.setPixmap(button.grab())
        self._ghost.raise_()
        self._ghost.show()

    def drag(self, global_pos):
        if self._moving:
            pt = self.mapFromGlobal(global_pos)
            self._ghost.move(pt - self._offset)
            self.hover = self._at(pt)
            self.update()

    def drop(self, global_pos):
        task = self._moving
        target = self._at(self.mapFromGlobal(global_pos))
        self.cancel()
        if not task or not self._origin or not target or target == self._origin:
            return
        # A dated to-do changes due date. A timed task keeps its original
        # time and duration, even if dragged by its second day.
        field = "scheduled_start" if task.get("scheduled_start") else "deadline"
        initial = parse_iso(task.get(field))
        if initial:
            self.view.change.emit(task["id"], {field: to_iso(initial + (target - self._origin))})

    def cancel(self):
        self._moving = None
        self._ghost.hide()
        self.hover = None
        self.update()

    def _at(self, pt):
        if self.rect().contains(pt.toPoint() if isinstance(pt, QPointF) else pt) and pt.y() >= 30:
            i = int((pt.y() - 30) * self.rows / (self.height() - 30)) * 7 + int(pt.x() * 7 / self.width())
            if 0 <= i < len(self.cells):
                return list(self.cells)[i]

    def mouseMoveEvent(self, event):
        day = self._at(event.position())
        if self.hover != day:
            self.hover = day
            self.update()

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, event):
        if (day := self._at(event.position())) and event.button() == Qt.MouseButton.LeftButton:
            self.view.select.emit(day)

    def mouseDoubleClickEvent(self, event):
        if (day := self._at(event.position())) and event.button() == Qt.MouseButton.LeftButton:
            rect = self.cell_rect(list(self.cells).index(day))
            if event.position().y() < rect.top() + 26:
                self.view.drill.emit(day, "day")
            else:
                self.view.create.emit(day, -1, 45)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        today = now_local().date()
        for i, d in enumerate(self.cells):
            r = self.cell_rect(i)
            x, y = round(r.x()), round(r.y())
            if i < 7:
                p.setFont(ui_font(13, 500))
                _text(
                    p, QRectF(x, 0, r.width() - 10, 28), _day_text(d, self.view.lang), COLORS["muted"], RIGHT
                )
            if d.weekday() >= 5:
                p.fillRect(r, QColor(WEEKEND))
            if d == self.hover:
                p.fillRect(r, QColor(50, 122, 242, 24) if self._moving else QColor(0, 0, 0, 5))
            p.fillRect(x, y, 1, round(r.height()) + 1, QColor(LINE))
            p.fillRect(x, y, round(r.width()) + 1, 1, QColor(LINE))
            color = COLORS["ink"] if d.month == self.view.selected.month else "#A3A3A8"
            center = QPointF(r.right() - 18, r.top() + 14)
            if d == today or d == self.view.selected:
                _disc(p, center, 11, TODAY if d == today else COLORS["brand_soft"])
                color = "white" if d == today else COLORS["ink"]
            p.setFont(ui_font(13, 600 if d == today else 400, tabular=True))
            _text(p, QRectF(center.x() - 12, center.y() - 11, 24, 22), str(d.day), color)
        p.end()


class DateTitle(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self._full_width = 160
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.parts = []

    def sizeHint(self):
        return QSize(self._full_width, 46)

    @staticmethod
    def _title_font(size, weight):
        font = ui_font(size, weight, tabular=True)
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, -0.65)
        return font

    def refresh(self, day, mode, lang):
        en = lang == "en"
        if mode == "year":
            self.parts = [(str(day.year) if en else f"{day.year}年", 700)]
        elif en:
            label = calendar.month_name[day.month]
            if mode in ("day", "agenda"):
                label += f" {day.day},"
            self.parts = [(label, 600), (f" {day.year}", 400)]
        else:
            label = f"{day.month}月"
            if mode in ("day", "agenda"):
                label += f"{day.day}日"
            self.parts = [(f"{day.year}年 ", 500), (label, 600)]
        self._full_width = 6 + sum(
            QFontMetrics(self._title_font(21, weight)).horizontalAdvance(text) for text, weight in self.parts
        )
        self.updateGeometry()
        self.setAccessibleName("".join(k for k, _ in self.parts))
        self.setToolTip(pick(lang, "前往日期  Ctrl+Shift+T", "Go to date  Ctrl+Shift+T"))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setPen(QColor(COLORS["brand_text"] if self.isDown() else COLORS["ink"]))
        size = 21 if self.width() >= self._full_width else max(12, int(21 * self.width() / self._full_width))
        x = 0.0
        for text, weight in self.parts:
            p.setFont(self._title_font(size, weight))
            p.drawText(QPointF(x, 30), text)
            x += p.fontMetrics().horizontalAdvance(text)
        if self.hasFocus() or self.underMouse():
            p.setPen(QPen(QColor(COLORS["sky"] if self.hasFocus() else COLORS["subtle"]), 1))
            p.drawLine(0, 38, round(x), 38)
        p.end()


class CalendarView(QWidget):
    """One date/selection model, four zoom levels and the existing agenda."""

    select = Signal(object)
    drill = Signal(object, str)
    create = Signal(object, int, int)
    inspect = Signal(dict, object)
    edit = Signal(dict)
    remove = Signal(dict)
    change = Signal(str, dict)
    menu = Signal(dict, object)
    backdrop_changed = Signal()
    day_changed = Signal()
    inspection_closed = Signal()

    def __init__(self, agenda, parent=None):
        super().__init__(parent)
        self.mode, self.lang, self.monday = "week", "zh", False
        self.selected = now_local().date()
        self.inspected = None
        self.days = week_dates(self.selected)
        self.tasks = []
        self._initial_scroll = True
        self._zoomed = False
        self.gutter = GUTTER
        self._last_day = self.selected
        self.setMinimumWidth(360)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        nav = self._navigation = QHBoxLayout()
        nav.setSpacing(4)
        nav.setContentsMargins(16, 0, 16, 0)
        self._toolbar_host = None
        self.title = DateTitle(self)
        nav.addWidget(self.title)
        nav.addStretch(1)
        self.date_controls = QWidget(self)
        self.date_controls.setFixedSize(116, 32)
        controls = QHBoxLayout(self.date_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(4)
        nav.addWidget(self.date_controls)
        self.prev = tool_button("chevron_left", "上一周", self, 16)
        self.today = QPushButton(self)
        self.next = tool_button("chevron_right", "下一周", self, 16)
        for b in (self.prev, self.today, self.next):
            b.setFixedSize(52 if b is self.today else 28, 32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("""
                QPushButton, QPushButton#Flat { background:transparent; border-radius:7px;
                    border:1px solid transparent; font-size:12px; padding:0; font-weight:500; }
                QPushButton:hover, QPushButton#Flat:hover {background:#EEECE9;}
                QPushButton:pressed, QPushButton#Flat:pressed {background:#E4E0D9;}
                QPushButton:focus, QPushButton#Flat:focus {border-color:#A34837;}
            """)
            controls.addWidget(b)
        self.today.setStyleSheet(
            self.today.styleSheet() + "QPushButton:!hover:!pressed {background:#F3F1EE;}"
        )
        self.prev.clicked.connect(lambda: self.step(-1))
        self.next.clicked.connect(lambda: self.step(1))
        self.today.clicked.connect(lambda: self.select.emit(now_local().date()))
        root.addLayout(nav)
        self.stack = QStackedWidget(self)
        self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        root.addWidget(self.stack, 1)
        self.hourly = QWidget(self.stack)
        body = QVBoxLayout(self.hourly)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.head = WeekHeader(self)
        body.addWidget(self.head)
        self.scroll = OverlayScrollArea(self.hourly)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidgetResizable(True)
        self.timeline = Timeline(self)
        self.scroll.setWidget(self.timeline)
        self.scroll.verticalScrollBar().setSingleStep(21)
        self.scroll.verticalScrollBar().valueChanged.connect(self.backdrop_changed)
        self.scroll.viewport().installEventFilter(self)
        body.addWidget(self.scroll, 1)
        self.stack.addWidget(self.hourly)
        self.month = MonthCanvas(self)
        self.stack.addWidget(self.month)
        self.year = OverlayScrollArea(self.stack)
        self.year.setWidgetResizable(True)
        self.year_host = QWidget()
        self.year_host.setObjectName("ScrollContent")
        self.year.setWidget(self.year_host)
        self.year_layout = QGridLayout(self.year_host)
        self.year_layout.setContentsMargins(16, 4, 16, 16)
        self.year_layout.setSpacing(16)
        self.tiles = []
        self._columns = 0
        for i in range(12):
            tile = MonthPicker(self.year_host, tile=True)
            tile.picked.connect(lambda d: self.drill.emit(d, "day"))
            tile.opened.connect(lambda d: self.drill.emit(d, "month"))
            self.tiles.append(tile)
        self.stack.addWidget(self.year)
        self.year.verticalScrollBar().valueChanged.connect(self.backdrop_changed)
        self.agenda = agenda
        self.stack.addWidget(agenda)
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick)
        self._clock.start(30000)

    def set_toolbar_host(self, host):
        """Dock the current date in the wide toolbar, leaving a second row on narrow windows."""
        if self._toolbar_host is host:
            return
        self._toolbar_host = host
        if host is not None:
            self.title.setParent(host)
            self.date_controls.setParent(host)
        else:
            self._navigation.insertWidget(0, self.title)
            self._navigation.addWidget(self.date_controls)
        self.title.show()
        self.date_controls.show()

    def _tick(self):
        today = now_local().date()
        self.timeline.update(0, 0, self.gutter, self.timeline.height())
        self.timeline.overlay.update()
        if self._last_day != today:
            self._last_day = today
            self.day_changed.emit()

    def bounds(self, i):
        width = max(1, self.timeline.width() - self.gutter)
        n = len(self.days)
        return self.gutter + round(i * width / n), self.gutter + round((i + 1) * width / n)

    def resizeEvent(self, event):
        self.gutter = 52 if self.width() < 800 else GUTTER
        self.timeline.reflow()
        self.head.reflow()
        self.head.update()
        # At the small Tahoe reference size a 42-DIP row fits an eight-hour
        # day. Larger windows have room for a second line in a 45 min task.
        if not self._zoomed:
            hour = max(42, min(HOUR, round((self.height() - 105) / 8.6)))
            if hour != self.timeline.hour:
                self._set_hour(hour, 0)
        if self.mode == "year":
            self._tile_year()
        self.backdrop_changed.emit()

    def _tile_year(self):
        cols = 4 if self.width() >= 780 else (3 if self.width() >= 550 else 2)
        if cols != self._columns:
            self._columns = cols
            for i, tile in enumerate(self.tiles):
                self.year_layout.addWidget(tile, i // cols, i % cols)

    def cancel(self):
        self.timeline.cancel()
        self.month.cancel()

    def focus_adjacent(self, origin, key):
        if self.mode == "month":
            buttons = [button for button, _, _ in self.month.buttons]
        else:
            buttons = self.timeline.buttons + [button for button, _, _ in self.head._buttons]
        horizontal = key in (Qt.Key.Key_Left, Qt.Key.Key_Right)
        sign = 1 if key in (Qt.Key.Key_Right, Qt.Key.Key_Down) else -1
        center = origin.mapTo(self, origin.rect().center())
        closest, best = None, float("inf")
        for button in buttons:
            if button is origin or not button.isVisible():
                continue
            delta = button.mapTo(self, button.rect().center()) - center
            along, across = (delta.x(), delta.y()) if horizontal else (delta.y(), delta.x())
            if sign * along > 0:
                score = abs(along) + abs(across) * 3
                if score < best:
                    best, closest = score, button
        if closest is not None:
            closest.setFocus(Qt.FocusReason.TabFocusReason)
            if closest.parentWidget() is self.timeline:
                self.scroll.ensureWidgetVisible(closest, 0, 24)

    def step(self, delta):
        if self.mode in ("month", "year"):
            d = shift_month(self.selected, delta * (12 if self.mode == "year" else 1))
        else:
            d = self.selected + timedelta(days=delta * (7 if self.mode == "week" else 1))
        self.select.emit(d)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel and obj is self.scroll.viewport():
            delta = event.angleDelta()
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.zoom(1 if delta.y() > 0 else -1, event.position().y())
                return True
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier or abs(delta.x()) > abs(delta.y()):
                if not getattr(self, "_stepping", False):
                    self._stepping = True
                    self.step(-1 if (delta.x() or delta.y()) > 0 else 1)
                    QTimer.singleShot(220, self, lambda: setattr(self, "_stepping", False))
                return True
        return super().eventFilter(obj, event)

    def zoom(self, direction, anchor):
        self._zoomed = True
        self._set_hour(max(40, min(136, self.timeline.hour + 8 * direction)), anchor)

    def _set_hour(self, hour, anchor):
        bar = self.scroll.verticalScrollBar()
        time_at_pointer = (bar.value() + anchor) / self.timeline.hour
        self.timeline.hour = hour
        self.timeline.setFixedHeight(24 * hour)
        if self.mode in ("day", "week"):
            self.timeline.refresh()
        bar.setValue(round(hour * time_at_pointer - anchor))

    def refresh(self, selected, mode, lang, monday, tasks, *, animate=False):
        self.cancel()
        old_mode, old_date = self.mode, self.selected
        before = self.stack.grab() if animate and self.isVisible() and not reduced_motion() else None
        self.mode, self.selected, self.lang, self.monday, self.tasks = mode, selected, lang, monday, tasks
        self.days = week_dates(selected, monday) if mode == "week" else [selected]
        self.title.refresh(selected, mode, lang)
        self.today.setText(pick(lang, "今天", "Today"))
        unit = {
            "day": ("天", "day"),
            "week": ("周", "week"),
            "month": ("月", "month"),
            "year": ("年", "year"),
            "agenda": ("天", "day"),
        }[mode]
        for b, zh, en in ((self.prev, "上一", "Previous "), (self.next, "下一", "Next ")):
            b.setToolTip(pick(lang, zh + unit[0], en + unit[1]))
            b.setAccessibleName(b.toolTip())
        if mode in ("week", "day"):
            self.stack.setCurrentWidget(self.hourly)
            self.head.refresh()
            self.timeline.refresh()
            if self._initial_scroll and (tasks or self.isVisible()):
                self._initial_scroll = False
                QTimer.singleShot(0, self, self.scroll_to_start)
            elif old_mode != mode or (old_date not in self.days and selected != old_date):
                QTimer.singleShot(0, self, self._ensure_day_visible)
        elif mode == "month":
            self.stack.setCurrentWidget(self.month)
            self.month.refresh()
        elif mode == "year":
            self.stack.setCurrentWidget(self.year)
            self._tile_year()
            today = now_local().date()
            marked = {task_day(t, today) for t in tasks}
            for i, tile in enumerate(self.tiles):
                tile.set_month(date(selected.year, i + 1, 1), selected, lang, monday, marked)
        elif mode == "agenda":
            self.stack.setCurrentWidget(self.agenda)
        self.backdrop_changed.emit()
        if before is not None:
            direction = "fade" if old_mode != mode else ("left" if selected > old_date else "right")
            play_slide_transition(self.stack, before, direction=direction, duration_ms=195)

    def _ensure_day_visible(self):
        if self.mode not in ("day", "week") or not self.timeline.buttons:
            return
        top = self.scroll.verticalScrollBar().value()
        bottom = top + self.scroll.viewport().height()
        if not any(b.y() + b.height() > top and b.y() < bottom for b in self.timeline.buttons):
            self.scroll_to_start()

    def scroll_to_start(self):
        first = min((b.slot.start for b in self.timeline.buttons), default=8 * 60)
        h = self.timeline.hour
        visible = self.scroll.viewport().height()
        start = min(8.25 * h, max(0, first / 60 * h - 0.5 * h))
        if first / 60 * h > start + visible - 1.5 * h:
            start = max(0, first / 60 * h - visible * 0.25)
        self.scroll.verticalScrollBar().setValue(round(start))

    def has_event(self, task_id):
        return any(button.task["id"] == task_id for button in self.timeline.buttons) or any(
            isinstance(button, EventButton) and button.task["id"] == task_id
            for button, _, _ in self.head._buttons
        )

    def reveal(self, task, *, inspect=False):
        if self.mode in ("year", "month"):
            self.drill.emit(task_day(task, now_local().date()), "day")
        if self.mode == "agenda":
            return
        for btn in [*self.timeline.buttons, *(b for b, i, j in self.head._buttons)]:
            if isinstance(btn, EventButton) and btn.task["id"] == task["id"]:
                if btn.slot:
                    self.scroll.ensureWidgetVisible(btn, 0, 48)
                btn.setFocus(Qt.FocusReason.OtherFocusReason)
                if self.mode == "day" or inspect:
                    self.inspect.emit(task, btn)
                return
        if self.mode in ("day", "week") and not task.get("scheduled_start"):
            self.drill.emit(task_day(task, now_local().date()), "agenda")
