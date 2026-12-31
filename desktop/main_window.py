"""Windows desktop shell for Mote conversations, dictation and the calendar."""

from __future__ import annotations

from collections import deque
from datetime import datetime
from time import monotonic
from typing import Any, Callable
from uuid import uuid4

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QSizePolicy,
    QTextEdit,
    QWidget,
)

from desktop.api_client import ApiWorker, MoteApiClient
from desktop.ui import (
    AIChatPage,
    AgentHubDialog,
    COLORS,
    OnboardingDialog,
    QuickWelcomeDialog,
    SettingsDialog,
    TaskListPage,
    make_icon,
    normalize_ui_mode,
    set_active_avatar,
    set_active_click_effect,
    set_active_click_intensity,
    set_active_ui_mode,
)
from desktop.ui.animations import ClickSparkleOverlay
from desktop.ui.overview import OverviewPane
from desktop.ui.pet_widget import active_avatar, detect_agent_persona, is_connected, persona_whisper_text
from desktop.ui.next_steps import NextStepsDialog, next_action, ranked_tasks
from desktop.ui.theme import make_label, icon_pixmap, pick
from desktop.ui.glass import GlassMenu, BAR, GlassGroup, GlassPanel, tool_button
from desktop.ui.vendor_icons import app_logo_pixmap, vendor_icon
from desktop.voice_helper import (
    VoiceDictationWorker,
    open_microphone_settings,
    request_microphone_permission,
)


_NAV_T: dict[str, tuple[str, str]] = {
    "title": ("Mote Planner · 日历", "Mote Planner · Calendar"),
    "tab_tasks": ("日历任务", "Calendar"),
    "tab_chat": ("AI 对话", "AI Chat"),
    "quick_start": ("1-3m 速建", "Quick Start"),
    "agents": ("Agent", "Agents"),
    "settings": ("设置", "Settings"),
    "undo": ("撤销", "Undo"),
    "demo": ("重置", "Reset"),
    "demo_fresh": ("恢复初始状态…", "Reset App to Initial State…"),
    "demo_week": ("用演示周替换现有数据…", "Replace App Data with Sample Week…"),
    "reset_detail": ("将清除当前任务、对话、撤销记录、自定义 Agent 和密钥，并重置偏好与伙伴进度。此操作无法撤销。", "This clears tasks, chat, undo history, custom agents and their saved keys, and resets preferences and companion progress. This cannot be undone."),
    "clear_chat": ("清空对话", "Clear Chat"),
    "clear_chat_detail": ("将删除全部对话记录。日历任务会保留。", "Delete all conversation history? Your calendar tasks will be kept."),
    "cancel": ("取消", "Cancel"),
    "lang_btn": ("EN", "中文"),
    "toast_applied": ("已应用变更，可撤销最近一批。", "Changes applied. You can undo the latest batch."),
    "toast_dismissed": ("已忽略该提案。", "Proposal dismissed."),
    "toast_no_undo": ("没有可撤销的排期调整。", "No schedule changes left to undo."),
    "toast_undone": ("已撤销上一次排期调整，任务已恢复。", "Reverted last schedule change."),
    "toast_task_created": ("已添加到日历。", "Task added to calendar."),
    "toast_todo_created": ("已加入待办，可点「AI 排期」安排时间。", "To-do saved. Use AI Schedule to find a time."),
    "schedule_empty": ("没有需要排期的待办。", "No tasks need scheduling."),
    "schedule_ai": ("AI 已安排 {n} 个时段，可撤销。", "AI scheduled {n} blocks. You can undo this."),
    "schedule_local": ("本地排期已安排 {n} 个时段，可撤销。", "Scheduled {n} blocks locally. You can undo this."),
    "schedule_fallback": ("AI 未给出可用时段，已在本地安排 {n} 个时段，可撤销。",
                          "AI returned no usable times. Scheduled {n} blocks locally. You can undo this."),
    "schedule_conflicts": ("{n} 项待办在截止前没有合适的空档。", "No time before the deadline for {n} tasks."),
    "toast_task_updated": ("任务已更新。", "Task updated."),
    "toast_task_deleted": ("已删除任务。", "Task deleted."),
    "toast_early_done": ("太棒了。提前完成这项任务，AI 娘给你点个赞。", "Finished early."),
    "toast_early_done_std": ("已标记完成。", "Marked complete."),
    "toast_pushed_tomorrow": ("已推到明天安排，随时可按 Ctrl+Z 撤销。", "Moved to tomorrow. Press Ctrl+Z anytime to undo."),
    "toast_pushed_later": ("已往后顺延到稍后的空档，随时可按 Ctrl+Z 撤销。", "Pushed to a later slot. Press Ctrl+Z anytime to undo."),
    "toast_prefs_saved": ("已保存个性化设置与 AI 娘形象。", "Preferences & AI-chan avatar saved."),
    "toast_prefs_saved_std": ("已保存偏好设置。", "Preferences saved."),
    "toast_focus_start": ("进入专注模式，AI 娘安静陪你推进这一步。", "Focus mode started — AI-chan is right here with you."),
    "toast_focus_start_std": ("已开始专注计时。", "Focus session started."),
    "toast_focus_end": ("专注完成。给你一个大大的击掌。", "Focus session complete."),
    "toast_focus_end_std": ("本段专注已完成。", "Focus session complete."),
    "toast_onboard_done": ("已在 {sec} 秒内完成 DDL 规划并自动排进日历。", "DDL plan created & scheduled in {sec}s."),
    "toast_agent_active": ("已切换当前 Agent：{name}", "Active agent switched to: {name}"),
    "toast_agent_added": ("已接入新 Agent：{name}", "Connected new agent: {name}"),
    "toast_agent_deleted": ("已移除自定义 Agent。", "Removed custom agent."),
    "toast_strict_on": ("已开启 MACP 严格约束守卫。", "MACP strict guardrails enabled."),
    "toast_strict_off": ("已切换为原始无约束模式（便于对比效果）。", "Raw unconstrained mode enabled."),
    "toast_bench_done": ("5 项一致性基准完成：原始 {raw:.0f} → 约束后 {macp:.0f}（+{delta:.0f}）", "5-case parity benchmark: Raw {raw:.0f} → MACP {macp:.0f} (+{delta:.0f})"),
    "toast_demo_reset": ("已重置日历状态。", "Calendar state reset."),
    "toast_chat_cleared": ("已清空对话记录。", "Chat history cleared."),
    "toast_replan_ready": ("已生成动态重排提案，请在下方确认应用。", "Dynamic replan proposal ready — review & apply below."),
}


_DETACHED_WORKERS: list[ApiWorker] = []


def _tr(key: str, lang: str, **kwargs: Any) -> str:
    zh, en = _NAV_T[key]
    text = en if lang == "en" else zh
    return text.format(**kwargs) if kwargs else text


