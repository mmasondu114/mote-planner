"""Exercise voice-first navigation and capture without opening a microphone."""

import ctypes
import os
import threading
import wave
from array import array
from datetime import timedelta

import pytest
from PySide6.QtCore import QDate, QMimeData, QObject, Qt, QUrl, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from desktop import main_window, voice_helper as speech
from desktop.ui.theme import now_local
from desktop.ui.voice_ui import DictationButton


class Recorder(QObject):
    status_changed = Signal(str)
    level_changed = Signal(float)
    transcribed = Signal(str, float)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, lang, parent, audio_path=None, continuous=False):
        super().__init__(parent)
        self.audio_path = audio_path
        self.cancelled = False
        self.continuous = continuous
        self.stage = "init"

    def start(self):
        self.stage = "transcribing" if self.audio_path else "conversation" if self.continuous else "recording"
        self.status_changed.emit(self.stage)

    def stop_and_transcribe(self):
        self.stage = "transcribing"
        self.status_changed.emit(self.stage)

    def stop_listening(self):
        self.cancelled = True

    def finish(self, text):
        self.transcribed.emit(text, 1.5)
        self.finished.emit()


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch):
    old_motion = app.property("reduceMotion")
    app.setProperty("reduceMotion", True)
    monkeypatch.setattr(main_window.MoteMainWindow, "load_bootstrap", lambda self: None)
    monkeypatch.setattr(main_window, "VoiceDictationWorker", Recorder)
    monkeypatch.setattr(main_window, "request_microphone_permission", lambda yes, no: yes())
    widget = main_window.MoteMainWindow()
    monkeypatch.setattr(widget, "_run_api", lambda *a, **kw: None)
    widget.resize(1190, 740)
    widget.show()
    widget.activateWindow()
    app.processEvents()
    yield widget
    if widget._voice_worker:
        widget._voice_worker.finished.emit()
    widget.close()
    widget.deleteLater()
    app.processEvents()
    app.setProperty("reduceMotion", old_motion)


