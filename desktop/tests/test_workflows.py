import os
import threading
import time

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDialog, QPushButton, QSpinBox

from desktop.main_window import MoteMainWindow
from desktop.ui.task_widgets import TaskDialog
from desktop.ui.task_widgets import TaskCardWidget
from desktop.ui.onboarding_dialog import OnboardingDialog
from fastapi.testclient import TestClient
from backend.app.main import create_app


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch):
    monkeypatch.setattr(MoteMainWindow, "load_bootstrap", lambda self: None)
    widget = MoteMainWindow()
    yield widget
    widget.close()
    widget.deleteLater()
    app.processEvents()


def test_edit_title_sends_only_the_change(window, monkeypatch):
    task = dict(id="calendar", title="Draft", category="research", estimated_minutes=525,
                scheduled_start="2026-12-12T11:04:55+08:00")
    changes = []
    window.task_page.task_edit_requested.disconnect()
    window.task_page.task_edit_requested.connect(lambda task_id, patch: changes.append((task_id, patch)))

    def edit(dialog):
        assert dialog._minutes.value() == 525 and dialog._category.currentData() == "research"
        dialog._title_edit.setText("Final")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(TaskDialog, "exec", edit)
    window.task_page._open_edit_dialog(task)
    assert changes == [("calendar", {"title": "Final"})]


@pytest.mark.parametrize("action", ["fresh_onboarding", "realistic_week", "clear_chat"])
def test_cancel_destructive_action(window, monkeypatch, action):
    window._messages = [{"content": "keep"}]
    calls = []
    monkeypatch.setattr(window, "_run_api", lambda *args: calls.append(args))
    defaults = []

    def cancel():
        box = QApplication.activeModalWidget()
        defaults.append(box.defaultButton().text())
        box.defaultButton().click()

    QTimer.singleShot(0, cancel)
    if action == "clear_chat":
        window._on_clear_chat()
    else:
        window._reset_demo(action)
    assert defaults == ["取消"] and not calls


def test_background_work_does_not_hold_chat_busy(window):
    background = threading.Event()
    results = []
    window._run_api(lambda: background.wait(5), results.append, set_busy=False)
    window._run_api(lambda: "reply", results.append)
    try:
        end = time.monotonic() + 3
        while "reply" not in results and time.monotonic() < end:
            QTest.qWait(10)
        assert results == ["reply"]
        assert not window.chat_page._busy
    finally:
        background.set()
        for worker in list(window._workers):
            worker.wait(2000)
        QApplication.processEvents()


def test_bootstrap_hides_unverified_legacy_avatars(window, monkeypatch):
    monkeypatch.setenv("MOTE_SKIP_WELCOME", "1")
    window._model_catalog = {"ai_gemini": []}
    calls = []
    monkeypatch.setattr(window, "_run_api", lambda *args, **kwargs: calls.append(args))
    window._apply_bootstrap_payload({
        "preferences": {"avatar_id": "ai_deepseek", "active_agent_id": "agent_builtin"},
        "agents": [{"id": "agent_builtin", "name": "Mote", "is_active": True},
                   {"id": "agent_local_gemini", "name": "Gemini", "is_active": False}],
    })
    assert window._active_agent() is None
    assert window._preferences["avatar_id"] == "none"
    assert window._preferences["pinned_avatars"] == []
    assert not calls


@pytest.fixture
def connected_window(window, monkeypatch):
    monkeypatch.setenv("MOTE_SKIP_WELCOME", "1")
    window._model_catalog = {"ai_gemini": []}
    with TestClient(create_app(":memory:")) as client:
        def request(method, path, **kwargs):
            kwargs.pop("read_timeout", None)
            response = client.request(method, path, **kwargs)
            response.raise_for_status()
            return response.json()
        monkeypatch.setattr(window.api, "_request", request)
        monkeypatch.setattr(window, "_run_api", lambda work, done, **kwargs: done(work()))
        window._apply_bootstrap_payload(window.api.bootstrap())
        yield window


def test_agent_center_empty_then_one_avatar_per_connection(connected_window):
    from desktop.ui.agent_drawer import AgentHubDialog
    from desktop.ui.settings_dialog import SettingsDialog
    window = connected_window
    hub = AgentHubDialog(parent=window)
    hub.set_agents(window._agents)
    hub.set_discovered_tools([{"tool_id": "unknown", "detected": False}])
    assert hub._discover_grid.itemAtPosition(0, 0).widget().text() == "空空如也"
    assert not hub._cards
    assert not SettingsDialog(preferences=window._preferences, parent=window)._avatar_cards
    first = {"id": "agent_local_gemini", "name": "Gemini", "provider": "local_cli", "is_active": True,
             "last_check": {"status": "ok", "checked_at": "2026-12-01T10:00:00+08:00"}}
    second = {**first, "id": "agent_local_codex", "name": "ChatGPT / Codex", "is_active": False}
    window._sync_agents([first], auto_switch_avatar=True)
    assert window._preferences["pinned_avatars"] == ["ai_gemini"]
    assert window._preferences["avatar_id"] == "ai_gemini"
    window._sync_agents([first, second])
    assert set(SettingsDialog(preferences=window._preferences, parent=window)._avatar_cards) == {"ai_gemini", "ai_chatgpt"}
    hub.set_agents([first, second, {**second, "id": "agent_local_chatgpt"}])
    assert len(hub._cards) == 2
    window._sync_agents([])
    assert not window._preferences["pinned_avatars"] and window._preferences["avatar_id"] == "none"


