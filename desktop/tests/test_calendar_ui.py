"""Calendar gestures and state shared by Mote's native desktop views."""

import os
from datetime import date, datetime, time, timedelta

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPixmap, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from desktop.main_window import MoteMainWindow
from desktop.ui.calendar_view import day_slots, month_dates, shift_month, week_dates
from desktop.ui.glass import lens
from desktop.ui.task_widgets import TaskDialog, _AgendaGrid
from desktop.ui.theme import local_tz, parse_iso, to_iso


LEFT = Qt.MouseButton.LeftButton
CTRL = Qt.KeyboardModifier.ControlModifier
ALT = Qt.KeyboardModifier.AltModifier
DAY = date(2028, 2, 29)


def task(key, hour, minute=0, duration=45, *, day=DAY, **values):
    start = datetime.combine(day, time(hour, minute), tzinfo=local_tz())
    return dict(
        id=key,
        title=key,
        scheduled_start=to_iso(start),
        estimated_minutes=duration,
        **{"category": "study", "status": "todo", "priority": "P2", **values},
    )


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch):
    monkeypatch.setattr(MoteMainWindow, "load_bootstrap", lambda *_: None)
    old_motion = app.property("reduceMotion")
    app.setProperty("reduceMotion", True)
    w = MoteMainWindow()
    monkeypatch.setattr(w, "_run_api", lambda *args, **kwargs: None)
    w.resize(1140, 740)
    w.switch_page(0)
    w.show()
    w.activateWindow()
    w.task_page.select_date(DAY)
    app.processEvents()
    yield w
    w.close()
    w.deleteLater()
    app.processEvents()
    app.setProperty("reduceMotion", old_motion)


def test_calendar_boundaries_and_leap_day():
    assert week_dates(DAY)[0] == date(2028, 2, 27)
    assert week_dates(DAY, monday=True)[0] == date(2028, 2, 28)
    assert shift_month(date(2028, 1, 31), 1) == DAY
    assert shift_month(DAY, 12) == date(2029, 2, 28)
    assert month_dates(date(2027, 1, 1))[0] == date(2026, 12, 27)
    assert len(month_dates(DAY)) == 42


def test_midnight_and_overlapping_events_are_clipped_and_packed_in_lanes():
    days = [DAY, DAY + timedelta(days=1)]
    tasks = [
        task("short", 10, 15, 30),
        task("long", 10, 0, 60),
        task("after", 11, 0, 60),
        task("late", 23, 30, 90),
        task("midnight", 23, 0, 60),
        {"id": "unscheduled", "scheduled_start": None},
    ]
    result = day_slots(tasks, days)
    first = {item.task["id"]: item for item in result[DAY]}
    assert first["long"].count == first["short"].count == 2
    assert first["long"].lane != first["short"].lane
    assert first["after"].count == 1
    assert first["late"].end == 1440
    (spill,) = result[days[1]]
    assert (spill.task["id"], spill.start, spill.end) == ("late", 0, 60)


def test_toolbar_and_sidebar_at_tahoe_reference_size(window, app):
    window.resize(814, 522)
    app.processEvents()
    page = window.task_page
    assert page.sidebar.width() == 190 and not page.sidebar.isHidden()
    assert page.calendar.timeline.hour == 42
    groups = [
        window._pages,
        window._new_group,
        window._agenda_group,
        window._seg_wrap,
        window._tools,
        window._inspector_group,
        window._search_group,
    ]
    for prev, following in zip(groups, groups[1:]):
        assert prev.height() == 32 and prev.geometry().right() < following.x()
    assert window._settings_btn.isHidden()
    QTest.mouseClick(window._inspector_btn, LEFT)
    assert page.sidebar.isHidden() and page._right_col.isVisible()
    QTest.mouseClick(window._tab_tasks_btn, LEFT)
    assert page.sidebar.isVisible() and page._right_col.isHidden()
    window.resize(1300, 800)
    app.processEvents()
    assert window._settings_btn.isVisible()
    assert page.calendar.timeline.hour == 64


def test_switch_views_with_drag_key_and_month_picker(window, app):
    page = window.task_page
    group = window._seg_wrap
    week = group.buttons[1]
    center = week.rect().center()
    month = center + QPoint(week.width(), 0)
    QTest.mousePress(week, LEFT, pos=center)
    QTest.mouseMove(week, month)
    QTest.mouseRelease(week, LEFT, pos=month)
    assert page.calendar.mode == "month" and group._active == 2
    QTest.keyClick(group.buttons[2], Qt.Key.Key_Right)
    assert page.calendar.mode == "year" and group._active == 3
    tile = page.calendar.tiles[1]
    cell = tile.cell_rect(month_dates(DAY).index(DAY))
    QTest.mouseClick(tile, LEFT, pos=cell.center().toPoint())
    assert page.calendar.mode == "day" and page.selected_date() == DAY
    QTest.keyClick(window, Qt.Key.Key_2, ALT)
    assert page.calendar.mode == "week"
    QTest.keyClick(window, Qt.Key.Key_Right, CTRL)
    assert page.selected_date() == DAY + timedelta(days=7)
    page.set_preferences({"week_start": "monday"})
    app.processEvents()
    assert page.calendar.days[0].weekday() == 0
    assert page.sidebar.picker.monday
    QTest.keyClick(window, Qt.Key.Key_5, ALT)
    assert page.calendar.mode == "agenda"


