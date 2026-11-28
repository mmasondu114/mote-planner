"""Cute 2D stationery Settings dialog: AI-chan avatar picker, calendar layout & focus rhythm."""

from __future__ import annotations

import os
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .animations import ClickSparkleOverlay, install_motion
from .pet_widget import AVATAR_CATALOG, MoteOrbAvatar, _valid_avatar_id, resolve_avatar_pixmap
from .theme import (
    COLORS,
    ensure_styled,
    make_badge,
    make_button,
    make_label,
    normalize_lang,
)


_T: dict[str, tuple[str, str]] = {
    "title": ("个性化设置", "Preferences"),
    "sub": ("挑选你喜欢的 2D AI 娘、日历排布与每日专注节奏。", "Pick your favorite 2D AI-chan, calendar layout, and daily focus rhythm."),
    "sec_avatar": ("1. 选择 ZipZipPipe 2D AI 娘形象（10 款全收录）", "1. Choose ZipZipPipe 2D AI-chan (All 10)"),
    "custom_btn": ("导入本地 2D 图片 (PNG/JPG)", "Import Custom 2D PNG/JPG"),
    "custom_active": ("已选自定义图片", "Custom image active"),
    "sec_cal": ("2. 主界面日历与时间表偏好", "2. Calendar & Timetable Layout"),
    "week_start": ("每周起始日", "Week Starts On"),
    "ws_sun": ("周日 → 周六 (默认)", "Sun → Sat (Default)"),
    "ws_mon": ("周一 → 周日", "Mon → Sun"),
    "cal_orient": ("周历小格子排布", "Week Strip Direction"),
    "co_vert": ("竖排（电脑端推荐）", "Vertical (Desktop)"),
    "co_horiz": ("横排（顶部一行）", "Horizontal (Top Row)"),
    "tt_orient": ("今日大格子时间表", "Today Timetable Style"),
    "to_vert": ("竖排时间段", "Vertical Timeline"),
    "to_horiz": ("横排时间栏", "Horizontal Columns"),
    "sec_rhythm": ("3. 每日专注节奏", "3. Daily Focus Rhythm"),
    "daily_focus": ("每日专注预算", "Daily Focus Budget"),
    "peak_win": ("高效专注时段", "Preferred Window"),
    "block_len": ("单段专注上限", "Max Focus Block"),
    "break_len": ("段间休息", "Break Buffer"),
    "win_morning": ("上午", "Morning"),
    "win_afternoon": ("下午", "Afternoon"),
    "win_evening": ("晚上", "Evening"),
    "win_flexible": ("灵活", "Flexible"),
    "cancel": ("取消", "Cancel"),
    "save": ("保存设置", "Save Preferences"),
    "pick_img": ("选择 2D 角色图片", "Select 2D Character Image"),
}


def _t(key: str, lang: str) -> str:
    zh, en = _T[key]
    return en if normalize_lang(lang) == "en" else zh


class _AvatarOptionCard(QFrame):
    clicked = Signal(str)

    def __init__(self, meta: dict, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.avatar_id = meta["id"]
        self._meta = meta
        self._lang = normalize_lang(lang)
        self._selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._preview = QLabel(self)
        self._preview.setFixedSize(78, 84)
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pm = resolve_avatar_pixmap(self.avatar_id)
        if not pm.isNull():
            self._preview.setPixmap(
                pm.scaled(74, 82, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        lay.addWidget(self._preview, 0, Qt.AlignmentFlag.AlignHCenter)

        self._name = make_label("", "H3")
        self._name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tag = make_label("", "Subtle", wrap=True)
        self._tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._name)
        lay.addWidget(self._tag)

        self.set_language(lang)
        self.set_selected(False)
        install_motion(self, rest_y=2.0, hover_y=5.0, press_y=0.0, shadow_color=meta["accent"])

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        en = self._lang == "en"
        self._name.setText(self._meta["name_en"] if en else self._meta["name_zh"])
        self._tag.setText(self._meta["tag_en"] if en else self._meta["tag_zh"])

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        accent = self._meta["accent"]
        bg = self._meta["soft_bg"] if selected else COLORS["surface"]
        border = COLORS["line"] if selected else "#DCCEC2"
        bw = 2 if selected else 1
        depth = 4 if selected else 2
        self.setStyleSheet(
            f"QFrame {{ background: {bg}; border: {bw}px solid {border}; border-bottom: {depth}px solid {accent if selected else '#DCCEC2'}; border-radius: 14px; }}"
            "QLabel { border: none; background: transparent; }"
        )

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.avatar_id)
        super().mouseReleaseEvent(event)


class _PillChoiceRow(QWidget):
    def __init__(self, options: list[tuple[object, str]], selected: object, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = selected
        self._buttons: dict[object, QPushButton] = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        for val, label in options:
            btn = QPushButton(label, self)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, v=val: self.set_value(v))
            self._buttons[val] = btn
            lay.addWidget(btn)
        lay.addStretch(1)
        self.set_value(selected)

    def set_value(self, value: object) -> None:
        self._value = value
        for val, btn in self._buttons.items():
            active = val == value
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {COLORS['brand']}; color: #FFFFFF; border: 2px solid {COLORS['line']};"
                    f" border-bottom: 3px solid {COLORS['line']}; border-radius: 10px; padding: 6px 12px; font-weight: 800; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {COLORS['surface']}; color: {COLORS['ink']}; border: 1.5px solid #DCCEC2;"
                    f" border-bottom: 2px solid #DCCEC2; border-radius: 10px; padding: 6px 12px; font-weight: 700; }}"
                    f"QPushButton:hover {{ background: {COLORS['soft']}; border-color: {COLORS['line']}; }}"
                )

    def value(self) -> object:
        return self._value


