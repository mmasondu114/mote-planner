"""Ultra-light 5-second first-launch preference card (zero bloated guides, straight to core calendar)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .animations import ClickSparkleOverlay, install_motion
from .pet_widget import (
    AVATAR_CATALOG,
    MoteOrbAvatar,
    avatar_meta,
    persona_whisper_text,
)
from .theme import COLORS, ensure_styled, make_button, make_label, normalize_lang


_FEATURED_IDS = ("ai_deepseek", "ai_claude", "ai_chatgpt", "ai_gemini", "ai_doubao", "ai_kimi")

_GOALS = (
    ("study", "课业 / 考试", "Study & Exams", {"daily_focus_minutes": 240, "preferred_window": "evening", "max_block_minutes": 45}),
    ("project", "项目 / 作品集", "Projects & Portfolio", {"daily_focus_minutes": 300, "preferred_window": "afternoon", "max_block_minutes": 60}),
    ("daily", "日常节奏", "Daily Rhythm", {"daily_focus_minutes": 180, "preferred_window": "flexible", "max_block_minutes": 30}),
)


class _MiniCompanionPick(QFrame):
    clicked = Signal(str)

    def __init__(self, meta: dict, style: str, lang: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.avatar_id = meta["id"]
        self._meta = meta
        self._lang = lang
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 6)
        lay.setSpacing(4)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._orb = MoteOrbAvatar(44, "calm", avatar_id=self.avatar_id, parent=self, style=style)
        lay.addWidget(self._orb, 0, Qt.AlignmentFlag.AlignHCenter)

        txt = meta["call_en"] if lang == "en" else meta["call_zh"]
        self._lbl = QLabel(txt, self)
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl.setStyleSheet(f"color: {COLORS['ink']}; font-size: 11px; font-weight: 800;")
        lay.addWidget(self._lbl)
        install_motion(self, rest_y=1.5, hover_y=4.5, press_y=0.0, shadow_color=meta["accent"])

    def set_style(self, style: str) -> None:
        self._orb.set_style(style)

    def set_selected(self, selected: bool) -> None:
        accent = self._meta["accent"]
        bg = self._meta["soft_bg"] if selected else COLORS["surface"]
        border = COLORS["line"] if selected else "#DFCFC2"
        self.setStyleSheet(
            f"QFrame {{ background: {bg}; border: {'2px' if selected else '1.4px'} solid {border};"
            f" border-bottom: {'3.5px' if selected else '2px'} solid {accent if selected else '#DFCFC2'};"
            " border-radius: 13px; }"
            "QLabel { border: none; background: transparent; }"
        )

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.avatar_id)
        super().mouseReleaseEvent(event)


class QuickWelcomeDialog(QDialog):
    """Minimal 3-tap welcome card: pick AI-chan, Standard/Chibi style, and focus goal -> straight into app."""

    completed = Signal(dict)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._avatar_id = "ai_deepseek"
        self._style = "standard"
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
            "选好喜欢的搭档就能直接开始排日程，之后随时都能在「设置」里微调。",
            "Muted",
            wrap=True,
        ) if self._lang == "zh" else make_label(
            "Pick your favorite companion and jump straight into your calendar.",
            "Muted",
            wrap=True,
        )
        root.addWidget(title)
        root.addWidget(sub)

        # 1. Pick Companion (6 popular ZipZipPipe AI-chans)
        root.addWidget(make_label("1. 先选一位常驻 AI 娘" if self._lang == "zh" else "1. Pick your AI-chan", "H3"))
        grid = QGridLayout()
        grid.setSpacing(8)
        self._picks: dict[str, _MiniCompanionPick] = {}
        featured = [m for m in AVATAR_CATALOG if m["id"] in _FEATURED_IDS]
        for idx, meta in enumerate(featured):
            card = _MiniCompanionPick(meta, self._style, self._lang, self)
            card.clicked.connect(self._select_avatar)
            self._picks[meta["id"]] = card
            grid.addWidget(card, idx // 3, idx % 3)
        root.addLayout(grid)

        # Live community persona greeting bubble!
        bubble = QFrame(self)
        bubble.setStyleSheet(
            f"QFrame {{ background: {COLORS['surface']}; border: 1.8px solid {COLORS['line']}; border-radius: 12px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(12, 8, 12, 8)
        self._quote = QLabel("", bubble)
        self._quote.setWordWrap(True)
        self._quote.setStyleSheet(f"color: {COLORS['ink']}; font-size: 12px; font-weight: 700;")
        bl.addWidget(self._quote)
        root.addWidget(bubble)

        # 2. Standard vs Q-Chibi Style
        root.addWidget(make_label("2. 喜欢哪种画风？" if self._lang == "zh" else "2. Preferred style?", "H3"))
        st_row = QHBoxLayout()
        st_row.setSpacing(8)
        self._style_btns: dict[str, QPushButton] = {}
        for key, zh, en in (("standard", "目前立绘（清晰高清）", "Standard HD"), ("chibi", "Q版萌系（大头Q版）", "Q-Chibi")):
            b = QPushButton(en if self._lang == "en" else zh, self)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._select_style(k))
            install_motion(b, rest_y=1.2, hover_y=4.0, press_y=0.0)
            self._style_btns[key] = b
            st_row.addWidget(b, 1)
        root.addLayout(st_row)

        # 3. Primary Usage
        root.addWidget(make_label("3. 主要用来规划什么？" if self._lang == "zh" else "3. Main focus?", "H3"))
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
        foot.addWidget(go)
        root.addLayout(foot)

        self._sync_ui()

    def _select_avatar(self, aid: str) -> None:
        self._avatar_id = aid
        self._sync_ui()

    def _select_style(self, st: str) -> None:
        self._style = st
        for card in self._picks.values():
            card.set_style(st)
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
        for aid, card in self._picks.items():
            card.set_selected(aid == self._avatar_id)
        for key, btn in self._style_btns.items():
            self._style_choice_btn(btn, key == self._style)
        for idx, btn in enumerate(self._goal_btns):
            self._style_choice_btn(btn, idx == self._goal_idx)
        meta = avatar_meta(self._avatar_id)
        name = meta["name_en"] if self._lang == "en" else meta["name_zh"]
        line = persona_whisper_text(self._avatar_id, "thinking", self._lang)
        self._quote.setText(f"{name}：「{line}」")

    def _on_skip(self) -> None:
        self.completed.emit({"onboarding_completed": True})
        self.accept()

    def _on_start(self) -> None:
        rhythm = dict(_GOALS[self._goal_idx][3])
        payload = {
            **rhythm,
            "avatar_id": self._avatar_id,
            "avatar_style": self._style,
            "onboarding_completed": True,
        }
        self.completed.emit(payload)
        self.accept()


__all__ = ["QuickWelcomeDialog"]