def test_filter_search_and_escape_preserve_selection(window, app):
    page = window.task_page
    page.set_tasks([task("Lecture", 9), task("Sketch", 10, category="project", notes="Prototype")])
    app.processEvents()
    project = page.sidebar.calendars["project"]
    QTest.mouseClick(project, LEFT)
    assert [b.task["id"] for b in page.calendar.timeline.buttons] == ["Lecture"]
    QTest.keyClick(window, Qt.Key.Key_F, CTRL)
    assert page.search.isVisible()
    page.search.query.setText("PROTOTYPE")
    assert page.search.results.count() == 1
    QTest.keyClick(page.search.query, Qt.Key.Key_Return)
    app.processEvents()
    assert not page.search.isVisible() and project.isChecked()
    btn = next(b for b in page.calendar.timeline.buttons if b.task["id"] == "Sketch")
    QTest.mouseClick(btn, LEFT)
    assert page.details.isVisible() and page.details.title.text() == "Sketch"
    QTest.keyClick(page.details.edit, Qt.Key.Key_Escape)
    assert not page.details.isVisible() and page.selected_date() == DAY
    page.set_filters("scheduled", "done")
    assert not page.calendar.timeline.buttons


def drag(widget, start, finish):
    QTest.mousePress(widget, LEFT, pos=start)
    QTest.mouseMove(widget, finish)
    QTest.mouseRelease(widget, LEFT, pos=finish)


