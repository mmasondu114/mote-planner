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
        waiting.pop()["on_error"]("Offline")
        assert page._typing.isHidden() and page._messages == before
        assert page.input_bar.text() == "添加明天上午10点看牙"
    page.input_bar._on_send()
    assert page._typing.isHidden() and len(page._messages) == len(before) + 2
    assert window._can_undo and window._tasks[0]["scheduled_start"][11:16] == "10:00"
    assert window._tasks[0]["title"] == "看牙"
    card = page._bubbles[-1].proposal_card()
    next(b for b in card.findChildren(QPushButton) if b.text() == "查看日历").click()
    assert window.task_page.selected_date().isoformat() == window._tasks[0]["scheduled_start"][:10]
    window._set_busy(True)
    assert page._typing.isHidden()
    window._set_busy(False)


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

    actions()["处理冲突"].click()
    assert "应用方案" not in actions() and not actions()["更新预览"].isEnabled()
    card().findChild(QCheckBox).click()
    QTest.qWait(320)
    assert card().edits()[second]["deadline"] is None
    assert actions()["更新预览"].isEnabled()
    actions()["取消修改"].click()
    assert window.api.bootstrap()["messages"][-1]["proposal"] == old
    actions()["处理冲突"].click()
    card().findChild(QComboBox).setCurrentText("P0")
    earlier = card().edits()
    card().findChild(QSpinBox).setValue(45)
    window.chat_page.show_trial(old["id"], earlier, old)
    assert not actions()["更新预览"].isEnabled()
    QTest.qWait(320)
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
    QTest.qWait(320)
    assert not window.api.bootstrap()["tasks"] and actions()["更新预览"].isEnabled()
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
