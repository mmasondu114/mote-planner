"""First-launch quick preference card: choose interface mode (Standard default vs AI-chan) and daily rhythm."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .animations import install_motion
from .pet_widget import avatar_face_pixmap
from .glass import GlassDialog
from .theme import COLORS, ensure_styled, icon_pixmap, make_button, make_label, normalize_lang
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
        lay.setContentsMargins(16, 16, 16, 16)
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
        self.tick = QLabel(self)
        self.tick.setFixedSize(18,18)
        self.tick.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tick.setPixmap(icon_pixmap("check","white",14))
        self.tick.setStyleSheet(f"background:{COLORS['brand']};border-radius:9px;")
        icons_row.addWidget(self.tick)
        lay.addLayout(icons_row)

        title = make_label(
            ("Standard" if en else "标准模式") if is_std else ("Companion" if en else "伙伴模式"),
            "H2",
        )
        desc = make_label(
            (
                "See upcoming deadlines and run a focus timer alongside your calendar."
                if en else "在日历旁查看近期截止时间，开始一段专注计时。"
            ) if is_std else (
                "Connect an assistant to unlock a companion with interactive expressions."
                if en else "连接助手后，在日历旁与伙伴互动，切换表情和形象。"
            ),
            "Subtle",
            wrap=True,
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(title.text())
        self.setAccessibleDescription(desc.text())
        desc.setObjectName("Muted")
        lay.addWidget(title)
        lay.addWidget(desc)
        install_motion(self, rest_y=1.5, hover_y=4.5, press_y=0.0, shadow_color=COLORS["depth"])
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        self.tick.setVisible(selected)
        self.setStyleSheet(
            f"QFrame#WelcomeModeCard {{ background: {'#ECECEF' if selected else '#F6F6F7'};"
            "border: 1px solid transparent; border-radius: 16px; }"
            "QFrame#WelcomeModeCard:hover { background:#E8E8EC; }"
            "QFrame#WelcomeModeCard:focus { border-color:#638ECE; }"
        )

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Space,Qt.Key.Key_Return,Qt.Key.Key_Enter):
            self.clicked.emit(self.mode_id)
        else:
            super().keyPressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.mode_id)
        super().mouseReleaseEvent(event)


class QuickWelcomeDialog(GlassDialog):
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

        root = QVBoxLayout(self)
        root.setContentsMargins(24,24,24,24)
        root.setSpacing(16)

        head = QHBoxLayout()
        head.setSpacing(12)
        logo = QLabel(self)
        logo.setFixedSize(40, 40)
        logo.setPixmap(app_logo_pixmap(40, 2.0))
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        hcol.addWidget(make_label("Welcome to Mote" if en else "欢迎使用 Mote", "H1"))
        hcol.addWidget(make_label(
            "Choose your view and schedule. You can change both in Settings."
            if en else "选择日历布局和专注节奏，之后可在设置中修改。",
            "Muted",
            wrap=True,
        ))
        head.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addLayout(hcol, 1)
        root.addLayout(head)

        root.addWidget(make_label("Interface mode" if en else "选择界面模式", "H3"))
        m_row = QHBoxLayout()
        m_row.setSpacing(8)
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
            b.setObjectName("Option")
            b.setCheckable(True)
            b.setAutoDefault(False)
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
        plan.setMinimumHeight(36)
        plan.clicked.connect(lambda: self._on_start(open_planner=True))
        go = make_button("Start Now" if en else "开始使用", "PrimaryButton", icon="arrow_right", icon_size=14)
        go.setDefault(True)
        go.setMinimumHeight(36)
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

    def _sync_ui(self) -> None:
        for mid, card in self._mode_cards.items():
            card.set_selected(mid == self._ui_mode)
        for idx, btn in enumerate(self._goal_btns):
            btn.setChecked(idx == self._goal_idx)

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