def test_initial_page_native_frame_and_sidebar(app, window):
    chat = window.chat_page
    assert not window.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert chat.isVisible() and chat.input_bar._mic_btn.isVisible()
    assert window._voice_worker is None and not chat.input_bar._recording
    assert not chat.plan.isVisible() and window.task_page.isVisible() and window.overview.isVisible()
    QTest.mouseClick(window._chat_zoom, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert chat.plan.isVisible()
    window.resize(814, 522)
    app.processEvents()
    assert not chat.plan.isVisible()
    window._inspector_btn.click()
    app.processEvents()
    assert chat.plan.isVisible() and chat.input_bar._mic_btn.isVisible()
    assert chat.input_bar.width() <= chat._pane.width()
    day = now_local().date()
    window.task_page.set_tasks(
        [
            dict(
                id="read",
                title="Read",
                category="study",
                status="todo",
                priority="P2",
                estimated_minutes=30,
                deadline=now_local().isoformat(),
            )
        ]
    )
    assert "Read" in chat.plan.rows.itemAt(0).widget().accessibleName()
    chat.plan.forward.click()
    assert chat.plan._date > day
    chat.plan.date_btn.click()
    assert chat.plan._date == day
    chat.plan.play.click()
    timer = window.task_page.focus_card()
    assert timer._running and chat.plan._running
    chat.plan.calendar_btn.click()
    assert window.task_page.isVisible() and window.task_page._view_mode == "day"
    window._tab_chat_btn.click()
    assert chat.plan._running and chat.plan.clock.text() == timer._clock.text()
    chat.plan.play.click()
    assert not timer._running


@pytest.mark.parametrize("width,height", [(1380, 880), (1191, 740), (814, 522)])
def test_shared_window_keeps_the_draft_and_chat_column(app, window, width, height):
    window.resize(width, height)
    chat = window.chat_page
    field = chat.input_bar._field
    edit = chat.input_bar._edit
    chat.set_messages([])
    app.processEvents()
    panes = (window.overview, window.task_page, chat)
    for pane, fraction in zip(panes, (0.25, 0.5, 0.25)):
        assert pane.isVisible() and abs(pane.width() - width * fraction) <= 1
    assert window.overview.cat.width() <= 84 and window.overview.cat.isVisible()
    assert chat._empty_hint.isVisible() and chat.toolbar.isVisible()
    assert field.mapTo(window, field.rect().topLeft()).x() > width * 0.75
    assert field.mapTo(window, field.rect().bottomRight()).y() > height - 30
    draft = "帮我把明天的会议移到下午，午饭后先留半个小时准备。"
    chat.prefill_text(draft)
    QTest.qWait(30)
    assert edit.verticalScrollBar().maximum() == 0
    for button in (chat.input_bar._mic_btn, chat.input_bar._send_btn, chat.input_bar._add):
        assert button.isVisible() and field.rect().contains(button.geometry())
    window.overview.play.click()
    assert window.task_page.focus_card()._running
    for zoom, mode in ((window._calendar_zoom, 0), (window._chat_zoom, 1)):
        QTest.mouseClick(zoom, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert window._zoom == mode and not window.overview.isVisible()
        QTest.keyClick(window, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier)
        app.processEvents()
        assert all(p.isVisible() for p in panes)
        assert chat.toolbar.parent() is chat
        assert edit.toPlainText() == draft and window.overview._running
    window.overview.play.click()
    assert not window.task_page.focus_card()._running
    chat.set_messages([])
    window._chat_zoom.click()
    app.processEvents()
    assert chat._intro.isVisible() and abs(field.mapTo(chat, field.rect().center()).y() - height / 2) < 62


def test_date_navigation_survives_docking_and_zoom(app, window):
    page = window.task_page
    calendar = page.calendar
    for width, host in ((1380, window._header), (814, calendar), (1240, window._header)):
        window.resize(width, 740)
        app.processEvents()
        assert calendar.title.parentWidget() is calendar.date_controls.parentWidget() is host
        assert not calendar.title.geometry().intersects(calendar.date_controls.geometry())
        if host is window._header:
            assert calendar.date_controls.geometry().right() < window._seg_wrap.x()
        QTest.mouseClick(calendar.title, Qt.MouseButton.LeftButton)
        assert page.date_picker.isVisible()
        assert page.rect().contains(page.date_picker.geometry())
        chosen = page.selected_date() + timedelta(days=2)
        page.date_picker.date.setDate(QDate(chosen))
        page.date_picker.go.click()
        assert page.selected_date() == chosen
        assert not page.date_picker.isVisible()
        window._calendar_zoom.click()
        app.processEvents()
        assert calendar.title.parentWidget() is calendar and calendar.title.isVisible()
        window._restore_columns.click()
        app.processEvents()
        assert page.selected_date() == chosen
        assert calendar.title.parentWidget() is host


def test_overview_deadlines_and_avatar_switch_are_live(app, window, monkeypatch):
    now = now_local()

    def row(title, offset, status="todo"):
        return dict(
            id=title,
            title=title,
            category="study",
            status=status,
            priority="P2",
            estimated_minutes=30,
            deadline=(now + timedelta(days=offset)).isoformat() if offset is not None else None,
        )

    window._tasks = [
        row("later", 8),
        row("done", 1, "done"),
        row("missing", None),
        row("first", 2, "in_progress"),
    ]
    window.task_page.set_tasks(window._tasks)
    window.chat_page.prefill_text("草稿")
    app.processEvents()
    panel = window.overview
    assert panel.count.text() == "2"
    first = panel._list.itemAt(0).widget()
    assert first.accessibleName().startswith("first")
    QTest.mouseClick(first, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert window.task_page.selected_date() == (now + timedelta(days=2)).date()
    assert window.chat_page.isVisible() and window.chat_page.input_bar.text() == "草稿"
    window._apply_ui_mode("companion")
    agents = [
        dict(
            id="agent_local_" + tool,
            name=tool,
            provider="local_cli",
            model_name=tool,
            endpoint_url="local://" + tool + "?path=c",
            is_active=tool == "codex",
            last_check={"status": "ok", "checked_at": now.isoformat()},
        )
        for tool in ("codex", "gemini")
    ]
    agents.append(
        dict(
            agents[0],
            id="agent_local_claude",
            name="Claude",
            is_active=False,
            last_check={"status": "failed"},
        )
    )
    window._sync_agents(agents)
    app.processEvents()
    assert panel.character.isVisible() and not panel.cat.isVisible()
    buttons = [b for b in panel.avatars.findChildren(QPushButton) if b.isVisible()]
    assert len(buttons) == 2
    activate = []
    monkeypatch.setattr(window, "_on_agent_activate", activate.append)
    next(b for b in buttons if not b.isChecked()).click()
    assert activate == ["agent_local_gemini"]
    window._sync_agents([])
    assert panel.cat.isVisible() and not panel.character.isVisible()


def test_long_response_reflows_without_changing_the_text(app, window):
    chat = window.chat_page
    code = "ref_" + "WX123456789" * 12
    chat.set_messages([dict(id="reply", role="assistant", content=code)])
    window.resize(814, 522)
    QTest.qWait(50)
    text = chat._bubbles[0]._content
    assert text.toPlainText() == code
    assert text.document().firstBlock().layout().lineCount() > 1
    assert text.horizontalScrollBar().maximum() == text.verticalScrollBar().maximum() == 0
    assert not chat._scroll.horizontalScrollBar().maximum()
    height = text.height()
    window._chat_zoom.click()
    QTest.qWait(50)
    assert text.toPlainText() == code and text.height() < height


def test_one_inline_mic_stays_in_place_during_dictation(app, window):
    chat = window.chat_page
    bar = chat.input_bar
    chat.set_messages([])
    app.processEvents()
    assert chat.findChildren(DictationButton) == [bar._mic_btn]
    assert bar._field.isAncestorOf(bar._mic_btn)
    assert bar._field.mapTo(chat, bar._field.rect().center()).y() > chat.height() - 85
    assert window.task_page.isVisible() and window.overview.isVisible()
    history = [
        {"id": str(i), "role": "assistant" if i % 2 else "user", "content": f"Message {i}"} for i in range(32)
    ]
    chat.set_messages(history)
    app.processEvents()
    assert chat._scroll.isVisible() and not chat._intro.isVisible()
    assert bar._field.mapTo(chat, bar._field.rect().center()).y() > chat.height() - 85
    bar.prefill_text("草稿")
    app.processEvents()
    geometry = bar._field.geometry()
    position = bar._mic_btn.mapTo(bar._field, bar._mic_btn.rect().center())
    QTest.mouseClick(bar._mic_btn, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert bar._field.geometry() == geometry and bar._rec_time.isVisible()
    assert bar._field.childAt(position) is bar._mic_btn
    assert chat._scroll.isVisible() and chat._messages == history
    QTest.mouseClick(bar._mic_btn, Qt.MouseButton.LeftButton, pos=bar._mic_btn.mapFrom(bar._field, position))
    assert bar._voice_stage == "transcribing"
    window._voice_worker.finish("补充")
    assert bar.text() == "草稿 补充" and chat._messages == history


def test_mic_shortcut_draft_review_and_followup(window, monkeypatch):
    chat = window.chat_page
    bar = chat.input_bar
    sent = []
    monkeypatch.setattr(window, "_send_chat_message", lambda *args: sent.append(args))
    bar.prefill_text("备注")
    QTest.mouseClick(bar._mic_btn, Qt.MouseButton.LeftButton)
    worker = window._voice_worker
    assert worker and bar._voice_stage == "recording"
    worker.level_changed.emit(0.67)
    assert bar._mic_btn._target[-1] == 0.67 and bar._mic_btn.width() == 78
    assert not bar._send_btn.isEnabled()
    QTest.keyClick(bar._edit, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)
    assert bar._voice_stage == "transcribing"
    QTest.keyClick(bar._edit, Qt.Key.Key_Return)
    assert not sent
    worker.finish("明天三点开会")
    assert not sent and bar.text() == "备注 明天三点开会"
    assert bar._voice_stage == "review" and not bar._recording
    bar._edit.insertPlainText("。")
    QTest.keyClick(bar._edit, Qt.Key.Key_Return)
    assert sent == [("备注 明天三点开会。", "voice")]
    assert bar._voice_stage == "idle"
    chat.set_messages([{"role": "user", "content": "你好", "id": "test"}])
    assert chat._scroll.isVisible() and bar._mic_btn.isVisible()
    assert bar._mic_btn.text() == "语音对话" and bar._mic_btn.width() >= 100 and not chat._intro.isVisible()
    bar._mic_btn.click()
    worker = window._voice_worker
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert worker.cancelled
    worker.finish("不应写入")
    assert not bar.text() and len(sent) == 1


def test_planner_controls_move_with_their_state(app, window):
    page, overview, chat = window.task_page, window.overview, window.chat_page
    side = page.sidebar
    buttons = (
        *side.calendars.values(),
        side.capture,
        side.steps,
        side.schedule,
        side.adjust,
        *side.filter_buttons.values(),
    )
    for width, height in ((1380, 880), (1180, 744), (814, 522)):
        window.resize(width, height)
        QTest.qWait(40)
        for item in (*buttons, side.next_title, side.next_detail, side.picker):
            assert item.isVisible() and overview.isAncestorOf(item)
            assert item.width() > 0 and item.height() > 0
            assert 0 <= item.mapTo(overview, item.rect().topLeft()).x()
            assert item.mapTo(overview, item.rect().bottomRight()).x() < overview.width()
        assert overview.scroll.horizontalScrollBar().maximum() == 0
        if height >= 744:
            assert overview.scroll.verticalScrollBar().maximum() == 0
        else:
            overview.scroll.ensureWidgetVisible(side.picker)
            app.processEvents()
            assert (
                overview.scroll.viewport()
                .rect()
                .contains(side.picker.mapTo(overview.scroll.viewport(), side.picker.rect().center()))
            )
    window.resize(1380, 880)
    app.processEvents()
    chat.prefill_text("保留原稿")
    side.calendars["study"].click()
    side.filter_buttons["open"].click()
    selected = now_local().date() + timedelta(days=2)
    side.picker.picked.emit(selected)
    assert page.selected_date() == selected
    for _ in range(3):
        window._calendar_zoom.click()
        app.processEvents()
        assert side.isVisible() and all(side.isAncestorOf(b) for b in buttons)
        window._restore_columns.click()
        app.processEvents()
        assert all(overview.isAncestorOf(b) and b.isVisible() for b in buttons)
        assert not side.calendars["study"].isChecked() and side.filter_buttons["open"].isChecked()
        assert side.picker.selected == selected and chat.input_bar.text() == "保留原稿"


def test_one_click_conversation_includes_short_commands(window, monkeypatch):
    bar = window.chat_page.input_bar
    sent = []
    monkeypatch.setattr(window, "_send_chat_message", lambda *args: sent.append(args))
    bar._mic_btn.click()
    worker = window._voice_worker
    assert worker.continuous and bar._voice_stage == "conversation"
    assert "自动发送" in bar._edit.placeholderText()
    assert bar._mic_btn.accessibleName() == "结束语音对话" and not bar._cancel.isVisible()
    worker.level_changed.emit(0.8)
    assert bar._mic_btn._target[-1] == 0.8
    for text in ("今天有什么安排？", "开始专注25分钟", "明天呢？"):
        worker.transcribed.emit(text, 2.4)
        assert bar._voice_stage == "conversation" and not bar.text()
    assert sent == [("今天有什么安排？", "voice"), ("开始专注25分钟", "voice"), ("明天呢？", "voice")]
    assert not window.overview._running
    bar._mic_btn.click()
    assert worker.cancelled and bar._voice_stage == "idle"
    worker.finish("停止后到达的结果")
    assert len(sent) == 3 and not bar.text()


def test_busy_voice_turns_wait_in_order_and_stop_preserves_draft(window, monkeypatch):
    bar = window.chat_page.input_bar
    sent = []

    def send(*args):
        sent.append(args)
        window._pending_chat = {"id": str(len(sent))}

    monkeypatch.setattr(window, "_send_chat_message", send)
    window.switch_page(0)
    QTest.keyClick(window, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)
    assert window.chat_page.isVisible() and window._zoom is None
    worker = window._voice_worker
    worker.transcribed.emit("第一句", 1)
    window._set_busy(True)
    worker.transcribed.emit("第二句", 1)
    worker.transcribed.emit("第三句", 1)
    assert sent == [("第一句", "voice")]
    assert "2 句待发送" in bar._edit.placeholderText() and bar._mic_btn.isEnabled()
    window._pending_chat = None
    window._send_next_voice_turn()
    assert sent[-1] == ("第二句", "voice") and len(sent) == 2
    bar._mic_btn.click()
    window._pending_chat = None
    window._set_busy(False)
    window._send_next_voice_turn()
    assert bar.text() == "第三句" and bar._voice_stage == "review" and len(sent) == 2
    assert not window._voice_turns and not window._voice_chat


@pytest.mark.parametrize(
    "stop", ["type", "attachment", "escape", "switch", "minimize", "deactivate", "hide", "error"]
)
def test_stopping_conversation_blocks_late_results(window, monkeypatch, stop):
    bar = window.chat_page.input_bar
    monkeypatch.setattr(window, "_send_chat_message", lambda *args: pytest.fail("late send"))
    bar._mic_btn.click()
    worker = window._voice_worker
    if stop == "type":
        bar._edit.insertPlainText("正在打字")
    elif stop == "attachment":
        bar.attach_image("test.png", b"data")
    elif stop == "escape":
        QTest.keyClick(bar._edit, Qt.Key.Key_Escape)
    elif stop == "switch":
        window.switch_page(0)
    elif stop == "hide":
        window.hide()
    elif stop == "minimize":
        window.showMinimized()
    elif stop == "deactivate":
        from PySide6.QtCore import QEvent

        monkeypatch.setattr(window, "isActiveWindow", lambda: False)
        QApplication.sendEvent(window, QEvent(QEvent.Type.ActivationChange))
    else:
        worker.failed.emit("audio disconnected")
    assert worker.cancelled and not window._voice_chat
    worker.finish("不应发送")
    assert bar.text() == ("正在打字" if stop == "type" else "")
    assert bool(bar.attachment()) == (stop == "attachment")
    assert not window._voice_turns


def test_segmenter_ignores_silence_and_taps_and_splits_only_on_long_pauses(monkeypatch):
    import webrtcvad

    out = []
    stream = speech.SpeechSegmenter(out.append)
    quiet = bytes(stream.FRAME)
    speech_frame = array("h", [1000] * (stream.FRAME // 2)).tobytes()
    # Feed real silence through WebRTC, then test timing with deterministic voiced frames.
    stream.feed(quiet * 500)
    assert not out and not stream._speech and len(stream._lead) <= 24
    monkeypatch.setattr(webrtcvad.Vad, "is_speech", lambda self, frame, rate: frame == speech_frame)
    audio = (
        speech_frame * 3
        + quiet * 60
        + speech_frame * 20
        + quiet * 19
        + speech_frame * 18
        + quiet * 50
        + speech_frame * 23
        + quiet * 70
    )
    for i in range(0, len(audio), 827):
        stream.feed(audio[i : i + 827])
    assert len(out) == 2 and out[0].count(speech_frame) == 38 and out[1].count(speech_frame) == 23
    assert not stream._speech and not stream._tail


def test_conversation_keeps_one_source_open_while_decoding(monkeypatch):
    import webrtcvad

    monkeypatch.setattr(speech, "model_ready", lambda: True)
    monkeypatch.setattr(speech, "_load_recognizer", lambda root: None)
    monkeypatch.setattr(webrtcvad.Vad, "is_speech", lambda self, frame, rate: any(frame))
    frame = array("h", [1200] * 320).tobytes()
    decoded = []
    writing = threading.Event()

    def source(stop, max_seconds, on_level, on_ready, on_chunk):
        assert max_seconds is None
        on_ready()
        on_chunk(frame * 20 + bytes(640 * 55))
        on_chunk(frame * 33 + bytes(640 * 55))
        writing.set()

    def decode(pcm, root):
        assert writing.wait(2)
        return str(pcm.count(frame))

    monkeypatch.setattr(speech, "_record_winmm", source)
    monkeypatch.setattr(speech, "_transcribe_pcm", decode)
    worker = speech.VoiceDictationWorker(continuous=True)
    worker.transcribed.connect(lambda text, secs: decoded.append(text))
    numbered = []
    worker.turn_ready.connect(lambda index, text, secs: numbered.append((index, text)))
    worker.run()
    assert decoded == ["20", "33"]
    assert numbered == [(1, "20"), (2, "33")]


def test_cancel_permission_and_leave_chat(window, monkeypatch):
    ready = []
    with monkeypatch.context() as mp:
        mp.setattr(main_window, "request_microphone_permission", lambda yes, no: ready.append(yes))
        window.chat_page.input_bar._mic_btn.click()
        assert len(ready) == 1
        window.chat_page.input_bar._cancel.click()
        ready.pop()()
        assert window._voice_worker is None
    bar = window.chat_page.input_bar
    bar.prefill_text("草稿")
    bar.attach_image("original.png", b"data")
    window.chat_page.input_bar._mic_btn.click()
    worker = window._voice_worker
    window.switch_page(0)
    assert worker.stage == "transcribing"
    worker.finish("补充")
    assert window.task_page.isVisible()
    assert bar.text() == "草稿 补充" and bar.attachment() == ("original.png", b"data")
    window.switch_page(1)
    window.chat_page.input_bar._mic_btn.click()
    worker = window._voice_worker
    worker.failed.emit("no sound")
    worker.finished.emit()
    assert bar._voice_stage == "review" and bar.text() == "草稿 补充"


def test_wave_drop_bypasses_microphone(window, monkeypatch, tmp_path):
    monkeypatch.setattr(
        main_window, "request_microphone_permission", lambda *_: pytest.fail("unexpected mic")
    )
    note = tmp_path / "voice.WAV"
    with wave.open(str(note), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(array("h", [500, 1500] * 8000).tobytes())
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(note))])
    bar = window.chat_page.input_bar
    assert bar._edit.canInsertFromMimeData(data)
    bar._edit.insertFromMimeData(data)
    worker = window._voice_worker
    assert os.path.samefile(worker.audio_path, note)
    pcm, rate = speech._read_wave(worker.audio_path, 60)
    assert rate == 16000 and pcm == array("h", [1000] * 8000).tobytes()
    worker.finish("记录")
    assert bar.text() == "记录" and not bar._recording


@pytest.mark.parametrize("stream", [False, True])
def test_capture_buffer_order_partial_tail_and_levels(monkeypatch, stream):
    # A single WinMM notification can finish several buffers, including
    # a wrap from the fourth buffer to the first. Reset returns a partial tail.
    from types import SimpleNamespace

    done = threading.Event()
    pending = []
    closed = []
    chunks = [array("h", [i * 400] * 10).tobytes() for i in range(1, 8)]

    def opened(handle, *_):
        ctypes.cast(handle, ctypes.POINTER(ctypes.c_void_p))[0] = 9
        return 0

    def add(handle, ptr, size):
        header = ctypes.cast(ptr, ctypes.POINTER(speech._WaveHdr)).contents
        assert not header.dwFlags & 1 and header.dwBytesRecorded == 0
        pending.append(header)
        return 0

    def fill(chunk):
        header = pending.pop(0)
        address = ctypes.c_void_p.from_address(ctypes.addressof(header)).value
        ctypes.memmove(address, chunk, len(chunk))
        header.dwFlags |= 1
        header.dwBytesRecorded = len(chunk)

    calls = iter([chunks[:3], chunks[3:6]])

    def wait(*_):
        batch = next(calls)
        for chunk in batch:
            fill(chunk)
        if batch[-1] == chunks[5]:
            done.set()
        return 0

    def reset(*_):
        fill(chunks[-1][:4])
        return 0

    fake = SimpleNamespace(
        waveInOpen=opened,
        waveInPrepareHeader=lambda *_: 0,
        waveInAddBuffer=add,
        waveInStart=lambda *_: 0,
        waveInReset=reset,
        waveInStop=lambda *_: 0,
        waveInUnprepareHeader=lambda *_: 0,
        waveInClose=lambda *_: closed.append("in"),
        CreateEventW=lambda *_: 42,
        CloseHandle=lambda *_: closed.append("handle"),
        WaitForSingleObject=wait,
    )
    monkeypatch.setattr(ctypes, "WinDLL", lambda _: fake, raising=False)
    levels = []
    frames = []
    got = speech._record_winmm(done, on_level=levels.append, on_chunk=frames.append if stream else None)
    if stream:
        assert not got and frames == chunks[:6]
    else:
        assert got == b"".join(chunks[:6]) + chunks[-1][:4]
    assert closed == ["in", "handle"]
    assert speech.pcm_level(bytes(120)) == 0
    assert 0 < levels[0] < levels[-1] <= 1 and len(levels) == 6
