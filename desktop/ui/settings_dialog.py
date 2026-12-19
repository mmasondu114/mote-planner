"""Cute 2D stationery Settings dialog: AI-chan style (立绘 vs Q版), 10 AI-chans & front-layer visibility,
click particle effect picker, calendar layout & focus rhythm.
"""

from __future__ import annotations

import os
from PySide6.QtCore import QPoint, Qt, Signal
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

from .animations import (
    CLICK_EFFECT_CATALOG,
    CLICK_INTENSITY_CATALOG,
    ClickSparkleOverlay,
    install_motion,
    set_active_click_effect,
    set_active_click_intensity,
)
from .pet_widget import (
    AVATAR_CATALOG,
    MoteOrbAvatar,
    _valid_avatar_id,
    _valid_avatar_style,
    resolve_avatar_pixmap,
)
from .theme import (
    COLORS,
    FlowLayout,
    ensure_styled,
    make_badge,
    make_button,
    make_label,
    normalize_lang,
    normalize_ui_mode,
)


_T: dict[str, tuple[str, str]] = {
    "title": ("个性化设置", "Preferences"),
    "sub": ("自由切换立绘 / Q版画风、勾选首页展示的 AI 娘，并选择喜欢的点击粒子特效。",
            "Switch between Standard / Chibi style, choose front-layer AI-chans, and pick click particles."),
    "sub_std": ("切换界面模式、选择点击粒子特效，并调整排版布局与每日专注节奏。",
                "Switch interface mode, pick click particles, and adjust layout & focus rhythm."),
    "sec_mode": ("界面模式", "Interface Mode"),
    "mode_std": ("标准模式（默认）", "Standard (Default)"),
    "mode_comp": ("AI 娘模式", "AI-chan Mode"),
    "mode_std_desc": ("保留 2D 手账风格，不显示 AI 娘；使用 Gemini / ChatGPT 等厂商图标，内置今日概览与专注计时。",
                      "Same 2D stationery style without AI-chan; uses vendor icons, daily overview & focus timer."),
    "mode_comp_desc": ("2D 手账风格，展示 AI 娘立绘、表情差分与摸头互动。",
                       "2D stationery style with anime companion art, expressions & pat interactions."),
    "sec_avatar": ("已解锁形象与首页展示", "Unlocked Avatars"),
    "style_lbl": ("形象画风", "Art Style"),
    "style_std": ("目前立绘（清晰高清）", "Standard Art (HD)"),
    "style_chibi": ("Q版萌系（大头Q版）", "Chibi Style (Q-Version)"),
    "pin_hint": ("选择要在首页显示的形象", "Choose avatars for the home screen"),
    "pin_all": ("全部显示", "Show All"),
    "pin_on": ("✓ 首页显示", "✓ On Home"),
    "pin_off": ("＋ 首页隐藏", "+ Hidden"),
    "custom_btn": ("导入本地 2D 图片 (PNG/JPG)", "Import Custom 2D PNG/JPG"),
    "custom_active": ("已选自定义图片", "Custom image active"),
    "sec_fx": ("点击粒子特效（点击下方按钮可直接预览）", "Click Particle Effect (Click to Preview)"),
    "fx_style": ("粒子样式", "Particle Style"),
    "fx_intensity": ("粒子数量", "Particle Amount"),
    "sec_cal": ("排版布局与日历偏好", "Workspace Layout & Calendar"),
    "layout_preset": ("主界面排版", "Layout Preset"),
    "lp_balanced": ("经典四栏（默认）", "Balanced 4-Col"),
    "lp_compact": ("三栏精简（大日程）", "Compact 3-Col"),
    "lp_comp_left": ("AI 娘在左侧", "AI-chan on Left"),
    "lp_focus_wide": ("顶栏周历宽屏", "Wide Focus"),
    "lp_balanced_std": ("标准两栏（默认）", "Standard (Default)"),
    "lp_compact_std": ("左侧周历 + 侧栏", "Left Week Rail"),
    "lp_comp_left_std": ("侧栏在左侧", "Sidebar on Left"),
    "lp_focus_wide_std": ("宽屏专注（隐藏侧栏）", "Focus Wide"),
    "week_start": ("每周起始日", "Week Starts On"),
    "ws_sun": ("周日 → 周六 (默认)", "Sun → Sat (Default)"),
    "ws_mon": ("周一 → 周日", "Mon → Sun"),
    "cal_orient": ("周历小格子排布", "Week Strip Direction"),
    "co_vert": ("竖排（电脑端推荐）", "Vertical (Desktop)"),
    "co_horiz": ("横排（顶部一行）", "Horizontal (Top Row)"),
    "tt_orient": ("今日大格子时间表", "Today Timetable Style"),
    "to_vert": ("竖排时间段", "Vertical Timeline"),
    "to_horiz": ("横排时间栏", "Horizontal Columns"),
    "sec_rhythm": ("每日专注节奏", "Daily Focus Rhythm"),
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
    pin_toggled = Signal(str, bool)

    def __init__(
        self,
        meta: dict,
        *,
        style: str = "standard",
        pinned: bool = True,
        lang: str = "zh",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.avatar_id = meta["id"]
        self._meta = meta
        self._lang = normalize_lang(lang)
        self._style = _valid_avatar_style(style)
        self._selected = False
        self._pinned = pinned
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(5)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._preview = QLabel(self)
        self._preview.setFixedSize(88, 96)
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._preview, 0, Qt.AlignmentFlag.AlignHCenter)

        self._name = make_label("", "H3")
        self._name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tag = make_label("", "Subtle", wrap=True)
        self._tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._name)
        lay.addWidget(self._tag)

        self._pin_btn = QPushButton("", self)
        self._pin_btn.setCheckable(True)
        self._pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pin_btn.clicked.connect(self._on_pin_clicked)
        lay.addWidget(self._pin_btn)

        self._refresh_preview()
        self.set_language(lang)
        self.set_pinned(pinned)
        self.set_selected(False)
        install_motion(self, rest_y=2.0, hover_y=5.0, press_y=0.0, shadow_color=meta["accent"])

    def set_style(self, style: str) -> None:
        self._style = _valid_avatar_style(style)
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        dpr = max(2.0, self.devicePixelRatioF())
        pm = resolve_avatar_pixmap(self.avatar_id, style=self._style)
        if not pm.isNull():
            scaled = pm.scaled(
                int(84 * dpr),
                int(92 * dpr),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled.setDevicePixelRatio(dpr)
            self._preview.setPixmap(scaled)

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        en = self._lang == "en"
        self._name.setText(self._meta["name_en"] if en else self._meta["name_zh"])
        self._tag.setText(self._meta["tag_en"] if en else self._meta["tag_zh"])
        self._sync_pin_btn()

    def set_pinned(self, pinned: bool) -> None:
        self._pinned = bool(pinned)
        self._sync_pin_btn()

    def _sync_pin_btn(self) -> None:
        self._pin_btn.setChecked(self._pinned)
        self._pin_btn.setText(_t("pin_on" if self._pinned else "pin_off", self._lang))
        if self._pinned:
            self._pin_btn.setStyleSheet(
                f"QPushButton {{ background: {COLORS['brand_soft']}; color: {COLORS['brand_text']};"
                f" border: 1.4px solid {COLORS['brand']}; border-radius: 8px; padding: 2px 6px;"
                " font-size: 10px; font-weight: 800; }"
            )
        else:
            self._pin_btn.setStyleSheet(
                f"QPushButton {{ background: {COLORS['soft']}; color: {COLORS['subtle']};"
                " border: 1.2px dashed #CBBFB4; border-radius: 8px; padding: 2px 6px;"
                " font-size: 10px; font-weight: 700; }"
            )

    def _on_pin_clicked(self) -> None:
        self.pin_toggled.emit(self.avatar_id, self._pin_btn.isChecked())

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        accent = self._meta["accent"]
        bg = self._meta["soft_bg"] if selected else COLORS["surface"]
        border = COLORS["line"] if selected else "#DCCEC2"
        bw = 2 if selected else 1
        depth = 4 if selected else 2
        self.setStyleSheet(
            f"QFrame {{ background: {bg}; border: {bw}px solid {border};"
            f" border-bottom: {depth}px solid {accent if selected else '#DCCEC2'}; border-radius: 14px; }}"
            "QLabel { border: none; background: transparent; }"
        )

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child is not self._pin_btn:
                self.clicked.emit(self.avatar_id)
        super().mouseReleaseEvent(event)


class _PillChoiceRow(QWidget):
    changed = Signal(object)

    def __init__(
        self,
        options: list[tuple[object, str]],
        selected: object,
        *,
        wrap: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._value = selected
        self._buttons: dict[object, QPushButton] = {}
        if wrap:
            lay = FlowLayout(self, h_spacing=7, v_spacing=7)
            lay.setContentsMargins(0, 0, 0, 0)
        else:
            lay = QHBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(6)
        for val, label in options:
            btn = QPushButton(label, self)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, v=val: self._pick(v))
            install_motion(btn, rest_y=1.0, hover_y=3.8, press_y=0.0)
            self._buttons[val] = btn
            lay.addWidget(btn)
        if not wrap:
            lay.addStretch(1)
        self.set_value(selected)

    def _pick(self, value: object) -> None:
        self.set_value(value)
        self.changed.emit(value)

    def button_for(self, value: object) -> QPushButton | None:
        return self._buttons.get(value)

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
    """Cute 2D settings modal: style (立绘/Q版), 10 AI-chans & front-layer pins, click particles, layout & rhythm."""

    settings_saved = Signal(dict)

    def __init__(self, preferences: dict | None = None, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._prefs = dict(preferences or {})
        self._ui_mode = normalize_ui_mode(self._prefs.get("ui_mode"))
        self._avatar_id = _valid_avatar_id(self._prefs.get("avatar_id"))
        self._avatar_style = _valid_avatar_style(self._prefs.get("avatar_style"))
        self._custom_path: str | None = self._prefs.get("custom_avatar_path") or None
        self._click_effect = str(self._prefs.get("click_effect") or "sparkle")
        self._click_intensity = str(self._prefs.get("click_effect_intensity") or "medium")

        unlocked = set(self._prefs.get("unlocked_avatars") or [])
        catalog = [m for m in AVATAR_CATALOG if m["id"] in unlocked]
        all_ids = [m["id"] for m in catalog]
        self._pinned = set(self._prefs.get("pinned_avatars") or []) & unlocked
        if self._avatar_id not in unlocked and not (unlocked and self._avatar_id == "custom"):
            self._avatar_id = "none"

        self.setModal(True)
        self.resize(940, 760)
        self.setMinimumSize(820, 620)
        self.setWindowTitle(_t("title", self._lang))
        self.setStyleSheet(f"QDialog {{ background: {COLORS['paper']}; }}")
        self._sparkle_overlay = ClickSparkleOverlay(
            self,
            effect_override=self._click_effect,
            intensity_override=self._click_intensity,
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        # Header
        head = QHBoxLayout()
        head.setSpacing(12)
        self._head_avatar = MoteOrbAvatar(
            52, "calm", self._avatar_id, self._custom_path, self,
            style=self._avatar_style, force_companion=(self._ui_mode == "companion"),
        )
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        hcol.addWidget(make_label(_t("title", self._lang), "H1"))
        self._sub_lbl = make_label(_t("sub_std" if self._ui_mode == "standard" else "sub", self._lang), "Muted", wrap=True)
        hcol.addWidget(self._sub_lbl)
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

        # Section 0: Interface Mode (Standard vs AI-chan)
        sec_mode = self._card()
        sm = QVBoxLayout(sec_mode)
        sm.setContentsMargins(16, 14, 16, 14)
        sm.setSpacing(8)
        sm.addWidget(make_label(_t("sec_mode", self._lang), "H2"))
        self._mode_row = _PillChoiceRow(
            [
                ("standard", _t("mode_std", self._lang)),
                ("companion", _t("mode_comp", self._lang)),
            ],
            self._ui_mode,
            parent=sec_mode,
        )
        self._mode_row.changed.connect(self._on_ui_mode_changed)
        sm.addWidget(self._mode_row)
        self._mode_desc = make_label("", "Muted", wrap=True)
        sm.addWidget(self._mode_desc)
        bl.addWidget(sec_mode)

        # Section 1: Style Toggle (立绘 vs Q版) + 10 AI-chans + Front-Layer Display Checkboxes
        sec1 = self._card()
        self._sec_avatar = sec1
        s1 = QVBoxLayout(sec1)
        s1.setContentsMargins(16, 14, 16, 14)
        s1.setSpacing(10)
        s1.addWidget(make_label(_t("sec_avatar", self._lang), "H2"))

        style_bar = QHBoxLayout()
        style_bar.setSpacing(10)
        slbl = make_label(_t("style_lbl", self._lang), "H3")
        self._style_row = _PillChoiceRow(
            [
                ("standard", _t("style_std", self._lang)),
                ("chibi", _t("style_chibi", self._lang)),
            ],
            self._avatar_style,
            parent=sec1,
        )
        self._style_row.changed.connect(self._on_style_changed)
        style_bar.addWidget(slbl)
        style_bar.addWidget(self._style_row, 1)
        s1.addLayout(style_bar)

        pin_bar = QHBoxLayout()
        pin_bar.setSpacing(8)
        pin_bar.addWidget(make_label(_t("pin_hint", self._lang) if all_ids else (
            "Connect an agent to unlock an avatar." if self._lang == "en" else "在 Agent 中心接入后，即可解锁对应形象。"), "Muted"), 1)
        btn_all = make_button(_t("pin_all", self._lang), "ChipButton")
        btn_all.clicked.connect(lambda: self._apply_pin_preset(all_ids))
        install_motion(btn_all, rest_y=1.0, hover_y=3.5, press_y=0.0)
        pin_bar.addWidget(btn_all)
        btn_all.setVisible(bool(all_ids))
        s1.addLayout(pin_bar)

        grid = QGridLayout()
        grid.setSpacing(10)
        self._avatar_cards: dict[str, _AvatarOptionCard] = {}
        for idx, meta in enumerate(catalog):
            card = _AvatarOptionCard(
                meta,
                style=self._avatar_style,
                pinned=(meta["id"] in self._pinned),
                lang=self._lang,
                parent=sec1,
            )
            card.clicked.connect(self._select_avatar)
            card.pin_toggled.connect(self._on_pin_toggled)
            self._avatar_cards[meta["id"]] = card
            grid.addWidget(card, idx // 5, idx % 5)
        s1.addLayout(grid)

        custom_row = QHBoxLayout()
        custom_row.setSpacing(10)
        self._custom_btn = make_button(_t("custom_btn", self._lang), "SecondaryButton", icon="upload", icon_size=15)
        self._custom_btn.setVisible(bool(unlocked))
        self._custom_btn.clicked.connect(self._pick_custom_image)
        install_motion(self._custom_btn, rest_y=1.2, hover_y=4.0, press_y=0.0)
        self._custom_badge = make_badge("", "coral")
        self._custom_badge.setVisible(False)
        custom_row.addWidget(self._custom_btn)
        custom_row.addWidget(self._custom_badge)
        custom_row.addStretch(1)
        s1.addLayout(custom_row)
        bl.addWidget(sec1)

        # Section 2: Click Particle Effects (style + intensity low/medium/high with live instant preview!)
        sec_fx = self._card()
        self._sec_fx = sec_fx
        sfx = QVBoxLayout(sec_fx)
        sfx.setContentsMargins(16, 14, 16, 14)
        sfx.setSpacing(10)
        sfx.addWidget(make_label(_t("sec_fx", self._lang), "H2"))

        fx_opts = [
            (item["id"], item["en" if self._lang == "en" else "zh"])
            for item in CLICK_EFFECT_CATALOG
        ]
        self._fx_row = _PillChoiceRow(fx_opts, self._click_effect, wrap=True, parent=sec_fx)
        self._fx_row.changed.connect(self._on_effect_preview)
        r_fxs = QHBoxLayout()
        lbl_fxs = make_label(_t("fx_style", self._lang), "H3")
        lbl_fxs.setFixedWidth(100)
        r_fxs.addWidget(lbl_fxs, 0, Qt.AlignmentFlag.AlignTop)
        r_fxs.addWidget(self._fx_row, 1)
        sfx.addLayout(r_fxs)

        int_opts = [
            (item["id"], item["en" if self._lang == "en" else "zh"])
            for item in CLICK_INTENSITY_CATALOG
        ]
        self._fx_int_row = _PillChoiceRow(int_opts, self._click_intensity, parent=sec_fx)
        self._fx_int_row.changed.connect(self._on_intensity_preview)
        r_fxi = QHBoxLayout()
        lbl_fxi = make_label(_t("fx_intensity", self._lang), "H3")
        lbl_fxi.setFixedWidth(100)
        r_fxi.addWidget(lbl_fxi)
        r_fxi.addWidget(self._fx_int_row, 1)
        sfx.addLayout(r_fxi)
        bl.addWidget(sec_fx)

        # Section 3: Workspace Layout Preset + Calendar & Timetable Layout
        sec2 = self._card()
        s2 = QVBoxLayout(sec2)
        s2.setContentsMargins(16, 14, 16, 14)
        s2.setSpacing(10)
        s2.addWidget(make_label(_t("sec_cal", self._lang), "H2"))

        self._lp_row = _PillChoiceRow(
            [
                ("balanced", _t("lp_balanced", self._lang)),
                ("compact", _t("lp_compact", self._lang)),
                ("companion_left", _t("lp_comp_left", self._lang)),
                ("focus_wide", _t("lp_focus_wide", self._lang)),
            ],
            self._prefs.get("layout_preset") or "balanced",
            wrap=True,
            parent=sec2,
        )
        self._ws_row = _PillChoiceRow(
            [("sunday", _t("ws_sun", self._lang)), ("monday", _t("ws_mon", self._lang))],
            self._prefs.get("week_start") or "sunday",
            parent=sec2,
        )
        self._co_row = _PillChoiceRow(
            [("vertical", _t("co_vert", self._lang)), ("horizontal", _t("co_horiz", self._lang))],
            self._prefs.get("calendar_orientation") or "vertical",
            parent=sec2,
        )
        self._to_row = _PillChoiceRow(
            [("vertical", _t("to_vert", self._lang)), ("horizontal", _t("to_horiz", self._lang))],
            self._prefs.get("timetable_orientation") or "vertical",
            parent=sec2,
        )
        self._co_row_host = QWidget(sec2)
        self._co_row_host.setObjectName("Transparent")
        for lbl_key, row_w in (
            ("layout_preset", self._lp_row),
            ("week_start", self._ws_row),
            ("cal_orient", self._co_row),
            ("tt_orient", self._to_row),
        ):
            r = QHBoxLayout()
            lbl = make_label(_t(lbl_key, self._lang), "H3")
            lbl.setFixedWidth(155)
            r.addWidget(lbl)
            r.addWidget(row_w, 1)
            if lbl_key == "cal_orient":
                r.setContentsMargins(0, 0, 0, 0)
                self._co_row_host.setLayout(r)
                s2.addWidget(self._co_row_host)
            else:
                s2.addLayout(r)
        bl.addWidget(sec2)

        # Section 4: Focus Rhythm
        sec3 = self._card()
        s3 = QVBoxLayout(sec3)
        s3.setContentsMargins(16, 14, 16, 14)
        s3.setSpacing(10)
        s3.addWidget(make_label(_t("sec_rhythm", self._lang), "H2"))

        self._focus_row = _PillChoiceRow(
            [(120, "2h"), (180, "3h"), (240, "4h"), (300, "5h"), (360, "6h")],
            int(self._prefs.get("daily_focus_minutes") or 240),
            parent=sec3,
        )
        self._win_row = _PillChoiceRow(
            [
                ("morning", _t("win_morning", self._lang)),
                ("afternoon", _t("win_afternoon", self._lang)),
                ("evening", _t("win_evening", self._lang)),
                ("flexible", _t("win_flexible", self._lang)),
            ],
            self._prefs.get("preferred_window") or "evening",
            parent=sec3,
        )
        self._block_row = _PillChoiceRow(
            [(25, "25m"), (45, "45m"), (60, "60m"), (90, "90m")],
            int(self._prefs.get("max_block_minutes") or 60),
            parent=sec3,
        )
        self._break_row = _PillChoiceRow(
            [(5, "5m"), (10, "10m"), (15, "15m"), (20, "20m")],
            int(15 if self._prefs.get("break_minutes") is None else self._prefs["break_minutes"]),
            parent=sec3,
        )
        for lbl_key, row_w in (
            ("daily_focus", self._focus_row),
            ("peak_win", self._win_row),
            ("block_len", self._block_row),
            ("break_len", self._break_row),
        ):
            r = QHBoxLayout()
            lbl = make_label(_t(lbl_key, self._lang), "H3")
            lbl.setFixedWidth(155)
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
        install_motion(save, rest_y=1.5, hover_y=4.5, press_y=0.0, shadow_color=COLORS["line"])
        foot.addWidget(cancel)
        foot.addWidget(save)
        root.addLayout(foot)

        self._sync_ui_mode()
        self._sync_avatar_selection()

    def _on_ui_mode_changed(self, value: object) -> None:
        self._ui_mode = normalize_ui_mode(str(value))
        self._sync_ui_mode()

    def _sync_ui_mode(self) -> None:
        comp = self._ui_mode == "companion"
        self._sec_avatar.setVisible(comp)
        self._sec_fx.setVisible(True)
        self._co_row_host.setVisible(comp)
        self._sub_lbl.setText(_t("sub" if comp else "sub_std", self._lang))
        self._mode_desc.setText(_t("mode_comp_desc" if comp else "mode_std_desc", self._lang))
        self._head_avatar.set_force_companion(comp)
        suffix = "" if comp else "_std"
        for val, base_key in (
            ("balanced", "lp_balanced"),
            ("compact", "lp_compact"),
            ("companion_left", "lp_comp_left"),
            ("focus_wide", "lp_focus_wide"),
        ):
            btn = self._lp_row.button_for(val)
            if btn is not None:
                btn.setText(_t(base_key + suffix, self._lang))

    def _card(self) -> QFrame:
        card = QFrame(self)
        card.setStyleSheet(
            f"QFrame {{ background: {COLORS['surface']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['depth']}; border-radius: 16px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        return card

    def _on_style_changed(self, value: object) -> None:
        self._avatar_style = _valid_avatar_style(str(value))
        for card in self._avatar_cards.values():
            card.set_style(self._avatar_style)
        self._head_avatar.set_style(self._avatar_style)

    def _on_pin_toggled(self, avatar_id: str, checked: bool) -> None:
        if checked:
            self._pinned.add(avatar_id)
        else:
            if len(self._pinned) <= 1 and avatar_id in self._pinned:
                # Always keep at least 1 AI-chan visible on home screen
                self._avatar_cards[avatar_id].set_pinned(True)
                return
            self._pinned.discard(avatar_id)
        self._avatar_cards[avatar_id].set_pinned(avatar_id in self._pinned)

    def _apply_pin_preset(self, ids: list[str]) -> None:
        self._pinned = set(ids)
        for aid, card in self._avatar_cards.items():
            card.set_pinned(aid in self._pinned)

    def _on_effect_preview(self, value: object) -> None:
        fx = str(value or "sparkle")
        self._click_effect = fx
        self._sparkle_overlay.set_effect_style(fx)
        btn = self._fx_row.button_for(value)
        if btn is not None:
            pos = self.mapFromGlobal(btn.mapToGlobal(QPoint(btn.width() // 2, btn.height() // 2)))
            self._sparkle_overlay.spawn_at(pos, style=fx, intensity=self._click_intensity)

    def _on_intensity_preview(self, value: object) -> None:
        iv = str(value or "medium")
        self._click_intensity = iv
        self._sparkle_overlay.set_intensity_level(iv)
        btn = self._fx_int_row.button_for(value)
        if btn is not None:
            pos = self.mapFromGlobal(btn.mapToGlobal(QPoint(btn.width() // 2, btn.height() // 2)))
            fx = "sparkle" if self._click_effect == "none" else self._click_effect
            self._sparkle_overlay.spawn_at(pos, style=fx, intensity=iv)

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
        self._head_avatar.set_avatar(self._avatar_id, self._custom_path, style=self._avatar_style)
        if self._avatar_id == "custom" and self._custom_path:
            name = os.path.basename(self._custom_path)
            self._custom_badge.setText(f"{_t('custom_active', self._lang)}: {name[:20]}")
            self._custom_badge.setVisible(True)
        else:
            self._custom_badge.setVisible(False)

    def _on_save(self) -> None:
        ordered_pinned = [m["id"] for m in AVATAR_CATALOG if m["id"] in self._pinned]
        set_active_click_effect(self._click_effect)
        set_active_click_intensity(self._click_intensity)
        payload = {
            "ui_mode": self._ui_mode,
            "avatar_id": self._avatar_id,
            "avatar_style": self._avatar_style,
            "custom_avatar_path": self._custom_path if self._avatar_id == "custom" else None,
            "click_effect": self._click_effect,
            "click_effect_intensity": self._click_intensity,
            "pinned_avatars": ordered_pinned,
            "layout_preset": str(self._lp_row.value()),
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
