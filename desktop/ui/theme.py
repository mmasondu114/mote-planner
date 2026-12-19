"""Mote Planner design system — cute 2D anime stationery palette, Qt stylesheet, vector icons,
sticker painting helpers and small shared widgets.

Pure PySide6 (QtWidgets / QtCore / QtGui). No WebView / WebEngine anywhere.
"""
from __future__ import annotations

import math
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QWidget,
    QWidgetItem,
)

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
COLORS: dict[str, str] = {
    # ---- warm notebook paper & sticker surfaces
    "canvas": "#FFFBF4",
    "paper": "#FFFBF4",
    "surface": "#FFFFFF",
    "sticker": "#FFFFFF",
    "soft": "#FFF4E6",
    "card_tint": "#FFF4E6",
    "cream_deep": "#FBEBD6",
    # ---- crisp 2D ink lines & hard (un-blurred) sticker depth
    "line": "#2D2638",
    "border": "#2D2638",
    "border_strong": "#2D2638",
    "hairline": "#EFE4D8",
    "divider": "#EFE4D8",
    "depth": "#E5D6C8",
    "dot": "#EBDCC9",
    # ---- text ink
    "ink": "#2B2433",
    "muted": "#6B5F75",
    "subtle": "#9A8DA5",
    # ---- candy pastel accents
    "brand": "#2EB897",
    "brand_hover": "#239B7E",
    "brand_pressed": "#1C8167",
    "brand_soft": "#E8FBF4",
    "brand_tint": "#BDEFDD",
    "brand_disabled": "#A9DECD",
    "brand_text": "#17775F",
    "mint": "#2EB897",
    "mint_hover": "#239B7E",
    "mint_soft": "#E8FBF4",
    "coral": "#FF5E7E",
    "coral_hover": "#E84768",
    "coral_soft": "#FFF0F3",
    "coral_text": "#D63A5C",
    "peach": "#FF9838",
    "peach_hover": "#E88222",
    "peach_soft": "#FFF4E4",
    "peach_text": "#B9600F",
    "sky": "#4B9EFF",
    "sky_hover": "#3286EB",
    "sky_soft": "#EDF6FF",
    "sky_text": "#1F6FD1",
    "lavender": "#8B6EFF",
    "lavender_hover": "#7354EB",
    "lavender_soft": "#F3EEFF",
    "lavender_text": "#5B3FD6",
    "late": "#FF7A4D",
    "late_hover": "#EB6233",
    "late_soft": "#FFF1EA",
    "lemon": "#FFD84D",
    "lemon_soft": "#FFF8D9",
    "blush": "#FF9DB0",
    # ---- semantic aliases kept for older widgets
    "danger": "#FF5E7E",
    "danger_soft": "#FFF0F3",
    "p0_soft": "#FFF0F3",
    "warning": "#FF9838",
    "warning_soft": "#FFF4E4",
    "slate": "#6B5F75",
    "slate_soft": "#F5F0F7",
    "info": "#4B9EFF",
    "info_soft": "#EDF6FF",
    "violet": "#8B6EFF",
    "violet_soft": "#F3EEFF",
    "gold": "#FFC23C",
    "white": "#FFFFFF",
    "eye": "#2D2638",
    "scroll": "#E5D6C8",
    "scroll_hover": "#CDB9A4",
}

PRIORITY_STYLES: dict[str, dict[str, str]] = {
    "P0": {"fg": "#FF5E7E", "bg": "#FFF0F3", "border": "#FFC2CF", "text": "#D63A5C",
           "label_zh": "P0 紧急", "label_en": "P0 Urgent"},
    "P1": {"fg": "#FF9838", "bg": "#FFF4E4", "border": "#FFD3A8", "text": "#B9600F",
           "label_zh": "P1 重要", "label_en": "P1 High"},
    "P2": {"fg": "#2EB897", "bg": "#E8FBF4", "border": "#BDEFDD", "text": "#17775F",
           "label_zh": "P2 常规", "label_en": "P2 Normal"},
    "P3": {"fg": "#4B9EFF", "bg": "#EDF6FF", "border": "#C4DEFF", "text": "#1F6FD1",
           "label_zh": "P3 随缘", "label_en": "P3 Low"},
}

RISK_STYLES: dict[str, dict[str, str]] = {
    "none": {"fg": "#17775F", "bg": "#E8FBF4", "label_zh": "稳妥", "label_en": "On track"},
    "tight": {"fg": "#B9600F", "bg": "#FFF4E4", "label_zh": "时间紧", "label_en": "Tight"},
    "overdue": {"fg": "#D63A5C", "bg": "#FFF0F3", "label_zh": "已逾期", "label_en": "Overdue"},
    "conflict": {"fg": "#D63A5C", "bg": "#FFF0F3", "label_zh": "时间冲突", "label_en": "Conflict"},
}

#: Candy mood palettes. ``start``/``end``/``aura`` are kept for older widgets; ``accent``/``soft``/``icon``
#: drive the 2D sticker companion (mood sticker colour, backdrop tint and corner icon).
MOOD_PALETTES: dict[str, dict[str, str]] = {
    "calm": {"start": "#5ED3B4", "end": "#2EB897", "aura": "#E8FBF4", "accent": "#2EB897", "soft": "#E8FBF4", "icon": "leaf"},
    "focused": {"start": "#7DB8FF", "end": "#4B9EFF", "aura": "#EDF6FF", "accent": "#4B9EFF", "soft": "#EDF6FF", "icon": "focus"},
    "cheering": {"start": "#FFB866", "end": "#FF9838", "aura": "#FFF4E4", "accent": "#FF9838", "soft": "#FFF4E4", "icon": "sparkle"},
    "cozy_tired": {"start": "#A993FF", "end": "#8B6EFF", "aura": "#F3EEFF", "accent": "#8B6EFF", "soft": "#F3EEFF", "icon": "moon"},
    "alert": {"start": "#FF8AA2", "end": "#FF5E7E", "aura": "#FFF0F3", "accent": "#FF5E7E", "soft": "#FFF0F3", "icon": "bolt"},
    "thinking": {"start": "#9DB4FF", "end": "#6C8CFF", "aura": "#EEF1FF", "accent": "#6C8CFF", "soft": "#EEF1FF", "icon": "nodes"},
}

MOOD_LABELS: dict[str, tuple[str, str]] = {
    "calm": ("平静", "Calm"),
    "focused": ("专注", "Focused"),
    "cheering": ("雀跃", "Cheering"),
    "cozy_tired": ("慵懒", "Cozy"),
    "alert": ("警觉", "Alert"),
    "thinking": ("思考中", "Thinking"),
}

#: Badge tones usable via ``make_badge(text, tone)`` / ``set_badge(label, text, tone)``.
BADGE_TONES: dict[str, tuple[str, str]] = {
    "brand": ("#17775F", "#E8FBF4"),
    "mint": ("#17775F", "#E8FBF4"),
    "danger": ("#D63A5C", "#FFF0F3"),
    "coral": ("#D63A5C", "#FFF0F3"),
    "warning": ("#B9600F", "#FFF4E4"),
    "peach": ("#B9600F", "#FFF4E4"),
    "slate": ("#5E5368", "#F5F0F7"),
    "info": ("#1F6FD1", "#EDF6FF"),
    "sky": ("#1F6FD1", "#EDF6FF"),
    "violet": ("#5B3FD6", "#F3EEFF"),
    "lavender": ("#5B3FD6", "#F3EEFF"),
    "lemon": ("#8A6A00", "#FFF8D9"),
    "neutral": ("#6B5F75", "#FFF4E6"),
    "solid": ("#FFFFFF", "#2EB897"),
    "dark": ("#FFFFFF", "#2D2638"),
}

