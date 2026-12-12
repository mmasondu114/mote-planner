"""Ultra-light 5-second first-launch preference card (zero bloated guides, straight to core calendar)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .animations import ClickSparkleOverlay, install_motion
from .theme import COLORS, ensure_styled, make_button, make_label, normalize_lang


_GOALS = (
    ("study", "课业 / 考试", "Study & Exams", {"daily_focus_minutes": 240, "preferred_window": "evening", "max_block_minutes": 45}),
    ("project", "项目 / 作品集", "Projects & Portfolio", {"daily_focus_minutes": 300, "preferred_window": "afternoon", "max_block_minutes": 60}),
    ("daily", "日常节奏", "Daily Rhythm", {"daily_focus_minutes": 180, "preferred_window": "flexible", "max_block_minutes": 30}),
)


class QuickWelcomeDialog(QDialog):
    """Choose a starting rhythm without selecting an unconnected agent."""

    completed = Signal(dict)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._goal_idx = 0

        self.setModal(True)
        self.setFixedWidth(560)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setWindowTitle("欢迎来到 Mote" if self._lang == "zh" else "Welcome to Mote")
        self.setStyleSheet(f"QDialog {{ background: {COLORS['paper']}; }}")
        self._sparkle_overlay = ClickSparkleOverlay(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        # Compact Title
        title = make_label("3 秒认识一下～" if self._lang == "zh" else "Quick 3-Second Setup", "H1")
        sub = make_label(
            "先选择每天的节奏。之后可以在 Agent 中心接入工具，每接入一个就解锁对应形象。",
            "Muted",
            wrap=True,
        ) if self._lang == "zh" else make_label(
            "Choose a daily rhythm. Connect agents in Agent Hub to unlock their avatars.",
            "Muted",
            wrap=True,
        )
        root.addWidget(title)
        root.addWidget(sub)

        root.addWidget(make_label("主要用来规划什么？" if self._lang == "zh" else "Main focus?", "H3"))
        g_row = QHBoxLayout()
        g_row.setSpacing(8)
        self._goal_btns: list[QPushButton] = []
        for idx, (_gid, zh, en, _rhythm) in enumerate(_GOALS):
            b = QPushButton(en if self._lang == "en" else zh, self)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=idx: self._select_goal(i))
            install_motion(b, rest_y=1.2, hover_y=4.0, press_y=0.0)
            self._goal_btns.append(b)
            g_row.addWidget(b, 1)
        root.addLayout(g_row)

        # Footer: Skip + Direct Start
        foot = QHBoxLayout()
        skip = make_button("跳过" if self._lang == "zh" else "Skip", "GhostButton")
        skip.clicked.connect(self._on_skip)
        go = make_button("直接开始" if self._lang == "zh" else "Start Now", "PrimaryButton", icon="sparkle", icon_size=15)
        go.setMinimumHeight(40)
        go.clicked.connect(self._on_start)
        install_motion(go, rest_y=1.5, hover_y=4.8, press_y=0.0, shadow_color=COLORS["line"])
        foot.addWidget(skip)
        foot.addStretch(1)
        plan = make_button("规划第一批任务" if self._lang == "zh" else "Plan my first tasks", "SecondaryButton")
        plan.clicked.connect(lambda: self._on_start(open_planner=True))
        foot.addWidget(plan)
        foot.addWidget(go)
        root.addLayout(foot)

        self._sync_ui()

    def _select_goal(self, idx: int) -> None:
        self._goal_idx = idx
        self._sync_ui()

    def _style_choice_btn(self, btn: QPushButton, active: bool) -> None:
        btn.setChecked(active)
        if active:
            btn.setStyleSheet(
                f"QPushButton {{ background: {COLORS['brand']}; color: #FFFFFF; border: 2px solid {COLORS['line']};"
                f" border-bottom: 3px solid {COLORS['line']}; border-radius: 11px; padding: 7px 10px; font-weight: 900; }}"
            )
        else:
            btn.setStyleSheet(
                f"QPushButton {{ background: {COLORS['surface']}; color: {COLORS['ink']}; border: 1.5px solid #DCCEC2;"
                f" border-bottom: 2px solid #DCCEC2; border-radius: 11px; padding: 7px 10px; font-weight: 700; }}"
                f"QPushButton:hover {{ background: {COLORS['soft']}; border-color: {COLORS['line']}; }}"
            )

    def _sync_ui(self) -> None:
        for idx, btn in enumerate(self._goal_btns):
            self._style_choice_btn(btn, idx == self._goal_idx)

    def _on_skip(self) -> None:
        self.completed.emit({"onboarding_completed": True})
        self.accept()

    def _on_start(self, checked=False, *, open_planner=False) -> None:
        rhythm = dict(_GOALS[self._goal_idx][3])
        payload = {
            **rhythm,
            "onboarding_completed": True,
        }
        if open_planner:
            payload["_open_planner"] = True
        self.completed.emit(payload)
        self.accept()


__all__ = ["QuickWelcomeDialog"]