class SettingsDialog(QDialog):
    """Cute 2D settings modal for AI-chan companion, calendar layout & focus rhythm."""

    settings_saved = Signal(dict)

    def __init__(self, preferences: dict | None = None, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._prefs = dict(preferences or {})
        self._avatar_id = _valid_avatar_id(self._prefs.get("avatar_id"))
        self._custom_path: str | None = self._prefs.get("custom_avatar_path") or None

        self.setModal(True)
        self.resize(860, 700)
        self.setMinimumSize(760, 580)
        self.setWindowTitle(_t("title", self._lang))
        self.setStyleSheet(f"QDialog {{ background: {COLORS['paper']}; }}")
        self._sparkle_overlay = ClickSparkleOverlay(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        # Header
        head = QHBoxLayout()
        head.setSpacing(12)
        self._head_avatar = MoteOrbAvatar(46, "calm", self._avatar_id, self._custom_path, self)
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        hcol.addWidget(make_label(_t("title", self._lang), "H1"))
        hcol.addWidget(make_label(_t("sub", self._lang), "Muted", wrap=True))
        head.addWidget(self._head_avatar)
        head.addLayout(hcol, 1)
        root.addLayout(head)

        # Scrollable content body
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        body.setObjectName("ScrollContent")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(2, 4, 8, 8)
        bl.setSpacing(14)

        # Section 1: 2D AI-chan Avatar Gallery
        sec1 = self._card()
        s1 = QVBoxLayout(sec1)
        s1.setContentsMargins(16, 14, 16, 14)
        s1.setSpacing(10)
        s1.addWidget(make_label(_t("sec_avatar", self._lang), "H2"))

        grid = QGridLayout()
        grid.setSpacing(10)
        self._avatar_cards: dict[str, _AvatarOptionCard] = {}
        for idx, meta in enumerate(AVATAR_CATALOG):
            card = _AvatarOptionCard(meta, self._lang, sec1)
            card.clicked.connect(self._select_avatar)
            self._avatar_cards[meta["id"]] = card
            grid.addWidget(card, idx // 5, idx % 5)
        s1.addLayout(grid)

        custom_row = QHBoxLayout()
        custom_row.setSpacing(10)
        self._custom_btn = make_button(_t("custom_btn", self._lang), "SecondaryButton", icon="upload", icon_size=15)
        self._custom_btn.clicked.connect(self._pick_custom_image)
        self._custom_badge = make_badge("", "coral")
        self._custom_badge.setVisible(False)
        custom_row.addWidget(self._custom_btn)
        custom_row.addWidget(self._custom_badge)
        custom_row.addStretch(1)
        s1.addLayout(custom_row)
        bl.addWidget(sec1)

        # Section 2: Calendar & Timetable Layout
        sec2 = self._card()
        s2 = QVBoxLayout(sec2)
        s2.setContentsMargins(16, 14, 16, 14)
        s2.setSpacing(10)
        s2.addWidget(make_label(_t("sec_cal", self._lang), "H2"))

        self._ws_row = _PillChoiceRow(
            [("sunday", _t("ws_sun", self._lang)), ("monday", _t("ws_mon", self._lang))],
            self._prefs.get("week_start") or "sunday",
            sec2,
        )
        self._co_row = _PillChoiceRow(
            [("vertical", _t("co_vert", self._lang)), ("horizontal", _t("co_horiz", self._lang))],
            self._prefs.get("calendar_orientation") or "vertical",
            sec2,
        )
        self._to_row = _PillChoiceRow(
            [("vertical", _t("to_vert", self._lang)), ("horizontal", _t("to_horiz", self._lang))],
            self._prefs.get("timetable_orientation") or "vertical",
            sec2,
        )
        for lbl_key, row_w in (("week_start", self._ws_row), ("cal_orient", self._co_row), ("tt_orient", self._to_row)):
            r = QHBoxLayout()
            lbl = make_label(_t(lbl_key, self._lang), "H3")
            lbl.setFixedWidth(150)
            r.addWidget(lbl)
            r.addWidget(row_w, 1)
            s2.addLayout(r)
        bl.addWidget(sec2)

        # Section 3: Focus Rhythm
        sec3 = self._card()
        s3 = QVBoxLayout(sec3)
        s3.setContentsMargins(16, 14, 16, 14)
        s3.setSpacing(10)
        s3.addWidget(make_label(_t("sec_rhythm", self._lang), "H2"))

        self._focus_row = _PillChoiceRow(
            [(120, "2h"), (180, "3h"), (240, "4h"), (300, "5h"), (360, "6h")],
            int(self._prefs.get("daily_focus_minutes") or 240),
            sec3,
        )
        self._win_row = _PillChoiceRow(
            [
                ("morning", _t("win_morning", self._lang)),
                ("afternoon", _t("win_afternoon", self._lang)),
                ("evening", _t("win_evening", self._lang)),
                ("flexible", _t("win_flexible", self._lang)),
            ],
            self._prefs.get("preferred_window") or "evening",
            sec3,
        )
        self._block_row = _PillChoiceRow(
            [(25, "25m"), (45, "45m"), (60, "60m"), (90, "90m")],
            int(self._prefs.get("max_block_minutes") or 60),
            sec3,
        )
        self._break_row = _PillChoiceRow(
            [(5, "5m"), (10, "10m"), (15, "15m"), (20, "20m")],
            int(self._prefs.get("break_minutes") or 15),
            sec3,
        )
        for lbl_key, row_w in (
            ("daily_focus", self._focus_row),
            ("peak_win", self._win_row),
            ("block_len", self._block_row),
            ("break_len", self._break_row),
        ):
            r = QHBoxLayout()
            lbl = make_label(_t(lbl_key, self._lang), "H3")
            lbl.setFixedWidth(150)
            r.addWidget(lbl)
            r.addWidget(row_w, 1)
            s3.addLayout(r)
        bl.addWidget(sec3)
        bl.addStretch(1)

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # Footer
        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel = make_button(_t("cancel", self._lang), "GhostButton")
        cancel.clicked.connect(self.reject)
        save = make_button(_t("save", self._lang), "PrimaryButton", icon="check", icon_size=15)
        save.clicked.connect(self._on_save)
        foot.addWidget(cancel)
        foot.addWidget(save)
        root.addLayout(foot)

        self._sync_avatar_selection()

    def _card(self) -> QFrame:
        card = QFrame(self)
        card.setStyleSheet(
            f"QFrame {{ background: {COLORS['surface']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['depth']}; border-radius: 16px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        return card

    def _select_avatar(self, avatar_id: str) -> None:
        self._avatar_id = avatar_id
        self._sync_avatar_selection()

    def _pick_custom_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            _t("pick_img", self._lang),
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if path and os.path.isfile(path):
            self._custom_path = path
            self._avatar_id = "custom"
            self._sync_avatar_selection()

    def _sync_avatar_selection(self) -> None:
        for aid, card in self._avatar_cards.items():
            card.set_selected(self._avatar_id == aid)
        self._head_avatar.set_avatar(self._avatar_id, self._custom_path)
        if self._avatar_id == "custom" and self._custom_path:
            name = os.path.basename(self._custom_path)
            self._custom_badge.setText(f"{_t('custom_active', self._lang)}: {name[:20]}")
            self._custom_badge.setVisible(True)
        else:
            self._custom_badge.setVisible(False)

    def _on_save(self) -> None:
        payload = {
            "avatar_id": self._avatar_id,
            "custom_avatar_path": self._custom_path if self._avatar_id == "custom" else None,
            "week_start": str(self._ws_row.value()),
            "calendar_orientation": str(self._co_row.value()),
            "timetable_orientation": str(self._to_row.value()),
            "daily_focus_minutes": int(self._focus_row.value()),
            "preferred_window": str(self._win_row.value()),
            "max_block_minutes": int(self._block_row.value()),
            "break_minutes": int(self._break_row.value()),
        }
        self.settings_saved.emit(payload)
        self.accept()


__all__ = ["SettingsDialog"]
