"""First-launch quick preference card: choose interface mode (Standard default vs AI-chan) and daily rhythm."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .animations import ClickSparkleOverlay, install_motion
from .pet_widget import avatar_face_pixmap
from .theme import COLORS, ensure_styled, make_badge, make_button, make_label, normalize_lang
from .vendor_icons import app_logo_pixmap, vendor_pixmap

_PREVIEW_BRANDS = ("ai_gemini", "ai_chatgpt", "ai_claude")

_GOALS = (
    ("study", "课业 / 考试", "Study & Exams", {"daily_focus_minutes": 240, "preferred_window": "evening", "max_block_minutes": 45}),
    ("project", "项目 / 作品集", "Projects & Portfolio", {"daily_focus_minutes": 300, "preferred_window": "afternoon", "max_block_minutes": 60}),
    ("daily", "日常节奏", "Daily Rhythm", {"daily_focus_minutes": 180, "preferred_window": "flexible", "max_block_minutes": 30}),
)


class _UiModeCard(QFrame):
    clicked = Signal(str)

    def __init__(self, mode_id: str, lang: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.mode_id = mode_id
        self._lang = normalize_lang(lang)
        self._selected = False
        self.setObjectName("WelcomeModeCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        en = self._lang == "en"
        is_std = mode_id == "standard"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 13, 14, 13)
        lay.setSpacing(8)

        # Mini visual icon preview strip
        icons_row = QHBoxLayout()
        icons_row.setSpacing(6)
        for bid in _PREVIEW_BRANDS:
            ic = QLabel(self)
            ic.setFixedSize(30, 30)
            pm = (
                vendor_pixmap(bid, 30, 2.0, framed=True)
                if is_std
                else avatar_face_pixmap(bid, None, size=30, dpr=2.0, force_companion=True)
            )
            ic.setPixmap(pm)
            icons_row.addWidget(ic)
        icons_row.addStretch(1)
        if is_std:
            bdg = make_badge("Default" if en else "默认", "solid")
            bdg.setStyleSheet(
                f"QLabel {{ background: {COLORS['brand']}; color: #FFFFFF; border: 1.5px solid {COLORS['line']};"
                " border-radius: 8px; padding: 2px 8px; font-size: 10.5px; font-weight: 800; }"
            )
            icons_row.addWidget(bdg)
        lay.addLayout(icons_row)

        title = make_label(
            ("Standard" if en else "标准模式") if is_std else ("AI-chan Mode" if en else "AI 娘模式"),
            "H2",
        )
        desc = make_label(
            (
                "Same 2D stationery style without AI-chan — vendor icons, overview & focus timer."
                if en else "同样 2D 手账风格，无 AI 娘；厂商图标，内置今日概览与专注计时。"
            ) if is_std else (
                "2D stationery style with AI-chan art, expressions & pat interactions."
                if en else "2D 手账风格，附带 AI 娘立绘、表情差分与摸头互动。"
            ),
            "Subtle",
            wrap=True,
        )
        desc.setStyleSheet(f"color: {COLORS['muted']}; font-size: 11.5px; font-weight: 600;")
        lay.addWidget(title)
        lay.addWidget(desc)
        install_motion(self, rest_y=1.5, hover_y=4.5, press_y=0.0, shadow_color=COLORS["depth"])
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        if selected:
            self.setStyleSheet(
                f"QFrame#WelcomeModeCard {{ background: {COLORS['brand_soft']}; border: 2px solid {COLORS['line']};"
                f" border-bottom: 4px solid {COLORS['line']}; border-radius: 15px; }}"
                "QLabel { border: none; background: transparent; }"
            )
        else:
            self.setStyleSheet(
                f"QFrame#WelcomeModeCard {{ background: {COLORS['surface']}; border: 1.8px solid #DCCEC2;"
                f" border-bottom: 3px solid {COLORS['depth']}; border-radius: 15px; }}"
                f"QFrame#WelcomeModeCard:hover {{ background: {COLORS['soft']}; border-color: {COLORS['line']}; }}"
                "QLabel { border: none; background: transparent; }"
            )

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.mode_id)
        super().mouseReleaseEvent(event)


class QuickWelcomeDialog(QDialog):
    """Choose interface mode (Standard default or AI-chan) and starting rhythm."""

    completed = Signal(dict)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        en = self._lang == "en"
        self._ui_mode = "standard"
        self._goal_idx = 0

        self.setModal(True)
        self.setFixedWidth(610)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setWindowTitle("Welcome to Mote" if en else "欢迎使用 Mote")
        self.setStyleSheet(f"QDialog {{ background: {COLORS['paper']}; }}")
        self._sparkle_overlay = ClickSparkleOverlay(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(12)
        logo = QLabel(self)
        logo.setFixedSize(40, 40)
        logo.setPixmap(app_logo_pixmap(40, 2.0))
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        hcol.addWidget(make_label("Welcome to Mote" if en else "欢迎使用 Mote", "H1"))
        hcol.addWidget(make_label(
            "Pick an interface style and daily rhythm. You can switch anytime in Settings."
            if en else "选择界面模式与日常节奏，之后随时可在设置中切换。",
            "Muted",
            wrap=True,
        ))
        head.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addLayout(hcol, 1)
        root.addLayout(head)

        root.addWidget(make_label("Interface mode" if en else "选择界面模式", "H3"))
        m_row = QHBoxLayout()
        m_row.setSpacing(10)
        self._mode_cards: dict[str, _UiModeCard] = {}
        for mid in ("standard", "companion"):
            card = _UiModeCard(mid, self._lang, self)
            card.clicked.connect(self._select_mode)
            self._mode_cards[mid] = card
            m_row.addWidget(card, 1)
        root.addLayout(m_row)

        root.addWidget(make_label("Main focus?" if en else "主要用来规划什么？", "H3"))
        g_row = QHBoxLayout()
        g_row.setSpacing(8)
        self._goal_btns: list[QPushButton] = []
        for idx, (_gid, zh, en_lbl, _rhythm) in enumerate(_GOALS):
            b = QPushButton(en_lbl if en else zh, self)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=idx: self._select_goal(i))
            install_motion(b, rest_y=1.2, hover_y=4.0, press_y=0.0)
            self._goal_btns.append(b)
            g_row.addWidget(b, 1)
        root.addLayout(g_row)

        foot = QHBoxLayout()
        skip = make_button("Skip" if en else "跳过", "GhostButton")
        skip.clicked.connect(self._on_skip)
        plan = make_button("Plan my first tasks" if en else "规划第一批任务", "SecondaryButton")
        plan.setMinimumHeight(38)
        plan.clicked.connect(lambda: self._on_start(open_planner=True))
        go = make_button("Start Now" if en else "开始使用", "PrimaryButton", icon="arrow_right", icon_size=14)
        go.setMinimumHeight(38)
        go.clicked.connect(self._on_start)
        install_motion(go, rest_y=1.5, hover_y=4.8, press_y=0.0, shadow_color=COLORS["line"])
        foot.addWidget(skip)
        foot.addStretch(1)
        foot.addWidget(plan)
        foot.addWidget(go)
        root.addLayout(foot)

        self._sync_ui()

    def _select_mode(self, mode_id: str) -> None:
        self._ui_mode = "companion" if mode_id == "companion" else "standard"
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
        for mid, card in self._mode_cards.items():
            card.set_selected(mid == self._ui_mode)
        for idx, btn in enumerate(self._goal_btns):
            self._style_choice_btn(btn, idx == self._goal_idx)

    def _on_skip(self) -> None:
        self.completed.emit({"ui_mode": self._ui_mode, "onboarding_completed": True})
        self.accept()

    def _on_start(self, checked=False, *, open_planner=False) -> None:
        rhythm = dict(_GOALS[self._goal_idx][3])
        payload = {
            **rhythm,
            "ui_mode": self._ui_mode,
            "onboarding_completed": True,
        }
        if open_planner:
            payload["_open_planner"] = True
        self.completed.emit(payload)
        self.accept()


__all__ = ["QuickWelcomeDialog"]