class MoteMainWindow(QMainWindow):
    """Top-level pure PySide6 application shell with 2 primary pages + Settings / Onboarding / Agent Hub."""

    def __init__(self, base_url: str = "http://127.0.0.1:8765", parent: QWidget | None = None,
                 *, api_token: str | None = None) -> None:
        super().__init__(parent)
        self.api = MoteApiClient(base_url=base_url, api_token=api_token)
        self._lang = "zh"
        self._ui_mode = "standard"
        self._sort_by = "scheduled"
        self._status_filter = "all"

        self._tasks: list[dict[str, Any]] = []
        self._preferences: dict[str, Any] = {}
        self._pet: dict[str, Any] = {}
        self._messages: list[dict[str, Any]] = []
        self._agents: list[dict[str, Any]] = []
        self._model_catalog: dict[str, list[str]] = {}
        self._model_endpoints: dict[str, str] = {}
        self._discovered_tools: list[dict[str, Any]] | None = None
        self._protocol_spec: dict[str, Any] = {}
        self._can_undo = False
        self._persona_zh = "Mote"
        self._persona_en = "Mote"
        self._pending_chat: dict | None = None
        self._failed_chat: dict[str, dict] = {}

        self._workers: list[ApiWorker] = []
        self._busy_requests = 0
        self._refresh_serial = 0
        self._local_revision = 0
        self._voice_worker: VoiceDictationWorker | None = None
        self._voice_request = None
        self._voice_cancelled = False
        self._voice_chat = False
        self._voice_turns: deque[str] = deque()
        self._onboarding_dlg: OnboardingDialog | None = None
        self._agent_dlg: AgentHubDialog | None = None

        self.setMinimumSize(814, 522)
        set_active_ui_mode(self._ui_mode)
        self._build_ui()
        self._apply_initial_screen_geometry()
        self._wire_signals()
        self._apply_ui_mode(self._ui_mode)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)

        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.switch_page(None))
        QShortcut(QKeySequence("Ctrl+1"), self, activated=lambda: self.switch_page(0))
        QShortcut(QKeySequence("Ctrl+2"), self, activated=lambda: self.switch_page(1))
        QShortcut(QKeySequence("Ctrl+Z"), self, activated=self._on_undo_shortcut)

        self.chat_page.focus_composer()
        QTimer.singleShot(30, self.load_bootstrap)

    # ------------------------------------------------------------------ UI Construction
    def _build_ui(self) -> None:
        # Use the platform frame, including Windows Snap and native caption buttons.
        central = QWidget(self)
        central.setStyleSheet(f"QWidget#CanvasRoot {{background:{COLORS['surface']};}}")
        self._central = central
        central.setObjectName("CanvasRoot")
        self.setCentralWidget(central)
        self._zoom: int | None = None
        root = self._columns = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.overview = OverviewPane(central)
        self.task_page = TaskListPage(lang=self._lang, parent=central)
        self.chat_page = AIChatPage(lang=self._lang, parent=central)
        for pane, weight in ((self.overview, 1), (self.task_page, 2), (self.chat_page, 1)):
            pane.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            root.addWidget(pane, weight)
        self.overview.set_planner(self.task_page.sidebar)
        self.task_page.set_embedded(True)
        self.chat_page.set_embedded(True)
        header = self._header = QWidget(central)
        self._toolbar_line = QWidget(header)
        self._toolbar_line.setStyleSheet(f"background:{COLORS['hairline']};")
        self._brand_logo = QLabel(header)
        self._brand_logo.setFixedSize(24, 24)
        self._brand_logo.setPixmap(app_logo_pixmap(24, 2.0))
        self._brand_logo.setToolTip("Mote Planner")
        self._brand_title = make_label("Mote", "H3", parent=header)
        self._brand_title.setFixedSize(41, 24)
        self._mini_pet = self.overview.character
        self._pages = GlassGroup(header)
        self._tab_chat_btn = self._pages.add("chat", "AI 对话", self._toggle_chat)
        self._tab_tasks_btn = self._pages.add("calendar", "日历", self._toggle_calendar)
        for b, w in ((self._tab_chat_btn, 99), (self._tab_tasks_btn, 89)):
            b.setFixedWidth(w)
            b.setCheckable(True)
            b.setStyleSheet("""
                QPushButton#Flat {padding: 0 5px; font-size:13px; font-weight:500;}
                QPushButton#Flat:checked {background:#F1E7E1; color:#904134; font-weight:600;}
            """)
        self._pages.setFixedWidth(188)
        self._new_group = GlassGroup(header)
        self._create_btn = self._new_group.add("plus", "新建任务", self.task_page._add_btn.click)
        self._agenda_group = GlassGroup(header)
        self._agenda_btn = self._agenda_group.add("agenda", "时间表", self._toggle_agenda)
        self._agenda_btn.setCheckable(True)
        self._agenda_btn.setStyleSheet("QPushButton#Flat:checked {background:rgba(0,0,0,24);}")
        self._seg_wrap = GlassGroup(header, segmented=True)
        self._calendar_modes = ("day", "week", "month", "year")
        for title in ("日", "周", "月", "年"):
            self._seg_wrap.add(name=title)
        self._seg_wrap.chosen.connect(lambda i: self.task_page.set_view(self._calendar_modes[i]))
        self._tools = GlassGroup(header)
        self._undo_btn = self._tools.add("undo", "撤销", lambda: self._on_undo())
        self._undo_btn.setEnabled(False)
        self._agents_btn = self._tools.add("nodes", "Agent", self.open_agent_hub)
        self._settings_btn = self._tools.add("settings", "设置", self.open_settings)
        self._demo_btn = self._tools.add("more", "更多")
        self._demo_menu = GlassMenu(self)
        self._lang_btn = QAction(self)
        self._lang_btn.triggered.connect(self._toggle_language)
        self._act_demo_fresh = QAction(self)
        self._act_demo_fresh.triggered.connect(lambda: self._reset_demo("fresh_onboarding"))
        self._act_demo_week = QAction(self)
        self._act_demo_week.triggered.connect(lambda: self._reset_demo("realistic_week"))
        self._demo_btn.clicked.connect(self._open_more)
        self._inspector_group = GlassGroup(header)
        self._inspector_btn = self._inspector_group.add("inspector", "概览", self._toggle_inspector)
        self._inspector_btn.setCheckable(True)
        self._inspector_btn.setStyleSheet("QPushButton#Flat:checked {background:rgba(0,0,0,24);}")
        self._search_group = GlassGroup(header)
        self._search_btn = self._search_group.add("search", "搜索", self._search_tasks)
        self._calendar_zoom = tool_button("expand", "", header, 17)
        self._chat_zoom = tool_button("expand", "", header, 17)
        self._restore_columns = tool_button("columns", "", header, 19)
        self._calendar_zoom.clicked.connect(lambda: self.switch_page(0))
        self._chat_zoom.clicked.connect(lambda: self.switch_page(1))
        self._restore_columns.clicked.connect(lambda: self.switch_page(None))
        self._chat_caption = make_label("AI 对话", "H3", parent=header)
        self._chat_caption.setStyleSheet("font-size:17px; font-weight:600;")
        self._chat_caption.setFixedSize(104, 32)
        self.task_page.view_changed.connect(self._layout_toolbar)
        self._toast_frame = GlassPanel(central, panel=False, radius=18)
        self._toast_frame.hide()
        t_lay = QHBoxLayout(self._toast_frame)
        t_lay.setContentsMargins(16, 8, 8, 8)
        t_lay.setSpacing(8)
        self._toast_badge = QLabel(self._toast_frame)
        self._toast_label = make_label("", "Body", wrap=True)
        self._toast_label.setTextFormat(Qt.TextFormat.PlainText)
        self._toast_close = tool_button("close", "关闭", self._toast_frame, 16)
        self._toast_close.setFixedSize(24, 24)
        self._toast_close.clicked.connect(self._hide_toast)
        t_lay.addWidget(self._toast_badge)
        t_lay.addWidget(self._toast_label, 1)
        t_lay.addWidget(self._toast_close)
        self._sparkle_overlay = ClickSparkleOverlay(self)
        self._layout_toolbar()
        self._mic_shortcut = QShortcut(QKeySequence("Ctrl+M"), self, activated=self._toggle_voice)
        self._mic_shortcut.setAutoRepeat(False)
        self._abort_voice = QShortcut(QKeySequence("Escape"), self, activated=self._cancel_voice)
        self._abort_voice.setEnabled(False)
        self._abort_voice.setAutoRepeat(False)
        for i, mode in enumerate((*self._calendar_modes, "agenda"), start=1):
            QShortcut(QKeySequence(f"Alt+{i}"), self, activated=lambda m=mode: self._calendar_mode(m))
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._search_tasks)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=lambda: self._add_task(False))
        QShortcut(QKeySequence("Ctrl+Shift+N"), self, activated=lambda: self._add_task(True))
        QShortcut(QKeySequence("Ctrl+T"), self, activated=lambda: self._navigate(0))
        QShortcut(QKeySequence("Ctrl+Shift+T"), self.task_page, activated=self.task_page.go_to_date)
        for seq, delta in (("Ctrl+Left", -1), ("Ctrl+Right", 1)):
            QShortcut(QKeySequence(seq), self.task_page, activated=lambda d=delta: self._navigate(d))
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self._settings_btn.click)

    def _add_task(self, batch):
        self._show_area(0)
        button = self.task_page._capture_btn if batch else self.task_page._add_btn
        button.click()

    def _navigate(self, delta):
        if (
            self._zoom != 1
            and not self.task_page.search.isVisible()
            and not self.task_page.date_picker.isVisible()
        ):
            calendar = self.task_page.calendar
            calendar.step(delta) if delta else calendar.today.click()

    def _calendar_mode(self, mode):
        self._show_area(0)
        self.task_page.set_view(mode)

    def _toggle_calendar(self):
        if self._zoom == 1:
            self.switch_page(0)
        else:
            self.task_page.toggle_sidebar()

    def _toggle_chat(self):
        self.switch_page(1)
        self.chat_page.focus_composer()

    def _open_focus_overview(self):
        self.switch_page(0)
        if not self.task_page._inspector_open:
            self.task_page.toggle_inspector()

    def _toggle_inspector(self):
        if self._zoom == 1:
            self.chat_page.toggle_plan()
        else:
            self.task_page.toggle_inspector()

    def _toggle_agenda(self):
        page = self.task_page
        if page._view_mode == "agenda":
            page.set_view(getattr(self, "_last_grid", "week"))
        else:
            self._last_grid = page._view_mode
            page.set_view("agenda")

    def _search_tasks(self):
        self._show_area(0)
        self.task_page.details.dismiss(restore=False)
        self.task_page.date_picker.dismiss(restore=False)
        self.task_page.search.start()

    def _open_more(self):
        self._finish_visible_voice()
        menu = self._demo_menu
        for action in menu.actions():
            if action.menu():
                action.menu().deleteLater()
        menu.clear()
        page = self.task_page
        for button, shortcut in (
            (page._add_btn, "Ctrl+N"),
            (page._capture_btn, "Ctrl+Shift+N"),
            (page._steps_btn, ""),
            (page._schedule_btn, ""),
            (page._replan_btn, ""),
        ):
            action = menu.addAction(button.icon(), button.text(), button.click)
            action.setEnabled(button.isEnabled())
            if shortcut:
                # The active shortcut is owned by the main window.
                action.setText(button.text() + "\t" + shortcut)
        menu.addSeparator()
        for button in (self._undo_btn, self._agents_btn, self._settings_btn):
            if button.isHidden():
                action = menu.addAction(
                    button.icon(), button.toolTip().replace("  Ctrl+", "\tCtrl+"), button.click
                )
                action.setEnabled(button.isEnabled())
        menu.addAction(pick(self._lang, "初始偏好…", "Initial preferences…"), self._open_quick_welcome)
        menu.addAction(self._lang_btn)
        reset = menu.submenu(_tr("demo", self._lang))
        reset.addAction(self._act_demo_week)
        reset.addAction(self._act_demo_fresh)
        menu.exec(self._demo_btn.mapToGlobal(QPoint(0, 36)))

    def _layout_toolbar(self):
        if not hasattr(self, "_tools"):
            return
        width = self.width()
        page = self.task_page
        split = self._zoom is None
        for control in (self._calendar_zoom, self._chat_zoom, self._chat_caption):
            control.setVisible(split)
        self._pages.setVisible(not split)
        self._restore_columns.setVisible(not split)
        self._inspector_group.setVisible(not split)
        self._toolbar_line.setVisible(split)
        if split:
            self._layout_columns(width)
            if self._toast_frame.isVisible():
                self._position_toast()
            return
        self._restore_columns.move(11, 8)
        self._seg_wrap.set_section_width(63)
        cal = self._zoom == 0
        visible = cal and not page.sidebar.isHidden()
        sidebar = page.sidebar.width() + 8 if visible else 0
        self.setWindowTitle(
            "Mote Planner · "
            + pick(self._lang, "日历" if cal else "AI 对话", "Calendar" if cal else "AI Chat")
        )
        self._brand_logo.hide()
        self._header.setGeometry(0, 0, width, BAR + 8)
        self._brand_logo.move(18, 12)
        self._brand_title.setText("Mote")
        self._brand_title.setFixedSize(41, 24)
        self._brand_title.setStyleSheet("")
        self._brand_title.move(48, 12)
        self._brand_title.setVisible(width >= 1040)
        self._pages.move(98 if not self._brand_title.isHidden() else 54, 8)
        self._tab_tasks_btn.setChecked(cal)
        self._tab_chat_btn.setChecked(not cal)
        origin = self._pages.x() + self._pages.width()
        self._new_group.move(origin + 8, 8)
        self._agenda_group.move(origin + 48, 8)
        self._agenda_btn.setChecked(page._view_mode == "agenda")
        self._new_group.setVisible(cal)
        self._agenda_group.setVisible(cal)
        self._seg_wrap.setVisible(cal)
        self._inspector_btn.setChecked(
            not page._right_col.isHidden() if cal else self.chat_page.plan_visible()
        )
        label = (
            pick(self._lang, "专注、伙伴与近期截止", "Focus, companion and deadlines")
            if cal
            else pick(self._lang, "今日安排和专注", "Today's schedule and focus")
        )
        self._inspector_btn.setToolTip(label)
        self._inspector_btn.setAccessibleName(label)
        inset = 10 if width < 950 else 16
        self._search_group.move(width - inset - 32, 8)
        self._inspector_group.move(width - inset - 72, 8)
        compact = cal and width < 980
        self._undo_btn.setVisible(not compact and (cal or self._can_undo))
        self._agents_btn.setVisible(cal and not compact)
        self._settings_btn.setVisible(not compact)
        self._tools.setFixedWidth(32 * sum(not button.isHidden() for button in self._tools.buttons))
        self._tools.move(width - inset - 80 - self._tools.width(), 8)
        self.chat_page.toolbar.setVisible(not cal)
        if not cal:
            self.chat_page.toolbar.setGeometry(origin + 16, 4, self._tools.x() - origin - 25, 40)
            self.chat_page.align_toolbar()
        if cal:
            seg = self._seg_wrap
            x = (sidebar + width - seg.width()) // 2
            x = min(x, self._tools.x() - seg.width() - 12)
            seg.move(max(origin + 88, x), 8)
            mode = page._view_mode
            index = self._calendar_modes.index(mode) if mode in self._calendar_modes else -1
            if seg._active != index:
                seg.set_index(index)
        if self._toast_frame.isVisible():
            self._position_toast()

    def _layout_columns(self, width):
        self.setWindowTitle(
            pick(self._lang, "Mote Planner · 日历与 AI 对话", "Mote Planner · Calendar and AI chat")
        )
        height = 56
        self._header.setGeometry(0, 0, width, height)
        self._toolbar_line.setGeometry(0, height - 1, width, 1)
        left = round(width / 4)
        right = width - left
        gutter = 16 if left >= 253 else 12
        self._brand_logo.setVisible(self._ui_mode == "standard")
        self._brand_logo.move(gutter, 16)
        self._brand_title.setText("Mote")
        self._brand_title.setFixedSize(68, 32)
        self._brand_title.setStyleSheet("font-size:20px; font-weight:600;")
        self._brand_title.show()
        self._brand_title.move(gutter + (32 if self._ui_mode == "standard" else 0), 12)
        self._undo_btn.setVisible(self._can_undo and left >= 245)
        self._agents_btn.hide()
        self._settings_btn.show()
        self._tools.setFixedWidth(32 * sum(not b.isHidden() for b in self._tools.buttons))
        self._tools.move(left - self._tools.width() - gutter + 4, 12)

        for group in (self._new_group, self._agenda_group, self._seg_wrap, self._search_group):
            group.show()
        self._agenda_btn.setChecked(self.task_page._view_mode == "agenda")
        self._calendar_zoom.move(right - 44, 12)
        self._search_group.move(right - 80, 12)
        seg = self._seg_wrap
        calendar = self.task_page.calendar
        compact = right - left < (616 if self._lang == "en" else 568)
        calendar.set_toolbar_host(None if compact else self._header)
        if compact:
            self._new_group.move(left + 12, 12)
            self._agenda_group.move(left + 48, 12)
            seg.set_section_width(min(56, (right - left - 184) // 4))
            seg.move((width - seg.width()) // 2, 12)
        else:
            self._new_group.move(right - 152, 12)
            self._agenda_group.move(right - 116, 12)
            seg.set_section_width(
                min(56, max(36, (right - left - 438 - (44 if self._lang == "en" else 0)) // 4))
            )
            seg.move(right - 168 - seg.width(), 12)
            available = seg.x() - left - 16 - calendar.date_controls.width() - 20
            title_width = min(calendar.title.sizeHint().width(), available)
            calendar.title.setGeometry(left + 16, 5, title_width, 46)
            calendar.date_controls.move(left + 24 + title_width, 12)
        mode = self.task_page._view_mode
        index = self._calendar_modes.index(mode) if mode in self._calendar_modes else -1
        if seg._active != index:
            seg.set_index(index)
        self._chat_caption.move(right + gutter, 12)
        self._chat_zoom.move(width - gutter - 28, 12)
        self.chat_page.toolbar.show()
        self.chat_page.align_toolbar()

    def _apply_initial_screen_geometry(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if not screen:
            self.resize(1280, 810)
            return
        area = screen.availableGeometry()
        w = min(1380, max(self.minimumWidth(), area.width() - 80))
        h = min(880, max(self.minimumHeight(), area.height() - 64))
        self.resize(w, h)
        self.move(area.x() + max(0, (area.width() - w) // 2), area.y() + max(0, (area.height() - h) // 2))
        self.task_page.apply_screen_scale(w, h)
        self._layout_toolbar()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "task_page"):
            self.task_page.apply_screen_scale(self.width(), self.height())
            self._layout_toolbar()

    def _wire_signals(self) -> None:
        # Page 1: 2D Calendar + Timetable signals
        self.task_page.pet_patted.connect(self._on_pet_patted)
        self.task_page.pet_action_clicked.connect(self._on_pet_action)
        self.task_page.quick_signal_triggered.connect(self._on_quick_signal)
        self.task_page.task_complete_clicked.connect(self._on_task_complete_toggle)
        self.task_page.task_early_complete_clicked.connect(self._on_task_early_complete)
        self.task_page.task_push_tomorrow_clicked.connect(self._on_task_push_tomorrow)
        self.task_page.task_push_later_clicked.connect(self._on_task_push_later)
        self.task_page.task_lock_clicked.connect(self._on_task_lock_toggle)
        self.task_page.task_create_requested.connect(self._on_task_create)
        self.task_page.auto_schedule_requested.connect(self._on_auto_schedule)
        self.task_page.task_quick_batch_requested.connect(self._on_task_quick_batch)
        self.task_page.task_edit_requested.connect(self._on_task_edit)
        self.task_page.task_delete_requested.connect(self._on_task_delete)
        self.task_page.task_focus_requested.connect(self._on_task_focus)
        self.task_page.open_onboarding_requested.connect(lambda: self.open_onboarding(quick=True))
        self.task_page.next_steps_requested.connect(self._open_next_steps)
        self.task_page.open_settings_requested.connect(self.open_settings)
        self.task_page.open_agents_requested.connect(self.open_agent_hub)
        self.task_page.avatar_quick_selected.connect(self._on_quick_avatar_select)
        self.task_page.timetable_orientation_toggled.connect(self._on_timetable_orientation_changed)
        self.task_page.filter_changed.connect(self._on_filter_changed)

        # The same pet, deadlines and focus timer drive all three layouts.
        overview = self.overview
        overview.open_task.connect(self._open_chat_task)
        overview.new_task.connect(lambda: self._add_task(False))
        overview.connect_agent.connect(self.open_agent_hub)
        overview.select_avatar.connect(self._on_quick_avatar_select)
        overview.pat.connect(self._pat_overview)
        overview.focus_overview.connect(self._open_focus_overview)
        self.task_page.tasks_changed.connect(lambda: overview.set_tasks(self.task_page._tasks))
        self.task_page.calendar.day_changed.connect(lambda: overview.set_tasks(self.task_page._tasks))

        self.chat_page.send_text.connect(self._on_chat_send)
        self.chat_page.send_voice.connect(lambda text: self._send_chat_message(text, "voice"))
        self.chat_page.cancel_voice.connect(self._cancel_voice)
        self.chat_page.input_bar.voice_file.connect(self._open_voice_file)
        self.chat_page.plan_visibility_changed.connect(self._layout_toolbar)
        plan = self.chat_page.plan
        plan.open_task.connect(self._open_chat_task)
        plan.open_day.connect(self._open_chat_date)
        plan.add_requested.connect(self._add_chat_task)
        self.task_page.tasks_changed.connect(
            lambda: plan.set_tasks(self.task_page._tasks, self.task_page._week_start == "monday")
        )
        self.task_page.calendar.day_changed.connect(plan.update_today)
        timer = self.task_page.focus_card()
        overview.toggle_focus.connect(timer._toggle_btn.click)
        overview.reset_focus.connect(timer._reset_btn.click)
        timer.clock_changed.connect(overview.set_timer)
        overview.set_timer(timer._clock.text(), timer._running, timer._timer_text())
        plan.focus_toggled.connect(timer._toggle_btn.click)
        timer.clock_changed.connect(plan.set_timer)
        plan.set_timer(timer._clock.text(), timer._running, timer._timer_text())
        self.chat_page.retry_requested.connect(self._retry_chat)
        self.chat_page.voice_record_toggled.connect(self._on_voice_toggled)
        self.chat_page.image_attached.connect(self._on_chat_image)
        self.chat_page.quick_signal_clicked.connect(self._on_quick_signal)
        self.chat_page.proposal_apply_clicked.connect(self._on_proposal_apply)
        self.chat_page.proposal_undo_clicked.connect(self._on_undo)
        self.chat_page.proposal_refresh_clicked.connect(self._on_proposal_refresh)
        self.chat_page.proposal_dismiss_clicked.connect(self._on_proposal_dismiss)
        self.chat_page.proposal_replan_clicked.connect(self._on_proposal_replan)
        self.chat_page.open_agents_requested.connect(self.open_agent_hub)
        self.chat_page.calendar_requested.connect(self._open_chat_task)
        self.chat_page.model_changed.connect(self._on_agent_model_change)
        self.chat_page.clear_chat_requested.connect(self._on_clear_chat)

    # ------------------------------------------------------------------ Async Worker Helper
    def _run_api(
        self,
        fn: Callable[[], Any],
        on_success: Callable[[Any], None],
        *,
        on_error: Callable[[str], None] | None = None,
        set_busy: bool = True,
        thinking_pet: bool = False,
    ) -> None:
        if set_busy:
            self._busy_requests += 1
            self._set_busy(True)
        if thinking_pet:
            self._mini_pet.set_mood("thinking")
            self.chat_page.set_pet({**self._pet, "mood": "thinking"})

        worker = ApiWorker(fn, self)
        self._workers.append(worker)

        def _finished() -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            worker.deleteLater()

        def _release_busy() -> None:
            if set_busy:
                self._busy_requests -= 1
                if not self._busy_requests:
                    self._set_busy(False)
                    if self._voice_turns:
                        # Release the chat slot only after its success/error handler runs.
                        QTimer.singleShot(0, self, self._send_next_voice_turn)

        def _ok(result: Any) -> None:
            _release_busy()
            on_success(result)

        def _err(msg: str) -> None:
            _release_busy()
            if thinking_pet and self._pet:
                self._sync_pet(self._pet)
            if on_error:
                on_error(msg)
            elif self._onboarding_dlg and self._onboarding_dlg.isVisible():
                self._onboarding_dlg.show_error(msg)
            elif self._agent_dlg and self._agent_dlg.isVisible():
                self._agent_dlg.show_notice(msg)
            else:
                self.show_toast(msg, tone="danger")

        worker.succeeded.connect(_ok)
        worker.failed.connect(_err)
        worker.finished.connect(_finished)
        worker.start()

    def _set_busy(self, busy: bool) -> None:
        self._undo_btn.setEnabled(self._can_undo and not busy)
        self._demo_btn.setEnabled(not busy)
        self._create_btn.setEnabled(not busy)
        self._agents_btn.setEnabled(not busy)
        self._settings_btn.setEnabled(not busy)
        self.task_page.set_busy(busy)
        self.chat_page.set_busy(busy)
        self.overview.set_busy(busy)
        if self._onboarding_dlg and self._onboarding_dlg.isVisible():
            self._onboarding_dlg.set_busy(busy)
        if self._agent_dlg and self._agent_dlg.isVisible():
            self._agent_dlg.set_busy(busy)

    # ------------------------------------------------------------------ Navigation & Toast
    def switch_page(self, index: int | None) -> None:
        """Explicit zoom controls. Ordinary actions keep all three columns open."""
        if self._zoom == index:
            return
        if index == 0:
            self._finish_visible_voice()
        self.task_page.search.dismiss(restore=False)
        self.task_page.date_picker.dismiss(restore=False)
        self.task_page.details.dismiss(restore=False)
        self._zoom = index
        split = index is None
        if not split:
            self.task_page.calendar.set_toolbar_host(None)
        self.overview.set_planner(self.task_page.sidebar if split else None)
        self.overview.setVisible(split)
        self.task_page.set_embedded(split)
        self.chat_page.set_embedded(split)
        self.chat_page.toolbar.setParent(self.chat_page if split else self._header)
        self.task_page.setVisible(index != 1)
        self.chat_page.setVisible(index != 0)
        self._columns.activate()
        self.task_page.apply_screen_scale(self.width(), self.height())
        self._layout_toolbar()
        if index == 1:
            self.chat_page.focus_composer()

    def _show_area(self, index):
        if self._zoom is not None and self._zoom != index:
            self.switch_page(index)

    def _position_toast(self):
        toast = self._toast_frame
        label = self._toast_label
        available = min(520, self.width() - 120)
        length = label.fontMetrics().horizontalAdvance(label.text())
        width = min(available, max(170, length + 87))
        height = max(42, label.heightForWidth(width - 82) + 22)
        toast.setGeometry((self.width() - width) // 2, BAR + 4, width, min(height, self.height() // 2))

    def show_toast(self, message: str, tone: str = "brand", duration_ms: int = 4200):
        error = tone == "danger"
        self._toast_badge.setPixmap(
            icon_pixmap("info" if error else "check", COLORS["danger" if error else "ink"], 18)
        )
        self._toast_label.setText(message)
        self._toast_label.setToolTip(message)
        self._toast_frame.hide()
        self._position_toast()
        self._toast_frame.set_sample(self._central.grab(self._toast_frame.geometry()))
        self._toast_frame.show()
        self._toast_frame.raise_()
        self._toast_timer.start(duration_ms)

    def _hide_toast(self) -> None:
        self._toast_frame.setVisible(False)

    def _toggle_language(self) -> None:
        self._lang = "en" if self._lang == "zh" else "zh"
        self.task_page.set_language(self._lang)
        self.chat_page.set_language(self._lang)
        self.overview.set_language(self._lang)
        if self._onboarding_dlg:
            self._onboarding_dlg.set_language(self._lang)
        if self._agent_dlg:
            self._agent_dlg.set_language(self._lang)
        self._apply_nav_texts()
        self._sync_pet(self._pet)
        self._update_agent_badge()
        self._sync_persona_from_agent(auto_switch_avatar=False)

    def _mkey(self, key: str) -> str:
        return f"{key}_std" if (self._ui_mode == "standard" and f"{key}_std" in _NAV_T) else key

    def _apply_ui_mode(self, mode: str | None = None) -> None:
        um = normalize_ui_mode(mode if mode is not None else self._ui_mode)
        self._ui_mode = um
        set_active_ui_mode(um)
        self._settings_btn.setIcon(make_icon("settings", COLORS["ink"], 18))
        self.task_page.set_ui_mode(um)
        self.chat_page.set_ui_mode(um)
        self.overview.set_pet(self._pet,self._preferences.get("unlocked_avatars"))
        self._apply_nav_texts()

    def _apply_nav_texts(self) -> None:
        lang = self._lang
        self._chat_caption.setText(pick(lang, "AI 对话", "AI Chat"))
        self._tab_chat_btn.setText(pick(lang, "AI 对话", "AI Chat"))
        self._tab_tasks_btn.setText(pick(lang, "日历", "Calendar"))
        pending = sum(
            isinstance(m.get("proposal"), dict) and m["proposal"].get("status") == "pending"
            for m in self._messages
        )
        for b, zh, en in (
            (self._calendar_zoom, "展开日历  Ctrl+1", "Expand calendar  Ctrl+1"),
            (self._chat_zoom, "展开对话  Ctrl+2", "Expand conversation  Ctrl+2"),
            (self._restore_columns, "恢复三栏  Ctrl+0", "Restore three columns  Ctrl+0"),
            (self._tab_tasks_btn, "日历与侧栏  Ctrl+1", "Calendar and sidebar  Ctrl+1"),
            (self._tab_chat_btn, "对话  Ctrl+2", "Chat  Ctrl+2"),
            (self._create_btn, "新建任务  Ctrl+N", "New task  Ctrl+N"),
            (self._agenda_btn, "时间表  Alt+5", "Agenda  Alt+5"),
            (self._settings_btn, "设置  Ctrl+,", "Settings  Ctrl+,"),
            (self._undo_btn, "撤销排期  Ctrl+Z", "Undo schedule  Ctrl+Z"),
            (self._demo_btn, "更多操作", "More actions"),
            (self._inspector_btn, "专注、伙伴与近期截止", "Focus, companion and deadlines"),
            (self._search_btn, "搜索任务  Ctrl+F", "Search tasks  Ctrl+F"),
            (self._toast_close, "关闭", "Close"),
        ):
            text = pick(lang, zh, en)
            if b is self._tab_chat_btn and pending:
                text += pick(lang, f"  ·  {pending} 个待确认方案", f"  ·  {pending} pending")
            b.setToolTip(text)
            b.setAccessibleName(text)
        self._tab_chat_btn.setIcon(make_icon("chat", COLORS["brand"] if pending else COLORS["ink"], 18))
        for i, (b, zh, en) in enumerate(
            zip(self._seg_wrap.buttons, ("日", "周", "月", "年"), ("Day", "Week", "Month", "Year"))
        ):
            b.setText(pick(lang, zh, en))
            b.setToolTip(f"{b.text()}  Alt+{i + 1}")
        self._layout_toolbar()
        self._act_demo_week.setText(_tr("demo_week", lang))
        self._act_demo_fresh.setText(_tr("demo_fresh", lang))
        self._lang_btn.setText(pick(lang, "English", "简体中文"))
        self._update_agent_badge()

    def _active_agent(self) -> dict[str, Any] | None:
        return next((a for a in self._agents if a.get("is_active") and is_connected(a)), None)

    def _update_agent_badge(self) -> None:
        active = self._active_agent()
        base = _tr("agents", self._lang)
        self._agents_btn.setToolTip(f"{base} · {active['name']}" if active else base)
        self._agents_btn.setAccessibleName(self._agents_btn.toolTip())
        if self._ui_mode == "standard":
            if active:
                matched, _, _ = detect_agent_persona(active)
                self._agents_btn.setIcon(vendor_icon(matched or "ai_mote", 15, framed=False))
            else:
                self._agents_btn.setIcon(make_icon("nodes",COLORS["ink"],18))
        else:
            self._agents_btn.setIcon(make_icon("nodes",COLORS["ink"],18))
        self.chat_page.set_active_agent(active)
        self.task_page.set_active_agent(active)

    def _find_connected_agent_for_avatar(self, avatar_id: str) -> dict[str, Any] | None:
        return next((a for a in self._agents if is_connected(a)
                     and detect_agent_persona(a)[0] == avatar_id), None)

    def _sync_persona_from_agent(self, *, auto_switch_avatar: bool = False) -> None:
        active = self._active_agent()
        prefs = self._preferences
        unlocked = list(
            dict.fromkeys(
                aid for ag in self._agents if is_connected(ag) if (aid := detect_agent_persona(ag)[0])
            )
        )
        pins = [aid for aid in (prefs.get("pinned_avatars") or []) if aid in unlocked]
        matched, zh, en = detect_agent_persona(active)
        if matched and auto_switch_avatar and matched not in pins:
            pins.append(matched)
        use_custom = active and prefs.get("avatar_id") == "custom" and not auto_switch_avatar
        avatar = "custom" if use_custom else matched or "none"
        prefs.update(avatar_id=avatar, unlocked_avatars=unlocked, pinned_avatars=pins or unlocked)
        if not use_custom:
            prefs["custom_avatar_path"] = None
        prev_avatar, _ = active_avatar()
        before_pm = None
        if auto_switch_avatar and active and avatar != prev_avatar:
            card = self.task_page._pet_card
            if card.isVisible() and card.width() > 40:
                before_pm = card.grab()
        set_active_avatar(avatar, prefs.get("custom_avatar_path"), style=prefs.get("avatar_style"))
        std = self._ui_mode == "standard"
        self._persona_zh, self._persona_en = zh, en
        self.task_page.set_active_agent(active, refresh=False)
        self.task_page.set_persona_name(zh, en)
        self.chat_page.set_persona_name(zh, en)
        self.task_page.set_preferences(prefs)
        self.overview.set_pet(self._pet, unlocked)
        if auto_switch_avatar and active:
            if self._pet and not std:
                mood = self._pet.get("mood") or "calm"
                self._sync_pet(
                    {
                        **self._pet,
                        "whisper": persona_whisper_text(avatar, mood, "zh"),
                        "whisper_en": persona_whisper_text(avatar, mood, "en"),
                    }
                )
            if avatar != prev_avatar:
                self.task_page.trigger_avatar_switch_anim(before_pm)
            if not std:
                self._mini_pet.trigger_bounce()

    def _block_during_reply(self) -> bool:
        if not self._pending_chat:
            return False
        self.show_toast("Please wait for the current reply to finish." if self._lang == "en"
                        else "请等待当前回复完成后再切换。")
        return True

    def _on_quick_avatar_select(self, avatar_id: str) -> None:
        if self._block_during_reply():
            return
        target = self._find_connected_agent_for_avatar(avatar_id)
        if target:
            self._on_agent_activate(target["id"])

    # ------------------------------------------------------------------ State Sync
    def _apply_bootstrap_payload(self, data: dict[str, Any]) -> None:
        self._refresh_serial += 1
        self._tasks = list(data.get("tasks") or [])
        self._preferences = dict(data.get("preferences") or {})
        self._pet = dict(data.get("pet") or {})
        # Keep failed requests that never reached the local server, including image bytes for retry.
        pending_id = (self._pending_chat or {}).get("id")
        messages = {m["id"]: m for m in data.get("messages") or [] if m["id"] != pending_id}
        for mid, failed in list(self._failed_chat.items()):
            if ((mid in messages and messages[mid].get("reply_status", "complete") == "complete")
                    or (mid not in messages and failed.get("_server_conflict"))):
                # A cleared turn must not return as a local retry after a conflict.
                del self._failed_chat[mid]
            elif mid != pending_id:
                messages[mid] = failed
        self._messages = list(messages.values())
        self._agents = list(data.get("agents") or [])
        self._can_undo = bool(data.get("can_undo", False))
        self.chat_page.set_undo_target(data.get("undoable_proposal_id"))

        self._apply_ui_mode(self._preferences.get("ui_mode"))
        self._sync_persona_from_agent()
        set_active_click_effect(self._preferences.get("click_effect") or "sparkle")
        set_active_click_intensity(self._preferences.get("click_effect_intensity") or "medium")

        self._undo_btn.setEnabled(self._can_undo and not self._busy_requests)
        self.task_page.set_energy_mode(str(self._preferences.get("energy_mode") or "normal"))
        self.task_page.set_tasks(self._tasks)
        if not getattr(self,"_positioned",False):
            self._positioned = True
            QTimer.singleShot(0,self.task_page.calendar,self.task_page.calendar.scroll_to_start)
        self._sync_pet(self._pet)
        self.chat_page.set_messages(self._messages + ([self._pending_chat] if self._pending_chat else []))
        if self._agent_dlg:
            self._agent_dlg.set_agents(self._agents)
        self._apply_nav_texts()
        if not self._model_catalog and self._active_agent():
            self._run_api(self.api.discover_agents, self._on_agents_discovered, set_busy=False)

    def _open_quick_welcome(self) -> None:
        dlg = QuickWelcomeDialog(lang=self._lang, parent=self)
        dlg.completed.connect(self._on_quick_welcome_done)
        dlg.exec()

    def _on_quick_welcome_done(self, patch: dict[str, Any]) -> None:
        open_planner = patch.pop("_open_planner", False)
        rhythm = {}
        if open_planner:
            rhythm = {k: patch.pop(k) for k in ("daily_focus_minutes", "preferred_window", "max_block_minutes")}
            patch.pop("onboarding_completed", None)

        def _done(res: dict[str, Any]) -> None:
            prefs = res.get("preferences") or {}
            self._preferences = prefs
            self._apply_ui_mode(prefs.get("ui_mode"))
            self._sync_persona_from_agent()
            if res.get("pet"):
                self._sync_pet(res["pet"])
            if self._ui_mode == "companion":
                self.task_page.trigger_avatar_switch_anim()
            if open_planner:
                self.open_onboarding(rhythm)

        self._run_api(lambda: self.api.update_preferences(patch), _done)

    def _sync_pet(self, pet: dict[str, Any]) -> None:
        if not pet:
            return
        self._pet = pet
        self.task_page.set_pet(pet)
        self.chat_page.set_pet(pet)
        self.overview.set_pet(pet, self._preferences.get("unlocked_avatars"))

    def load_bootstrap(self) -> None:
        self._run_api(self.api.bootstrap, self._apply_bootstrap_payload)

    def _refresh_all_state(self) -> None:
        self._refresh_serial += 1
        serial, revision = self._refresh_serial, self._local_revision

        def refreshed(data):
            if serial != self._refresh_serial:
                return  # A newer full read already owns this refresh.
            if revision != self._local_revision:
                # An edit or a new reply landed while the old GET was in flight.
                self._refresh_all_state()
                return
            self._apply_bootstrap_payload(data)

        self._run_api(self.api.bootstrap, refreshed, set_busy=False)

    def _reset_demo(self, mode: str) -> None:
        action = "demo_week" if mode == "realistic_week" else "demo_fresh"
        if not self._confirm_removal(action, "reset_detail"):
            return

        def _done(data: dict[str, Any]) -> None:
            self._pending_chat = None
            self._failed_chat.clear()
            self.chat_page.set_replying(False)
            self._apply_bootstrap_payload(data)
            self._show_area(1)
            self.show_toast(_tr("toast_demo_reset", self._lang))

        self._run_api(lambda: self.api.reset_demo(mode), _done)

    # ------------------------------------------------------------------ Settings
    def open_settings(self) -> None:
        self._finish_visible_voice()
        dlg = SettingsDialog(preferences=self._preferences, lang=self._lang, parent=self)
        dlg.settings_saved.connect(self._on_settings_saved)
        dlg.exec()

    def _on_settings_saved(self, patch: dict[str, Any]) -> None:
        target = self._find_connected_agent_for_avatar(patch.get("avatar_id", ""))
        if target:
            patch["active_agent_id"] = target["id"]
        def _done(res: dict[str, Any]) -> None:
            prefs = res.get("preferences") or {}
            rhythm = ("daily_focus_minutes", "preferred_window", "max_block_minutes", "break_minutes", "energy_mode")
            rhythm_changed = any(self._preferences.get(k) != prefs.get(k) for k in rhythm)
            self._preferences = prefs
            if target:
                for agent in self._agents:
                    agent["is_active"] = agent["id"] == target["id"]
            set_active_click_effect(prefs.get("click_effect") or "sparkle")
            set_active_click_intensity(prefs.get("click_effect_intensity") or "medium")
            self._apply_ui_mode(prefs.get("ui_mode"))
            self._sync_persona_from_agent()
            if res.get("pet"):
                self._sync_pet(res["pet"])
            if self._ui_mode == "companion":
                self.task_page.trigger_avatar_switch_anim()
            if target:
                self._update_agent_badge()
            self.show_toast(_tr(self._mkey("toast_prefs_saved"), self._lang))
            if rhythm_changed:
                self._refresh_all_state()

        self._run_api(lambda: self.api.update_preferences(patch), _done)

    def _on_timetable_orientation_changed(self, orient: str) -> None:
        self._preferences["timetable_orientation"] = orient
        self._run_api(
            lambda: self.api.update_preferences({"timetable_orientation": orient}),
            lambda _res: None,
            set_busy=False,
        )

    # ------------------------------------------------------------------ Task Operations
    def _on_filter_changed(self, sort_by: str, status_filter: str) -> None:
        self._sort_by = sort_by
        self._status_filter = status_filter

    def _on_task_create(self, payload: dict[str, Any]) -> None:
        clean = {
            "title": payload["title"],
            "notes": payload.get("notes", ""),
            "category": payload.get("category", "study"),
            "priority": payload.get("priority", "P2"),
            "scheduled_start": payload.get("scheduled_start"),
            "deadline": payload.get("deadline"),
            "estimated_minutes": int(payload.get("estimated_minutes") or 45),
            "energy_required": payload.get("energy_required", "medium"),
            "locked": bool(payload.get("locked", False)),
            "source": "manual",
        }

        def _done(task: dict[str, Any]) -> None:
            def show_created(data):
                self._apply_bootstrap_payload(data)
                self.task_page.reveal_task(task)
                self.show_toast(_tr("toast_task_created" if task.get("scheduled_start") else "toast_todo_created",
                                    self._lang))

            self._run_api(self.api.bootstrap, show_created, set_busy=False)

        self._run_api(lambda: self.api.create_task(clean), _done)

    def _on_auto_schedule(self) -> None:
        if self._busy_requests:
            return
        self.task_page.set_scheduling(True)

        def done(result):
            self.task_page.set_scheduling(False)
            self._apply_bootstrap_payload(result["state"])
            messages = []
            if result["scheduled"]:
                first = next(t for t in self._tasks if t["id"] == result["first_task_id"])
                self.task_page.reveal_task(first)
                messages.append(_tr("schedule_" + result["method"], self._lang, n=result["scheduled"]))
            if result["remaining"]:
                messages.append(_tr("schedule_conflicts", self._lang, n=result["remaining"]))
            self.show_toast(" ".join(messages) or _tr("schedule_empty", self._lang))

        def failed(message):
            self.task_page.set_scheduling(False)
            self.show_toast(message, tone="danger")
            self._refresh_all_state()

        self._run_api(self.api.auto_schedule, done, on_error=failed, thinking_pet=True)

    def _on_task_quick_batch(self, payload: dict[str, Any]) -> None:
        if payload.get("_review"):
            self.open_onboarding(quick=True, prefill=payload)
            return
        language = self._lang
        text = payload.get("text") or ""
        image = payload.get("image_bytes")

        def preview():
            if image:
                result = self.api.intake_image(payload["image_filename"], image, hint=text,
                                               language=language, auto_propose=False)
            else:
                result = self.api.intake_text(text, language=language, auto_propose=False)
            return self.api.preview_batch(result["extracted_tasks"], source="image" if image else "text",
                                          start=payload.get("default_start"), language=language)

        self._run_api(preview, self._show_batch_preview, thinking_pet=True)

    def _show_batch_preview(self, message: dict) -> None:
        self._show_area(1)
        self._messages.append(message)
        self.chat_page.set_messages(self._messages)
        self._apply_nav_texts()
        self._refresh_all_state()

    def _displayed_version(self, task_id: str) -> str | None:
        return next((t.get("updated_at") for t in self._tasks if t.get("id") == task_id), None)

    def _on_task_write_error(self, message: str) -> None:
        if message.startswith(("HTTP 404:", "HTTP 409:")):
            self._refresh_all_state()
            message = ("任务已变化或不存在，本次修改未保存。请核对最新日历。" if self._lang == "zh" else
                       "Task changed or is missing. No edits saved. Check the updated calendar.")
        self.show_toast(message, tone="danger")

    def _on_task_edit(self, task_id: str, payload: dict[str, Any]) -> None:
        changes = dict(payload)
        version = changes.pop("_expected_updated_at", None) or self._displayed_version(task_id)
        if not version:
            self._refresh_all_state()
            return

        def _done(result: dict[str, Any]) -> None:
            task = result["task"]
            for index, old in enumerate(self._tasks):
                if old["id"] == task_id:
                    if datetime.fromisoformat(old["updated_at"]) > datetime.fromisoformat(task["updated_at"]):
                        return
                    self._local_revision += 1
                    self._tasks[index] = task
                    self.task_page.update_task(task)
                    if old["updated_at"] != task["updated_at"]:
                        self._mark_previews_stale()
                    break
            self._can_undo = result["can_undo"]
            self.chat_page.set_undo_target(result.get("undoable_proposal_id"))
            self._undo_btn.setEnabled(self._can_undo and not self._busy_requests)
            self._sync_pet(result["pet"])
            self.show_toast(_tr("toast_task_updated", self._lang))

        self._run_api(
            lambda: self.api.update_task(task_id, changes, include_state=True, expected_updated_at=version),
            _done, set_busy=False, on_error=self._on_task_write_error,
        )

    def _on_task_delete(self, task_id: str, version: str) -> None:
        def _done(_res: dict[str, Any]) -> None:
            self.show_toast(_tr("toast_task_deleted", self._lang))
            self._refresh_all_state()

        def _failed(message: str) -> None:
            if message.startswith(("HTTP 404:", "HTTP 409:")):
                self._refresh_all_state()
                message = ("任务已变化或不存在，未删除。请核对最新日历。" if self._lang == "zh" else
                           "Task changed or is missing. Nothing was deleted. Check the updated calendar.")
            self.show_toast(message, tone="danger")

        self._run_api(lambda: self.api.delete_task(task_id, expected_updated_at=version), _done, on_error=_failed)

    def _on_task_complete_toggle(self, task_id: str) -> None:
        existing = next((t for t in self._tasks if t.get("id") == task_id), None)
        if not existing or not existing.get("updated_at"):
            self._refresh_all_state()
            return
        version = existing["updated_at"]
        if existing.get("status") == "done":
            self._run_api(
                lambda: self.api.update_task(task_id, {"status": "todo"}, expected_updated_at=version),
                lambda _: self._refresh_all_state(), on_error=self._on_task_write_error,
            )
            return

        def _done(res: dict[str, Any]) -> None:
            self._mini_pet.set_expression("happy", hold_seconds=3.4)
            self.task_page.set_pet_expression("happy", hold_seconds=3.8)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self._refresh_all_state()

        self._run_api(lambda: self.api.toggle_complete(task_id, expected_updated_at=version), _done,
                      on_error=self._on_task_write_error)

    def _on_task_early_complete(self, task_id: str) -> None:
        """Per-task '提前完成': completes this task & celebrates."""
        version = self._displayed_version(task_id)
        if not version:
            self._refresh_all_state()
            return

        def _run() -> dict[str, Any]:
            self.api.toggle_complete(task_id, expected_updated_at=version)
            return self.api.bootstrap()

        def _done(boot: dict[str, Any]) -> None:
            self._apply_bootstrap_payload(boot)
            self._mini_pet.set_expression("happy", hold_seconds=3.4)
            self.task_page.set_pet_expression("happy", hold_seconds=3.8)
            self.show_toast(_tr(self._mkey("toast_early_done"), self._lang))

        self._run_api(_run, _done, on_error=self._on_task_write_error)

    def _on_task_push_tomorrow(self, task_id: str) -> None:
        self._on_quick_signal("push_tomorrow", {"task_id": task_id})

    def _on_task_push_later(self, task_id: str) -> None:
        self._on_quick_signal("push_later", {"task_id": task_id, "minutes_delta": 60})

    def _on_task_lock_toggle(self, task_id: str) -> None:
        version = self._displayed_version(task_id)
        if not version:
            self._refresh_all_state()
            return
        self._run_api(lambda: self.api.toggle_lock(task_id, expected_updated_at=version),
                      lambda _: self._refresh_all_state(), on_error=self._on_task_write_error)

    def _open_next_steps(self) -> None:
        if self._busy_requests:
            return
        tasks = ranked_tasks(self._tasks)
        if not tasks:
            self.show_toast("暂无可拆解的待办。先快速录入一项任务，未来的固定日程会保留。"
                            if self._lang == "zh" else "Capture a task first. Future locked appointments are excluded.")
            return
        can_time = self._ui_mode == "standard" and self._preferences.get("layout_preset") != "focus_wide"
        versions = {task["id"]: task["updated_at"] for task in tasks}
        dialog = NextStepsDialog(tasks, self._lang, self, can_time=can_time)

        def save(task_id, patch, start):
            def work():
                result = self.api.update_task(task_id, patch, include_state=True,
                                              expected_updated_at=versions[task_id])
                return result, self.api.bootstrap()

            def saved(payload):
                result, state = payload
                dialog.accept()
                self._apply_bootstrap_payload(state)
                task = result["task"]
                self.task_page.reveal_task(task)
                if start and task["status"] != "done":
                    step = next_action(task, self._lang)
                    if can_time and step:
                        self.task_page.focus_card().start_for_task({
                            **task, "title": step["title"], "estimated_minutes": step["minutes"], "_step": True})
                    self._run_api(lambda: self.api.interact_pet("focus_start"), self._sync_pet, set_busy=False)
                    self.show_toast(("开始专注 · " if self._lang == "zh" else "Starting · ") + step["title"])
                else:
                    self.show_toast("步骤已保存" if self._lang == "zh" else "Steps saved")

            def failed(message):
                if message.startswith(("HTTP 404:", "HTTP 409:")):
                    self._refresh_all_state()
                    message = ("任务已变化，步骤未保存。请关闭后重新打开。" if self._lang == "zh" else
                               "Task changed. Steps were not saved. Close and reopen this dialog.")
                dialog.show_error(message)

            self._run_api(work, saved, on_error=failed)

        dialog.save_requested.connect(save)
        dialog.exec()
        dialog.deleteLater()

    def _on_task_focus(self, task_id: str, *, from_timer: bool = False) -> None:
        existing = next((t for t in self._tasks if t.get("id") == task_id), None)
        if not existing or not existing.get("updated_at"):
            self._refresh_all_state()
            return
        version = existing["updated_at"]

        def _run() -> dict[str, Any]:
            if existing.get("status") == "todo":
                self.api.update_task(task_id, {"status": "in_progress"}, expected_updated_at=version)
            return self.api.interact_pet("focus_start")

        def _done(pet: dict[str, Any]) -> None:
            if self._ui_mode == "standard" and not from_timer:
                self.task_page.focus_card().start_for_task(existing)
            self._sync_pet(pet)
            self.show_toast(_tr(self._mkey("toast_focus_start"), self._lang))
            self._refresh_all_state()

        def _failed(message: str) -> None:
            if from_timer:
                self.task_page.focus_card().stop_timer()
            self._on_task_write_error(message)

        self._run_api(_run, _done, on_error=_failed)

    # ------------------------------------------------------------------ Companion Pet Actions
    def _pat_overview(self):
        self._run_api(lambda: self.api.interact_pet("pat"), self._sync_pet, set_busy=False)

    def _on_pet_patted(self) -> None:
        if self._ui_mode == "standard":
            return
        self._mini_pet.trigger_bounce()
        self._run_api(lambda: self.api.interact_pet("pat"), self._sync_pet, set_busy=False)

    def _on_pet_action(self, action: dict[str, Any]) -> None:
        kind = str(action.get("action_type") or "")
        payload = action.get("payload") or {}
        if kind in ("intake", "start_onboarding"):
            self.task_page.open_quick_add()
        elif kind == "focus_next":
            task_id = payload.get("task_id")
            if task_id:
                self._on_task_focus(str(task_id), from_timer=bool(payload.get("_from_timer")))
            else:
                self._run_api(lambda: self.api.interact_pet("focus_start"), self._sync_pet)
        elif kind == "focus_end":
            def _done(pet: dict[str, Any]) -> None:
                self._mini_pet.trigger_bounce()
                self._sync_pet(pet)
                self.show_toast(_tr(self._mkey("toast_focus_end"), self._lang))

            self._run_api(lambda: self.api.interact_pet("focus_end"), _done)
        elif kind == "replan_late":
            self._on_quick_signal("running_late", {"minutes_delta": 45})
        elif kind == "low_energy":
            self._on_quick_signal("low_energy", {})
        else:
            self._on_pet_patted()

    # ------------------------------------------------------------------ Quick Replan & Proposals
    def _on_quick_signal(self, signal: str, payload: dict[str, Any]) -> None:
        if self._busy_requests:
            return
        if signal in ("running_late", "low_energy") and not any(
            t.get("status") in ("todo", "in_progress") and not t.get("locked") for t in self._tasks
        ):
            self.show_toast("没有可移动的待办。已锁定和已完成的任务会保留。"
                            if self._lang == "zh" else "No movable tasks. Locked and completed tasks stay in place.")
            return
        extra = dict(payload or {})
        if "estimated_minutes" in extra and "minutes_delta" not in extra:
            extra["minutes_delta"] = int(extra.pop("estimated_minutes"))
        cleaned = {k: v for k, v in extra.items() if v is not None and v != ""}

        if signal == "low_energy":
            self._mini_pet.set_expression("sleepy", hold_seconds=4.0)
            self.task_page.set_pet_expression("sleepy", hold_seconds=4.5)
        elif signal in ("running_late", "urgent_dropin"):
            self._mini_pet.set_expression("surprised", hold_seconds=3.6)
            self.task_page.set_pet_expression("surprised", hold_seconds=4.0)

        def _done(res: dict[str, Any]) -> None:
            self._local_revision += 1
            self._show_area(1)
            for key in ("user_message", "assistant_message"):
                if res.get(key):
                    self._messages.append(res[key])
            self.chat_page.set_messages(self._messages)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self._apply_nav_texts()
            changes = len((res.get("proposal") or {}).get("diffs", []))
            if changes:
                self.show_toast(f"预览中有 {changes} 处变化，应用前日历保持不变。" if self._lang == "zh"
                                else f"Review {changes} changes. Your calendar is unchanged until you apply.")
            else:
                self.show_toast("没有需要调整的时段。" if self._lang == "zh" else "No time slots need to change.")

        self._run_api(
            lambda: self.api.quick_replan(signal, extra=cleaned, language=self._lang),
            _done,
            thinking_pet=True,
        )

    def _mark_previews_stale(self) -> None:
        for message in self._messages:
            proposal = message.get("proposal")
            if proposal and proposal["status"] == "pending" and not proposal.get("stale"):
                proposal["stale"] = True
                self.chat_page.update_proposal(proposal)

    def _on_proposal_error(self, message: str) -> None:
        if message.startswith("HTTP 409:"):
            self._refresh_all_state()
            message = ("日历或提案已变化，请查看最新预览。" if self._lang == "zh" else
                       "The calendar or proposal changed. Review the latest preview.")
        self.show_toast(message, tone="danger")

    def _on_proposal_replan(self, proposal_id: str, edits: dict, preview_only: bool) -> None:
        language = self._lang
        if preview_only:
            self._run_api(
                lambda: self.api.replan_batch(proposal_id, language, edits, preview_only=True),
                lambda res: self.chat_page.show_trial(proposal_id, edits, res["proposal"]),
                on_error=lambda _: self.chat_page.show_trial(proposal_id, edits, None),
                set_busy=False,
            )
            return

        def refresh():
            self.api.replan_batch(proposal_id, language, edits)
            return self.api.bootstrap()

        def failed(message):
            if edits and message.startswith("HTTP 409:"):
                self._refresh_all_state()
                self.show_toast("预览已在其他窗口更新，本次修改未保存。请核对最新版。" if language == "zh" else
                                "Preview changed elsewhere. Your edits were not saved. Check the latest version.",
                                tone="danger")
            else:
                self._on_proposal_error(message)

        self._run_api(refresh, self._apply_bootstrap_payload, on_error=failed)

    def _on_proposal_refresh(self, proposal_id: str) -> None:
        if self._busy_requests:
            return

        def _refresh():
            self.api.refresh_proposal(proposal_id)
            return self.api.bootstrap()

        self._run_api(_refresh, self._apply_bootstrap_payload, on_error=self._on_proposal_error, thinking_pet=True)

    def _on_proposal_apply(self, proposal_id: str) -> None:
        if self._busy_requests:
            return

        def _done(res: dict[str, Any]) -> None:
            self._local_revision += 1
            self._tasks = list(res.get("tasks") or [])
            self._can_undo = bool(res.get("can_undo", False))
            self.chat_page.set_undo_target(res.get("undoable_proposal_id"))
            self._undo_btn.setEnabled(self._can_undo and not self._busy_requests)
            updated_prop = res.get("proposal")
            if updated_prop:
                for msg in self._messages:
                    if isinstance(msg.get("proposal"), dict) and msg["proposal"].get("id") == proposal_id:
                        msg["proposal"] = updated_prop
            self.chat_page.set_messages(self._messages)
            self.task_page.set_tasks(self._tasks)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self._mini_pet.trigger_bounce()
            self.show_toast(_tr("toast_applied", self._lang))
            changed = [d.get("task_id") for d in (updated_prop or {}).get("diffs", [])]
            by_id = {t["id"]: t for t in self._tasks}
            target = next((tid for tid in changed if tid in by_id), None)
            if target and not (self._zoom == 1 and (updated_prop or {}).get("refreshable")):
                self._show_area(0)
                self.task_page.reveal_task(by_id[target])

            def refreshed(data):
                self._apply_bootstrap_payload(data)
                if target and self._zoom != 1:
                    self.task_page.reveal_task(by_id[target])

            self._run_api(self.api.bootstrap, refreshed)

        self._run_api(lambda: self.api.apply_proposal(proposal_id), _done, on_error=self._on_proposal_error)

    def _on_proposal_dismiss(self, proposal_id: str) -> None:
        if self._busy_requests:
            return

        def _done(res: dict[str, Any]) -> None:
            self._local_revision += 1
            updated_prop = res.get("proposal")
            if updated_prop:
                for msg in self._messages:
                    if isinstance(msg.get("proposal"), dict) and msg["proposal"].get("id") == proposal_id:
                        msg["proposal"] = updated_prop
            self.chat_page.set_messages(self._messages)
            self._apply_nav_texts()
            self.show_toast(_tr("toast_dismissed", self._lang))

        self._run_api(lambda: self.api.dismiss_proposal(proposal_id), _done, on_error=self._on_proposal_error)

    def _on_undo_shortcut(self) -> None:
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QPlainTextEdit, QTextEdit)):
            focus.undo()
            return
        self._on_undo()

    def _on_undo(self, proposal_id: str | None = None) -> None:
        if not self._can_undo or self._busy_requests:
            return
        # Bind toolbar and shortcut undo to what the user actually saw, too.
        proposal_id = proposal_id or self.chat_page.undo_target()
        if not proposal_id:
            self._refresh_all_state()
            return

        def _done(res: dict[str, Any]) -> None:
            self._local_revision += 1
            prior = {task["id"]: task.get("scheduled_start") for task in self._tasks}
            self._tasks = list(res.get("tasks") or [])
            self._can_undo = bool(res.get("can_undo", False))
            self.chat_page.set_undo_target(res.get("undoable_proposal_id"))
            self._undo_btn.setEnabled(self._can_undo and not self._busy_requests)
            self.task_page.set_tasks(self._tasks)
            restored = next((task for task in self._tasks if task.get("scheduled_start")
                             and task["scheduled_start"] != prior.get(task["id"])), None)
            if restored and self._zoom != 1:
                self.task_page.reveal_task(restored)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self.show_toast(_tr("toast_undone" if res["undone"] else "toast_no_undo", self._lang))
            self._refresh_all_state()

        self._run_api(lambda: self.api.undo_schedule(proposal_id), _done, on_error=self._on_proposal_error)

    # ------------------------------------------------------------------ Page 2: Multimodal AI Chat
    def _add_chat_task(self, day):
        self._finish_visible_voice()
        self.task_page._create_interval(day, -1, 45)

    def _open_chat_date(self, day):
        self._calendar_mode("day")
        self.task_page.select_date(day)

    def _open_chat_task(self, task_id: str) -> None:
        task = next((t for t in self._tasks if t["id"] == task_id), None)
        if not task:
            self.show_toast("任务已不在日历中。" if self._lang == "zh" else "This task is no longer on the calendar.")
            return
        self._show_area(0)
        self.task_page.reveal_task(task, inspect=True)

    def _on_chat_send(self, text: str) -> None:
        self._send_chat_message(text, "text")

    def _retry_chat(self, message_id: str) -> None:
        if self._busy_requests or self._pending_chat:
            return
        msg = next((m for m in self._messages if m["id"] == message_id), None)
        if not msg or msg.get("reply_status") not in {"failed", "pending"}:
            return
        attachment = msg.get("_attachment")
        if msg["input_mode"] == "image" and not attachment:
            bar = self.chat_page.input_bar
            if not bar.text() and not bar.attachment():
                bar.prefill_text(msg["content"])
            self.show_toast("Please reattach the image to send it." if self._lang == "en" else "请重新附上图片后发送。")
            return
        self._send_chat_message(msg["content"], msg["input_mode"], attachment, message_id=message_id)

    def _send_chat_message(self, text: str, mode: str, attachment: tuple[str, bytes] | None = None,
                           *, message_id: str | None = None) -> None:
        if self._pending_chat:
            return
        agent_id = (self._active_agent() or {}).get("id", "agent_builtin")
        mid = message_id or f"msg_{uuid4().hex}"
        self._messages = [m for m in self._messages if m.get("id") != mid]
        pending = {"id": mid, "role": "user", "input_mode": mode, "content": text,
                   "attachment_preview": attachment[0] if attachment else None,
                   "created_at": datetime.now().astimezone().isoformat()}
        self._pending_chat = pending
        self.chat_page.set_messages([*self._messages, pending])
        self.chat_page.set_replying(True)

        def send():
            if attachment:
                return self.api.intake_image(*attachment, hint=text, language=self._lang,
                                             agent_id=agent_id, from_chat=True, message_id=mid)
            return self.api.send_chat(text, input_mode=mode, language=self._lang, agent_id=agent_id,
                                      message_id=mid)

        def sent(result):
            if self._pending_chat is not pending:
                return
            self._local_revision += 1
            self._pending_chat = None
            self._failed_chat.pop(mid, None)
            self.chat_page.set_replying(False)
            if attachment:
                self._messages.extend([dict(pending, content=result["extracted_text"]), result["message"]])
            else:
                self._messages.extend([result["user_message"], result["assistant_message"]])
            self.chat_page.set_messages(self._messages)
            self._sync_pet(result["pet"])
            self._apply_nav_texts()
            if attachment or (result.get("proposal") or {}).get("status") == "applied":
                self._refresh_all_state()

        def failed(message):
            if self._pending_chat is not pending:
                return
            self._pending_chat = None
            self.chat_page.set_replying(False)
            detail = message.partition(": ")[2] if message.startswith("HTTP ") else message
            failure = dict(pending, reply_status="failed", reply_error=detail[:300], _attachment=attachment)
            conflict = message.startswith("HTTP 409:")
            if conflict:
                failure["_server_conflict"] = True
            if self._voice_chat and (mode == "voice" or conflict):
                self._cancel_voice()
            self._failed_chat[mid] = failure
            self._messages.append(failure)
            self.chat_page.set_messages(self._messages)
            if conflict:
                self._refresh_all_state()

        self._run_api(send, sent, on_error=failed, thinking_pet=True)

    def _show_mic_denied(self, reason: str) -> None:
        if reason == "no_device":
            self.show_toast("No microphone detected." if self._lang == "en" else "未检测到麦克风设备。", tone="danger")
            return
        if reason == "unsupported":
            self.show_toast("Voice dictation is only supported on Windows." if self._lang == "en"
                            else "当前系统暂不支持内置语音转文字。", tone="danger")
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle("Microphone permission" if self._lang == "en" else "需要麦克风权限")
        box.setText(
            "Allow microphone access for desktop apps in Windows Settings, then click the mic button again."
            if self._lang == "en"
            else "请在 Windows 设置中允许桌面应用访问麦克风，开启后再点一次麦克风按钮。"
        )
        open_btn = box.addButton("Open Settings" if self._lang == "en" else "打开系统设置", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(_tr("cancel", self._lang), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            open_microphone_settings()

    def _toggle_voice(self):
        if self._zoom == 0:
            self.switch_page(None)
        self.chat_page.input_bar._on_mic()

    def _set_voice_stage(self, stage, msg=""):
        self._abort_voice.setEnabled(stage not in ("idle", "review"))
        self.chat_page.input_bar.set_stage(stage, msg)

    def _restore_voice(self):
        self._set_voice_stage("review" if self.chat_page.input_bar._has_dictation else "idle")

    def _cancel_voice(self):
        self._voice_chat = False
        self._voice_request = None
        self._voice_cancelled = True
        if self._voice_worker is not None:
            self._voice_worker.stop_listening()
        self._restore_voice()
        # A turn waiting for the preceding reply must never go out after Stop.
        if self._voice_turns:
            draft = "\n".join(self._voice_turns)
            self._voice_turns.clear()
            self.chat_page.input_bar.accept_transcript(draft)

    def _finish_visible_voice(self):
        stage = self.chat_page.input_bar._voice_stage
        if self._voice_chat or stage in ("preparing", "downloading"):
            self._cancel_voice()
        elif stage == "recording":
            self._on_voice_toggled(False)

    def _on_voice_toggled(self, recording: bool) -> None:
        worker = self._voice_worker
        if not recording:
            if (
                worker
                and worker.stage == "recording"
                and self.chat_page.input_bar._voice_stage != "transcribing"
            ):
                self._set_voice_stage("transcribing", pick(self._lang, "正在转写…", "Transcribing…"))
                worker.stop_and_transcribe()
            else:
                self._cancel_voice()
            return
        if self._voice_request is not None or self.chat_page.input_bar._busy:
            return
        if worker is not None:
            self.show_toast(
                pick(
                    self._lang,
                    "正在结束上次录音，请稍后重试。",
                    "Finishing the previous recording. Try again shortly.",
                )
            )
            return

        bar = self.chat_page.input_bar
        continuous = not bar.text().strip() and bar.attachment() is None
        request = self._voice_request = object()
        self._set_voice_stage("preparing", pick(self._lang, "正在连接麦克风…", "Opening microphone…"))

        def _start() -> None:
            if self._voice_request is not request:
                return
            self._voice_request = None
            if continuous and (
                bar.text().strip()
                or bar.attachment() is not None
                or not self.isActiveWindow()
                or not self.chat_page.isVisible()
            ):
                self._restore_voice()
                return
            self._voice_chat = continuous
            if continuous:
                worker = VoiceDictationWorker(lang=self._lang, parent=self, continuous=True)
            else:
                worker = VoiceDictationWorker(lang=self._lang, parent=self)
            self._start_voice_worker(worker)

        def _denied(reason: str) -> None:
            if self._voice_request is not request:
                return
            self._voice_request = None
            self._restore_voice()
            self._show_mic_denied(reason)

        request_microphone_permission(_start, _denied)

    def _open_voice_file(self, path):
        if not path or self._voice_worker or self._voice_request or self._busy_requests:
            return
        self._show_area(1)
        self._set_voice_stage("transcribing", pick(self._lang, "正在读取录音…", "Reading recording…"))
        self._start_voice_worker(VoiceDictationWorker(lang=self._lang, parent=self, audio_path=path))

    def _start_voice_worker(self, worker):
        self._voice_cancelled = False
        self._voice_worker = worker
        worker.status_changed.connect(self._voice_status)
        if hasattr(worker, "level_changed"):
            worker.level_changed.connect(self._voice_level)
        self._last_voice_sequence = 0
        self._legacy_voice_events = {}
        if self._voice_chat and hasattr(worker, "turn_ready"):
            # Connect only one signal. The worker also serves older observers.
            worker.turn_ready.connect(self._voice_turn_ready)
        else:
            worker.transcribed.connect(self._voice_text)
        worker.failed.connect(self._voice_failed)
        worker.finished.connect(self._voice_finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _voice_status(self, status):
        worker = self.sender()
        if worker is not self._voice_worker or self._voice_cancelled:
            return
        stage = {"init": "preparing", "loading": "preparing" if self._voice_chat else "transcribing"}.get(
            worker.stage, worker.stage
        )
        if self.chat_page.input_bar._voice_stage == "transcribing" and stage not in (
            "transcribing",
            "downloading",
        ):
            return
        self._set_voice_stage(stage, status)

    def _voice_level(self, level):
        if self.sender() is self._voice_worker and self.chat_page.input_bar._voice_stage in (
            "recording",
            "conversation",
        ):
            self.chat_page.set_level(level)

    def _voice_turn_ready(self, sequence, transcript, elapsed):
        if self.sender() is not self._voice_worker or self._voice_cancelled or not self._voice_chat:
            return
        if sequence <= self._last_voice_sequence:
            return
        self._last_voice_sequence = sequence
        self._queue_voice_text(transcript)

    def _voice_text(self, transcript, elapsed):
        if self.sender() is not self._voice_worker or self._voice_cancelled:
            return
        if not self._voice_chat:
            if self._last_voice_sequence:
                return
            self._last_voice_sequence = 1
            self._abort_voice.setEnabled(False)
            self.chat_page.input_bar.accept_transcript(transcript)
            return
        # Legacy continuous providers have no event ID. Coalesce short retries
        # in this worker only. Numbered speech segments never use this heuristic.
        now = monotonic()
        self._legacy_voice_events = {k: t for k, t in self._legacy_voice_events.items() if now - t < 3}
        event = (transcript.strip(), elapsed)
        if event in self._legacy_voice_events:
            return
        self._legacy_voice_events[event] = now
        self._queue_voice_text(transcript)

    def _queue_voice_text(self, transcript):
        if transcript.strip():
            self._voice_turns.append(transcript.strip())
            self._send_next_voice_turn()

    def _send_next_voice_turn(self):
        """Serialize turns through the same chat endpoint as messages typed by hand."""
        if not self._voice_chat or not self._voice_turns:
            return
        bar = self.chat_page.input_bar
        if (
            not self.chat_page.isVisible()
            or self.isMinimized()
            or not self.isActiveWindow()
            or QApplication.activeModalWidget() is not None
            or bar.text().strip()
            or bar.attachment() is not None
        ):
            self._cancel_voice()
            return
        if not self._pending_chat and not self._busy_requests:
            self._send_chat_message(self._voice_turns.popleft(), "voice")
        bar.set_waiting_turns(len(self._voice_turns))

    def _voice_failed(self, reason):
        if self.sender() is self._voice_worker and not self._voice_cancelled:
            self._cancel_voice()
            self.show_toast(reason, tone="danger")

    def _voice_finished(self):
        if self.sender() is self._voice_worker:
            self._voice_worker = None
            if self._voice_chat:
                self._cancel_voice()
            elif self.chat_page.input_bar._recording:
                self._restore_voice()

    def _on_chat_image(self, filename: str, raw_bytes: bytes, hint: str) -> None:
        self._send_chat_message(hint, "image", (filename, raw_bytes))

    def _confirm_removal(self, action: str, detail: str) -> bool:
        box = QMessageBox(self)
        label = _tr(action, self._lang).rstrip("…")
        box.setWindowTitle(label)
        box.setText(_tr(detail, self._lang))
        confirm = box.addButton(label, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(_tr("cancel", self._lang), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is confirm

    def _on_clear_chat(self) -> None:
        if not self._messages or not self._confirm_removal("clear_chat", "clear_chat_detail"):
            return

        def _done(_res: dict[str, Any]) -> None:
            self._pending_chat = None
            self._failed_chat.clear()
            self._local_revision += 1
            self._messages = []
            self.chat_page.set_messages([])
            self._apply_nav_texts()
            self.show_toast(_tr("toast_chat_cleared", self._lang))

        self._run_api(self.api.clear_chat, _done)

    # ------------------------------------------------------------------ 1-3 Min Onboarding Dialog
    def open_onboarding(self, rhythm=None, *, quick=False, prefill=None) -> None:
        self._finish_visible_voice()
        if self._busy_requests or self._onboarding_dlg:
            return
        dlg = OnboardingDialog(lang=self._lang, parent=self, rhythm=rhythm, quick=quick)
        self._onboarding_dlg = dlg
        dlg.intake_text_requested.connect(self._on_onboard_text)
        dlg.intake_voice_requested.connect(self._on_onboard_voice)
        dlg.intake_image_requested.connect(self._on_onboard_image)
        dlg.onboarding_finished.connect(self._on_onboarding_finished)
        if prefill:
            dlg.batch_start = prefill.get("default_start")
            if prefill.get("image_bytes"):
                dlg._select_mode("photo")
                dlg._set_image(prefill["image_filename"], prefill["image_bytes"])
                dlg._hint_edit.setText(prefill.get("text") or "")
            else:
                dlg._text_edit.setPlainText(prefill.get("text") or "")
            QTimer.singleShot(0, dlg, dlg._on_primary)
        dlg.exec()
        self._onboarding_dlg = None
        dlg.deleteLater()

    def _review_callback(self):
        dialog = self._onboarding_dlg

        def ready(result):
            if dialog is not None and self._onboarding_dlg is dialog:
                dialog.review_extraction(result)

        return ready

    def _on_onboard_text(self, text: str) -> None:
        self._run_api(
            lambda: self.api.intake_text(text, language=self._lang, auto_propose=False),
            self._review_callback(),
        )

    def _on_onboard_voice(self, transcript: str) -> None:
        self._run_api(
            lambda: self.api.intake_voice(transcript, duration_sec=6.0, language=self._lang, auto_propose=False),
            self._review_callback(),
        )

    def _on_onboard_image(self, filename: str, raw_bytes: bytes, hint: str) -> None:
        self._run_api(
            lambda: self.api.intake_image(filename, raw_bytes, hint=hint, language=self._lang, auto_propose=False),
            self._review_callback(),
        )

    def _on_onboarding_finished(self, payload: dict[str, Any]) -> None:
        dialog = self._onboarding_dlg
        drafts = payload["confirmed_drafts"]
        rhythm = {key: payload[key] for key in ("daily_focus_minutes", "preferred_window",
                                                "max_block_minutes", "break_minutes", "elapsed_seconds")}
        if dialog and dialog.quick:
            rhythm = None  # Reuse current settings without changing the user's preferences.

        def ready(message):
            if self._onboarding_dlg is dialog and dialog:
                dialog.accept()
            self._show_batch_preview(message)

        start = dialog.batch_start if dialog else None
        self._run_api(lambda: self.api.preview_batch(drafts, start=start, onboarding=rhythm, source=payload["source"],
                                                     language=self._lang), ready, thinking_pet=True)

    # ------------------------------------------------------------------ Multi-Agent Hub
    def open_agent_hub(self) -> None:
        self._finish_visible_voice()
        if self._block_during_reply():
            return
        dlg = AgentHubDialog(lang=self._lang, parent=self)
        self._agent_dlg = dlg
        if self._model_catalog:
            dlg.set_model_catalog(self._model_catalog, self._model_endpoints)
        if self._discovered_tools is not None:
            dlg.set_discovered_tools(self._discovered_tools)
        dlg.set_agents(self._agents)
        self._run_api(
            self.api.discover_agents, self._on_agents_discovered, set_busy=False,
            on_error=lambda msg: (self._agent_dlg.set_discovered_tools([]), self._agent_dlg.show_notice(msg))
            if self._agent_dlg is dlg else None,
        )

        dlg.agent_activate_requested.connect(self._on_agent_activate)
        dlg.agent_toggle_strict_requested.connect(self._on_agent_strict_toggle)
        dlg.agent_model_changed.connect(self._on_agent_model_change)
        dlg.agent_benchmark_requested.connect(self._on_agent_benchmark)
        dlg.agent_check_requested.connect(lambda aid: self._run_api(lambda: self.api.check_agent(aid),
                                                                     self._on_agent_config_saved))
        dlg.agent_key_changed.connect(lambda aid, key: self._run_api(
            lambda: self.api.update_agent(aid, {"api_key": key}), self._on_agent_config_saved))
        dlg.agent_create_requested.connect(self._on_agent_create)
        dlg.agent_delete_requested.connect(self._on_agent_delete)
        dlg.agent_quick_connect_requested.connect(self._on_agent_quick_connect)
        dlg.agent_launch_requested.connect(self._on_agent_launch)
        dlg.exec()
        self._agent_dlg = None

    def _on_agents_discovered(self, data: dict[str, Any]) -> None:
        tools = data.get("tools") or []
        self._discovered_tools = list(tools)
        self._model_catalog = dict(data.get("models") or {})
        self._model_endpoints = {mid: url for tool in tools for mid, url in tool.get("model_endpoints", {}).items()}
        self.chat_page.set_model_catalog(self._model_catalog, self._model_endpoints)
        if self._agent_dlg:
            self._agent_dlg.set_model_catalog(self._model_catalog, self._model_endpoints)
            self._agent_dlg.set_discovered_tools(tools)

    def _on_agent_model_change(self, agent_id: str, model_name: str) -> None:
        if self._block_during_reply():
            self._update_agent_badge()
            return
        clean = str(model_name or "").strip()
        if not clean:
            return
        self._finish_visible_voice()

        def _done(updated: dict[str, Any]) -> None:
            self._on_agent_config_saved(updated)
            if self._agent_dlg:
                self._agent_dlg.show_notice("")
            self.show_toast(
                f"Model switched to {clean}" if self._lang == "en" else f"已切换模型：{clean}",
                duration_ms=2800,
            )

        def failed(message):
            self._update_agent_badge()
            if self._agent_dlg:
                self._agent_dlg.set_agents(self._agents)
                self._agent_dlg.show_notice(message)
            else:
                self.show_toast(message, tone="danger")

        if self._agent_dlg:
            self._agent_dlg.show_notice("Testing new model…" if self._lang == "en" else "正在切换并测试模型连接，请稍候…")
        self._run_api(lambda: self.api.update_agent(agent_id, {"model_name": clean}), _done, on_error=failed)

    def _on_agent_config_saved(self, updated: dict) -> None:
        self._sync_agents([updated if agent["id"] == updated["id"] else agent for agent in self._agents])
        if self._agent_dlg and not is_connected(updated):
            self._agent_dlg.show_notice("Connection failed. Reconnect to retry." if self._lang == "en"
                                        else "连接测试未通过，请重新接入。")

    def _on_agent_quick_connect(self, tool_id: str, model_name: str = "") -> None:
        def _done(res: dict[str, Any]) -> None:
            self._sync_agents(res.get("agents") or [], auto_switch_avatar=True)
            if self._agent_dlg:
                self._agent_dlg.connected()
            ag = res.get("agent") or self._active_agent()
            if ag:
                self.show_toast(_tr("toast_agent_active", self._lang, name=ag.get("name", tool_id)))

        if self._agent_dlg:
            self._agent_dlg.show_notice("Testing connection…" if self._lang == "en" else "正在发送测试消息，等待模型回复…")
        self._run_api(lambda: self.api.quick_connect_agent(tool_id, model_name), _done)

    def _on_agent_launch(self, tool_id: str) -> None:
        def _done(res: dict[str, Any]) -> None:
            if res.get("launched"):
                nm = str(res.get("name") or tool_id)
                self.show_toast(f"正在打开 {nm}…" if self._lang == "zh" else f"Opening {nm}…")
            else:
                self.show_toast(str(res.get("detail") or "Launch failed"), tone="danger")

        self._run_api(lambda: self.api.launch_local_agent(tool_id), _done, set_busy=False)

    def _on_protocol_loaded(self, spec: dict[str, Any]) -> None:
        self._protocol_spec = spec
        if self._agent_dlg:
            self._agent_dlg.set_protocol_spec(spec)

    def _on_agent_activate(self, agent_id: str) -> None:
        if self._block_during_reply():
            return
        active = self._active_agent()
        if active and active.get("id") == agent_id:
            return
        self._finish_visible_voice()

        def _done(res: dict[str, Any]) -> None:
            self._sync_agents(res.get("agents") or [], auto_switch_avatar=True)
            active = self._active_agent()
            if active:
                self.show_toast(_tr("toast_agent_active", self._lang, name=active.get("name", agent_id)))

        self._run_api(lambda: self.api.activate_agent(agent_id), _done)

    def _on_agent_strict_toggle(self, agent_id: str, strict: bool) -> None:
        def _done(_updated: dict[str, Any]) -> None:
            self._run_api(self.api.list_agents, lambda r: self._sync_agents(r.get("agents") or []), set_busy=False)
            self.show_toast(_tr("toast_strict_on" if strict else "toast_strict_off", self._lang))

        self._run_api(lambda: self.api.update_agent(agent_id, {"strict_constraints": strict}), _done)

    def _on_agent_benchmark(self, agent_id: str) -> None:
        def _done(res: dict[str, Any]) -> None:
            if self._agent_dlg:
                self._agent_dlg.set_benchmark_result(res)
            self._run_api(self.api.list_agents, lambda r: self._sync_agents(r.get("agents") or []), set_busy=False)
            self.show_toast(
                _tr(
                    "toast_bench_done",
                    self._lang,
                    raw=float(res.get("raw_average_score") or 0),
                    macp=float(res.get("constrained_average_score") or 0),
                    delta=float(res.get("parity_delta") or 0),
                ),
                duration_ms=6500,
            )

        self._run_api(lambda: self.api.benchmark_agent(agent_id), _done)

    def _on_agent_create(self, payload: dict[str, Any]) -> None:
        def _done(created: dict[str, Any]) -> None:
            others = [{**a, "is_active": False} for a in self._agents]
            self._sync_agents([*others, created], auto_switch_avatar=True)
            if self._agent_dlg:
                self._agent_dlg.connected()
            self.show_toast(_tr("toast_agent_added", self._lang, name=created["name"]))

        self._run_api(lambda: self.api.create_agent(payload), _done)

    def _on_agent_delete(self, agent_id: str) -> None:
        def _done(_res: dict[str, Any]) -> None:
            self._run_api(self.api.list_agents, lambda r: self._sync_agents(r.get("agents") or []), set_busy=False)
            self.show_toast(_tr("toast_agent_deleted", self._lang))

        self._run_api(lambda: self.api.delete_agent(agent_id), _done)

    def _sync_agents(self, agents: list[dict[str, Any]], *, auto_switch_avatar: bool = False) -> None:
        self._agents = list(agents)
        if self._agent_dlg:
            self._agent_dlg.set_agents(self._agents)
        self._sync_persona_from_agent(auto_switch_avatar=auto_switch_avatar)
        self._update_agent_badge()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (
            event.type() == event.Type.ActivationChange
            and not self.isActiveWindow()
            and getattr(self, "_voice_chat", False)
        ):
            self._cancel_voice()
        if event.type() == event.Type.WindowStateChange and self.isMinimized() and hasattr(self, "chat_page"):
            self._finish_visible_voice()

    def hideEvent(self, event):
        if self._voice_chat:
            self._cancel_voice()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._voice_request = None
        self._voice_cancelled = True
        self._voice_chat = False
        self._voice_turns.clear()
        workers = list(self._workers)
        if self._voice_worker is not None:
            try:
                self._voice_worker.stop_listening()
            except RuntimeError:
                pass
            workers.append(self._voice_worker)
            self._voice_worker = None
        for w in workers:
            for sig_name in ("succeeded", "failed", "transcribed", "turn_ready", "fallback_ready", "status_changed", "level_changed"):
                sig = getattr(w, sig_name, None)
                if sig is not None:
                    try:
                        sig.disconnect()
                    except Exception:
                        pass
            try:
                if w.isRunning() and not w.wait(400):
                    # Detach & retain reference so Qt never aborts on parent destruction
                    w.setParent(None)
                    _DETACHED_WORKERS.append(w)
                    w.finished.connect(
                        lambda worker=w: (
                            _DETACHED_WORKERS.remove(worker) if worker in _DETACHED_WORKERS else None,
                            worker.deleteLater(),
                        )
                    )
            except RuntimeError:
                pass
        self._workers.clear()
        super().closeEvent(event)