FONT_FAMILIES = ["Nunito", "Quicksand", "M PLUS Rounded 1c", "Segoe UI Variable Text", "Segoe UI",
                 "Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC"]
FONT_STACK = ", ".join(f'"{f}"' for f in FONT_FAMILIES) + ", sans-serif"
MONO_STACK = '"Cascadia Mono", "JetBrains Mono", Consolas, "Microsoft YaHei UI", monospace'


def normalize_ui_mode(mode: str | None) -> str:
    return "companion" if str(mode or "").strip().lower() == "companion" else "standard"

# ---------------------------------------------------------------------------
# Language helpers
# ---------------------------------------------------------------------------
def normalize_lang(lang: str | None) -> str:
    """Return ``"en"`` or ``"zh"`` (default)."""
    return "en" if str(lang or "").lower().startswith("en") else "zh"


def pick(lang: str, zh: str, en: str) -> str:
    return en if normalize_lang(lang) == "en" else zh


# ---------------------------------------------------------------------------
# Vector icon set (drawn on a 24x24 grid)
# ---------------------------------------------------------------------------
ICON_NAMES = (
    "check", "lock", "unlock", "focus", "edit", "trash", "mic", "image", "send", "plus", "close",
    "clock", "calendar", "bolt", "shield", "sparkle", "chevron_down", "chevron_up", "chevron_right",
    "chevron_left", "moon", "battery", "flag", "nodes", "leaf", "text", "wave", "arrow_right",
    "play", "pause", "refresh", "settings", "upload", "eye", "eye_off", "info", "broom",
)


def _stroke(p: QPainter, color: QColor, width: float = 1.8) -> None:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _poly(p: QPainter, pts: list[tuple[float, float]], close: bool = False) -> None:
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    if close:
        path.closeSubpath()
    p.drawPath(path)


def _draw_icon(p: QPainter, name: str, color: QColor) -> None:  # noqa: C901 - flat dispatch table
    _stroke(p, color)
    soft = QColor(color)
    soft.setAlphaF(color.alphaF() * 0.18)
    if name == "check":
        _poly(p, [(5, 12.5), (10, 17), (19, 7.5)])
    elif name in ("lock", "unlock"):
        if name == "lock":
            p.setBrush(soft)
        p.drawRoundedRect(QRectF(5, 11, 14, 10), 2.6, 2.6)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(8, 11))
        path.lineTo(8, 8)
        path.arcTo(QRectF(8, 4, 8, 8), 180, -180)
        if name == "lock":
            path.lineTo(16, 11)
        p.drawPath(path)
        p.drawLine(QPointF(12, 15), QPointF(12, 17))
    elif name == "focus":
        p.drawEllipse(QPointF(12, 12), 8, 8)
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(12, 12), 3, 3)
    elif name == "edit":
        _poly(p, [(4.5, 19.5), (5.5, 15), (15, 5.5), (18.5, 9), (9, 18.5)], close=True)
        p.drawLine(QPointF(13, 7.5), QPointF(16.5, 11))
    elif name == "trash":
        p.drawLine(QPointF(4, 7), QPointF(20, 7))
        _poly(p, [(9, 7), (9.5, 4.5), (14.5, 4.5), (15, 7)])
        _poly(p, [(6, 7), (7, 20), (17, 20), (18, 7)])
        p.drawLine(QPointF(10, 11), QPointF(10, 16))
        p.drawLine(QPointF(14, 11), QPointF(14, 16))
    elif name == "mic":
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        path = QPainterPath()
        path.arcMoveTo(QRectF(5.5, 4, 13, 12.5), 180)
        path.arcTo(QRectF(5.5, 4, 13, 12.5), 180, 180)
        p.drawPath(path)
        p.drawLine(QPointF(12, 16.5), QPointF(12, 20))
        p.drawLine(QPointF(9, 20.5), QPointF(15, 20.5))
    elif name == "image":
        p.drawRoundedRect(QRectF(3.5, 5, 17, 14), 3, 3)
        p.drawEllipse(QPointF(9, 10), 1.6, 1.6)
        _poly(p, [(4.5, 17.5), (10, 12.5), (14, 16), (16.5, 13.5), (20, 17)])
    elif name == "send":
        p.drawLine(QPointF(12, 19), QPointF(12, 5.5))
        _poly(p, [(6.5, 11), (12, 5.5), (17.5, 11)])
    elif name == "plus":
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == "close":
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    elif name == "clock":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        _poly(p, [(12, 7.5), (12, 12), (15, 14)])
    elif name == "calendar":
        p.drawRoundedRect(QRectF(4, 5.5, 16, 14.5), 3, 3)
        p.drawLine(QPointF(4, 10), QPointF(20, 10))
        p.drawLine(QPointF(8.5, 3.5), QPointF(8.5, 7))
        p.drawLine(QPointF(15.5, 3.5), QPointF(15.5, 7))
    elif name == "bolt":
        p.setBrush(soft)
        _poly(p, [(13.5, 3), (5.5, 13.5), (11.5, 13.5), (10.5, 21), (18.5, 10.5), (12.5, 10.5)], close=True)
    elif name == "shield":
        p.setBrush(soft)
        path = QPainterPath(QPointF(12, 3))
        path.lineTo(19, 6)
        path.lineTo(19, 11.5)
        path.cubicTo(19, 16, 15.5, 19.5, 12, 21)
        path.cubicTo(8.5, 19.5, 5, 16, 5, 11.5)
        path.lineTo(5, 6)
        path.closeSubpath()
        p.drawPath(path)
        _poly(p, [(9, 12), (11.2, 14.2), (15.2, 10)])
    elif name == "sparkle":
        p.setBrush(soft)
        path = QPainterPath(QPointF(12, 3))
        path.quadTo(13, 11, 21, 12)
        path.quadTo(13, 13, 12, 21)
        path.quadTo(11, 13, 3, 12)
        path.quadTo(11, 11, 12, 3)
        p.drawPath(path)
    elif name == "chevron_down":
        _poly(p, [(7, 10), (12, 15), (17, 10)])
    elif name == "chevron_up":
        _poly(p, [(7, 14), (12, 9), (17, 14)])
    elif name == "chevron_right":
        _poly(p, [(10, 7), (15, 12), (10, 17)])
    elif name == "chevron_left":
        _poly(p, [(14, 7), (9, 12), (14, 17)])
    elif name == "moon":
        p.setBrush(soft)
        outer = QPainterPath()
        outer.addEllipse(QPointF(12, 12), 8, 8)
        cut = QPainterPath()
        cut.addEllipse(QPointF(16.5, 8.5), 6.5, 6.5)
        p.drawPath(outer.subtracted(cut))
    elif name == "battery":
        p.drawRoundedRect(QRectF(3, 8, 16, 9), 2.5, 2.5)
        p.drawLine(QPointF(21, 11), QPointF(21, 14))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(5.5, 10.5, 4, 4), 1, 1)
    elif name == "flag":
        p.drawLine(QPointF(6, 21), QPointF(6, 4))
        p.setBrush(soft)
        _poly(p, [(6, 4.5), (18, 4.5), (15, 8.5), (18, 12.5), (6, 12.5)], close=True)
    elif name == "nodes":
        p.drawLine(QPointF(7, 7), QPointF(17, 7))
        p.drawLine(QPointF(7, 7), QPointF(12, 17))
        p.drawLine(QPointF(17, 7), QPointF(12, 17))
        p.setBrush(QColor(Qt.GlobalColor.white))
        for c in ((7, 7), (17, 7), (12, 17)):
            p.drawEllipse(QPointF(*c), 2.8, 2.8)
    elif name == "leaf":
        p.setBrush(soft)
        path = QPainterPath(QPointF(5, 19))
        path.cubicTo(4, 10, 10, 4.5, 19.5, 4.5)
        path.cubicTo(19.5, 14, 14, 19.5, 5, 19)
        p.drawPath(path)
        p.drawLine(QPointF(5, 19), QPointF(13, 11))
    elif name == "text":
        p.drawLine(QPointF(5, 6), QPointF(19, 6))
        p.drawLine(QPointF(12, 6), QPointF(12, 19))
    elif name == "wave":
        for x, h in ((5, 4), (9, 10), (13, 14), (17, 8), (21, 3)):
            p.drawLine(QPointF(x - 1, 12 - h / 2), QPointF(x - 1, 12 + h / 2))
    elif name == "arrow_right":
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
        _poly(p, [(13.5, 6.5), (19, 12), (13.5, 17.5)])
    elif name == "play":
        p.setBrush(soft)
        _poly(p, [(8, 5.5), (18.5, 12), (8, 18.5)], close=True)
    elif name == "pause":
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(6.5, 5.5, 3.8, 13), 1.4, 1.4)
        p.drawRoundedRect(QRectF(13.7, 5.5, 3.8, 13), 1.4, 1.4)
    elif name == "refresh":
        path = QPainterPath()
        path.arcMoveTo(QRectF(4.5, 4.5, 15, 15), 40)
        path.arcTo(QRectF(4.5, 4.5, 15, 15), 40, 290)
        p.drawPath(path)
        _poly(p, [(15.2, 4.5), (19.0, 5.8), (17.5, 9.6)])
    elif name == "settings":
        p.drawLine(QPointF(4, 7), QPointF(20, 7))
        p.drawLine(QPointF(4, 12), QPointF(20, 12))
        p.drawLine(QPointF(4, 17), QPointF(20, 17))
        p.setBrush(QColor("#FFFFFF"))
        for cx, cy in ((9, 7), (15, 12), (10.5, 17)):
            p.drawEllipse(QPointF(cx, cy), 2.3, 2.3)
    elif name == "upload":
        p.drawLine(QPointF(12, 15), QPointF(12, 4.5))
        _poly(p, [(7.5, 9), (12, 4.5), (16.5, 9)])
        _poly(p, [(4.5, 14.5), (4.5, 19.5), (19.5, 19.5), (19.5, 14.5)])
    elif name in ("eye", "eye_off"):
        path = QPainterPath(QPointF(3, 12))
        path.quadTo(12, 3, 21, 12)
        path.quadTo(12, 21, 3, 12)
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 12), 2.8, 2.8)
        if name == "eye_off":
            p.drawLine(QPointF(5, 19), QPointF(19, 5))
    elif name == "info":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawLine(QPointF(12, 11), QPointF(12, 16.5))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(12, 7.8), 1.2, 1.2)
    elif name == "broom":
        p.drawLine(QPointF(17.5, 4), QPointF(12, 11))
        p.setBrush(soft)
        _poly(p, [(9.5, 9.5), (14.5, 13.5), (11, 20), (4, 20), (5.5, 13.5)], close=True)
    else:  # fallback dot
        p.drawEllipse(QPointF(12, 12), 3, 3)