def test_light_models_are_first_and_cli_labels_stay_out_of_requests(connected_window):
    from desktop.ui.agent_drawer import AgentHubDialog
    from desktop.ui.model_picker import ModelPicker

    window = connected_window
    hub = AgentHubDialog(parent=window)
    active = "gemini-4-neon-high"
    light = "gemini-3.1-flash-lite"
    models = [active, "gemini-4-neon-low", light]
    endpoints = {active: "local://agy?path=a", light: "local://gemini?path=b"}
    tool = {"tool_id": "gemini", "name": "Gemini", "detected": True, "can_connect": True,
            "models": models, "model_name": active, "model_endpoints": endpoints, "endpoint_url": endpoints[active]}
    hub.set_discovered_tools([tool])
    picker = hub._discover_host.findChild(ModelPicker)
    assert picker.model_id() == active and picker.itemData(0) == "gemini-4-neon-low"
    picker.setCurrentIndex(picker.findData(light))
    assert "Gemini CLI" in picker.currentText()
    selected = []
    hub.agent_quick_connect_requested.connect(lambda *args: selected.append(args))
    next(b for b in hub._discover_host.findChildren(QPushButton) if b.text() == "一键接入").click()
    assert selected == [("gemini", light)]
    page = window.chat_page
    page.set_model_catalog({"ai_gemini": models}, endpoints)
    page.set_active_agent({"id": "agent_local_gemini", "provider": "local_cli", "model_name": active})
    page.model_changed.disconnect()
    page.model_changed.connect(lambda *args: selected.append(args))
    combo = page._model_combo
    combo.setCurrentIndex(combo.findData(light))
    combo.activated.emit(combo.currentIndex())
    assert selected[-1] == ("agent_local_gemini", light)


def test_chat_optimistic_bubble_failure_and_calendar_refresh(connected_window, monkeypatch):
    window = connected_window
    page = window.chat_page
    before = list(window._messages)
    waiting = []
    with monkeypatch.context() as scoped:
        scoped.setattr(window, "_run_api", lambda work, done, **kw: waiting.append(kw))
        page.input_bar.prefill_text("添加明天上午10点看牙")
        page.input_bar._on_send()
        assert not page._typing.isHidden() and page._messages[-1]["role"] == "user"
        assert page._messages[-1]["content"] == "添加明天上午10点看牙"
        assert page._list.indexOf(page._bubbles[-1]) < page._list.indexOf(page._typing)
        mid = page._messages[-1]["id"]
        window._apply_bootstrap_payload({"messages": [dict(page._messages[-1], reply_status="pending")]})
        assert [m["id"] for m in page._messages].count(mid) == 1
        assert page._bubbles[-1].retry_btn is None
        page.input_bar.prefill_text("新草稿")
        waiting.pop()["on_error"]("Offline")
        assert page._typing.isHidden() and page._messages[-1]["reply_status"] == "failed"
        assert page._messages[-1]["reply_error"] == "Offline"
    window._apply_bootstrap_payload(window.api.bootstrap())
    assert page._messages[-1]["id"] == mid and page.input_bar.text() == "新草稿"
    page._bubbles[-1].retry_btn.click()
    assert page.input_bar.text() == "新草稿" and page._messages[-2]["id"] == mid
    assert page._bubbles[-2].retry_btn is None
    assert page._typing.isHidden() and len(page._messages) == len(before) + 2
    assert window._can_undo and window._tasks[0]["scheduled_start"][11:16] == "10:00"
    assert window._tasks[0]["title"] == "看牙"
    card = page._bubbles[-1].proposal_card()
    next(b for b in card.findChildren(QPushButton) if b.text() == "查看日历").click()
    assert window.task_page.selected_date().isoformat() == window._tasks[0]["scheduled_start"][:10]
    window._set_busy(True)
    assert page._typing.isHidden()
    window._set_busy(False)


def test_create_without_time_then_schedule_and_undo(connected_window, monkeypatch):
    window = connected_window
    page = window.task_page

    def create(dialog):
        assert not dialog._sched_toggle.isChecked() and dialog._sched_edit.isHidden()
        assert dialog._lock_box.isHidden() and dialog._details.isHidden()
        assert dialog.get_payload()["deadline"] is None
        dialog._title_edit.setText("写实验报告")
        dialog._preset_btns["plus3"].click()
        dialog._energy_btns["high"].click()
        dialog._sched_toggle.click()
        assert dialog.get_payload()["scheduled_start"][11:16] == "09:00"
        dialog._locked.click()
        dialog._sched_toggle.click()
        assert dialog._ok_btn.text() == "加入待办"
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(TaskDialog, "exec", create)
    page._open_create_dialog(9)
    task, = window._tasks
    assert not task["scheduled_start"] and not task["locked"] and task["energy_required"] == "high"
    assert page.selected_date().isoformat() == task["deadline"][:10]
    page._schedule_btn.click()
    scheduled, = window._tasks
    assert scheduled["id"] == task["id"] and scheduled["scheduled_start"]
    assert page.selected_date().isoformat() == scheduled["scheduled_start"][:10]
    window._undo_btn.click()
    assert window._tasks == [task]


def test_quick_batch_and_onboarding_use_preview(connected_window):
    window = connected_window
    window._on_task_quick_batch({"text": "Review slides 30m; Buy milk 15m",
                                 "default_start": "2029-04-03T09:00:00+08:00"})
    proposal = window._messages[-1]["proposal"]
    assert len(proposal["diffs"]) == 2 and not window.api.bootstrap()["tasks"]
    window._on_proposal_dismiss(proposal["id"])
    dialog = OnboardingDialog(rhythm={"preferred_window": "flexible", "max_block_minutes": 30}, parent=window)
    dialog.set_extracted_drafts([{"title": "Task", "estimated_minutes": 25}])
    window._onboarding_dlg = dialog
    dialog._go(2)
    dialog.onboarding_finished.connect(window._on_onboarding_finished)
    dialog._finish()
    proposal = window._messages[-1]["proposal"]
    assert not window.api.bootstrap()["preferences"]["onboarding_completed"]
    window._on_proposal_apply(proposal["id"])
    boot = window.api.bootstrap()
    assert [t["title"] for t in boot["tasks"]] == ["Task"]
    assert boot["preferences"]["preferred_window"] == "flexible" and boot["can_undo"]


