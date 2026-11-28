"""Main native PySide6 controller window for Mote Planner (Cute 2D Calendar + AI-chan, Zero WebView)."""

from __future__ import annotations

import os
from typing import Any, Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QMainWindow,
    QMenu,
    QPushButton,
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
    set_active_avatar,
    set_active_click_effect,
    set_active_click_intensity,
)
from desktop.ui.animations import AnimatedStackedWidget, ClickSparkleOverlay, install_motion
from desktop.ui.pet_widget import avatar_call_name, detect_agent_persona, persona_whisper_text
from desktop.ui.theme import make_badge, make_button, make_label, set_badge
from desktop.voice_helper import SAMPLE_VOICE_TRANSCRIPTS, VoiceDictationWorker


_NAV_T: dict[str, tuple[str, str]] = {
    "title": ("Mote · 2D 手账日历与 AI 娘伴学", "Mote · 2D Anime DDL Planner"),
    "subtitle": ("可爱 2D 手账日程", "2D Kawaii DDL"),
    "tab_tasks": ("日历任务", "Calendar"),
    "tab_chat": ("AI 对话", "AI Chat"),
    "quick_start": ("1-3m 速建", "Quick Start"),
    "agents": ("Agent", "Agents"),
    "settings": ("设置", "Settings"),
    "undo": ("撤销", "Undo"),
    "demo": ("重置", "Reset"),
    "demo_fresh": ("清空全部任务（干净日历）", "Clear All Tasks (Clean Calendar)"),
    "demo_week": ("填入一周演示数据（仅答辩演示用）", "Load Sample Week (Demo Only)"),
    "lang_btn": ("EN", "中文"),
    "toast_applied": ("已应用排期提案，随时可点击顶部「撤销」回退。", "Proposal applied. Use Undo anytime to revert."),
    "toast_dismissed": ("已忽略该提案。", "Proposal dismissed."),
    "toast_undone": ("已撤销上一次排期调整，任务已恢复。", "Reverted last schedule change."),
    "toast_task_created": ("已添加到日历！", "Task added to calendar!"),
    "toast_task_updated": ("任务已更新。", "Task updated."),
    "toast_task_deleted": ("已删除任务。", "Task deleted."),
    "toast_early_done": ("太棒了！提前完成这项任务，AI 娘给你点个赞！", "Awesome! Finished early — high five from AI-chan!"),
    "toast_pushed_tomorrow": ("已推到明天安排，随时可按 Ctrl+Z 撤销。", "Moved to tomorrow! Press Ctrl+Z anytime to undo."),
    "toast_pushed_later": ("已往后顺延到稍后的空档，随时可按 Ctrl+Z 撤销。", "Pushed to a later slot! Press Ctrl+Z anytime to undo."),
    "toast_prefs_saved": ("已保存个性化设置与 AI 娘形象！", "Preferences & AI-chan avatar saved!"),
    "toast_focus_start": ("进入专注模式，AI 娘安静陪你推进这一步。", "Focus mode started — AI-chan is right here with you."),
    "toast_focus_end": ("专注完成！给你一个大大的击掌！", "Focus session complete! High five!"),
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

    def __init__(self, base_url: str = "http://127.0.0.1:8765", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.api = MoteApiClient(base_url=base_url)
        self._lang = "zh"
        self._sort_by = "scheduled"
        self._status_filter = "all"

        self._tasks: list[dict[str, Any]] = []
        self._preferences: dict[str, Any] = {}
        self._pet: dict[str, Any] = {}
        self._messages: list[dict[str, Any]] = []
        self._agents: list[dict[str, Any]] = []
        self._model_catalog: dict[str, list[str]] = {}
        self._protocol_spec: dict[str, Any] = {}
        self._can_undo = False
        self._persona_zh = "DeepSeek"
        self._persona_en = "DeepSeek"
        self._manual_persona_override: str | None = None
        self._welcome_shown = False
        self._initial_startup_synced = False

        self._workers: list[ApiWorker] = []
        self._voice_worker: VoiceDictationWorker | None = None
        self._onboarding_dlg: OnboardingDialog | None = None
        self._agent_dlg: AgentHubDialog | None = None

        self.setMinimumSize(1160, 700)
        self._build_ui()
        self._apply_initial_screen_geometry()
        self._wire_signals()
        self._apply_nav_texts()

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
        central.setObjectName("CanvasRoot")
        central.setStyleSheet(f"QWidget#CanvasRoot {{ background: {COLORS['paper']}; }}")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header Navigation Bar (2D cream stationery style)
        header = QFrame(central)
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

        # Left Brand + Mini 2D AI-chan face badge
        brand_row = QHBoxLayout()
        brand_row.setSpacing(8)
        self._mini_pet = MotePetWidget("mini", header)
        self._mini_pet.clicked.connect(self._on_pet_patted)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        self._brand_title = make_label("Mote", "H3")
        self._brand_sub = make_label("", "Subtle")
        brand_col.addWidget(self._brand_title)
        brand_col.addWidget(self._brand_sub)
        brand_row.addWidget(self._mini_pet)
        brand_row.addLayout(brand_col)
        h_lay.addLayout(brand_row)

        h_lay.addStretch(1)

        # Center 2-Page Segmented Switcher
        seg_wrap = QFrame(header)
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
        self._undo_btn.clicked.connect(self._on_undo)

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
        self.chat_page.voice_record_toggled.connect(self._on_voice_toggled)
        self.chat_page.voice_sample_requested.connect(self._on_voice_sample)
        self.chat_page.image_attached.connect(self._on_chat_image)
        self.chat_page.quick_signal_clicked.connect(self._on_quick_signal)
        self.chat_page.proposal_apply_clicked.connect(self._on_proposal_apply)
        self.chat_page.proposal_dismiss_clicked.connect(self._on_proposal_dismiss)
        self.chat_page.open_agents_requested.connect(self.open_agent_hub)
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
            self._set_busy(True)
        if thinking_pet:
            self._mini_pet.set_mood("thinking")
            self.chat_page.set_pet({**self._pet, "mood": "thinking"})

        worker = ApiWorker(fn, self)
        self._workers.append(worker)

        def _cleanup() -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            worker.deleteLater()
            if set_busy and not self._workers:
                self._set_busy(False)

        def _ok(result: Any) -> None:
            _cleanup()
            on_success(result)

        def _err(msg: str) -> None:
            _cleanup()
            if thinking_pet and self._pet:
                self._sync_pet(self._pet)
            if on_error:
                on_error(msg)
            else:
                self.show_toast(msg, tone="danger")

        worker.succeeded.connect(_ok)
        worker.failed.connect(_err)
        worker.start()

    def _set_busy(self, busy: bool) -> None:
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
        badge_txt = "!" if tone == "danger" else (self._persona_en if self._lang == "en" else self._persona_zh)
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

    def _apply_nav_texts(self) -> None:
        lang = self._lang
        self.setWindowTitle(_tr("title", lang))
        self._brand_sub.setText(_tr("subtitle", lang))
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
        for ag in self._agents:
            if ag.get("is_active"):
                return ag
        return self._agents[0] if self._agents else None

    def _update_agent_badge(self) -> None:
        active = self._active_agent()
        base = _tr("agents", self._lang)
        if active:
            short = str(active.get("name") or base)
            if len(short) > 12:
                short = short[:11] + "…"
            self._agents_btn.setText(f"{base}: {short}")
            self.chat_page.set_active_agent(active)
            self.task_page.set_active_agent(active)
        else:
            self._agents_btn.setText(base)
            self.task_page.set_active_agent(None)

    def _connected_real_agents(self) -> list[dict[str, Any]]:
        """All user-connected external or local agents (excluding the 2 built-in demo agents)."""
        return [ag for ag in self._agents if ag.get("id") not in ("agent_builtin", "agent_noisy")]

    def _find_connected_agent_for_avatar(self, avatar_id: str) -> dict[str, Any] | None:
        """Strictly find the connected agent belonging to ``avatar_id`` (preferring active / real API key)."""
        aid = str(avatar_id or "")
        candidates: list[dict[str, Any]] = []
        for ag in self._connected_real_agents():
            matched_aid, _, _ = detect_agent_persona(ag, fallback_avatar_id=None)
            if matched_aid == aid:
                candidates.append(ag)
        if not candidates:
            return None

        def _rank(a: dict[str, Any]) -> tuple:
            is_real_api = a.get("provider") in ("openai_compatible", "anthropic_compatible", "webhook_macp")
            return (
                bool(a.get("is_active")),
                is_real_api and bool(a.get("has_api_key")),
                is_real_api,
                bool(a.get("has_api_key")),
            )

        candidates.sort(key=_rank, reverse=True)
        return candidates[0]

    def _active_model_display_name(self, agent: dict[str, Any] | None) -> str:
        """Human-readable model name for '(由xxx假扮)' when an unconnected AI-chan is selected."""
        if not agent or agent.get("id") == "agent_builtin":
            return "Mote Built-in" if self._lang == "en" else "Mote内置模型"
        if agent.get("id") == "agent_noisy":
            return "Demo Model" if self._lang == "en" else "演示模型"
        mn = str(agent.get("model_name") or "").strip()
        friendly = {
            "codex-local": "Codex",
            "chatgpt-local": "ChatGPT",
            "claude-local": "Claude Code",
            "claude-code-cli": "Claude Code",
            "gemini-local": "Gemini",
        }.get(mn.lower())
        if friendly:
            return friendly
        if mn and mn not in ("reference-v1", "noisy-demo-v1"):
            return mn
        return str(agent.get("name") or "Agent").strip()

    def _impersonated_by_label(self, avatar_id: str) -> str:
        """Empty string when ``avatar_id`` genuinely uses its own connected API; otherwise last selected model name."""
        active = self._active_agent()
        is_real = bool(active and active.get("id") not in ("agent_builtin", "agent_noisy"))
        active_brand_aid, _, _ = detect_agent_persona(active, fallback_avatar_id=None)
        if is_real and active_brand_aid == avatar_id:
            return ""
        return self._active_model_display_name(active)

    def _route_agent_for_avatar(self, avatar_id: str, *, show_notice: bool = False) -> dict[str, Any] | None:
        """Strictly route API & quota to the connected agent matching ``avatar_id`` when available."""
        matching = self._find_connected_agent_for_avatar(avatar_id)
        if not matching:
            return None
        was_active = bool(matching.get("is_active"))
        target_id = str(matching["id"])
        for ag in self._agents:
            ag["is_active"] = (ag.get("id") == target_id)
        if self._agent_dlg:
            self._agent_dlg.set_agents(self._agents)
        self._update_agent_badge()
        if not was_active:
            self._run_api(
                lambda aid=target_id: self.api.activate_agent(aid),
                lambda res: self._on_silent_agent_synced(res.get("agents") or []),
                set_busy=False,
            )
            if show_notice:
                nm = str(matching.get("name") or matching.get("model_name") or target_id)
                self.show_toast(
                    f"Switched API to {nm}" if self._lang == "en" else f"已同步切换至 {nm} 接口",
                    duration_ms=2800,
                )
        return matching

    def _on_silent_agent_synced(self, agents: list[dict[str, Any]]) -> None:
        if agents:
            self._agents = list(agents)
            if self._agent_dlg:
                self._agent_dlg.set_agents(self._agents)
            self._update_agent_badge()
            self._sync_persona_from_agent(auto_switch_avatar=False)

    def _sync_persona_from_agent(self, *, auto_switch_avatar: bool = False) -> None:
        """Keep AI-chan avatar, '一键告诉 XXX', and '(由xxx假扮)' strictly in sync with connected APIs."""
        active = self._active_agent()
        cur_aid = str(self._preferences.get("avatar_id") or "ai_deepseek")

        if self._manual_persona_override and not auto_switch_avatar:
            aid = self._manual_persona_override
            call_zh = avatar_call_name(aid, "zh")
            call_en = avatar_call_name(aid, "en")
            self._persona_zh, self._persona_en = call_zh, call_en
            imp = self._impersonated_by_label(aid)
            self.task_page.set_persona_name(call_zh, call_en)
            self.chat_page.set_persona_name(call_zh, call_en, impersonated_by=imp)
            return

        matched_aid, call_zh, call_en = detect_agent_persona(active, fallback_avatar_id=cur_aid)

        if auto_switch_avatar and matched_aid and matched_aid != cur_aid:
            self._preferences["avatar_id"] = matched_aid
            self._preferences["custom_avatar_path"] = None
            set_active_avatar(matched_aid, None, style=self._preferences.get("avatar_style"))
            mood = str((self._pet or {}).get("mood") or "calm")
            if self._pet is not None:
                self._pet["whisper"] = persona_whisper_text(matched_aid, mood, "zh")
                self._pet["whisper_en"] = persona_whisper_text(matched_aid, mood, "en")
                self._sync_pet(self._pet)
            self._persona_zh, self._persona_en = call_zh, call_en
            imp = self._impersonated_by_label(matched_aid)
            self.task_page.set_persona_name(call_zh, call_en)
            self.chat_page.set_persona_name(call_zh, call_en, impersonated_by=imp)
            self.task_page.trigger_avatar_switch_anim()
            self._mini_pet.trigger_bounce()
            self._run_api(
                lambda aid=matched_aid: self.api.update_preferences(
                    {"avatar_id": aid, "custom_avatar_path": None}
                ),
                lambda res: self._preferences.update(res.get("preferences") or {}),
                set_busy=False,
            )
            return

        # Display the currently selected avatar's call name, with '(由xxx假扮)' if its brand isn't active
        shown_aid = cur_aid
        shown_zh = avatar_call_name(shown_aid, "zh")
        shown_en = avatar_call_name(shown_aid, "en")
        self._persona_zh, self._persona_en = shown_zh, shown_en
        imp = self._impersonated_by_label(shown_aid)
        self.task_page.set_persona_name(shown_zh, shown_en)
        self.chat_page.set_persona_name(shown_zh, shown_en, impersonated_by=imp)

    def _on_quick_avatar_select(self, avatar_id: str) -> None:
        """Clicking any ZipZipPipe AI-chan switches avatar AND strictly routes to that brand's connected API."""
        self._manual_persona_override = avatar_id
        self._preferences["avatar_id"] = avatar_id
        self._preferences["custom_avatar_path"] = None
        set_active_avatar(avatar_id, None, style=self._preferences.get("avatar_style"))

        # Strictly switch active backend Agent to this brand's connected API/quota if available!
        self._route_agent_for_avatar(avatar_id, show_notice=True)

        call_zh = avatar_call_name(avatar_id, "zh")
        call_en = avatar_call_name(avatar_id, "en")
        self._persona_zh, self._persona_en = call_zh, call_en
        imp = self._impersonated_by_label(avatar_id)
        mood = str((self._pet or {}).get("mood") or "calm")
        if self._pet is not None:
            self._pet["whisper"] = persona_whisper_text(avatar_id, mood, "zh")
            self._pet["whisper_en"] = persona_whisper_text(avatar_id, mood, "en")
            self._sync_pet(self._pet)
        self.task_page.set_persona_name(call_zh, call_en)
        self.chat_page.set_persona_name(call_zh, call_en, impersonated_by=imp)
        self.task_page.trigger_avatar_switch_anim()
        self._mini_pet.trigger_bounce()
        self._run_api(
            lambda aid=avatar_id: self.api.update_preferences(
                {"avatar_id": aid, "custom_avatar_path": None}
            ),
            lambda res: self._preferences.update(res.get("preferences") or {}),
            set_busy=False,
        )

    # ------------------------------------------------------------------ State Sync
    def _apply_bootstrap_payload(self, data: dict[str, Any]) -> None:
        self._tasks = list(data.get("tasks") or [])
        self._preferences = dict(data.get("preferences") or {})
        self._pet = dict(data.get("pet") or {})
        self._messages = list(data.get("messages") or [])
        self._agents = list(data.get("agents") or [])
        self._can_undo = bool(data.get("can_undo", False))

        # Initial startup routing rule:
        # - Exactly 1 connected external/local agent (e.g. Gemini) -> enter directly as that brand, never DeepSeek!
        # - 2+ connected agents -> preserve the user's last saved choice and strictly match its API if connected.
        saved_aid = str(self._preferences.get("avatar_id") or "ai_deepseek")
        if not self._initial_startup_synced:
            self._initial_startup_synced = True
            connected = self._connected_real_agents()
            if len(connected) == 1:
                only_ag = connected[0]
                brand_aid, _, _ = detect_agent_persona(only_ag, fallback_avatar_id=None)
                if brand_aid:
                    if saved_aid != brand_aid:
                        saved_aid = brand_aid
                        self._preferences["avatar_id"] = brand_aid
                        self._preferences["custom_avatar_path"] = None
                        self._run_api(
                            lambda aid=brand_aid: self.api.update_preferences(
                                {"avatar_id": aid, "custom_avatar_path": None}
                            ),
                            lambda res: self._preferences.update(res.get("preferences") or {}),
                            set_busy=False,
                        )
                    self._route_agent_for_avatar(brand_aid, show_notice=False)
            elif len(connected) >= 2:
                # Preserve last saved avatar choice; if that brand is connected, ensure its API is active!
                self._route_agent_for_avatar(saved_aid, show_notice=False)

        # Sync global 2D AI-chan avatar, style (standard/chibi) & click particle effect everywhere
        set_active_avatar(
            saved_aid,
            self._preferences.get("custom_avatar_path"),
            style=self._preferences.get("avatar_style") or "standard",
        )
        set_active_click_effect(self._preferences.get("click_effect") or "sparkle")
        set_active_click_intensity(self._preferences.get("click_effect_intensity") or "medium")

        self._undo_btn.setEnabled(self._can_undo)
        self.task_page.set_energy_mode(str(self._preferences.get("energy_mode") or "normal"))
        self.task_page.set_preferences(self._preferences)
        self.task_page.set_tasks(self._tasks)
        self._sync_pet(self._pet)
        self.chat_page.set_messages(self._messages)
        if self._agent_dlg:
            self._agent_dlg.set_agents(self._agents)
        self._apply_nav_texts()
        self._sync_persona_from_agent(auto_switch_avatar=False)
        if not self._model_catalog:
            self._run_api(self.api.get_agent_models, self._on_model_catalog_loaded, set_busy=False)

        # Ultra-minimal 3-second preference picker on very first launch only
        if (
            not self._welcome_shown
            and not self._preferences.get("onboarding_completed")
            and os.environ.get("MOTE_SKIP_WELCOME") != "1"
        ):
            self._welcome_shown = True
            QTimer.singleShot(180, self._open_quick_welcome)

    def _open_quick_welcome(self) -> None:
        cur_aid = str(self._preferences.get("avatar_id") or "ai_deepseek")
        dlg = QuickWelcomeDialog(lang=self._lang, initial_avatar_id=cur_aid, parent=self)
        dlg.completed.connect(self._on_quick_welcome_done)
        dlg.exec()

    def _on_quick_welcome_done(self, patch: dict[str, Any]) -> None:
        def _done(res: dict[str, Any]) -> None:
            prefs = res.get("preferences") or {}
            self._preferences = prefs
            aid = str(prefs.get("avatar_id") or "ai_deepseek")
            if "avatar_id" in patch:
                self._manual_persona_override = aid
                self._route_agent_for_avatar(aid, show_notice=False)
            set_active_avatar(aid, prefs.get("custom_avatar_path"), style=prefs.get("avatar_style") or "standard")
            self.task_page.set_preferences(prefs)
            self._sync_persona_from_agent(auto_switch_avatar=False)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self.task_page.trigger_avatar_switch_anim()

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
        def _done(data: dict[str, Any]) -> None:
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
        def _done(res: dict[str, Any]) -> None:
            prefs = res.get("preferences") or {}
            self._preferences = prefs
            aid = str(prefs.get("avatar_id") or "ai_deepseek")
            if "avatar_id" in patch:
                self._manual_persona_override = aid
                self._route_agent_for_avatar(aid, show_notice=False)
            set_active_avatar(
                aid,
                prefs.get("custom_avatar_path"),
                style=prefs.get("avatar_style") or "standard",
            )
            set_active_click_effect(prefs.get("click_effect") or "sparkle")
            set_active_click_intensity(prefs.get("click_effect_intensity") or "medium")
            self.task_page.set_preferences(prefs)
            self._sync_persona_from_agent(auto_switch_avatar=False)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self.task_page.trigger_avatar_switch_anim()
            self.show_toast(_tr("toast_prefs_saved", self._lang))

        self._run_api(lambda: self.api.update_preferences(patch), _done)

    def _on_timetable_orientation_changed(self, orient: str) -> None:
        self._preferences["timetable_orientation"] = orient
        self._run_api(
            lambda: self.api.update_preferences({"timetable_orientation": orient}),
            lambda res: self._preferences.update(res.get("preferences") or {}),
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

        def _done(_task: dict[str, Any]) -> None:
            self.show_toast(_tr("toast_task_created", self._lang))
            self._refresh_all_state()

        self._run_api(lambda: self.api.create_task(clean), _done)

    def _on_task_quick_batch(self, payload: dict[str, Any]) -> None:
        """Quick-Add merged inside normal New Task dialog: extracts text/voice/photo and creates normal tasks."""
        text = str(payload.get("text") or "").strip()
        img_bytes = payload.get("image_bytes")
        img_name = str(payload.get("image_filename") or "capture.png")
        default_start = payload.get("default_start")

        def _run() -> dict[str, Any]:
            drafts: list[dict[str, Any]] = []
            if img_bytes:
                res = self.api.intake_image(img_name, bytes(img_bytes), hint=text, language=self._lang, auto_propose=False)
                drafts = list(res.get("extracted_tasks") or [])
            elif text:
                res = self.api.intake_text(text, language=self._lang, auto_propose=False)
                drafts = list(res.get("extracted_tasks") or [])
            created_n = 0
            for d in drafts:
                title = str(d.get("title") or "").strip()
                if not title:
                    continue
                self.api.create_task(
                    {
                        "title": title,
                        "category": str(d.get("category") or "study"),
                        "priority": str(d.get("priority") or "P2"),
                        "scheduled_start": d.get("scheduled_start") or default_start,
                        "deadline": d.get("deadline"),
                        "estimated_minutes": max(5, int(d.get("estimated_minutes") or 45)),
                        "energy_required": str(d.get("energy_required") or "medium"),
                        "notes": str(d.get("notes") or ""),
                        "locked": False,
                        "source": "image" if img_bytes else "text",
                    }
                )
                created_n += 1
            return {"count": created_n, "boot": self.api.bootstrap()}

        def _done(res: dict[str, Any]) -> None:
            self._apply_bootstrap_payload(res["boot"])
            self._mini_pet.set_expression("happy", hold_seconds=3.2)
            self.task_page.set_pet_expression("happy", hold_seconds=3.6)
            cnt = int(res.get("count") or 0)
            msg = (
                f"已速建并添加 {cnt} 项普通任务到日历！"
                if self._lang == "zh"
                else f"Quick-added {cnt} task(s) to your calendar!"
            )
            self.show_toast(msg)

        self._run_api(_run, _done, thinking_pet=True)

    def _on_task_edit(self, task_id: str, payload: dict[str, Any]) -> None:
        def _done(_task: dict[str, Any]) -> None:
            self.show_toast(_tr("toast_task_updated", self._lang))
            self._refresh_all_state()

        self._run_api(lambda: self.api.update_task(task_id, payload), _done)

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
            self.show_toast(_tr("toast_early_done", self._lang))

        self._run_api(_run, _done)

    def _on_task_push_tomorrow(self, task_id: str) -> None:
        """Per-task '推到明天': proposes & applies atomically with 1-click Undo enabled."""
        def _run() -> dict[str, Any]:
            res = self.api.quick_replan("push_tomorrow", extra={"task_id": task_id}, language=self._lang)
            prop = res.get("proposal")
            if isinstance(prop, dict) and prop.get("id") and prop.get("status") == "pending":
                self.api.apply_proposal(prop["id"])
            return self.api.bootstrap()

        def _done(boot: dict[str, Any]) -> None:
            self._apply_bootstrap_payload(boot)
            self.show_toast(_tr("toast_pushed_tomorrow", self._lang))

        self._run_api(_run, _done, thinking_pet=True)

    def _on_task_push_later(self, task_id: str) -> None:
        """Per-task '推到后面': pushes task to a later open slot with 1-click Undo enabled."""
        def _run() -> dict[str, Any]:
            res = self.api.quick_replan(
                "push_later",
                extra={"task_id": task_id, "minutes_delta": 60},
                language=self._lang,
            )
            prop = res.get("proposal")
            if isinstance(prop, dict) and prop.get("id") and prop.get("status") == "pending":
                self.api.apply_proposal(prop["id"])
            return self.api.bootstrap()

        def _done(boot: dict[str, Any]) -> None:
            self._apply_bootstrap_payload(boot)
            self.show_toast(_tr("toast_pushed_later", self._lang))

        self._run_api(_run, _done, thinking_pet=True)

    def _on_task_lock_toggle(self, task_id: str) -> None:
        self._run_api(lambda: self.api.toggle_lock(task_id), lambda _: self._refresh_all_state())

    def _on_task_focus(self, task_id: str) -> None:
        def _run() -> dict[str, Any]:
            existing = next((t for t in self._tasks if t.get("id") == task_id), None)
            if existing and existing.get("status") == "todo":
                self.api.update_task(task_id, {"status": "in_progress"})
            return self.api.interact_pet("focus_start")

        def _done(pet: dict[str, Any]) -> None:
            self._sync_pet(pet)
            self.show_toast(_tr("toast_focus_start", self._lang))
            self._refresh_all_state()

        self._run_api(_run, _done)

    # ------------------------------------------------------------------ Companion Pet Actions
    def _on_pet_patted(self) -> None:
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
                self._on_task_focus(str(task_id))
            else:
                self._run_api(lambda: self.api.interact_pet("focus_start"), self._sync_pet)
        elif kind == "focus_end":
            def _done(pet: dict[str, Any]) -> None:
                self._mini_pet.trigger_bounce()
                self._sync_pet(pet)
                self.show_toast(_tr("toast_focus_end", self._lang))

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

    def _on_proposal_apply(self, proposal_id: str) -> None:
        def _done(res: dict[str, Any]) -> None:
            self._tasks = list(res.get("tasks") or [])
            self._can_undo = bool(res.get("can_undo", False))
            self._undo_btn.setEnabled(self._can_undo)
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

        self._run_api(lambda: self.api.apply_proposal(proposal_id), _done)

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

        self._run_api(lambda: self.api.dismiss_proposal(proposal_id), _done)

    def _on_undo_shortcut(self) -> None:
        if self._can_undo:
            self._on_undo()

    def _on_undo(self) -> None:
        def _done(res: dict[str, Any]) -> None:
            self._tasks = list(res.get("tasks") or [])
            self._can_undo = bool(res.get("can_undo", False))
            self._undo_btn.setEnabled(self._can_undo)
            self.task_page.set_tasks(self._tasks)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self.show_toast(_tr("toast_undone", self._lang))
            self._refresh_all_state()

        self._run_api(self.api.undo_schedule, _done)

    # ------------------------------------------------------------------ Page 2: Multimodal AI Chat
    def _on_chat_send(self, text: str) -> None:
        def _done(res: dict[str, Any]) -> None:
            for key in ("user_message", "assistant_message"):
                if res.get(key):
                    self._messages.append(res[key])
            self.chat_page.set_messages(self._messages)
            if res.get("pet"):
                self._sync_pet(res["pet"])
            self._apply_nav_texts()

        self._run_api(
            lambda: self.api.send_chat(text, input_mode="text", language=self._lang),
            _done,
            thinking_pet=True,
        )

    def _on_voice_toggled(self, recording: bool) -> None:
        if not recording:
            if self._voice_worker and self._voice_worker.isRunning():
                self._voice_worker.stop_listening()
            self.chat_page.set_recording(False, "")
            return

        self.chat_page.set_recording(True, _tr("voice_listening", self._lang))
        worker = VoiceDictationWorker(lang=self._lang, timeout_sec=7, parent=self)
        self._voice_worker = worker

        def _on_text(transcript: str, elapsed: float) -> None:
            self.chat_page.set_recording(False, "")
            self._submit_voice_transcript(transcript, elapsed)

        def _on_fallback(_reason: str) -> None:
            self.chat_page.set_recording(False, "")
            default_sample = SAMPLE_VOICE_TRANSCRIPTS[self._lang]
            text, ok = QInputDialog.getMultiLineText(
                self,
                _tr("voice_fallback_title", self._lang),
                _tr("voice_fallback_msg", self._lang),
                default_sample,
            )
            if ok and text.strip():
                self._submit_voice_transcript(text.strip(), 5.0)

        worker.transcribed.connect(_on_text)
        worker.fallback_ready.connect(_on_fallback)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_voice_sample(self) -> None:
        self._submit_voice_transcript(SAMPLE_VOICE_TRANSCRIPTS[self._lang], 4.5)

    def _submit_voice_transcript(self, transcript: str, duration_sec: float) -> None:
        self._run_api(
            lambda: self.api.intake_voice(transcript, duration_sec=duration_sec, language=self._lang, auto_propose=True),
            lambda _res: self._refresh_all_state(),
            thinking_pet=True,
        )

    def _on_chat_image(self, filename: str, raw_bytes: bytes, hint: str) -> None:
        self._run_api(
            lambda: self.api.intake_image(filename, raw_bytes, hint=hint, language=self._lang, auto_propose=True),
            lambda _res: self._refresh_all_state(),
            thinking_pet=True,
        )

    def _on_clear_chat(self) -> None:
        def _done(_res: dict[str, Any]) -> None:
            self._messages = []
            self.chat_page.set_messages([])
            self._apply_nav_texts()
            self.show_toast(_tr("toast_chat_cleared", self._lang))

        self._run_api(self.api.clear_chat, _done)

    # ------------------------------------------------------------------ 1-3 Min Onboarding Dialog
    def open_onboarding(self) -> None:
        dlg = OnboardingDialog(lang=self._lang, parent=self)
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
        elapsed = int(round(float(payload.get("elapsed_seconds") or 0)))
        rhythm = {
            "daily_focus_minutes": int(payload.get("daily_focus_minutes") or 240),
            "preferred_window": str(payload.get("preferred_window") or "evening"),
            "max_block_minutes": int(payload.get("max_block_minutes") or 60),
            "break_minutes": int(payload.get("break_minutes") or 15),
            "elapsed_seconds": float(payload.get("elapsed_seconds") or 0),
        }
        drafts = list(payload.get("confirmed_drafts") or [])

        def _commit_all() -> dict[str, Any]:
            self.api.complete_onboarding(rhythm)
            for draft in drafts:
                title = str(draft.get("title") or "").strip()
                if not title:
                    continue
                self.api.create_task(
                    {
                        "title": title,
                        "category": str(draft.get("category") or "study"),
                        "priority": str(draft.get("priority") or "P2"),
                        "deadline": draft.get("deadline"),
                        "estimated_minutes": max(5, int(draft.get("estimated_minutes") or 45)),
                        "energy_required": str(draft.get("energy_required") or "medium"),
                        "notes": str(draft.get("notes") or ""),
                        "locked": False,
                        "source": "text",
                    }
                )
            if drafts:
                plan_prompt = (
                    "Plan my open tasks according to my focus rhythm"
                    if self._lang == "en"
                    else "请根据我的专注节奏自动排期所有待办任务"
                )
                chat_res = self.api.send_chat(plan_prompt, input_mode="text", language=self._lang)
                prop = chat_res.get("proposal")
                if isinstance(prop, dict) and prop.get("id") and prop.get("status") == "pending":
                    self.api.apply_proposal(prop["id"])
            return self.api.bootstrap()

        def _done(boot: dict[str, Any]) -> None:
            self._apply_bootstrap_payload(boot)
            self.switch_page(0)
            self._mini_pet.trigger_bounce()
            self.show_toast(_tr("toast_onboard_done", self._lang, sec=max(1, elapsed)), duration_ms=6000)

        self._run_api(_commit_all, _done, thinking_pet=True)

    # ------------------------------------------------------------------ Multi-Agent Hub
    def open_agent_hub(self) -> None:
        dlg = AgentHubDialog(lang=self._lang, parent=self)
        self._agent_dlg = dlg
        if self._model_catalog:
            dlg.set_model_catalog(self._model_catalog)
        dlg.set_agents(self._agents)
        self._run_api(self.api.discover_agents, self._on_agents_discovered, set_busy=False)
        if self._protocol_spec:
            dlg.set_protocol_spec(self._protocol_spec)
        else:
            self._run_api(self.api.get_protocol, self._on_protocol_loaded, set_busy=False)

        dlg.agent_activate_requested.connect(self._on_agent_activate)
        dlg.agent_toggle_strict_requested.connect(self._on_agent_strict_toggle)
        dlg.agent_model_changed.connect(self._on_agent_model_change)
        dlg.agent_benchmark_requested.connect(self._on_agent_benchmark)
        dlg.agent_create_requested.connect(self._on_agent_create)
        dlg.agent_delete_requested.connect(self._on_agent_delete)
        dlg.agent_quick_connect_requested.connect(self._on_agent_quick_connect)
        dlg.agent_launch_requested.connect(self._on_agent_launch)
        dlg.exec()
        self._agent_dlg = None

    def _on_model_catalog_loaded(self, data: dict[str, Any]) -> None:
        models = dict(data.get("models") or {})
        if not models:
            return
        self._model_catalog = models
        self.chat_page.set_model_catalog(models)
        if self._agent_dlg:
            self._agent_dlg.set_model_catalog(models)

    def _on_agents_discovered(self, data: dict[str, Any]) -> None:
        if data.get("models"):
            self._on_model_catalog_loaded(data)
        if self._agent_dlg:
            self._agent_dlg.set_discovered_tools(list(data.get("tools") or []))

    def _on_agent_model_change(self, agent_id: str, model_name: str) -> None:
        clean = str(model_name or "").strip()
        if not clean:
            return
        for ag in self._agents:
            if ag.get("id") == agent_id:
                ag["model_name"] = clean
        self._update_agent_badge()
        self._sync_persona_from_agent(auto_switch_avatar=False)

        def _done(_updated: dict[str, Any]) -> None:
            self._run_api(self.api.list_agents, lambda r: self._sync_agents(r.get("agents") or []), set_busy=False)
            self.show_toast(
                f"Model switched to {clean}" if self._lang == "en" else f"已切换模型：{clean}",
                duration_ms=2800,
            )

        self._run_api(lambda: self.api.update_agent(agent_id, {"model_name": clean}), _done, set_busy=False)

    def _on_agent_quick_connect(self, tool_id: str) -> None:
        def _done(res: dict[str, Any]) -> None:
            self._manual_persona_override = None
            self._sync_agents(res.get("agents") or [], auto_switch_avatar=True)
            ag = res.get("agent") or self._active_agent()
            if ag:
                self.show_toast(_tr("toast_agent_active", self._lang, name=ag.get("name", tool_id)))

        self._run_api(lambda: self.api.quick_connect_agent(tool_id), _done)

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
        def _done(res: dict[str, Any]) -> None:
            self._manual_persona_override = None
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
            def _after_list(r: dict[str, Any]) -> None:
                agents = r.get("agents") or []
                self._agents = list(agents)
                connected = self._connected_real_agents()
                # If this is the ONLY connected agent, activate it and switch avatar to its brand immediately!
                if len(connected) == 1 and created.get("id"):
                    self._on_agent_activate(str(created["id"]))
                else:
                    self._sync_agents(agents)

            self._run_api(self.api.list_agents, _after_list, set_busy=False)
            self.show_toast(_tr("toast_agent_added", self._lang, name=created.get("name", "")))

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
        self._update_agent_badge()
        self._sync_persona_from_agent(auto_switch_avatar=auto_switch_avatar)

    def closeEvent(self, event) -> None:  # noqa: N802
        for w in list(self._workers):
            try:
                w.succeeded.disconnect()
                w.failed.disconnect()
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