_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}


def icon_pixmap(name: str, color: str | QColor = COLORS["muted"], size: int = 18, scale: float = 2.0) -> QPixmap:
    col = QColor(color)
    px = max(1, int(round(size * scale)))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(px / 24.0, px / 24.0)
    _draw_icon(p, name, col)
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def make_icon(name: str, color: str | QColor = COLORS["muted"], size: int = 18) -> QIcon:
    """Crisp vector icon rendered with QPainter at 1x/2x/3x."""
    key = (name, QColor(color).name(QColor.NameFormat.HexArgb), size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    icon = QIcon()
    for scale in (1.0, 2.0, 3.0):
        icon.addPixmap(icon_pixmap(name, color, size, scale))
    _ICON_CACHE[key] = icon
    return icon


# ---------------------------------------------------------------------------
# QSS image assets (generated once on disk so the stylesheet can reference them)
# ---------------------------------------------------------------------------
def _build_qss_assets() -> dict[str, str]:
    specs = {
        "check": ("#FFFFFF", 14, "check"),
        "chevron_down": (COLORS["line"], 12, "chevron_down"),
        "chevron_up": (COLORS["line"], 12, "chevron_up"),
    }
    out: dict[str, str] = {}
    try:
        folder = Path(tempfile.gettempdir()) / "mote_planner_ui_assets_v3_sticker"
        folder.mkdir(parents=True, exist_ok=True)
        for key, (color, size, icon) in specs.items():
            for scale, suffix in ((1, ""), (2, "@2x"), (3, "@3x")):
                target = folder / f"{key}{suffix}.png"
                if target.exists():
                    continue
                px = size * scale
                img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(Qt.GlobalColor.transparent)
                painter = QPainter(img)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.scale(px / 24.0, px / 24.0)
                pen_col = QColor(color)
                _stroke(painter, pen_col, 3.0 if key == "check" else 2.6)
                if icon == "check":
                    _poly(painter, [(5, 12.5), (10, 17), (19, 7.5)])
                else:
                    _draw_icon(painter, icon, pen_col)
                painter.end()
                img.save(str(target))
            out[key] = (folder / f"{key}.png").as_posix()
        # warm cream notebook paper tile with a softly painted dot
        tile = folder / "paper_dots.png"
        if not tile.exists():
            img = QImage(22, 22, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(QColor(COLORS["paper"]))
            painter = QPainter(img)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(COLORS["dot"]))
            painter.drawEllipse(QPointF(11.0, 11.0), 1.3, 1.3)
            painter.end()
            img.save(str(tile))
        out["paper_dots"] = tile.as_posix()
    except Exception:  # pragma: no cover - asset generation is a nicety
        return out
    return out


_ASSETS = _build_qss_assets()


def _img(key: str) -> str:
    path = _ASSETS.get(key)
    return f'image: url("{path}");' if path else ""


def _paper_bg() -> str:
    path = _ASSETS.get("paper_dots")
    if not path:
        return f"background-color: {COLORS['paper']};"
    return (f"background-color: {COLORS['paper']}; background-image: url(\"{path}\");"
            " background-repeat: repeat-xy; background-position: top left;")


def _badge_rules() -> str:
    return "\n".join(
        f'QLabel#Badge[tone="{tone}"] {{ color: {fg}; background: {bg}; }}' for tone, (fg, bg) in BADGE_TONES.items()
    )


# ---------------------------------------------------------------------------
# Application stylesheet — cute 2D anime stationery (ink outlines + hard sticker depth, no glow)
# ---------------------------------------------------------------------------
C = COLORS
INK = C["line"]
APP_QSS: str = f"""
QWidget {{
    color: {C['ink']};
    font-family: {FONT_STACK};
    font-size: 13px;
}}
QMainWindow, QDialog, QWidget#Canvas, QWidget#CanvasRoot {{ {_paper_bg()} }}
QLabel {{ background: transparent; }}
QToolTip {{
    background: {INK}; color: #FFFFFF; border: 2px solid {INK}; border-radius: 8px;
    padding: 5px 9px; font-size: 12px; font-weight: 600;
}}

/* ---------- sticker surfaces ---------- */
QFrame#Card {{ background: {C['surface']}; border: 2px solid {INK}; border-radius: 16px; }}
QFrame#Card[hoverable="true"]:hover {{ background: #FFFEFB; }}
QFrame#Card[state="done"] {{ background: #FFFDF8; border-color: #B9AEC2; }}
QFrame#Card[accent="danger"] {{ border: 2px solid {C['coral']}; }}
QFrame#SoftCard {{ background: {C['soft']}; border: 2px solid #F0DCC6; border-radius: 14px; }}
QFrame#BannerCard {{ background: {C['surface']}; border: 2px solid {INK}; border-radius: 22px; }}
QFrame#ShieldCard {{ background: {C['brand_soft']}; border: 2px solid {C['brand_tint']}; border-radius: 12px; }}
QFrame#DropZone {{ background: {C['surface']}; border: 2px dashed #D9C3AC; border-radius: 16px; }}
QFrame#DropZone[hover="true"] {{ background: {C['brand_soft']}; border: 2px dashed {C['brand']}; }}
QFrame#UserBubble {{
    background: {C['brand_soft']}; border: 2px solid {INK}; border-radius: 18px; border-bottom-right-radius: 6px;
}}
QFrame#AssistantBubble {{
    background: {C['surface']}; border: 2px solid {INK}; border-radius: 18px; border-bottom-left-radius: 6px;
}}
QFrame#SegGroup {{ background: {C['soft']}; border: 2px solid {INK}; border-radius: 12px; }}
QFrame#Divider {{ background: {C['hairline']}; border: none; max-height: 2px; min-height: 2px; }}
QFrame#ModeCard {{ background: {C['surface']}; border: 2px solid {INK}; border-radius: 14px; }}
QFrame#ModeCard[checked="true"] {{ background: {C['brand_soft']}; border: 2px solid {INK}; border-bottom: 4px solid {INK}; }}
QFrame#StickerNote {{ background: {C['lemon_soft']}; border: 2px solid {INK}; border-radius: 12px; }}
QFrame#TaskCard, QWidget#TaskCard {{ background: transparent; border: none; }}
QWidget#ScrollContent, QWidget#Transparent, QFrame#Transparent {{ background: transparent; border: none; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget#ScrollContent {{ background: transparent; }}

/* ---------- typography ---------- */
QLabel#Display {{ font-size: 25px; font-weight: 800; color: {C['ink']}; }}
QLabel#H1 {{ font-size: 20px; font-weight: 800; color: {C['ink']}; }}
QLabel#H2 {{ font-size: 15px; font-weight: 800; color: {C['ink']}; }}
QLabel#H3 {{ font-size: 13px; font-weight: 700; color: {C['ink']}; }}
QLabel#Body {{ font-size: 13px; color: {C['ink']}; }}
QLabel#Muted {{ font-size: 13px; color: {C['muted']}; }}
QLabel#Subtle {{ font-size: 12px; color: {C['subtle']}; }}
QLabel#Caption {{ font-size: 11px; font-weight: 800; color: {C['muted']}; letter-spacing: 0.5px; }}
QLabel#Whisper {{ font-size: 13px; font-weight: 600; color: {C['ink']}; }}
QLabel#Mono {{ font-family: {MONO_STACK}; font-size: 11px; color: {C['muted']}; }}
QLabel#StatValue {{ font-size: 18px; font-weight: 800; color: {C['ink']}; }}
QLabel#StatLabel {{ font-size: 11px; font-weight: 600; color: {C['subtle']}; }}
QLabel#ErrorText {{ font-size: 12px; font-weight: 700; color: {C['coral_text']}; }}
QLabel#TimerPill {{
    background: {INK}; color: #FFFFFF; border-radius: 10px; padding: 3px 12px;
    font-family: {MONO_STACK}; font-size: 13px; font-weight: 700;
}}
QLabel#TimerPill[tone="warn"] {{ background: {C['peach']}; color: {INK}; }}
QLabel#TodaySticker {{
    background: {C['coral']}; color: #FFFFFF; border: 2px solid {INK}; border-radius: 9px;
    padding: 1px 8px; font-size: 11px; font-weight: 800;
}}

/* ---------- badges & chips ---------- */
QLabel#Badge {{ border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 700; }}
{_badge_rules()}
QLabel#Badge[tone="solid"], QLabel#Badge[tone="dark"] {{ border: 1.5px solid {INK}; }}
QLabel#MetaChip {{
    color: {C['muted']}; background: {C['canvas']}; border: 1px solid {C['depth']};
    border-radius: 10px; padding: 2px 8px; font-size: 11px; font-weight: 600;
}}

/* ---------- tactile 2D sticker buttons ---------- */
QPushButton {{ outline: none; }}
QPushButton#PrimaryButton {{
    background: {C['brand']}; color: #FFFFFF; border: 2px solid {INK}; border-bottom: 4px solid {INK};
    border-radius: 12px; padding: 6px 16px; font-weight: 800;
}}
QPushButton#PrimaryButton:hover {{ background: {C['brand_hover']}; }}
QPushButton#PrimaryButton:pressed {{ border-bottom: 2px solid {INK}; margin-top: 2px; }}
QPushButton#PrimaryButton:disabled {{ background: {C['brand_disabled']}; color: #F4FBF8; border-color: #9C93A6; }}

QPushButton#SecondaryButton {{
    background: {C['surface']}; color: {C['ink']}; border: 2px solid {INK}; border-bottom: 4px solid {INK};
    border-radius: 12px; padding: 6px 14px; font-weight: 700;
}}
QPushButton#SecondaryButton:hover {{ background: {C['soft']}; }}
QPushButton#SecondaryButton:pressed {{ border-bottom: 2px solid {INK}; margin-top: 2px; }}
QPushButton#SecondaryButton:checked {{ background: {C['brand_soft']}; color: {C['brand_text']}; }}
QPushButton#SecondaryButton:disabled {{ color: {C['subtle']}; background: {C['canvas']}; border-color: #C9BFD0; }}

QPushButton#GhostButton {{
    background: transparent; color: {C['muted']}; border: 2px solid transparent; border-radius: 10px;
    padding: 5px 10px; font-weight: 700;
}}
QPushButton#GhostButton:hover {{ background: {C['soft']}; color: {C['ink']}; border-color: #F0DCC6; }}
QPushButton#GhostButton:pressed {{ background: {C['cream_deep']}; }}
QPushButton#GhostButton:disabled {{ color: #C4BACB; }}

QPushButton#ChipButton {{
    background: {C['surface']}; color: {C['ink']}; border: 2px solid {INK};
    border-radius: 14px; padding: 4px 12px; font-size: 12px; font-weight: 700;
}}
QPushButton#ChipButton:hover {{ background: {C['soft']}; }}
QPushButton#ChipButton:pressed {{ background: {C['cream_deep']}; }}
QPushButton#ChipButton:checked {{ background: {C['brand_soft']}; color: {C['brand_text']}; border-bottom: 3px solid {INK}; }}
QPushButton#ChipButton:disabled {{ color: #C4BACB; background: {C['canvas']}; border-color: #C9BFD0; }}
QPushButton#ChipButton[tone="danger"]:checked {{ background: {C['coral_soft']}; color: {C['coral_text']}; }}
QPushButton#ChipButton[tone="warning"]:checked {{ background: {C['peach_soft']}; color: {C['peach_text']}; }}
QPushButton#ChipButton[tone="slate"]:checked {{ background: {C['sky_soft']}; color: {C['sky_text']}; }}
QPushButton#ChipButton[tone="sky"]:checked {{ background: {C['sky_soft']}; color: {C['sky_text']}; }}
QPushButton#ChipButton[tone="lavender"]:checked {{ background: {C['lavender_soft']}; color: {C['lavender_text']}; }}

QPushButton#DangerButton {{
    background: {C['coral_soft']}; color: {C['coral_text']}; border: 2px solid {INK}; border-bottom: 4px solid {INK};
    border-radius: 12px; padding: 6px 16px; font-weight: 800;
}}
QPushButton#DangerButton:hover {{ background: {C['coral']}; color: #FFFFFF; }}
QPushButton#DangerButton:pressed {{ border-bottom: 2px solid {INK}; margin-top: 2px; }}

QPushButton#SegTab {{
    background: transparent; color: {C['muted']}; border: 2px solid transparent; border-radius: 9px;
    padding: 4px 12px; font-weight: 700; font-size: 12px;
}}
QPushButton#SegTab:hover {{ color: {C['ink']}; background: #FFFDF8; }}
QPushButton#SegTab:checked {{ background: {C['surface']}; color: {C['ink']}; border: 2px solid {INK}; }}

QPushButton#IconButton {{ background: transparent; border: 2px solid transparent; border-radius: 9px; padding: 4px; }}
QPushButton#IconButton:hover {{ background: {C['soft']}; border-color: #F0DCC6; }}
QPushButton#IconButton:pressed {{ background: {C['cream_deep']}; }}
QPushButton#IconButton:checked {{ background: {C['brand_soft']}; border-color: {C['brand_tint']}; }}
QPushButton#IconButton[tone="danger"]:hover {{ background: {C['coral_soft']}; border-color: #FFC2CF; }}

QPushButton#CheckCircle {{
    background: {C['surface']}; border: 2px solid {INK}; border-radius: 11px;
    min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px; padding: 0px;
}}
QPushButton#CheckCircle:hover {{ background: {C['brand_soft']}; }}
QPushButton#CheckCircle:checked {{ background: {C['brand']}; }}

QPushButton#SendButton {{
    background: {C['brand']}; border: 2px solid {INK}; border-bottom: 4px solid {INK}; border-radius: 19px;
    min-width: 34px; max-width: 34px; min-height: 32px; max-height: 32px; padding: 0;
}}
QPushButton#SendButton:hover {{ background: {C['brand_hover']}; }}
QPushButton#SendButton:pressed {{ border-bottom: 2px solid {INK}; }}
QPushButton#SendButton:disabled {{ background: {C['brand_disabled']}; border-color: #9C93A6; }}

QPushButton#LinkButton {{ background: transparent; border: none; color: {C['brand_text']}; font-weight: 800; padding: 2px 4px; }}
QPushButton#LinkButton:hover {{ color: {C['brand_pressed']}; text-decoration: underline; }}

/* inline sticker pills at the back of task cards */
QPushButton#PillAction {{
    border: 2px solid {INK}; border-bottom: 3px solid {INK}; border-radius: 11px;
    padding: 2px 9px; font-size: 11px; font-weight: 800; color: {C['ink']}; background: #FFFFFF;
}}
QPushButton#PillAction:pressed {{ border-bottom: 2px solid {INK}; margin-top: 1px; }}
QPushButton#PillAction[tone="mint"] {{ background: {C['mint_soft']}; color: {C['brand_text']}; }}
QPushButton#PillAction[tone="mint"]:hover {{ background: {C['brand_tint']}; }}
QPushButton#PillAction[tone="peach"] {{ background: {C['peach_soft']}; color: {C['peach_text']}; }}
QPushButton#PillAction[tone="peach"]:hover {{ background: #FFE2C2; }}
QPushButton#PillAction[tone="sky"] {{ background: {C['sky_soft']}; color: {C['sky_text']}; }}
QPushButton#PillAction[tone="sky"]:hover {{ background: #D6E9FF; }}

/* SUPER prominent mid-flight block buttons */
QPushButton#BigSignalButton {{
    border: 2px solid {INK}; border-bottom: 5px solid {INK}; border-radius: 14px;
    padding: 6px 14px; font-size: 16px; font-weight: 900; color: #FFFFFF; text-align: left;
}}
QPushButton#BigSignalButton:pressed {{ border-bottom: 2px solid {INK}; margin-top: 3px; }}
QPushButton#BigSignalButton:disabled {{ background: #D8CFDD; color: #FFFFFF; border-color: #9C93A6; }}
QPushButton#BigSignalButton[tone="late"] {{ background: {C['late']}; }}
QPushButton#BigSignalButton[tone="late"]:hover {{ background: {C['late_hover']}; }}
QPushButton#BigSignalButton[tone="tired"] {{ background: {C['lavender']}; }}
QPushButton#BigSignalButton[tone="tired"]:hover {{ background: {C['lavender_hover']}; }}
QPushButton#BigSignalButton[tone="tired"]:checked {{ background: {C['lavender_hover']}; border-color: {INK}; }}
QPushButton#BigSignalButton[tone="urgent"] {{ background: {C['coral']}; }}
QPushButton#BigSignalButton[tone="urgent"]:hover {{ background: {C['coral_hover']}; }}
QPushButton#BigSignalMore {{
    border: 2px solid {INK}; border-bottom: 5px solid {INK}; border-radius: 14px; padding: 0px;
    background: {C['late']}; color: #FFFFFF; font-size: 13px; font-weight: 900;
}}
QPushButton#BigSignalMore:hover {{ background: {C['late_hover']}; }}
QPushButton#BigSignalMore:pressed {{ border-bottom: 2px solid {INK}; margin-top: 3px; }}

QPushButton#WeekNavButton {{
    background: {C['surface']}; color: {C['ink']}; border: 2px solid {INK}; border-bottom: 3px solid {INK};
    border-radius: 10px; padding: 2px 8px; font-weight: 800; font-size: 12px;
}}
QPushButton#WeekNavButton:hover {{ background: {C['lemon_soft']}; }}
QPushButton#WeekNavButton:pressed {{ border-bottom: 2px solid {INK}; margin-top: 1px; }}

/* ---------- inputs ---------- */
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDateTimeEdit {{
    background: {C['surface']}; border: 2px solid {INK}; border-radius: 10px;
    padding: 5px 9px; color: {C['ink']};
    selection-background-color: {C['brand_tint']}; selection-color: {C['ink']};
}}
QPlainTextEdit, QTextEdit {{ padding: 7px 9px; }}
QLineEdit, QComboBox, QSpinBox, QDateTimeEdit {{ min-height: 20px; }}
QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover, QSpinBox:hover, QDateTimeEdit:hover {{ background: #FFFEFB; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDateTimeEdit:focus {{
    border: 2px solid {C['brand']}; background: #FFFFFF;
}}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDateTimeEdit:disabled {{
    background: {C['canvas']}; color: {C['subtle']}; border-color: #C9BFD0;
}}
QLineEdit[error="true"] {{ border: 2px solid {C['coral']}; background: {C['coral_soft']}; }}
QPlainTextEdit#Composer {{ background: transparent; border: none; padding: 8px 4px; font-size: 14px; }}
QComboBox {{ padding-right: 30px; }}
QComboBox::drop-down, QDateTimeEdit::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right; width: 28px; border: none;
}}
QComboBox::down-arrow, QDateTimeEdit::down-arrow {{ {_img('chevron_down')} width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {C['surface']}; border: 2px solid {INK}; border-radius: 10px; padding: 4px;
    selection-background-color: {C['brand_soft']}; selection-color: {C['ink']}; outline: 0;
}}
QSpinBox {{ padding-right: 26px; }}
QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 22px; border: none; background: transparent; }}
QSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: 9px; margin-top: 2px; margin-right: 2px; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 9px; margin-bottom: 2px; margin-right: 2px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {C['soft']}; }}
QSpinBox::up-arrow {{ {_img('chevron_up')} width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ {_img('chevron_down')} width: 10px; height: 10px; }}

QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; font-weight: 600; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 6px; border: 2px solid {INK}; background: {C['surface']}; }}
QCheckBox::indicator:hover {{ background: {C['brand_soft']}; }}
QCheckBox::indicator:checked {{ background: {C['brand']}; {_img('check')} }}
QCheckBox::indicator:disabled {{ background: {C['canvas']}; border-color: #C9BFD0; }}

QCalendarWidget QWidget {{ alternate-background-color: {C['soft']}; }}
QCalendarWidget QToolButton {{ color: {C['ink']}; background: transparent; border-radius: 8px; padding: 4px 8px; font-weight: 800; }}
QCalendarWidget QToolButton:hover {{ background: {C['soft']}; }}
QCalendarWidget QAbstractItemView {{ selection-background-color: {C['brand']}; selection-color: #FFFFFF; }}

/* ---------- tabs ---------- */
QTabWidget::pane {{ border: none; top: 0px; background: transparent; }}
QTabWidget::tab-bar {{ left: 0px; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: transparent; color: {C['muted']}; padding: 6px 14px; margin: 0 6px 10px 0;
    border: 2px solid transparent; border-radius: 11px; font-weight: 800;
}}
QTabBar::tab:hover:!selected {{ background: {C['soft']}; color: {C['ink']}; }}
QTabBar::tab:selected {{ background: {C['surface']}; color: {C['ink']}; border: 2px solid {INK}; border-bottom: 4px solid {INK}; }}

/* ---------- menus ---------- */
QMenu {{ background: {C['surface']}; border: 2px solid {INK}; border-radius: 12px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px 7px 12px; border-radius: 8px; color: {C['ink']}; font-weight: 600; }}
QMenu::item:selected {{ background: {C['lemon_soft']}; color: {C['ink']}; }}
QMenu::item:disabled {{ color: {C['subtle']}; }}
QMenu::separator {{ height: 2px; background: {C['hairline']}; margin: 4px 6px; }}

/* ---------- scrollbars ---------- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px 4px 2px; }}
QScrollBar::handle:vertical {{ background: {C['scroll']}; border-radius: 3px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: {C['scroll_hover']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px 2px 4px; }}
QScrollBar::handle:horizontal {{ background: {C['scroll']}; border-radius: 3px; min-width: 36px; }}
QScrollBar::handle:horizontal:hover {{ background: {C['scroll_hover']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; background: transparent; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMessageBox {{ background: {C['surface']}; }}
QMessageBox QLabel {{ color: {C['ink']}; font-weight: 600; }}
"""
del C, INK

def apply_theme(app: QApplication) -> None:
    """Convenience: install the stylesheet + a matching rounded base font on the app."""
    app.setStyle("Fusion")
    font = QFont(FONT_FAMILIES[0])
    font.setFamilies(FONT_FAMILIES)
    font.setPixelSize(13)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    app.setStyleSheet(APP_QSS)


def ensure_styled(widget: QWidget) -> None:
    """Apply APP_QSS locally when the application itself has no stylesheet (e.g. isolated tests)."""
    app = QApplication.instance()
    if app is not None and not app.styleSheet():
        widget.setStyleSheet(APP_QSS)


def apply_shadow(widget: QWidget, blur: int = 24, y_offset: int = 6, alpha: int = 18) -> None:
    """2D sticker depth: a crisp, *un-blurred* warm offset under the ink outline (never a soft glow)."""
    del blur, alpha
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(0)
    effect.setOffset(0, max(2, min(4, int(round(y_offset / 2.0)) or 3)))
    effect.setColor(QColor(COLORS["depth"]))
    widget.setGraphicsEffect(effect)

def repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def set_prop(widget: QWidget, name: str, value) -> None:
    """Set a dynamic property used by QSS selectors and refresh the style."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        repolish(widget)


def make_badge(text: str = "", tone: str = "neutral", parent: QWidget | None = None) -> QLabel:
    label = QLabel(text, parent)
    label.setObjectName("Badge")
    label.setProperty("tone", tone if tone in BADGE_TONES else "neutral")
    label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return label


def set_badge(label: QLabel, text: str, tone: str | None = None) -> None:
    label.setText(text)
    if tone is not None:
        set_prop(label, "tone", tone if tone in BADGE_TONES else "neutral")


def make_pill(text: str, fg: str, bg: str, parent: QWidget | None = None, bold: bool = True) -> QLabel:
    """Arbitrary-colour pill (used for priorities / moods / providers)."""
    label = QLabel(text, parent)
    style_pill(label, fg, bg, bold)
    label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return label


def style_pill(label: QLabel, fg: str, bg: str, bold: bool = True, border: str | None = None) -> None:
    border_css = f"border: 1px solid {border};" if border else "border: none;"
    label.setStyleSheet(
        f"QLabel {{ color: {fg}; background: {bg}; {border_css} border-radius: 9px;"
        f" padding: 2px 8px; font-size: 11px; font-weight: {'600' if bold else '500'}; }}"
    )


def make_label(text: str = "", object_name: str = "Body", wrap: bool = False, parent: QWidget | None = None) -> QLabel:
    label = QLabel(text, parent)
    label.setObjectName(object_name)
    if wrap:
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    return label


def make_button(text: str = "", kind: str = "SecondaryButton", icon: str | None = None,
                icon_color: str | None = None, icon_size: int = 16, parent: QWidget | None = None) -> QPushButton:
    btn = QPushButton(text, parent)
    btn.setObjectName(kind)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon:
        default = {"PrimaryButton": "#FFFFFF", "DangerButton": COLORS["danger"], "SendButton": "#FFFFFF"}.get(kind, COLORS["muted"])
        btn.setIcon(make_icon(icon, icon_color or default, icon_size))
        btn.setIconSize(QSize(icon_size, icon_size))
    return btn


def make_icon_button(icon: str, tooltip: str = "", color: str | None = None, size: int = 16,
                     parent: QWidget | None = None) -> QPushButton:
    btn = QPushButton(parent)
    btn.setObjectName("IconButton")
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setIcon(make_icon(icon, color or COLORS["muted"], size))
    btn.setIconSize(QSize(size, size))
    btn.setFixedSize(size + 14, size + 14)
    btn.setToolTip(tooltip)
    return btn


def make_divider(parent: QWidget | None = None) -> QFrame:
    line = QFrame(parent)
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    return line


def clear_layout(layout: QLayout) -> None:
    """Remove and delete every item (widgets + nested layouts) in ``layout``."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def blend(c1: str | QColor, c2: str | QColor, t: float) -> QColor:
    a, b = QColor(c1), QColor(c2)
    t = max(0.0, min(1.0, t))
    return QColor.fromRgbF(
        a.redF() + (b.redF() - a.redF()) * t,
        a.greenF() + (b.greenF() - a.greenF()) * t,
        a.blueF() + (b.blueF() - a.blueF()) * t,
        a.alphaF() + (b.alphaF() - a.alphaF()) * t,
    )


# ---------------------------------------------------------------------------
# Date / duration formatting (bilingual)
# ---------------------------------------------------------------------------
_WEEK_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_WEEK_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def local_tz():
    return datetime.now().astimezone().tzinfo


def now_local() -> datetime:
    return datetime.now().astimezone()


def parse_iso(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=local_tz())
    return dt.astimezone(local_tz())


def to_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=local_tz())
    return dt.isoformat(timespec="seconds")