def test_stale_preview_recalculate_then_apply(connected_window):
    window = connected_window
    task = window.api.create_task({"title": "Call"})
    start = "2029-04-03T09:00:00+08:00"
    window._on_task_quick_batch({"text": "Read 30m", "default_start": start})
    old = window._messages[-1]["proposal"]
    window.chat_page.input_bar.prefill_text("unsent draft")
    window._on_task_edit(task["id"], {"scheduled_start": start})

    def actions():
        card = window.chat_page._bubbles[-1].proposal_card()
        return {button.text(): button for button in card.findChildren(QPushButton)}

    assert old["stale"] and "应用方案" not in actions()
    actions()["重新排期"].click()
    new = window._messages[-1]["proposal"]
    assert new["id"] != old["id"] and not new["stale"]
    assert new["diffs"][0]["before_summary"] == old["diffs"][0]["after_summary"]
    assert len(window.api.bootstrap()["tasks"]) == 1
    assert window.chat_page.input_bar.text() == "unsent draft"
    actions()["应用方案"].click()
    assert len(window._tasks) == 2 and window._can_undo
    window._on_undo()
    assert [t["id"] for t in window._tasks] == [task["id"]]


def test_onboarding_preserves_short_and_long_durations_when_switching_language(window):
    dialog = OnboardingDialog(parent=window)
    dialog.set_extracted_drafts([{"title": "Pay bill", "estimated_minutes": 2},
                                 {"title": "Prepare course", "estimated_minutes": 810}])
    dialog.set_language("en")
    result = []
    dialog.onboarding_finished.connect(result.append)
    dialog._finish()
    assert [d["estimated_minutes"] for d in result[0]["confirmed_drafts"]] == [2, 810]


def test_inline_edit_live_feedback_cancel_and_apply(connected_window):
    window = connected_window
    start = "2029-04-03T09:00:00+08:00"
    deadline = "2029-04-03T09:45:35+08:00"
    message = window.api.preview_batch([{"title": "Read", "estimated_minutes": 60},
                                        {"title": "Write", "estimated_minutes": 75, "deadline": deadline}], start=start)
    window._show_batch_preview(message)
    window.chat_page.input_bar.prefill_text("unsent draft")
    old = message["proposal"]
    first, second = [diff["task_id"] for diff in old["diffs"]]

    def card():
        return window.chat_page._bubbles[-1].proposal_card()

    def actions():
        return {button.text(): button for button in card().findChildren(QPushButton)}

    def wait_for_preview():
        deadline = time.monotonic() + 2
        while not actions()["更新预览"].isEnabled() and time.monotonic() < deadline:
            QTest.qWait(20)
        assert actions()["更新预览"].isEnabled()

    actions()["处理冲突"].click()
    assert "应用方案" not in actions() and not actions()["更新预览"].isEnabled()
    card().findChild(QCheckBox).click()
    wait_for_preview()
    assert card().edits()[second]["deadline"] is None
    actions()["取消修改"].click()
    assert window.api.bootstrap()["messages"][-1]["proposal"] == old
    actions()["处理冲突"].click()
    card().findChild(QComboBox).setCurrentText("P0")
    earlier = card().edits()
    card().findChild(QSpinBox).setValue(45)
    window.chat_page.show_trial(old["id"], earlier, old)
    assert not actions()["更新预览"].isEnabled()
    wait_for_preview()
    assert len(window.api.bootstrap()["messages"]) == len(window._messages)
    assert card().edits()[second]["deadline"] == deadline
    assert "无法" not in card()._trial_labels[second].text()
    assert "试排" in card()._trial_labels[first].text()
    assert card()._trial_tags[second].text() == "可排入"
    window.api.create_task({"title": "Added in a second window"})
    window._refresh_all_state()
    window._toggle_language()
    window._toggle_language()
    assert card().edits()[second]["estimated_minutes"] == 45
    window.api.delete_task(window._tasks[0]["id"])
    window._refresh_all_state()
    wait_for_preview()
    assert not window.api.bootstrap()["tasks"]
    actions()["更新预览"].click()
    assert window._messages[-1]["proposal"]["id"] != old["id"]
    assert not window.api.bootstrap()["tasks"] and "处理冲突" not in actions()
    assert window.chat_page.input_bar.text() == "unsent draft"
    actions()["应用方案"].click()
    assert "编辑" not in actions()
    task = next(t for t in window._tasks if t["id"] == second)
    assert task["priority"] == "P0" and task["estimated_minutes"] == 45 and task["deadline"] == deadline


