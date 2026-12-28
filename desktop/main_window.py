"""Main native PySide6 controller window for Mote Planner (Cute 2D Calendar + AI-chan, Zero WebView)."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any, Callable
from uuid import uuid4

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from desktop.api_client import ApiWorker, MoteApiClient
from desktop.ui import (
    AIChatPage,
    AgentHubDialog,
    COLORS,
    MotePetWidget,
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
from desktop.ui.animations import AnimatedStackedWidget, ClickSparkleOverlay, install_motion
from desktop.ui.pet_widget import active_avatar, detect_agent_persona, is_connected, persona_whisper_text
from desktop.ui.theme import make_badge, make_button, make_label, set_badge
from desktop.ui.vendor_icons import app_logo_pixmap, vendor_icon
from desktop.voice_helper import (
    SAMPLE_VOICE_TRANSCRIPTS,
    VoiceDictationWorker,
    open_microphone_settings,
    request_microphone_permission,
)


_NAV_T: dict[str, tuple[str, str]] = {
    "title": ("Mote · 2D 手账日历与 AI 娘伴学", "Mote · 2D Anime DDL Planner"),
    "title_std": ("Mote · 2D 手账日历与日程规划", "Mote · 2D Stationery DDL Planner"),
    "subtitle": ("可爱 2D 手账日程", "2D Kawaii DDL"),
    "subtitle_std": ("2D 手账日程", "2D DDL Planner"),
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
    "toast_task_created": ("已添加到日历！", "Task added to calendar!"),
    "toast_todo_created": ("已加入待办，可点「AI 排期」安排时间。", "To-do saved. Use AI Schedule to find a time."),
    "schedule_empty": ("没有需要排期的待办。", "No tasks need scheduling."),
    "schedule_ai": ("AI 已安排 {n} 个时段，可撤销。", "AI scheduled {n} blocks. You can undo this."),
    "schedule_local": ("本地排期已安排 {n} 个时段，可撤销。", "Scheduled {n} blocks locally. You can undo this."),
    "schedule_fallback": ("AI 未给出可用时段，已在本地安排 {n} 个时段，可撤销。",
                          "AI returned no usable times. Scheduled {n} blocks locally. You can undo this."),
    "schedule_conflicts": ("{n} 项待办在截止前没有合适的空档。", "No time before the deadline for {n} tasks."),
    "toast_task_updated": ("任务已更新。", "Task updated."),
    "toast_task_deleted": ("已删除任务。", "Task deleted."),
    "toast_early_done": ("太棒了！提前完成这项任务，AI 娘给你点个赞！", "Awesome! Finished early — high five from AI-chan!"),
    "toast_early_done_std": ("已标记完成。", "Marked complete."),
    "toast_pushed_tomorrow": ("已推到明天安排，随时可按 Ctrl+Z 撤销。", "Moved to tomorrow! Press Ctrl+Z anytime to undo."),
    "toast_pushed_later": ("已往后顺延到稍后的空档，随时可按 Ctrl+Z 撤销。", "Pushed to a later slot! Press Ctrl+Z anytime to undo."),
    "toast_prefs_saved": ("已保存个性化设置与 AI 娘形象！", "Preferences & AI-chan avatar saved!"),
    "toast_prefs_saved_std": ("已保存偏好设置。", "Preferences saved."),
    "toast_focus_start": ("进入专注模式，AI 娘安静陪你推进这一步。", "Focus mode started — AI-chan is right here with you."),
    "toast_focus_start_std": ("已开始专注计时。", "Focus session started."),
    "toast_focus_end": ("专注完成！给你一个大大的击掌！", "Focus session complete! High five!"),
    "toast_focus_end_std": ("本段专注已完成。", "Focus session complete."),
    "toast_onboard_done": ("已在 {sec} 秒内完成 DDL 规划并自动排进日历！", "DDL plan created & scheduled in {sec}s!"),
    "toast_agent_active": ("已切换当前 Agent：{name}", "Active agent switched to: {name}"),
    "toast_agent_added": ("已接入新 Agent：{name}", "Connected new agent: {name}"),
    "toast_agent_deleted": ("已移除自定义 Agent。", "Removed custom agent."),
    "toast_strict_on": ("已开启 MACP 严格约束守卫。", "MACP strict guardrails enabled."),
    "toast_strict_off": ("已切换为原始无约束模式（便于对比效果）。", "Raw unconstrained mode enabled."),
    "toast_bench_done": ("5 项一致性基准完成：原始 {raw:.0f} → 约束后 {macp:.0f}（+{delta:.0f}）", "5-case parity benchmark: Raw {raw:.0f} → MACP {macp:.0f} (+{delta:.0f})"),
    "toast_demo_reset": ("已重置日历状态。", "Calendar state reset."),
    "toast_chat_cleared": ("已清空对话记录。", "Chat history cleared."),
    "toast_replan_ready": ("已生成动态重排提案，请在下方确认应用。", "Dynamic replan proposal ready — review & apply below."),
    "voice_listening": ("正在聆听语音… 请说话", "Listening… speak now"),
    "voice_fallback_title": ("语音转写输入（无麦克风/降级模式）", "Voice Transcript Input"),
    "voice_fallback_msg": ("系统语音识别未捕获到音频，可直接编辑或使用下方示例语音转写：", "Desktop mic speech wasn't captured. Edit or confirm this voice transcript:"),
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
        self._welcome_shown = False

        self._workers: list[ApiWorker] = []
        self._busy_requests = 0
        self._voice_worker: VoiceDictationWorker | None = None
        self._onboarding_dlg: OnboardingDialog | None = None
        self._agent_dlg: AgentHubDialog | None = None

        self.setMinimumSize(1160, 700)
        set_active_ui_mode(self._ui_mode)
        self._build_ui()
        self._apply_initial_screen_geometry()
        self._wire_signals()
        self._apply_ui_mode(self._ui_mode)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)

        QShortcut(QKeySequence("Ctrl+1"), self, activated=lambda: self.switch_page(0))
        QShortcut(QKeySequence("Ctrl+2"), self, activated=lambda: self.switch_page(1))
        QShortcut(QKeySequence("Ctrl+Z"), self, activated=self._on_undo_shortcut)

        QTimer.singleShot(30, self.load_bootstrap)

    # ------------------------------------------------------------------ UI Construction
    def _build_ui(self) -> None:
        central = QWidget(self)
        self._central = central
        central.setObjectName("CanvasRoot")
        central.setStyleSheet(f"QWidget#CanvasRoot {{ background: {COLORS['paper']}; }}")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame(central)
        self._header = header
        header.setObjectName("TopNav")
        header.setStyleSheet(
            f"""
            QFrame#TopNav {{
                background: {COLORS['surface']};
                border-bottom: 2px solid {COLORS['line']};
            }}
            """
        )
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(18, 8, 18, 8)
        h_lay.setSpacing(10)

        # Left Brand: crisp Mote app icon (Standard) or Mini AI-chan badge (Companion)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(9)
        self._brand_logo = QLabel(header)
        self._brand_logo.setFixedSize(30, 30)
        self._brand_logo.setPixmap(app_logo_pixmap(30, 2.0))
        self._mini_pet = MotePetWidget("mini", header)
        self._mini_pet.clicked.connect(self._on_pet_patted)
        self._mini_pet.hide()
        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        self._brand_title = make_label("Mote", "H3")
        self._brand_sub = make_label("", "Subtle")
        brand_col.addWidget(self._brand_title)
        brand_col.addWidget(self._brand_sub)
        brand_row.addWidget(self._brand_logo)
        brand_row.addWidget(self._mini_pet)
        brand_row.addLayout(brand_col)
        h_lay.addLayout(brand_row)

        h_lay.addStretch(1)

        # Center 2-Page Segmented Switcher
        seg_wrap = QFrame(header)
        self._seg_wrap = seg_wrap
        seg_wrap.setStyleSheet(
            f"QFrame {{ background: {COLORS['soft']}; border: 2px solid {COLORS['line']}; border-radius: 14px; }}"
        )
        seg_lay = QHBoxLayout(seg_wrap)
        seg_lay.setContentsMargins(4, 4, 4, 4)
        seg_lay.setSpacing(4)

        self._tab_tasks_btn = QPushButton(seg_wrap)
        self._tab_tasks_btn.setObjectName("SegTab")
        self._tab_tasks_btn.setCheckable(True)
        self._tab_tasks_btn.setChecked(True)
        self._tab_tasks_btn.setIcon(make_icon("calendar", COLORS["ink"], 15))
        self._tab_tasks_btn.clicked.connect(lambda: self.switch_page(0))
        install_motion(self._tab_tasks_btn, rest_y=1.0, hover_y=3.5, press_y=0.0)

        self._tab_chat_btn = QPushButton(seg_wrap)
        self._tab_chat_btn.setObjectName("SegTab")
        self._tab_chat_btn.setCheckable(True)
        self._tab_chat_btn.setIcon(make_icon("sparkle", COLORS["ink"], 15))
        self._tab_chat_btn.clicked.connect(lambda: self.switch_page(1))
        install_motion(self._tab_chat_btn, rest_y=1.0, hover_y=3.5, press_y=0.0)

        seg_lay.addWidget(self._tab_tasks_btn)
        seg_lay.addWidget(self._tab_chat_btn)
        h_lay.addWidget(seg_wrap)

        h_lay.addStretch(1)

        # Right Action Pills (速建已融入普通「新建任务」，顶栏更清爽)
        self._agents_btn = make_button("", "ChipButton", icon="shield", icon_color=COLORS["brand"], icon_size=14)
        self._agents_btn.clicked.connect(self.open_agent_hub)

        self._settings_btn = make_button("", "ChipButton", icon="sparkle", icon_color=COLORS["peach"], icon_size=14)
        self._settings_btn.clicked.connect(self.open_settings)

        self._undo_btn = make_button("", "GhostButton", icon="chevron_left", icon_color=COLORS["muted"], icon_size=14)
        self._undo_btn.setEnabled(False)
        self._undo_btn.clicked.connect(lambda: self._on_undo())

        self._demo_btn = make_button("", "GhostButton")
        self._demo_menu = QMenu(self)
        self._act_demo_fresh = QAction(self)
        self._act_demo_fresh.triggered.connect(lambda: self._reset_demo("fresh_onboarding"))
        self._act_demo_week = QAction(self)
        self._act_demo_week.triggered.connect(lambda: self._reset_demo("realistic_week"))
        self._demo_menu.addAction(self._act_demo_fresh)
        self._demo_menu.addAction(self._act_demo_week)
        self._demo_btn.setMenu(self._demo_menu)

        self._lang_btn = make_button("EN", "GhostButton")
        self._lang_btn.setFixedWidth(50)
        self._lang_btn.clicked.connect(self._toggle_language)

        for btn in (
            self._agents_btn,
            self._settings_btn,
            self._undo_btn,
            self._demo_btn,
            self._lang_btn,
        ):
            install_motion(btn, rest_y=1.0, hover_y=3.8, press_y=0.0)
            h_lay.addWidget(btn)

        root.addWidget(header)

        # Toast Strip
        self._toast_frame = QFrame(central)
        self._toast_frame.setVisible(False)
        t_lay = QHBoxLayout(self._toast_frame)
        t_lay.setContentsMargins(20, 7, 20, 7)
        t_lay.setSpacing(8)
        self._toast_badge = make_badge("Mote", "brand")
        self._toast_label = make_label("", "Body")
        self._toast_close = make_button("×", "GhostButton")
        self._toast_close.setFixedSize(24, 24)
        self._toast_close.clicked.connect(self._hide_toast)
        t_lay.addWidget(self._toast_badge)
        t_lay.addWidget(self._toast_label, 1)
        t_lay.addWidget(self._toast_close)
        root.addWidget(self._toast_frame)

        # Core 2-Page Animated Stacked Content
        self._stack = AnimatedStackedWidget(central)
        self.task_page = TaskListPage(lang=self._lang, parent=self._stack)
        self.chat_page = AIChatPage(lang=self._lang, parent=self._stack)
        self._stack.addWidget(self.task_page)
        self._stack.addWidget(self.chat_page)
        root.addWidget(self._stack, 1)

        # Global 2D click sparkle overlay across the entire window
        self._sparkle_overlay = ClickSparkleOverlay(self)

    def _apply_initial_screen_geometry(self) -> None:
        """Open spaciously sized for 1K (1080p) and 2K (1440p) screens without overflowing."""
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(1520, 920)
            self.task_page.apply_screen_scale(1520, 920)
            return
        avail = screen.availableGeometry()
        if avail.width() >= 2100 or avail.height() >= 1200:
            # 2K / 4K spacious desktop
            w = min(1820, max(1560, int(avail.width() * 0.78)))
            h = min(1060, max(920, int(avail.height() * 0.84)))
        else:
            # 1K (1920x1080 at 100% or 125% scaling)
            w = min(1580, max(1180, avail.width() - 36))
            h = min(940, max(720, avail.height() - 40))
        self.resize(w, h)
        self.move(
            avail.x() + max(0, (avail.width() - w) // 2),
            avail.y() + max(0, (avail.height() - h) // 2),
        )
        self.task_page.apply_screen_scale(w, h)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "task_page"):
            self.task_page.apply_screen_scale(self.width(), self.height())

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
        self.task_page.open_onboarding_requested.connect(self.open_onboarding)
        self.task_page.open_settings_requested.connect(self.open_settings)
        self.task_page.open_agents_requested.connect(self.open_agent_hub)
        self.task_page.avatar_quick_selected.connect(self._on_quick_avatar_select)
        self.task_page.timetable_orientation_toggled.connect(self._on_timetable_orientation_changed)
        self.task_page.filter_changed.connect(self._on_filter_changed)

        # Page 2: AI Chat signals
        self.chat_page.send_text.connect(self._on_chat_send)
        self.chat_page.retry_requested.connect(self._retry_chat)
        self.chat_page.voice_record_toggled.connect(self._on_voice_toggled)
        self.chat_page.voice_sample_requested.connect(self._on_voice_sample)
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

        def _ok(result: Any) -> None:
            _release_busy()
            on_success(result)

        def _err(msg: str) -> None:
            _release_busy()
            if thinking_pet and self._pet:
                self._sync_pet(self._pet)
            if on_error:
                on_error(msg)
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
        self._agents_btn.setEnabled(not busy)
        self._settings_btn.setEnabled(not busy)
        self.task_page.set_busy(busy)
        self.chat_page.set_busy(busy)
        if self._onboarding_dlg and self._onboarding_dlg.isVisible():
            self._onboarding_dlg.set_busy(busy)
        if self._agent_dlg and self._agent_dlg.isVisible():
            self._agent_dlg.set_busy(busy)

    # ------------------------------------------------------------------ Navigation & Toast
    def switch_page(self, index: int) -> None:
        self._stack.setCurrentIndexAnimated(index)
        self._tab_tasks_btn.setChecked(index == 0)
        self._tab_chat_btn.setChecked(index == 1)
        if index == 1:
            self.chat_page.scroll_to_bottom()

    def show_toast(self, message: str, tone: str = "brand", duration_ms: int = 4200) -> None:
        bg = COLORS["coral_soft"] if tone == "danger" else COLORS["lemon_soft"]
        self._toast_frame.setStyleSheet(
            f"QFrame {{ background: {bg}; border-bottom: 1.5px solid {COLORS['line']}; }}"
            "QLabel { border: none; background: transparent; }"
        )
        badge_txt = "!" if tone == "danger" else (
            "Mote" if self._ui_mode == "standard" else (self._persona_en if self._lang == "en" else self._persona_zh)
        )
        set_badge(self._toast_badge, badge_txt, "danger" if tone == "danger" else "brand")
        self._toast_label.setText(message)
        self._toast_frame.setVisible(True)
        self._toast_timer.start(duration_ms)

    def _hide_toast(self) -> None:
        self._toast_frame.setVisible(False)

    def _toggle_language(self) -> None:
        self._lang = "en" if self._lang == "zh" else "zh"
        self.task_page.set_language(self._lang)
        self.chat_page.set_language(self._lang)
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
        std = um == "standard"
        self._ui_mode = um
        set_active_ui_mode(um)
        self._settings_btn.setIcon(make_icon("settings" if std else "sparkle", COLORS["peach"], 14))
        self._brand_logo.setVisible(std)
        aid, _ = active_avatar()
        self._mini_pet.setVisible((not std) and aid != "none")
        self.chat_page.pet.setVisible(std or aid != "none")
        self.chat_page.hero_pet.setVisible(std or aid != "none")
        self.task_page.set_ui_mode(um)
        self.chat_page.set_ui_mode(um)
        self._apply_nav_texts()

    def _apply_nav_texts(self) -> None:
        lang = self._lang
        self.setWindowTitle(_tr(self._mkey("title"), lang))
        self._brand_sub.setText(_tr(self._mkey("subtitle"), lang))
        open_cnt = sum(1 for t in self._tasks if t.get("status") in ("todo", "in_progress"))
        pending_cnt = sum(
            1
            for m in self._messages
            if isinstance(m.get("proposal"), dict) and m["proposal"].get("status") == "pending"
        )
        t_lbl = _tr("tab_tasks", lang)
        c_lbl = _tr("tab_chat", lang)
        self._tab_tasks_btn.setText(f"{t_lbl} ({open_cnt})" if open_cnt else t_lbl)
        self._tab_chat_btn.setText(f"{c_lbl} · {pending_cnt}" if pending_cnt else c_lbl)
        self._settings_btn.setText(_tr("settings", lang))
        self._undo_btn.setText(_tr("undo", lang))
        self._demo_btn.setText(_tr("demo", lang))
        self._act_demo_week.setText(_tr("demo_week", lang))
        self._act_demo_fresh.setText(_tr("demo_fresh", lang))
        self._lang_btn.setText(_tr("lang_btn", lang))
        self._update_agent_badge()

    def _active_agent(self) -> dict[str, Any] | None:
        return next((a for a in self._agents if a.get("is_active") and is_connected(a)), None)

    def _update_agent_badge(self) -> None:
        active = self._active_agent()
        base = _tr("agents", self._lang)
        self._agents_btn.setText(f"{base} · {active['name']}" if active else base)
        if self._ui_mode == "standard":
            if active:
                matched, _, _ = detect_agent_persona(active)
                self._agents_btn.setIcon(vendor_icon(matched or "ai_mote", 15, framed=False))
            else:
                self._agents_btn.setIcon(make_icon("nodes", "#4B5563", 14))
        else:
            self._agents_btn.setIcon(make_icon("shield", COLORS["brand"], 14))
        self.chat_page.set_active_agent(active)
        self.task_page.set_active_agent(active)

    def _find_connected_agent_for_avatar(self, avatar_id: str) -> dict[str, Any] | None:
        return next((a for a in self._agents if is_connected(a)
                     and detect_agent_persona(a)[0] == avatar_id), None)

    def _sync_persona_from_agent(self, *, auto_switch_avatar: bool = False) -> None:
        active = self._active_agent()
        prefs = self._preferences
        unlocked = list(dict.fromkeys(aid for ag in self._agents if is_connected(ag)
                                      if (aid := detect_agent_persona(ag)[0])))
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
        self._brand_logo.setVisible(std)
        self._mini_pet.setVisible((not std) and avatar != "none")
        self.chat_page.pet.setVisible(std or avatar != "none")
        self.chat_page.hero_pet.setVisible(std or avatar != "none")
        self._persona_zh, self._persona_en = zh, en
        self.task_page.set_active_agent(active, refresh=False)
        self.task_page.set_persona_name(zh, en)
        self.chat_page.set_persona_name(zh, en)
        self.task_page.set_preferences(prefs)
        if auto_switch_avatar and active:
            if self._pet and not std:
                mood = self._pet.get("mood") or "calm"
                self._sync_pet({**self._pet, "whisper": persona_whisper_text(avatar, mood, "zh"),
                                "whisper_en": persona_whisper_text(avatar, mood, "en")})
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
        self._tasks = list(data.get("tasks") or [])
        self._preferences = dict(data.get("preferences") or {})
        self._pet = dict(data.get("pet") or {})
        # Keep failed requests that never reached the local server, including image bytes for retry.
        pending_id = (self._pending_chat or {}).get("id")
        messages = {m["id"]: m for m in data.get("messages") or [] if m["id"] != pending_id}
        for mid, failed in list(self._failed_chat.items()):
            if mid in messages and messages[mid].get("reply_status", "complete") == "complete":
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
        self._sync_pet(self._pet)
        self.chat_page.set_messages(self._messages + ([self._pending_chat] if self._pending_chat else []))
        if self._agent_dlg:
            self._agent_dlg.set_agents(self._agents)
        self._apply_nav_texts()
        if not self._model_catalog and self._active_agent():
            self._run_api(self.api.discover_agents, self._on_agents_discovered, set_busy=False)

        # Ultra-minimal 3-second preference picker on very first launch only
        if (
            not self._welcome_shown
            and not self._preferences.get("onboarding_completed")
            and os.environ.get("MOTE_SKIP_WELCOME") != "1"
        ):
            self._welcome_shown = True
            QTimer.singleShot(180, self._open_quick_welcome)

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
        mood = str(pet.get("mood") or "calm")
        self._mini_pet.set_mood(mood)
        self.task_page.set_pet(pet)
        self.chat_page.set_pet(pet)

    def load_bootstrap(self) -> None:
        # Never auto-pop onboarding modal; start cleanly on the adorable empty 2D calendar.
        self._run_api(self.api.bootstrap, self._apply_bootstrap_payload)

    def _refresh_all_state(self) -> None:
        self._run_api(self.api.bootstrap, self._apply_bootstrap_payload, set_busy=False)

    def _reset_demo(self, mode: str) -> None:
        action = "demo_week" if mode == "realistic_week" else "demo_fresh"
        if not self._confirm_removal(action, "reset_detail"):
            return

        def _done(data: dict[str, Any]) -> None:
            self._pending_chat = None
            self._failed_chat.clear()
            self.chat_page.set_replying(False)
            self._apply_bootstrap_payload(data)
            self.switch_page(0)
            self.show_toast(_tr("toast_demo_reset", self._lang))

        self._run_api(lambda: self.api.reset_demo(mode), _done)

    # ------------------------------------------------------------------ Settings
    def open_settings(self) -> None:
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
        self.switch_page(1)
        self._messages.append(message)
        self.chat_page.set_messages(self._messages)
        self._apply_nav_texts()
        self._refresh_all_state()

    def _on_task_edit(self, task_id: str, payload: dict[str, Any]) -> None:
        def _done(result: dict[str, Any]) -> None:
            task = result["task"]
            for index, old in enumerate(self._tasks):
                if old["id"] == task_id:
                    if datetime.fromisoformat(old["updated_at"]) > datetime.fromisoformat(task["updated_at"]):
                        return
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

        self._run_api(lambda: self.api.update_task(task_id, payload, include_state=True), _done, set_busy=False)

    def _on_task_delete(self, task_id: str) -> None:
        def _done(_res: dict[str, Any]) -> None:
            self.show_toast(_tr("toast_task_deleted", self._lang))
            self._refresh_all_state()

        self._run_api(lambda: self.api.delete_task(task_id), _done)

    def _on_task_complete_toggle(self, task_id: str) -> None:
        existing = next((t for t in self._tasks if t.get("id") == task_id), None)
        if existing and existing.get("status") == "done":
            self._run_api(
                lambda: self.api.update_task(task_id, {"status": "todo"}),
                lambda _: self._refresh_all_state(),
            )
            return

        def _done(res: dict[str, Any]) -> None:
            self._mini_pet.set_expression("happy", hold_seconds=3.4)
            self.task_page.set_pet_expression("happy", hold_seconds=3.8)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self._refresh_all_state()

        self._run_api(lambda: self.api.toggle_complete(task_id), _done)

    def _on_task_early_complete(self, task_id: str) -> None:
        """Per-task '提前完成': completes this task & celebrates."""
        def _run() -> dict[str, Any]:
            self.api.toggle_complete(task_id)
            return self.api.bootstrap()

        def _done(boot: dict[str, Any]) -> None:
            self._apply_bootstrap_payload(boot)
            self._mini_pet.set_expression("happy", hold_seconds=3.4)
            self.task_page.set_pet_expression("happy", hold_seconds=3.8)
            self.show_toast(_tr(self._mkey("toast_early_done"), self._lang))

        self._run_api(_run, _done)

    def _on_task_push_tomorrow(self, task_id: str) -> None:
        self._move_task(task_id, "push_tomorrow", "toast_pushed_tomorrow")

    def _on_task_push_later(self, task_id: str) -> None:
        self._move_task(task_id, "push_later", "toast_pushed_later")

    def _move_task(self, task_id: str, signal: str, toast: str) -> None:
        """A direct calendar action may move just the selected task to a valid slot."""
        extra = {"task_id": task_id}
        if signal == "push_later":
            extra["minutes_delta"] = 60

        def _run():
            prop = self.api.quick_replan(signal, extra=extra, language=self._lang)["proposal"]
            ops = prop["operations"]
            safe = (prop["status"] == "pending" and len(ops) == 1 and ops[0]["op"] == "RESCHEDULE_TASK"
                    and ops[0]["task_id"] == task_id and bool(ops[0].get("scheduled_start"))
                    and len(prop["diffs"]) == 1 and prop["diffs"][0]["risk_flag"] == "none")
            if safe:
                self.api.apply_proposal(prop["id"])
            return self.api.bootstrap(), safe

        def _done(result):
            boot, applied = result
            self._apply_bootstrap_payload(boot)
            if not applied:
                self.switch_page(1)
            self.show_toast(_tr(toast if applied else "toast_replan_ready", self._lang))

        self._run_api(_run, _done, on_error=self._on_proposal_error, thinking_pet=True)

    def _on_task_lock_toggle(self, task_id: str) -> None:
        self._run_api(lambda: self.api.toggle_lock(task_id), lambda _: self._refresh_all_state())

    def _on_task_focus(self, task_id: str, *, from_timer: bool = False) -> None:
        existing = next((t for t in self._tasks if t.get("id") == task_id), None)
        if self._ui_mode == "standard" and not from_timer and existing:
            self.task_page.focus_card().start_for_task(existing)

        def _run() -> dict[str, Any]:
            if existing and existing.get("status") == "todo":
                self.api.update_task(task_id, {"status": "in_progress"})
            return self.api.interact_pet("focus_start")

        def _done(pet: dict[str, Any]) -> None:
            self._sync_pet(pet)
            self.show_toast(_tr(self._mkey("toast_focus_start"), self._lang))
            self._refresh_all_state()

        self._run_api(_run, _done)

    # ------------------------------------------------------------------ Companion Pet Actions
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

        self.switch_page(1)

        def _done(res: dict[str, Any]) -> None:
            for key in ("user_message", "assistant_message"):
                if res.get(key):
                    self._messages.append(res[key])
            self.chat_page.set_messages(self._messages)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self._apply_nav_texts()
            self.show_toast(_tr("toast_replan_ready", self._lang))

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
        def _refresh():
            self.api.refresh_proposal(proposal_id)
            return self.api.bootstrap()

        self._run_api(_refresh, self._apply_bootstrap_payload, on_error=self._on_proposal_error, thinking_pet=True)

    def _on_proposal_apply(self, proposal_id: str) -> None:
        def _done(res: dict[str, Any]) -> None:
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
            self._refresh_all_state()

        self._run_api(lambda: self.api.apply_proposal(proposal_id), _done, on_error=self._on_proposal_error)

    def _on_proposal_dismiss(self, proposal_id: str) -> None:
        def _done(res: dict[str, Any]) -> None:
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

        def _done(res: dict[str, Any]) -> None:
            self._tasks = list(res.get("tasks") or [])
            self._can_undo = bool(res.get("can_undo", False))
            self.chat_page.set_undo_target(res.get("undoable_proposal_id"))
            self._undo_btn.setEnabled(self._can_undo and not self._busy_requests)
            self.task_page.set_tasks(self._tasks)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self.show_toast(_tr("toast_undone" if res["undone"] else "toast_no_undo", self._lang))
            self._refresh_all_state()

        self._run_api(lambda: self.api.undo_schedule(proposal_id), _done, on_error=self._on_proposal_error)

    # ------------------------------------------------------------------ Page 2: Multimodal AI Chat
    def _open_chat_task(self, task_id: str) -> None:
        task = next((t for t in self._tasks if t["id"] == task_id), None)
        if task and task.get("scheduled_start"):
            self.task_page.select_date(datetime.fromisoformat(task["scheduled_start"]).astimezone().date())
        self.switch_page(0)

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
            self._failed_chat[mid] = failure
            self._messages.append(failure)
            self.chat_page.set_messages(self._messages)
            if message.startswith("HTTP 409"):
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

    def _on_voice_toggled(self, recording: bool) -> None:
        worker = self._voice_worker
        if not recording:
            if worker and worker.isRunning():
                if worker.stage == "downloading":
                    worker.stop_listening()
                    self.chat_page.set_recording(False, "")
                elif worker.stage in ("init", "recording"):
                    worker.stop_and_transcribe()
                    self.chat_page.set_recording(True, "Transcribing…" if self._lang == "en" else "正在识别…")
                else:
                    self.chat_page.set_recording(True, "Transcribing…" if self._lang == "en" else "正在识别…")
                return
            self.chat_page.set_recording(False, "")
            return

        if worker and worker.isRunning():
            return

        def _start() -> None:
            w = VoiceDictationWorker(lang=self._lang, parent=self)
            self._voice_worker = w

            def _on_status(msg: str) -> None:
                if self._voice_worker is w:
                    self.chat_page.set_recording(True, msg)

            def _on_text(transcript: str, _elapsed: float) -> None:
                if self._voice_worker is not w:
                    return
                self.chat_page.set_recording(False, "")
                cur = self.chat_page.input_bar.text().strip()
                self.chat_page.input_bar.prefill_text(f"{cur} {transcript}" if cur else transcript)

            def _on_failed(reason: str) -> None:
                if self._voice_worker is not w:
                    return
                self.chat_page.set_recording(False, "")
                self.show_toast(reason, tone="danger")

            w.status_changed.connect(_on_status)
            w.transcribed.connect(_on_text)
            w.failed.connect(_on_failed)
            w.finished.connect(lambda wk=w: setattr(self, "_voice_worker", None) if self._voice_worker is wk else None)
            w.finished.connect(w.deleteLater)
            w.start()

        def _denied(reason: str) -> None:
            self.chat_page.set_recording(False, "")
            self._show_mic_denied(reason)

        request_microphone_permission(_start, _denied)

    def _on_voice_sample(self) -> None:
        self._submit_voice_transcript(SAMPLE_VOICE_TRANSCRIPTS[self._lang], 4.5)

    def _submit_voice_transcript(self, transcript: str, duration_sec: float) -> None:
        self._send_chat_message(transcript, "voice")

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
            self._messages = []
            self.chat_page.set_messages([])
            self._apply_nav_texts()
            self.show_toast(_tr("toast_chat_cleared", self._lang))

        self._run_api(self.api.clear_chat, _done)

    # ------------------------------------------------------------------ 1-3 Min Onboarding Dialog
    def open_onboarding(self, rhythm=None) -> None:
        dlg = OnboardingDialog(lang=self._lang, parent=self, rhythm=rhythm)
        self._onboarding_dlg = dlg
        dlg.intake_text_requested.connect(self._on_onboard_text)
        dlg.intake_voice_requested.connect(self._on_onboard_voice)
        dlg.intake_image_requested.connect(self._on_onboard_image)
        dlg.onboarding_finished.connect(self._on_onboarding_finished)
        dlg.exec()
        self._onboarding_dlg = None

    def _on_onboard_text(self, text: str) -> None:
        self._run_api(
            lambda: self.api.intake_text(text, language=self._lang, auto_propose=False),
            lambda res: self._onboarding_dlg.set_extracted_drafts(res.get("extracted_tasks") or [])
            if self._onboarding_dlg
            else None,
        )

    def _on_onboard_voice(self, transcript: str) -> None:
        self._run_api(
            lambda: self.api.intake_voice(transcript, duration_sec=6.0, language=self._lang, auto_propose=False),
            lambda res: self._onboarding_dlg.set_extracted_drafts(res.get("extracted_tasks") or [])
            if self._onboarding_dlg
            else None,
        )

    def _on_onboard_image(self, filename: str, raw_bytes: bytes, hint: str) -> None:
        self._run_api(
            lambda: self.api.intake_image(filename, raw_bytes, hint=hint, language=self._lang, auto_propose=False),
            lambda res: self._onboarding_dlg.set_extracted_drafts(
                res.get("extracted_tasks") or [],
                extracted_note=str(res.get("extracted_text") or ""),
            )
            if self._onboarding_dlg
            else None,
        )

    def _on_onboarding_finished(self, payload: dict[str, Any]) -> None:
        dialog = self._onboarding_dlg
        drafts = payload["confirmed_drafts"]
        rhythm = {key: payload[key] for key in ("daily_focus_minutes", "preferred_window",
                                                "max_block_minutes", "break_minutes", "elapsed_seconds")}
        def ready(message):
            if self._onboarding_dlg is dialog and dialog:
                dialog.accept()
            self._show_batch_preview(message)

        self._run_api(lambda: self.api.preview_batch(drafts, onboarding=rhythm, source=payload["source"],
                                                     language=self._lang), ready, thinking_pet=True)

    # ------------------------------------------------------------------ Multi-Agent Hub
    def open_agent_hub(self) -> None:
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

    def closeEvent(self, event) -> None:  # noqa: N802
        workers = list(self._workers)
        if self._voice_worker is not None:
            try:
                self._voice_worker.stop_listening()
            except RuntimeError:
                pass
            workers.append(self._voice_worker)
            self._voice_worker = None
        for w in workers:
            for sig_name in ("succeeded", "failed", "transcribed", "fallback_ready", "status_changed"):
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