def format_clock(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def day_label(dt: datetime, lang: str, now: datetime | None = None) -> str:
    now = now or now_local()
    delta = (dt.date() - now.date()).days
    if delta == 0:
        return pick(lang, "今天", "Today")
    if delta == 1:
        return pick(lang, "明天", "Tomorrow")
    if delta == -1:
        return pick(lang, "昨天", "Yesterday")
    if 1 < delta < 7:
        return pick(lang, _WEEK_ZH[dt.weekday()], _WEEK_EN[dt.weekday()])
    return pick(lang, f"{dt.month}月{dt.day}日", f"{_WEEK_EN[dt.weekday()]} {dt.month}/{dt.day}")


def format_datetime(value, lang: str) -> str:
    dt = parse_iso(value)
    if dt is None:
        return pick(lang, "未设置", "Not set")
    return f"{day_label(dt, lang)} {format_clock(dt)}"


def format_minutes(minutes, lang: str) -> str:
    try:
        m = int(minutes or 0)
    except (TypeError, ValueError):
        m = 0
    if m < 60:
        return pick(lang, f"{m} 分钟", f"{m}m")
    h, rem = divmod(m, 60)
    if rem == 0:
        return pick(lang, f"{h} 小时", f"{h}h")
    return pick(lang, f"{h} 小时 {rem} 分", f"{h}h {rem}m")


def _span(seconds: float, lang: str) -> str:
    seconds = abs(seconds)
    minutes = int(seconds // 60)
    if minutes < 60:
        return pick(lang, f"{max(minutes, 1)} 分钟", f"{max(minutes, 1)}m")
    hours = minutes // 60
    if hours < 48:
        return pick(lang, f"{hours} 小时", f"{hours}h")
    days, h = divmod(hours, 24)
    return pick(lang, f"{days} 天" + (f" {h} 小时" if h else ""), f"{days}d" + (f" {h}h" if h else ""))


def format_countdown(deadline, lang: str, now: datetime | None = None) -> tuple[str, str]:
    """Return ``(text, urgency)`` where urgency ∈ none | overdue | urgent | soon | normal."""
    dt = parse_iso(deadline)
    if dt is None:
        return pick(lang, "无截止", "No deadline"), "none"
    now = now or now_local()
    secs = (dt - now).total_seconds()
    if secs < 0:
        return pick(lang, f"已逾期 {_span(secs, lang)}", f"Overdue {_span(secs, lang)}"), "overdue"
    if secs < 24 * 3600:
        return pick(lang, f"{_span(secs, lang)}后截止", f"Due in {_span(secs, lang)}"), "urgent"
    if secs < 72 * 3600:
        return pick(lang, f"{_span(secs, lang)}后截止", f"Due in {_span(secs, lang)}"), "soon"
    return pick(lang, f"{day_label(dt, lang)} {format_clock(dt)} 截止", f"Due {day_label(dt, lang)} {format_clock(dt)}"), "normal"


def format_window(start, end, lang: str) -> str:
    s, e = parse_iso(start), parse_iso(end)
    if s is None:
        return pick(lang, "未排期", "Unscheduled")
    if e is None:
        return f"{day_label(s, lang)} {format_clock(s)}"
    return f"{day_label(s, lang)} {format_clock(s)}–{format_clock(e)}"


def preset_deadline(key: str) -> datetime:
    """Quick deadline presets shared by dialogs: today | tonight | tomorrow | plus3 | in2h | week."""
    now = now_local().replace(second=0, microsecond=0)
    if key == "in2h":
        return now + timedelta(hours=2)
    if key in ("today", "tonight"):
        target = now.replace(hour=23, minute=59) if key == "today" else now.replace(hour=21, minute=0)
        return target if target > now else now + timedelta(hours=1)
    if key == "tomorrow":
        return (now + timedelta(days=1)).replace(hour=23, minute=59)
    if key == "plus3":
        return (now + timedelta(days=3)).replace(hour=23, minute=59)
    if key == "week":
        return (now + timedelta(days=7)).replace(hour=23, minute=59)
    return now + timedelta(days=1)


# ---------------------------------------------------------------------------
# Small shared widgets
# ---------------------------------------------------------------------------
class ElidedLabel(QLabel):
    """Single-line label that elides with an ellipsis instead of forcing its width."""

    def __init__(self, text: str = "", object_name: str = "Muted", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName(object_name)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(24)
        self.set_full_text(text)

    def set_full_text(self, text: str) -> None:
        self._full = " ".join(str(text or "").split())
        self.setToolTip(self._full if len(self._full) > 40 else "")
        self._refresh()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self) -> None:
        width = max(10, self.width() - 2)
        super().setText(self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, width))


class FlowLayout(QLayout):
    """Wrapping layout for chips/pills so nothing clips at narrow widths."""

    def __init__(self, parent: QWidget | None = None, h_spacing: int = 6, v_spacing: int = 6):
        super().__init__(parent)
        self._items: list = []
        self._h = h_spacing
        self._v = v_spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def addWidget(self, widget: QWidget) -> None:  # noqa: N802
        self.addChildWidget(widget)
        self.addItem(QWidgetItem(widget))
        self.invalidate()

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            if item.widget() is not None and not item.widget().isVisible() and item.widget().isHidden():
                continue
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        effective = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = effective.x(), effective.y(), 0
        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h
            if next_x - self._h > effective.right() + 1 and line_h > 0:
                x = effective.x()
                y += line_h + self._v
                next_x = x + hint.width() + self._h
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


class ToggleSwitch(QAbstractButton):
    """Chunky 2D sticker pill switch (checkable) with an ink outline."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._animate)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(46, 28)

    def _on_anim(self, value) -> None:
        self._pos = float(value)
        self.update()

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def set_checked_silent(self, checked: bool) -> None:
        self.blockSignals(True)
        QAbstractButton.setChecked(self, checked)
        self.blockSignals(False)
        self._pos = 1.0 if checked else 0.0
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = 42.0, 22.0
        ox = (self.width() - w) / 2
        oy = (self.height() - h) / 2 - 1
        pos = max(0.0, min(1.0, self._pos))
        ink = QColor(COLORS["line"])
        if not self.isEnabled():
            ink.setAlphaF(0.4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        p.drawRoundedRect(QRectF(ox, oy + 2.5, w, h), h / 2, h / 2)  # hard sticker depth
        track = blend(COLORS["hairline"], COLORS["brand"], pos)
        p.setBrush(track)
        p.setPen(QPen(ink, 2))
        p.drawRoundedRect(QRectF(ox, oy, w, h), h / 2, h / 2)
        knob = h - 8
        knob_x = ox + 4 + self._pos * (w - knob - 8)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(knob_x, oy + 4, knob, knob))


class BusyIndicator(QWidget):
    """Slim indeterminate candy progress line (pure QPainter, animates only while running)."""

    def __init__(self, parent: QWidget | None = None, height: int = 3):
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._running = False
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)

    def is_running(self) -> bool:
        return self._running

    def set_running(self, running: bool) -> None:
        self._running = bool(running)
        if self._running:
            self._clock.restart()
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def start(self) -> None:
        self.set_running(True)

    def stop(self) -> None:
        self.set_running(False)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802
        if self._running:
            self._timer.start()
        super().showEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        if not self._running:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(COLORS["brand_soft"]))
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        t = (self._clock.elapsed() / 1000.0) % 1.4 / 1.4
        eased = 0.5 - 0.5 * math.cos(math.pi * t)
        seg = w * 0.32
        x = -seg + (w + seg) * eased
        grad = QLinearGradient(x, 0, x + seg, 0)
        c0 = QColor(COLORS["brand"])
        c0.setAlpha(0)
        grad.setColorAt(0.0, c0)
        grad.setColorAt(0.5, QColor(COLORS["brand"]))
        grad.setColorAt(1.0, c0)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(QRectF(x, 0, seg, h), h / 2, h / 2)


class TypingDots(QWidget):
    """Three softly bouncing dots ("Mote is thinking…")."""

    def __init__(self, color: str = COLORS["brand"], parent: QWidget | None = None):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(34, 14)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)

    def showEvent(self, event) -> None:  # noqa: N802
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        t = self._clock.elapsed() / 1000.0
        for i in range(3):
            phase = (t * 2.2 - i * 0.18) % 1.0
            lift = max(0.0, math.sin(phase * math.pi * 2)) * 3.5
            c = QColor(self._color)
            c.setAlphaF(0.45 + 0.55 * (lift / 3.5))
            p.setBrush(c)
            p.drawEllipse(QPointF(6 + i * 11, 9 - lift), 3.2, 3.2)


def scroll_to_bottom_later(scroll_area) -> None:
    def _go():
        bar = scroll_area.verticalScrollBar()
        bar.setValue(bar.maximum())

    QTimer.singleShot(0, scroll_area, _go)
    QTimer.singleShot(60, scroll_area, _go)


def device_pixel_ratio() -> float:
    screen = QGuiApplication.primaryScreen()
    return float(screen.devicePixelRatio()) if screen else 1.0


# ---------------------------------------------------------------------------
# 2D stationery painting helpers (shared by custom-painted widgets)
# ---------------------------------------------------------------------------
def asset_root() -> Path:
    """Bundled ``assets`` folder — PyInstaller-safe (``sys._MEIPASS``)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "assets"


def avatars_dir() -> Path:
    return asset_root() / "avatars"


def paint_dot_grid(p: QPainter, rect: QRectF, spacing: float = 22.0, color: str | QColor | None = None,
                   radius: float = 1.25) -> None:
    """Softly painted notebook dot grid inside ``rect``."""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color or COLORS["dot"]))
    x0 = rect.left() + spacing / 2
    y = rect.top() + spacing / 2
    while y < rect.bottom():
        x = x0
        while x < rect.right():
            p.drawEllipse(QPointF(x, y), radius, radius)
            x += spacing
        y += spacing
    p.restore()