def test_drag_move_resize_and_lock_guards(window, app):
    page = window.task_page
    page.set_tasks(
        [
            task("Study", 10),
            task("Fixed", 11, locked=True),
            task("Finished", 12, status="done"),
        ]
    )
    app.processEvents()
    view = page.calendar
    timeline = view.timeline
    changes = []
    page.task_edit_requested.disconnect()
    page.task_edit_requested.connect(lambda key, patch: changes.append((key, patch)))
    view.scroll.verticalScrollBar().setValue(timeline.hour * 8)
    movable, fixed, finished = timeline.buttons
    col = view.days.index(DAY)
    dx = view.bounds(col + 1)[0] - view.bounds(col)[0]
    center = movable.rect().center()
    drag(movable, center, center + QPoint(dx, timeline.hour // 2))
    assert changes == [
        ("Study", {"scheduled_start": task("new", 10, 30, day=DAY + timedelta(days=1))["scheduled_start"]})
    ]
    at_edge = QPoint(center.x(), movable.height() - 2)
    drag(movable, at_edge, at_edge + QPoint(0, timeline.hour // 2))
    assert changes[-1] == ("Study", {"estimated_minutes": 75})
    for button in (fixed, finished):
        pt = button.rect().center()
        drag(button, pt, pt + QPoint(0, timeline.hour))
    assert len(changes) == 2
    QTest.mousePress(movable, LEFT, pos=center)
    QTest.mouseMove(movable, center + QPoint(0, timeline.hour))
    assert timeline.preview
    QTest.keyClick(movable, Qt.Key.Key_Escape)
    QTest.mouseRelease(movable, LEFT, pos=center)
    assert not timeline.preview and len(changes) == 2


def test_drag_creation_and_zoom_anchor(window, monkeypatch):
    page = window.task_page
    view = page.calendar
    timeline = view.timeline
    proposed = []

    def preview(dialog):
        proposed.append(dialog.get_payload())
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(TaskDialog, "exec", preview)
    hour = timeline.hour
    bar = view.scroll.verticalScrollBar()
    bar.setValue(hour * 8)
    start = QPoint(view.bounds(view.days.index(DAY))[0] + 32, round(10.25 * hour) + 1)
    drag(timeline, start, start + QPoint(0, hour))
    assert len(proposed) == 1 and proposed[0]["estimated_minutes"] == 60
    assert parse_iso(proposed[0]["scheduled_start"]) == datetime.combine(DAY, time(10, 15), tzinfo=local_tz())
    anchor = 170
    minute = (bar.value() + anchor) * 60 / hour
    view.zoom(1, anchor)
    assert timeline.hour > hour
    assert abs((bar.value() + anchor) * 60 / timeline.hour - minute) <= 1
    window.resize(1000, 640)
    assert timeline.hour == hour + 8


def test_focus_and_chat_survive_view_changes(window):
    page = window.task_page
    window.chat_page.prefill_text("未发送的草稿")
    timer = page.focus_card()
    timer._pick_preset(25)
    page.sidebar.play.click()
    assert timer._running
    timer._tick()
    assert "24:59" in page.sidebar.clock.text()
    page.set_view("day")
    QTest.keyClick(window, Qt.Key.Key_2, CTRL)
    assert window.chat_page.isVisible() and not page.isVisible()
    assert window.chat_page.input_bar.text() == "未发送的草稿"
    QTest.keyClick(window, Qt.Key.Key_1, CTRL)
    page.set_view("month")
    window._set_busy(True)  # a pending request must not prevent pausing
    page.sidebar.play.click()
    window._set_busy(False)
    assert timer is page.focus_card() and not timer._running and timer._remaining == 1499


def test_lens_flattens_transparent_content_and_can_be_disabled(app):
    source = QPixmap(140, 80)
    source.fill(Qt.GlobalColor.transparent)
    original = app.property("reduceTransparency")
    try:
        app.setProperty("reduceTransparency", False)
        material = lens(source, source.size(), 14)
        assert material.pixelColor(64, 50) == QColor("white")
        app.setProperty("reduceTransparency", True)
        assert lens(source, source.size(), 14).isNull()
    finally:
        app.setProperty("reduceTransparency", original)


def test_month_drag_preserves_time_and_allows_only_dated_items(window, app):
    page = window.task_page
    page.set_view("month")
    page.set_tasks([task("Visit", 10, 15)])
    app.processEvents()
    month = page.calendar.month
    button, i, _ = month.buttons[0]
    patches = []
    page.task_edit_requested.disconnect()
    page.task_edit_requested.connect(lambda key, patch: patches.append((key, patch)))
    destination = button.mapFrom(month, month.cell_rect(i + 2).center().toPoint())
    drag(button, button.rect().center(), destination)
    expected = task("Visit", 10, 15, day=DAY + timedelta(days=2))
    assert patches == [("Visit", {"scheduled_start": expected["scheduled_start"]})]
    assert month._ghost.isHidden()
    drag(button, button.rect().center(), QPoint(-2000, -2000))
    assert len(patches) == 1


def test_unscheduled_drag_and_select_all_calendars(window, app):
    page = window.task_page
    todo = task("Notes", 18, category="project")
    todo["deadline"] = todo.pop("scheduled_start")
    page.set_tasks([todo])
    app.processEvents()
    view = page.calendar
    box = page.sidebar.calendars["project"]
    QTest.mouseClick(box, LEFT, CTRL)
    assert not any(c.isChecked() for c in page.sidebar.calendars.values())
    QTest.mouseClick(box, LEFT, CTRL)
    assert all(c.isChecked() for c in page.sidebar.calendars.values())
    button, _, _ = view.head._buttons[0]
    view.scroll.verticalScrollBar().setValue(8 * view.timeline.hour)
    target = QPoint(view.bounds(view.days.index(DAY))[0] + 24, round(10.5 * view.timeline.hour))
    patches = []
    page.task_edit_requested.disconnect()
    page.task_edit_requested.connect(lambda key, patch: patches.append((key, patch)))
    dest = button.mapFromGlobal(view.timeline.mapToGlobal(target))
    drag(button, button.rect().center(), dest)
    assert patches == [("Notes", {"scheduled_start": task("Notes", 10, 30)["scheduled_start"]})]


def test_date_popover_and_arrow_key_navigation(window, app):
    page = window.task_page
    QTest.keyClick(window, Qt.Key.Key_T, CTRL | Qt.KeyboardModifier.ShiftModifier)
    assert page.date_picker.isVisible()
    editor = page.date_picker.date
    editor.setDate(editor.date().addDays(5))
    QTest.keyClick(editor, Qt.Key.Key_Return)
    assert page.selected_date() == DAY + timedelta(days=5)
    assert not page.date_picker.isVisible()
    page.select_date(DAY)
    page.set_tasks([task("Review", 9), task("Practice", 11)])
    app.processEvents()
    first, second = page.calendar.timeline.buttons
    first.setFocus()
    QTest.keyClick(first, Qt.Key.Key_Down)
    assert second.hasFocus()


def test_day_inspector_selection_lock_and_restore(window, app):
    page = window.task_page
    page.set_view("day")
    event = task("Design review", 10, notes="Bring sketches")
    page.set_tasks([event])
    app.processEvents()
    assert page.sidebar.isHidden() and page._day_header.isVisible()
    assert page.calendar.date_controls.parentWidget() is page._day_header
    (entry,) = page.calendar.timeline.buttons
    QTest.mouseClick(entry, LEFT)
    details = page._day_details
    assert details.isVisible() and details.notes.text() == event["notes"]
    app.processEvents()
    assert details.lock.isEnabled() and details.lock.isVisible()
    assert details.lock.width() > 0 and not details.lock.isChecked()
    assert not details.lock.signalsBlocked()
    locks = []
    page.task_lock_clicked.disconnect()
    page.task_lock_clicked.connect(locks.append)
    QTest.mouseClick(details.lock, LEFT)
    assert details.lock.isChecked()
    assert locks == [event["id"]]
    page.set_tasks([{**event, "locked": True, "notes": "Confirmed"}])
    app.processEvents()
    assert details.lock.isChecked() and details.notes.text() == "Confirmed"
    assert locks == [event["id"]]
    picker = page._day_picker
    dest = DAY - timedelta(days=3)
    cell = picker.cell_rect(month_dates(DAY).index(dest))
    QTest.mouseClick(picker, LEFT, pos=cell.center().toPoint())
    assert page.selected_date() == dest
    assert not details.isVisible() and page.calendar.inspected is None
    page.set_view("week")
    app.processEvents()
    assert page.sidebar.isVisible() and not page._right_col.isVisible()
    assert page.calendar.date_controls.parentWidget() is page.calendar
    assert page.calendar.date_controls.isVisible()


def test_wheel_scrolling_and_zoom_preserve_focus(window, app):
    page = window.task_page
    event = task("Design review", 10)
    page.set_tasks([event])
    view = page.calendar
    bar = view.scroll.verticalScrollBar()
    vp = view.scroll.viewport()
    app.processEvents()
    bar.setValue(view.timeline.hour * 7)
    (current,) = view.timeline.buttons
    current.setFocus()
    page.set_tasks([{**event, "notes": "Updated"}])
    app.processEvents()
    assert current.hasFocus() and "Updated" in current.toolTip()

    def scroll(delta, modifiers=Qt.KeyboardModifier.NoModifier):
        pos = vp.rect().center()
        wheel = QWheelEvent(
            QPointF(pos),
            QPointF(vp.mapToGlobal(pos)),
            QPoint(),
            QPoint(0, delta),
            Qt.MouseButton.NoButton,
            modifiers,
            Qt.ScrollPhase.ScrollUpdate,
            False,
        )
        QApplication.sendEvent(vp, wheel)
        app.processEvents()

    start = bar.value()
    scroll(-120)
    assert bar.value() > start and view.scroll._thumb.isVisible()
    hour = view.timeline.hour
    scroll(120, CTRL)
    assert view.timeline.hour == hour + 8 and current.hasFocus()
    scroll(120, Qt.KeyboardModifier.ShiftModifier)
    assert page.selected_date() == DAY - timedelta(days=7)
    page.set_view("month")
    window.resize(900, 590)
    page._open_view(DAY + timedelta(days=2), "day")
    app.processEvents()
    assert view.days == [DAY + timedelta(days=2)] and not view.timeline.buttons


def test_short_events_near_midnight_keep_separate_targets():
    result = day_slots([task("Late", 23, 30, 20), task("Later", 23, 55, 5)], [DAY], 64)
    first, last = result[DAY]
    assert first.count == last.count == 2
    assert first.lane != last.lane


def test_latest_chat_follows_bottom_without_moving_a_reader(window, app):
    window.switch_page(1)
    chat = window.chat_page
    chat.set_messages(
        [
            {"id": str(i), "role": "user", "content": f"Item {i}", "created_at": "2028-02-29T11:28:00+08:00"}
            for i in range(20)
        ]
    )
    bar = chat._scroll.verticalScrollBar()
    for _ in range(100):
        QTest.qWait(10)
        if bar.maximum():
            break
    assert bar.value() == bar.maximum() > 0
    window.resize(814, 522)
    app.processEvents()
    assert bar.value() == bar.maximum()
    bar.setValue(42)
    chat.set_messages(chat._messages)
    window.resize(1220, 820)
    app.processEvents()
    assert bar.value() == 42


def test_horizontal_agenda_adapts_without_clipping(window, app):
    page = window.task_page
    page.set_view("agenda")
    due = task("Return book", 16)
    due["deadline"] = due.pop("scheduled_start")
    page.set_tasks([task("Class", 9), task("Walk", 15), task("Review", 20), due])
    page.timetable_orientation_toggled.disconnect()
    page._tt_toggle_btn.click()
    for width, height, expected in [(1380, 880, 4), (814, 522, 2), (1380, 880, 4)]:
        window.resize(width, height)
        app.processEvents()
        grid = page._tt_body.findChild(_AgendaGrid)
        assert grid._columns == expected
        assert page._tt_scroll.horizontalScrollBar().maximum() == 0
        assert min(zone.width() for zone in grid.zones) >= 215