def test_single_edit_preserves_calendar_and_chat(connected_window, monkeypatch):
    window = connected_window
    for title in ("Read", "Write"):
        window.api.create_task({"title": title})
    window._apply_bootstrap_payload(window.api.bootstrap())
    window.chat_page.input_bar.prefill_text("unsent draft")
    date = window.task_page.selected_date()
    scroll = window.task_page._tt_scroll.verticalScrollBar()
    scroll_position = scroll.value()
    unchanged = next(c for c in window.task_page.findChildren(TaskCardWidget) if c.task()["title"] == "Write")
    monkeypatch.setattr(window.api, "bootstrap", lambda: pytest.fail("Unexpected full reload"))
    window._on_task_edit(window._tasks[0]["id"], {"title": "Read chapter 2"})
    cards = window.task_page.findChildren(TaskCardWidget)
    assert unchanged in cards and any(c.task()["title"] == "Read chapter 2" for c in cards)
    assert window.task_page.selected_date() == date and scroll.value() == scroll_position
    assert window.chat_page.input_bar.text() == "unsent draft"


def test_show_trial_card_click_failed_agent_settings_zero_and_undo_shortcut(window, app, monkeypatch):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QLabel, QLineEdit
    from desktop.ui.agent_drawer import AgentHubDialog
    from desktop.ui.settings_dialog import SettingsDialog
    from desktop.ui.task_widgets import _ClickableSlotZone

    window.chat_page.set_messages([
        {"id": "msg_1", "role": "user", "content": "hi", "reply_status": "failed", "reply_error": "err"},
        {"id": "msg_2", "role": "assistant", "content": "ok", "proposal": {
            "id": "prop_1", "summary": "s", "status": "pending",
            "operations": [{"op": "CREATE_TASK", "task_id": "t1", "title": "A", "priority": "P2", "estimated_minutes": 30, "reason": "r"}],
            "diffs": [{"task_id": "t1", "title": "A", "change_type": "added", "before_summary": "", "after_summary": "10:00", "risk_flag": "none"}],
        }},
    ])
    window.chat_page.show_trial("prop_1", {}, None)
    window._busy_requests = 1
    window._can_undo = True
    window._set_busy(True)
    assert not window.chat_page._bubbles[0].retry_btn.isEnabled()
    assert not window._demo_btn.isEnabled() and not window.task_page._add_btn.isEnabled()
    assert not window.chat_page._agent_btn.isEnabled()
    assert not window.task_page._avatar_grid_host.isEnabled() and not window.task_page._rail2_agent_btn.isEnabled()
    assert not window.chat_page.input_bar._mic_btn.isEnabled() and not window._undo_btn.isEnabled()
    window.chat_page.set_messages([
        {"id": "msg_3", "role": "user", "content": "again", "reply_status": "failed", "reply_error": "err"},
        {"id": "msg_4", "role": "assistant", "content": "ok", "proposal": {
            "id": "prop_2", "summary": "s", "status": "pending",
            "operations": [{"op": "CREATE_TASK", "task_id": "t2", "title": "B", "priority": "P2", "estimated_minutes": 30, "reason": "r"}],
            "diffs": [{"task_id": "t2", "title": "B", "change_type": "added", "before_summary": "", "after_summary": "11:00", "risk_flag": "none"}],
        }},
    ])
    assert not window.chat_page._bubbles[0].retry_btn.isEnabled()
    assert not window.chat_page._bubbles[1].proposal_card().isEnabled()
    window._busy_requests = 0
    window._set_busy(False)

    zone = _ClickableSlotZone(title="M", time_range="8-12", accent="#000", soft_bg="#fff", default_hour=9, empty_hint="h", horizontal=False)
    card = TaskCardWidget({"id": "t1", "title": "Hello", "priority": "P2", "estimated_minutes": 30}, parent=zone)
    zone.add_card(card)
    zone.resize(500, 200)
    zone.show()
    app.processEvents()
    hits = []
    zone.blank_clicked.connect(hits.append)
    lbl = next(l for l in card.findChildren(QLabel) if l.text() == "P2")
    pos = QPointF(lbl.width() / 2, lbl.height() / 2)
    QApplication.sendEvent(lbl, QMouseEvent(QMouseEvent.Type.MouseButtonRelease, pos, lbl.mapToGlobal(pos),
                                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert hits == []
    zone.close()
    zone.deleteLater()

    hub = AgentHubDialog(parent=window)
    failed_local = {"id": "agent_local_gemini", "name": "Gemini", "provider": "local_cli", "model_name": "g1",
                    "endpoint_url": "local://agy?path=a", "last_check": {"status": "auth", "checked_at": "2026-12-12T10:00:00+08:00"}}
    failed_custom = {"id": "agent_c", "name": "MyGPT", "provider": "openai_compatible",
                     "last_check": {"status": "auth", "checked_at": "2026-12-12T10:00:00+08:00"}}
    legacy_local_api = {"id": "agent_local_deepseek", "name": "DeepSeek", "provider": "openai_compatible", "last_check": None}
    hub.set_agents([failed_local, failed_custom, legacy_local_api])
    assert len(hub._cards) == 2 and hasattr(hub._cards[1], "key_btn")
    hub.set_discovered_tools([{"tool_id": "gemini", "name": "Gemini", "detected": True, "can_connect": True,
                               "models": ["g1"], "model_name": "g1", "endpoint_url": "local://agy?path=a"}])
    assert any(b.text() == "一键接入" and b.isEnabled() for b in hub._discover_host.findChildren(QPushButton))
    ok_legacy = {**failed_local, "endpoint_url": r"local://agy?path=C:\bin\agy.exe",
                 "last_check": {"status": "ok", "checked_at": "2026-12-12T10:00:00+08:00"}}
    hub.set_agents([ok_legacy])
    hub.set_discovered_tools([{"tool_id": "gemini", "name": "Gemini", "detected": True, "can_connect": True,
                               "models": ["g1"], "model_name": "g1", "endpoint_url": "local://agy?path=C%3A%5Cbin%5Cagy.exe"}])
    assert any(b.text() == "已接入" and not b.isEnabled() for b in hub._discover_host.findChildren(QPushButton))

    codex_ok = {"id": "agent_local_codex", "name": "Codex", "provider": "local_cli", "model_name": "c1",
                "endpoint_url": "local://codex?path=c", "is_active": False,
                "last_check": {"status": "ok", "checked_at": "2026-12-12T10:00:00+08:00"}}
    gem_ok = {**ok_legacy, "is_active": True}
    window._agent_dlg = hub
    window._sync_agents([gem_ok, codex_ok], auto_switch_avatar=True)
    calls = {"tt": 0, "wk": 0, "r2": 0, "disc": 0, "api": 0}
    def _count(obj, attr, key):
        orig = getattr(obj, attr)
        def wrapped(*a, **kw):
            calls[key] += 1
            return orig(*a, **kw)
        return wrapped
    with monkeypatch.context() as mp:
        mp.setattr(window.task_page, "_render_center_timetable", _count(window.task_page, "_render_center_timetable", "tt"))
        mp.setattr(window.task_page, "_render_week_strip", _count(window.task_page, "_render_week_strip", "wk"))
        mp.setattr(window.task_page, "_render_right_rail2", _count(window.task_page, "_render_right_rail2", "r2"))
        mp.setattr(hub, "_render_discovered", _count(hub, "_render_discovered", "disc"))
        mp.setattr(window, "_run_api", lambda *a, **kw: calls.__setitem__("api", calls["api"] + 1))
        window._on_agent_activate("agent_local_gemini")
        assert calls["api"] == 0
        window._pending_chat = {"id": "in_flight"}
        window._on_agent_activate("agent_local_codex")
        window._on_quick_avatar_select("ai_chatgpt")
        window.open_agent_hub()
        window._on_agent_model_change("agent_local_gemini", "g2")
        assert calls["api"] == 0
        window._pending_chat = None
        window._sync_agents([{**gem_ok, "is_active": False}, {**codex_ok, "is_active": True}], auto_switch_avatar=True)
    assert calls["tt"] == 0 and calls["wk"] == 0 and calls["r2"] == 1 and calls["disc"] == 0
    assert "Codex" in window.task_page._rail2_agent_lbl.text()
    window._agent_dlg = None
    window.chat_page.set_messages([
        {"id": "m_mod", "role": "assistant", "content": "hi", "agent_name": "Gemini", "model_name": "gemini-4-hydrogen-high"},
        {"id": "m_old", "role": "assistant", "content": "old"},
    ])
    mod_texts = [l.text() for l in window.chat_page._bubbles[0].findChildren(QLabel)]
    old_texts = [l.text() for l in window.chat_page._bubbles[1].findChildren(QLabel)]
    assert "Gemini" in mod_texts and "gemini-4-hydrogen-high" in mod_texts and "Mote" in old_texts

    # MACP shield / protocol UI is hidden while strict_constraints remains enabled by default.
    assert hub._proto_badge.isHidden() and not hub._tabs.isTabVisible(2) and hub._bench_card.isHidden()
    assert hub._cards[0].toggle.isHidden() and hub._cards[0].bench_btn.isHidden()
    assert window.chat_page._strict_badge.isHidden()
    window.chat_page.set_messages([{
        "id": "m_prop", "role": "assistant", "content": "ok", "proposal": {
            "id": "prop_s", "summary": "s", "status": "pending",
            "operations": [{"op": "CREATE_TASK", "task_id": "t9", "title": "X", "priority": "P2", "estimated_minutes": 30, "reason": "r"}],
            "diffs": [{"task_id": "t9", "title": "X", "change_type": "added", "before_summary": "", "after_summary": "10:00", "risk_flag": "none"}],
            "compliance": {"agent_id": "a", "agent_name": "A", "raw_valid_json": True, "repair_attempts": 0, "fallback_used": False, "score": 100, "latency_ms": 1, "violations": []},
        },
    }])
    assert not window.chat_page._bubbles[0].findChildren(QPushButton, "ShieldCard")
    from PySide6.QtWidgets import QFrame
    assert not window.chat_page._bubbles[0].findChildren(QFrame, "ShieldCard")

    # Voice helper: requests permission, prefills input (appending) without auto-sending, stops cleanly.
    from desktop import main_window as mw_mod
    from PySide6.QtCore import QObject, Signal
    sent_calls = []
    denied_reasons = []
    worker_events = []

    class _StubVoiceWorker(QObject):
        status_changed = Signal(str)
        transcribed = Signal(str, float)
        failed = Signal(str)
        finished = Signal()
        def __init__(self, lang="zh", parent=None, *, continuous=False):
            super().__init__(parent)
            assert not continuous
            self.stage = "recording"
            self._running = True
        def isRunning(self): return self._running
        def start(self): worker_events.append("start")
        def stop_and_transcribe(self):
            worker_events.append("stop_and_transcribe")
            self._running = False
            self.transcribed.emit("明天两点上SAT课", 1.5)
            self.finished.emit()
        def stop_listening(self):
            worker_events.append("stop_listening")
            self._running = False
            self.finished.emit()

    with monkeypatch.context() as mp:
        mp.setattr(window, "_send_chat_message", lambda *a, **kw: sent_calls.append(a))
        mp.setattr(window, "_show_mic_denied", lambda r: denied_reasons.append(r))
        mp.setattr(mw_mod, "request_microphone_permission", lambda ok, no: no("denied"))
        window._on_voice_toggled(True)
        assert denied_reasons == ["denied"]
        mp.setattr(mw_mod, "request_microphone_permission", lambda ok, no: ok())
        mp.setattr(mw_mod, "VoiceDictationWorker", _StubVoiceWorker)
        window.chat_page.input_bar.prefill_text("备注:")
        window._on_voice_toggled(True)
        window._on_voice_toggled(False)
        assert worker_events == ["start", "stop_and_transcribe"]
        assert window.chat_page.input_bar.text() == "备注: 明天两点上SAT课"
        assert sent_calls == []
        # Cancel during download aborts without transcribing.
        worker_events.clear()
        window._on_voice_toggled(True)
        window._voice_worker.stage = "downloading"
        window._on_voice_toggled(False)
        assert worker_events == ["start", "stop_listening"]

    assert SettingsDialog({"break_minutes": 0}, parent=window)._break_row.value() == 0

    edit = QLineEdit(window)
    edit.insert("abc")
    called = []
    window._on_undo = lambda: called.append(True)
    with monkeypatch.context() as mp:
        mp.setattr(QApplication, "focusWidget", staticmethod(lambda: edit))
        window._on_undo_shortcut()
        assert edit.text() == "" and not called
        mp.setattr(QApplication, "focusWidget", staticmethod(lambda: None))
        window._on_undo_shortcut()
        assert called == [True]

    authed = MoteMainWindow(api_token="tok-123")
    assert authed.api._headers == {"X-Mote-Token": "tok-123"}
    authed.close()
    authed.deleteLater()
    app.processEvents()


def test_standard_mode_default_welcome_picker_settings_and_vendor_icons(connected_window, monkeypatch):
    from desktop.ui.settings_dialog import SettingsDialog
    from desktop.ui.vendor_icons import VENDOR_META, vendor_pixmap
    from desktop.ui.welcome_dialog import QuickWelcomeDialog

    window = connected_window
    assert window._ui_mode == "standard"
    assert not window._brand_logo.isHidden() and window._mini_pet.isHidden()
    assert not window.task_page.focus_card().isHidden()
    assert window.task_page._pet_card.isHidden() and window.task_page._right_rail2.isHidden()
    assert window.task_page._is_horiz_cal()
    assert "AI 娘" not in window.windowTitle()

    # Patting is disabled in standard mode.
    patted = []
    with monkeypatch.context() as mp:
        mp.setattr(window, "_run_api", lambda *a, **kw: patted.append(a))
        window._on_pet_patted()
    assert patted == []

    # Focus timer transitions cleanly (English & Chinese labels).
    fc = window.task_page.focus_card()
    fc.set_state([], {}, max_block_minutes=25, lang="en")
    assert fc._toggle_btn.text() == "Start Focus" and fc._clock.text() == "25:00"
    fc.start_for_task({"id": "t1", "title": "SAT Prep", "estimated_minutes": 30})
    assert fc._running and fc._clock.text() == "30:00" and "SAT Prep" in fc._target_lbl.full_text()
    fc.stop_timer()

    # All vendor brand icons render crisply.
    for bid in (*VENDOR_META.keys(), "none", "custom"):
        pm = vendor_pixmap(bid, 32, 2.0)
        assert not pm.isNull() and pm.width() == 64

    # First-launch welcome picker defaults to standard and allows choosing AI-chan mode.
    seen = []
    w_std = QuickWelcomeDialog(lang="zh", parent=window)
    assert w_std._ui_mode == "standard"
    w_std.completed.connect(seen.append)
    w_std._on_start()
    assert seen[-1]["ui_mode"] == "standard"

    w_comp = QuickWelcomeDialog(lang="zh", parent=window)
    w_comp.completed.connect(seen.append)
    w_comp._select_mode("companion")
    w_comp._on_skip()
    assert seen[-1] == {"ui_mode": "companion", "onboarding_completed": True}

    # Settings hides AI-chan avatar section in standard mode (keeps click particle effects) and saves ui_mode.
    dlg = SettingsDialog(preferences={"ui_mode": "standard", "unlocked_avatars": ["ai_gemini"]}, parent=window)
    assert dlg._sec_avatar.isHidden() and not dlg._sec_fx.isHidden() and dlg._co_row_host.isHidden()
    dlg._mode_row._pick("companion")
    assert not dlg._sec_avatar.isHidden() and not dlg._sec_fx.isHidden() and not dlg._co_row_host.isHidden()
    saved = []
    dlg.settings_saved.connect(saved.append)
    dlg._on_save()
    assert saved[0]["ui_mode"] == "companion"

    # Applying companion mode toggles back cleanly.
    window._on_settings_saved({"ui_mode": "companion"})
    assert window._ui_mode == "companion"
    assert window._brand_logo.isHidden()
    assert not window.task_page._pet_card.isHidden() and not window.task_page._right_rail2.isHidden()
    assert window.task_page.focus_card().isHidden()
    window._on_settings_saved({"ui_mode": "standard"})
    assert window._ui_mode == "standard"


def _capture_report(window, monkeypatch):
    def capture(dialog):
        assert dialog.quick
        dialog._text_edit.setPlainText("周五前交课程报告 50 分钟 P1，要求：列出观点，补充证据和参考资料\n周六 18:00 前准备小组展示 30 分钟 P2")
        dialog._next_btn.click()
        assert len(dialog._rows) == 2 and not dialog._next_btn.isEnabled()
        report, slides = dialog._rows
        assert "证据" in report.notes.text()
        assert report._needs_check and not slides._needs_check
        report.include.setChecked(False)
        assert dialog._next_btn.isEnabled()
        slides.include.setChecked(False)
        assert not dialog._next_btn.isEnabled()
        report.include.setChecked(True)
        assert not dialog._next_btn.isEnabled()
        # Setting a precise deadline counts as verification.
        report.due.setDateTime(report.due.dateTime().addSecs(-21540))
        assert report.confirm.isChecked() and dialog._next_btn.isEnabled()
        dialog._next_btn.click()
        return dialog.result()

    prefs = window.api.bootstrap()["preferences"]
    monkeypatch.setattr(OnboardingDialog, "exec", capture)
    window.task_page._capture_btn.click()
    assert not window.api.bootstrap()["tasks"]
    preview = window._messages[-1]["proposal"]
    window._on_proposal_apply(preview["id"])
    state = window.api.bootstrap()
    assert len(state["tasks"]) == 1 and state["preferences"] == prefs
    task = state["tasks"][0]
    assert "18:00" in task["deadline"] and "证据" in task["notes"]
    return task


def test_capture_requires_review_before_commit_and_supports_undo(connected_window, monkeypatch):
    window = connected_window
    _capture_report(window, monkeypatch)
    window._on_undo()
    assert not window.api.bootstrap()["tasks"]


def test_next_steps_budget_save_resume_and_finish(connected_window, monkeypatch):
    from desktop.ui.next_steps import NextStepsDialog

    window = connected_window
    report = _capture_report(window, monkeypatch)
    original_start = report["scheduled_start"]
    def start(dialog):
        assert [s["minutes"] for s in dialog.values()] == [15, 25, 10]
        dialog.budget.setValue(10)
        assert not dialog.start.isEnabled() and dialog.save.isEnabled()
        dialog.budget.setValue(60)
        dialog.rows[0][1].setText("  ")
        assert not dialog.start.isEnabled() and not dialog.save.isEnabled()
        dialog.rows[0][1].setText("提出观点")
        dialog.start.click()
        return dialog.result()

    monkeypatch.setattr(NextStepsDialog, "exec", start)
    window.task_page._steps_btn.click()
    card = window.task_page.focus_card()
    assert card._running and card._remaining == 900
    assert card._pinned_task == (report["id"], "提出观点")

    def save(dialog):
        assert dialog.values()[0]["title"] == "提出观点"
        dialog.rows[0][0].setChecked(True)
        dialog.rows[2][3].click()
        assert not dialog.selector.isEnabled()
        dialog.save.click()
        return dialog.result()

    monkeypatch.setattr(NextStepsDialog, "exec", save)
    window.task_page._steps_btn.click()
    task = window.api.bootstrap()["tasks"][0]
    assert task["steps"][0]["done"] and task["steps"][1]["minutes"] == 10
    assert task["status"] == "in_progress" and task["scheduled_start"] == original_start
    assert not card._running and card._pinned_task is None

    def finish(dialog):
        for check, *_ in dialog.rows:
            check.setChecked(True)
        dialog.start.click()
        return dialog.result()

    monkeypatch.setattr(NextStepsDialog, "exec", finish)
    window.task_page._steps_btn.click()
    assert window.api.bootstrap()["tasks"][0]["status"] == "done"


def test_radar_labels_real_due_date_and_excludes_undated_work(window):
    from PySide6.QtWidgets import QLabel
    from desktop.ui.task_widgets import _DdlRadarCard
    from desktop.ui.theme import now_local

    start = now_local().replace(year=2030, month=1, day=2, hour=10, minute=0)
    task = dict(id="r", title="Report", priority="P1", status="todo", scheduled_start=start.isoformat())
    page = window.task_page
    page._tasks = [task, dict(task, id="2", deadline=start.replace(day=5, hour=18).isoformat())]
    page._render_radar()
    card = page._radar_list_lay.itemAt(0).widget()
    assert isinstance(card, _DdlRadarCard)
    assert page._rail2_radar_badge.text() == "1"
    assert any("01/05 18:00" in w.text() for w in card.findChildren(QLabel))


def test_recommendations_ignore_completed_and_future_fixed_appointments():
    from datetime import timedelta
    from desktop.ui.next_steps import ranked_tasks, suggested_steps
    from desktop.ui.theme import now_local

    now = now_local()
    task = dict(title="Homework", status="todo", estimated_minutes=20, priority="P1")
    future = (now + timedelta(hours=2)).isoformat()
    tasks = [
        dict(task, id="fixed", locked=True, scheduled_start=future),
        dict(task, id="closed", status="done"), dict(task, id="normal"),
        dict(task, id="due", priority="P3", deadline=future),
        dict(task, id="now", scheduled_start=now.isoformat(), scheduled_end=future),
    ]
    assert [t["id"] for t in ranked_tasks(tasks, now)] == ["now", "due", "normal"]
    for minutes in (5, 14, 15, 29, 30, 50, 115):
        steps = suggested_steps(dict(task, estimated_minutes=minutes), "en")
        assert all(s["title"] and s["minutes"] > 0 for s in steps)
        assert sum(s["minutes"] for s in steps) == minutes


def test_compact_proposal_keeps_apply_visible_and_undo_is_atomic(connected_window, app):
    from datetime import timedelta
    from PySide6.QtCore import Qt
    from desktop.ui.theme import now_local, to_iso

    window = connected_window
    window.resize(1180, 744)
    window.show()
    window.activateWindow()
    start = (now_local() + timedelta(days=7)).replace(hour=10, minute=0, second=0, microsecond=0)
    window._on_task_quick_batch({"text": "Review slides 30m; Buy milk 15m", "default_start": to_iso(start)})
    QTest.qWait(300)
    chat = window.chat_page
    assert chat.isVisible() and not window.api.bootstrap()["tasks"]
    window.resize(814, 522)
    app.processEvents()
    card = chat._bubbles[-1].proposal_card()
    apply = next(b for b in card.findChildren(QPushButton) if b.text().strip() == "应用方案" and b.isVisible())
    viewport = chat._scroll.viewport()
    assert viewport.rect().contains(apply.mapTo(viewport, apply.rect().center()))
    QTest.mouseClick(apply, Qt.MouseButton.LeftButton)
    QTest.qWait(300)
    assert window.task_page.isVisible() and len(window.api.bootstrap()["tasks"]) == 2
    assert window._undo_btn.isHidden()
    QTest.keyClick(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert not window.api.bootstrap()["tasks"]


def _chat_actions(window, index=-1):
    card = window.chat_page._bubbles[index].proposal_card()
    return {b.text(): b for b in card.findChildren(QPushButton) if not b.isHidden() and b.isEnabled()}


def test_chat_delete_review_and_undo_target(connected_window):
    from PySide6.QtWidgets import QLabel

    w = connected_window
    w._on_chat_send("添加整理作品集30分钟")
    initial = w.api.bootstrap()
    assert "撤销本次" in _chat_actions(w)
    w._on_chat_send("删除整理作品集")
    assert w.api.bootstrap()["tasks"] == initial["tasks"]
    assert set(_chat_actions(w)) == {"确认删除", "暂不需要"}
    from PySide6.QtCore import Qt
    QTest.keyClick(_chat_actions(w)["确认删除"], Qt.Key.Key_Escape)
    assert w._messages[-1]["proposal"]["status"] == "dismissed"
    assert w.api.bootstrap()["undoable_proposal_id"] == initial["undoable_proposal_id"]
    w._on_chat_send("删除整理作品集")
    _chat_actions(w)["确认删除"].click()
    assert not w.api.bootstrap()["tasks"]
    assert "撤销本次" not in _chat_actions(w, -5)
    assert set(_chat_actions(w)) == {"撤销本次"}
    _chat_actions(w)["撤销本次"].click()
    assert w.api.bootstrap()["tasks"] == initial["tasks"]
    card = w.chat_page._bubbles[-1].proposal_card()
    labels = [l.text() for l in card.findChildren(QLabel)]
    assert "已恢复" in labels and "No task" not in labels
    assert "撤销本次" not in _chat_actions(w)
    assert "撤销本次" in _chat_actions(w, -5)
    _chat_actions(w, -5)["撤销本次"].click()
    assert not w._tasks and not w._can_undo


def test_chat_refresh_and_manual_edit_invalidation(connected_window):
    w = connected_window
    w._on_chat_send("添加整理作品集30分钟")
    w._on_chat_send("把整理作品集推到明天")
    assert "应用方案" in _chat_actions(w)
    w._on_task_edit(w._tasks[0]["id"], {"notes": "保留手动内容"})
    assert not w._can_undo and "撤销本次" not in _chat_actions(w, -3)
    assert set(_chat_actions(w)) == {"暂不需要", "重新预览"}
    before = w.api.bootstrap()["tasks"]
    _chat_actions(w)["重新预览"].click()
    assert not w._can_undo and w._tasks == before
    assert w._messages[-2]["proposal"]["replaced_by"] == w._messages[-1]["proposal"]["id"]
    _chat_actions(w)["应用方案"].click()
    assert w._tasks[0]["scheduled_start"] != before[0]["scheduled_start"]
    _chat_actions(w)["撤销本次"].click()
    assert w._tasks == before and not w._can_undo


def test_calendar_push_with_deadline_keeps_original_slot(connected_window):
    w = connected_window
    w._on_chat_send("添加明天整理作品集30分钟")
    first = w.api.bootstrap()
    w._on_task_push_tomorrow(first["tasks"][0]["id"])
    after = w.api.bootstrap()
    assert after["tasks"] == first["tasks"]
    assert after["undoable_proposal_id"] == first["undoable_proposal_id"]
    assert after["messages"][-1]["proposal"]["status"] == "pending"


def test_legacy_deleted_row_displays_restoration(window):
    from PySide6.QtWidgets import QLabel
    from desktop.ui.chat_widgets import ProposalDiffCard

    card = ProposalDiffCard({
        "id": "legacy", "status": "undone",
        "operations": [{"op": "DELETE_TASK", "task_id": "t1"}],
        "diffs": [{"task_id": "t1", "title": "Read", "change_type": "updated",
                   "before_summary": "Read 10:00", "after_summary": "No task"}],
    }, lang="en", parent=window)
    labels = [l.text() for l in card.findChildren(QLabel)]
    assert "Restored" in labels and "No task" not in labels and "Read 10:00" in labels



def test_editor_keeps_the_version_it_opened_with(connected_window, monkeypatch):
    from desktop.api_client import ApiWorker

    w = connected_window
    task = w.api.create_task({"title": "英语作业", "estimated_minutes": 45})
    w._apply_bootstrap_payload(w.api.bootstrap())
    latest, errors = [], []

    def edit(dialog):
        dialog._title_edit.setText("旧窗口的改动")
        latest.append(w.api.update_task(task["id"], {"title": "英语练习", "locked": True}))
        w._apply_bootstrap_payload(w.api.bootstrap())
        return QDialog.DialogCode.Accepted

    def run_api(work, done, *, on_error=None, **_):
        worker = ApiWorker(work)
        worker.succeeded.connect(done)
        worker.failed.connect(errors.append)
        if on_error:
            worker.failed.connect(on_error)
        worker.run()

    monkeypatch.setattr(TaskDialog, "exec", edit)
    monkeypatch.setattr(w, "_run_api", run_api)
    w.task_page._open_edit_dialog(task)
    assert len(errors) == 1 and errors[0].startswith("HTTP 409:")
    assert w.api.bootstrap()["tasks"] == w._tasks == latest