def paint_sticker(p: QPainter, rect: QRectF, radius: float = 16.0, fill: str | QColor = "#FFFFFF",
                  border: str | QColor | None = None, border_width: float = 2.0, depth: float = 3.0,
                  depth_color: str | QColor | None = None) -> QPainterPath:
    """Hard-edged 2D sticker: flat offset depth + filled body with crisp ink outline.

    ``rect`` is the full area including depth; the body occupies ``rect`` minus ``depth`` at the bottom.
    Returns the body path (useful for clipping inner decorations).
    """
    half = border_width / 2.0
    body = QRectF(rect.left() + half, rect.top() + half, rect.width() - border_width,
                  rect.height() - border_width - depth)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if depth > 0:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(depth_color or COLORS["depth"]))
        p.drawRoundedRect(body.translated(0, depth), radius, radius)
    path = QPainterPath()
    path.addRoundedRect(body, radius, radius)
    p.setBrush(QColor(fill) if not isinstance(fill, QBrush) else fill)
    p.setPen(QPen(QColor(border or COLORS["line"]), border_width) if border_width > 0 else Qt.PenStyle.NoPen)
    p.drawPath(path)
    p.restore()
    return path


def heart_path(cx: float, cy: float, size: float) -> QPainterPath:
    """Chubby 2D heart centred on (cx, cy); ``size`` ≈ half-width."""
    s = size
    path = QPainterPath(QPointF(cx, cy + s * 0.95))
    path.cubicTo(QPointF(cx - s * 1.25, cy + s * 0.15), QPointF(cx - s * 1.05, cy - s * 0.95), QPointF(cx, cy - s * 0.38))
    path.cubicTo(QPointF(cx + s * 1.05, cy - s * 0.95), QPointF(cx + s * 1.25, cy + s * 0.15), QPointF(cx, cy + s * 0.95))
    path.closeSubpath()
    return path


def sparkle_path(cx: float, cy: float, size: float, pinch: float = 0.2) -> QPainterPath:
    """Four-point anime sparkle (✦)."""
    k = size * pinch
    path = QPainterPath(QPointF(cx, cy - size))
    path.quadTo(QPointF(cx + k, cy - k), QPointF(cx + size, cy))
    path.quadTo(QPointF(cx + k, cy + k), QPointF(cx, cy + size))
    path.quadTo(QPointF(cx - k, cy + k), QPointF(cx - size, cy))
    path.quadTo(QPointF(cx - k, cy - k), QPointF(cx, cy - size))
    path.closeSubpath()
    return path


class PaperCanvas(QWidget):
    """Plain container that paints warm cream notebook paper with a subtle dot grid."""

    def __init__(self, parent: QWidget | None = None, spacing: float = 22.0, fill: str | None = None):
        super().__init__(parent)
        self._spacing = spacing
        self._fill = fill or COLORS["paper"]
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(self._fill))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_dot_grid(p, QRectF(self.rect()), self._spacing)


__all__ = [
    "COLORS", "PRIORITY_STYLES", "RISK_STYLES", "MOOD_PALETTES", "MOOD_LABELS", "BADGE_TONES", "APP_QSS",
    "FONT_STACK", "FONT_FAMILIES", "MONO_STACK", "ICON_NAMES",
    "apply_shadow", "apply_theme", "ensure_styled", "repolish", "set_prop", "normalize_lang", "pick",
    "normalize_ui_mode",
    "make_icon", "icon_pixmap", "make_badge", "set_badge", "make_pill", "style_pill", "make_label",
    "make_button", "make_icon_button", "make_divider", "clear_layout", "blend",
    "parse_iso", "to_iso", "now_local", "local_tz", "format_clock", "format_datetime", "format_minutes",
    "format_countdown", "format_window", "day_label", "preset_deadline",
    "ElidedLabel", "FlowLayout", "ToggleSwitch", "BusyIndicator", "TypingDots", "scroll_to_bottom_later",
    "asset_root", "avatars_dir", "paint_dot_grid", "paint_sticker", "heart_path", "sparkle_path", "PaperCanvas",
]
