"""Pure PySide6 60fps interaction animations: hover lift, click squish-bounce, sparkles & slide switches.

Zero WebView / WebEngine. Safe against deleted widgets and nested layouts.
"""

from __future__ import annotations

import math
import random

from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QStackedWidget,
    QWidget,
)

from .theme import COLORS, heart_path, sparkle_path, reduced_motion


# ---------------------------------------------------------------------------
# 1. Hover and press elevation
# ---------------------------------------------------------------------------
class HoverPressMotion(QObject):
    """Soft hover elevation for native form controls.

    Never alters layout geometry so sibling widgets never jitter.
    """

    def __init__(
        self,
        target: QWidget,
        *,
        rest_y: float = 2.0,
        hover_y: float = 5.5,
        press_y: float = 0.0,
        shadow_color: str | None = None,
        blur_hover: float = 0.0,
    ) -> None:
        super().__init__(target)
        self._target = target
        self._rest = 0.
        self._hover = min(2.0, hover_y * .45)
        self._press = press_y
        self._blur_hover = blur_hover or 9.
        self._hovered = False
        self._pressed = False

        self._effect = QGraphicsDropShadowEffect(target)
        self._effect.setBlurRadius(0.0)
        self._effect.setOffset(0., 0.)
        self._effect.setColor(QColor(0, 0, 0, 26))
        self._effect.setEnabled(False)
        target.setGraphicsEffect(self._effect)

        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._apply_val)
        target.installEventFilter(self)

    def _apply_val(self, val: float) -> None:
        try:
            y = float(val)
            self._effect.setEnabled(y > 0.01)
            self._effect.setOffset(0.0, max(0.0, y))
            if self._blur_hover > 0:
                ratio = max(0.0, min(1.0, (y - self._rest) / max(0.5, self._hover - self._rest)))
                self._effect.setBlurRadius(self._blur_hover * ratio)
        except RuntimeError:
            pass

    def _animate_to(self, end: float, duration_ms: int, curve: QEasingCurve.Type) -> None:
        try:
            cur = float(self._effect.yOffset())
        except RuntimeError:
            return
        self._anim.stop()
        self._anim.setDuration(duration_ms)
        self._anim.setEasingCurve(curve)
        self._anim.setStartValue(cur)
        self._anim.setEndValue(float(end))
        self._anim.start()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if obj is self._target and self._target.isEnabled() and not reduced_motion():
            et = event.type()
            if et == QEvent.Type.Enter:
                self._hovered = True
                if not self._pressed:
                    self._animate_to(self._hover, 135, QEasingCurve.Type.OutCubic)
            elif et == QEvent.Type.Leave:
                self._hovered = False
                self._pressed = False
                self._animate_to(self._rest, 165, QEasingCurve.Type.OutCubic)
            elif et == QEvent.Type.MouseButtonPress:
                self._pressed = True
                self._animate_to(self._press, 55, QEasingCurve.Type.OutQuad)
            elif et == QEvent.Type.MouseButtonRelease:
                self._pressed = False
                dest = self._hover if self._hovered else self._rest
                self._animate_to(dest, 210, QEasingCurve.Type.OutBack)
        return super().eventFilter(obj, event)


def install_motion(
    widget: QWidget,
    *,
    rest_y: float = 2.0,
    hover_y: float = 5.5,
    press_y: float = 0.0,
    shadow_color: str | None = None,
    blur_hover: float = 0.0,
) -> HoverPressMotion:
    """Attach smooth hover-lift & click-squish animation to any button or clickable card."""
    existing = widget.findChild(HoverPressMotion)
    if existing is not None:
        return existing
    return HoverPressMotion(
        widget,
        rest_y=rest_y,
        hover_y=hover_y,
        press_y=press_y,
        shadow_color=shadow_color,
        blur_hover=blur_hover,
    )


# ---------------------------------------------------------------------------
# 2. Global Click-Through 2D Particle Overlay (User-Selectable Styles in Settings)
# ---------------------------------------------------------------------------
CLICK_EFFECT_CATALOG: list[dict] = [
    {"id": "sparkle", "zh": "玻璃微光", "en": "Glint"},
    {"id": "hearts", "zh": "元气爱心", "en": "Cute Hearts"},
    {"id": "petals", "zh": "樱花花瓣", "en": "Sakura Petals"},
    {"id": "bubbles", "zh": "蓝鲸泡泡", "en": "Whale Bubbles"},
    {"id": "confetti", "zh": "手账彩纸", "en": "Pastel Confetti"},
    {"id": "none", "zh": "关闭特效", "en": "Off"},
]
CLICK_INTENSITY_CATALOG: list[dict] = [
    {"id": "low", "zh": "轻", "en": "Low"},
    {"id": "medium", "zh": "中", "en": "Medium"},
    {"id": "high", "zh": "强", "en": "High"},
]
_VALID_CLICK_EFFECTS = {item["id"] for item in CLICK_EFFECT_CATALOG}
_VALID_INTENSITIES = {item["id"] for item in CLICK_INTENSITY_CATALOG}
_ACTIVE_CLICK_EFFECT: str = "sparkle"
_ACTIVE_CLICK_INTENSITY: str = "medium"


def active_click_effect() -> str:
    return _ACTIVE_CLICK_EFFECT


def set_active_click_effect(effect_id: str | None) -> None:
    global _ACTIVE_CLICK_EFFECT
    eid = str(effect_id or "sparkle").strip().lower()
    _ACTIVE_CLICK_EFFECT = eid if eid in _VALID_CLICK_EFFECTS else "sparkle"


def active_click_intensity() -> str:
    return _ACTIVE_CLICK_INTENSITY


def set_active_click_intensity(intensity: str | None) -> None:
    global _ACTIVE_CLICK_INTENSITY
    iv = str(intensity or "medium").strip().lower()
    _ACTIVE_CLICK_INTENSITY = iv if iv in _VALID_INTENSITIES else "medium"


class ClickSparkleOverlay(QWidget):
    """Transparent click-through overlay painting selectable 2D anime click particles."""

    _PALETTES = {
        "sparkle": ("#A7B6C5", "#C9D7E9", "#FFFFFF"),
        "hearts": ("#FF5E7E", "#FF85A1", "#FFB3C6", "#FF7A59", "#FFD166"),
        "petals": ("#FFB7C5", "#FF9EB5", "#FFD6E0", "#FFC4D6", "#FFF0F5"),
        "bubbles": ("#4B9EFF", "#7CC4FF", "#A8DCFF", "#6ED8C0", "#C9F0FF"),
        "confetti": ("#FF5E7E", "#FFD84D", "#2EB897", "#4B9EFF", "#8B6EFF", "#FF9838"),
    }

    def __init__(
        self,
        host_window: QWidget,
        effect_override: str | None = None,
        intensity_override: str | None = None,
    ) -> None:
        super().__init__(host_window)
        self._host = host_window
        self._effect_override = effect_override
        self._intensity_override = intensity_override
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setGeometry(host_window.rect())
        self.raise_()

        self._rng = random.Random()
        self._clock = QElapsedTimer()
        self._clock.start()
        self._bursts: list[dict] = []

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

        # One application filter observes clicks on nested widgets and host resizes.
        QApplication.instance().installEventFilter(self)

    def effect_style(self) -> str:
        return self._effect_override if self._effect_override is not None else _ACTIVE_CLICK_EFFECT

    def set_effect_style(self, style: str | None) -> None:
        self._effect_override = style

    def intensity_level(self) -> str:
        return self._intensity_override if self._intensity_override is not None else _ACTIVE_CLICK_INTENSITY

    def set_intensity_level(self, level: str | None) -> None:
        self._intensity_override = level

    def spawn_at(self, local_pos: QPoint, style: str | None = None, intensity: str | None = None) -> None:
        kind = style or self.effect_style()
        if kind == "none" or reduced_motion():
            return
        if kind not in self._PALETTES:
            kind = "sparkle"
        lvl = intensity or self.intensity_level()
        if lvl not in _VALID_INTENSITIES:
            lvl = "medium"
        pal = self._PALETTES[kind]
        t0 = self._clock.elapsed() / 1000.0
        color = self._rng.choice(pal)
        base_cnt = {"sparkle": 5, "hearts": 6, "petals": 6, "bubbles": 7, "confetti": 8}.get(kind, 5)
        if lvl == "low":
            count = 3
            dist_lo, dist_hi = 13.0, 22.0
            sz_lo, sz_hi = 3.2, 4.8
            ring_max, alpha_mul = 15.0, 0.58
        elif lvl == "high":
            count = min(14, base_cnt * 2)
            dist_lo, dist_hi = 22.0, 48.0
            sz_lo, sz_hi = 4.6, 7.8
            ring_max, alpha_mul = 32.0, 0.95
        else:
            count = base_cnt
            dist_lo, dist_hi = 18.0, 34.0
            sz_lo, sz_hi = 4.0, 6.6
            ring_max, alpha_mul = 22.0, 0.78

        if kind == "sparkle":
            # The existing default preference now gives a small local glint.
            count = {"low": 1, "medium": 2, "high": 3}[lvl]
            ring_max, alpha_mul = ring_max * .55, alpha_mul * .34
            dist_lo, dist_hi = 6., ring_max + 3.
            sz_lo, sz_hi = 1.6, 3.
            color = "#8994A8"
        particles = []
        base_ang = self._rng.uniform(0, math.tau)
        for i in range(count):
            ang = base_ang + i * (math.tau / count) + self._rng.uniform(-0.28, 0.28)
            particles.append(
                {
                    "ang": ang,
                    "dist": self._rng.uniform(dist_lo, dist_hi),
                    "size": self._rng.uniform(sz_lo, sz_hi),
                    "color": self._rng.choice(pal),
                    "spin": self._rng.uniform(-180.0, 180.0),
                    "rot0": self._rng.uniform(0.0, 360.0),
                    "drift_y": -10.0 if kind in ("hearts", "bubbles") else (14.0 if kind == "petals" else 0.0),
                }
            )
        self._bursts.append(
            {
                "kind": kind,
                "lvl": lvl,
                "x": float(local_pos.x()),
                "y": float(local_pos.y()),
                "t0": t0,
                "life": .23 if kind == "sparkle" else {"low": .3, "medium": .38, "high": .46}[lvl],
                "ring_max": ring_max,
                "alpha_mul": alpha_mul,
                "color": color,
                "particles": particles,
            }
        )
        self.setGeometry(self._host.rect())
        self.raise_()
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def _tick(self) -> None:
        now = self._clock.elapsed() / 1000.0
        self._bursts = [b for b in self._bursts if (now - b["t0"]) < b["life"]]
        if not self._bursts:
            self._timer.stop()
        self.update()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        et = event.type()
        if obj is self._host and et == QEvent.Type.Resize:
            self.setGeometry(self._host.rect())
            self.raise_()
        elif et == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            if obj.window() is self._host and self._host.isVisible():
                try:
                    gpos = event.globalPosition().toPoint()
                    lpos = self._host.mapFromGlobal(gpos)
                    if self._host.rect().contains(lpos):
                        self.spawn_at(lpos)
                except Exception:
                    pass
        # This observer never consumes events. Forwarding transient layout wrappers
        # back through the PySide QObject API during reconstruction can raise TypeError.
        return False

    def paintEvent(self, _event) -> None:  # noqa: N802
        if not self._bursts:
            return
        now = self._clock.elapsed() / 1000.0
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = QColor(COLORS["line"])
        for b in self._bursts:
            kind = b["kind"]
            u = max(0.0, min(1.0, (now - b["t0"]) / b["life"]))
            eased = 1.0 - (1.0 - u) ** 3
            alpha = max(0.0, 1.0 - u)

            # Expanding 2D comic ring (+ second echo ring on 'high' intensity!)
            ring_r = 4.0 + eased * b.get("ring_max", 22.0)
            c = QColor(b["color"])
            c.setAlphaF(alpha * b.get("alpha_mul", 0.78))
            p.setPen(QPen(c, max(1.2, 2.6 * (1.0 - u))))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(b["x"], b["y"]), ring_r, ring_r)
            if b.get("lvl") == "high" and kind != "sparkle":
                c2 = QColor(b["color"])
                c2.setAlphaF(alpha * 0.45)
                p.setPen(QPen(c2, 1.5))
                p.drawEllipse(QPointF(b["x"], b["y"]), ring_r * 0.62, ring_r * 0.62)

            for pt in b["particles"]:
                sx = b["x"] + math.cos(pt["ang"]) * pt["dist"] * eased
                sy = b["y"] + math.sin(pt["ang"]) * pt["dist"] * eased + pt["drift_y"] * (u * u)
                sz = pt["size"] * (1.0 - 0.45 * u)
                p.save()
                p.setOpacity(alpha)
                p.translate(sx, sy)
                if kind == "sparkle":
                    p.setPen(QPen(QColor(255, 255, 255, 220), .65))
                    p.setBrush(QColor(pt["color"]))
                    p.drawPath(sparkle_path(0.0, 0.0, sz, 0.24))
                elif kind == "hearts":
                    p.rotate(pt["spin"] * 0.12 * u)
                    p.setPen(QPen(ink, 0.9))
                    p.setBrush(QColor(pt["color"]))
                    p.drawPath(heart_path(0.0, 0.0, sz * 1.15))
                elif kind == "petals":
                    p.rotate(pt["rot0"] + pt["spin"] * u)
                    p.setPen(QPen(QColor("#D96B8A"), 0.9))
                    p.setBrush(QColor(pt["color"]))
                    p.drawEllipse(QRectF(-sz * 1.1, -sz * 0.55, sz * 2.2, sz * 1.1))
                elif kind == "bubbles":
                    bc = QColor(pt["color"])
                    bc.setAlphaF(0.45)
                    p.setPen(QPen(QColor("#2E78C9"), 1.1))
                    p.setBrush(bc)
                    p.drawEllipse(QPointF(0.0, 0.0), sz, sz)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(255, 255, 255, 220))
                    p.drawEllipse(QPointF(-sz * 0.32, -sz * 0.32), sz * 0.26, sz * 0.26)
                elif kind == "confetti":
                    p.rotate(pt["rot0"] + pt["spin"] * u)
                    p.setPen(QPen(ink, 0.8))
                    p.setBrush(QColor(pt["color"]))
                    p.drawRoundedRect(QRectF(-sz * 0.9, -sz * 0.5, sz * 1.8, sz), 1.5, 1.5)
                p.restore()
        p.end()


# ---------------------------------------------------------------------------
# 3. Smooth Slide + Cross-Fade Overlay (Day Switch, Timetable Flip, Page Switch)
# ---------------------------------------------------------------------------
class _SlideOverlay(QWidget):
    def __init__(
        self,
        parent: QWidget,
        old_pm: QPixmap,
        new_pm: QPixmap,
        dx: int,
        dy: int,
        duration_ms: int = 230,
    ) -> None:
        super().__init__(parent)
        self._old = old_pm
        self._new = new_pm
        self._dx = float(dx)
        self._dy = float(dy)
        self._progress = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(duration_ms)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_step)
        self._anim.finished.connect(self._finish)
        self._anim.start()

    def _on_step(self, val: float) -> None:
        self._progress = float(val)
        self.update()

    def _finish(self) -> None:
        self.hide()
        self.deleteLater()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        u = self._progress
        r = QRectF(self.rect())
        # Hide the live layer for the brief crossfade. Otherwise moving ink
        # is superimposed on the stationary labels underneath.
        p.fillRect(r, Qt.GlobalColor.white)

        # Outgoing slides slightly out & fades
        p.setOpacity(max(0.0, 1.0 - u))
        p.drawPixmap(r.translated(-self._dx * 0.45 * u, -self._dy * 0.45 * u), self._old, QRectF(self._old.rect()))

        # Incoming slides into place & fades in
        p.setOpacity(min(1.0, u))
        p.drawPixmap(r.translated(self._dx * (1.0 - u), self._dy * (1.0 - u)), self._new, QRectF(self._new.rect()))
        p.end()


def play_slide_transition(
    widget: QWidget,
    before_pm: QPixmap,
    *,
    direction: str = "up",
    duration_ms: int = 220,
) -> None:
    """Cross-fade + slide ``widget`` from ``before_pm`` into its current painted state."""
    if reduced_motion() or not widget.isVisible() or widget.width() < 20 or widget.height() < 20 or before_pm.isNull():
        return
    # Remove any in-flight overlay on this widget
    for child in widget.findChildren(_SlideOverlay):
        child.hide()
        child.deleteLater()

    after_pm = widget.grab()
    offsets = {
        "left": (42, 0),
        "right": (-42, 0),
        "up": (0, 24),
        "down": (0, -24),
        "fade": (0, 8),
    }
    dx, dy = offsets.get(direction, (0, 20))
    _SlideOverlay(widget, before_pm, after_pm, dx, dy, duration_ms=duration_ms)


class AnimatedStackedWidget(QStackedWidget):
    """QStackedWidget with crisp directional slide + fade page transitions."""

    def setCurrentIndexAnimated(self, index: int, duration_ms: int = 240) -> None:  # noqa: N802
        cur = self.currentIndex()
        if index == cur or index < 0 or index >= self.count():
            self.setCurrentIndex(index)
            return
        if reduced_motion() or not self.isVisible() or self.width() < 40:
            self.setCurrentIndex(index)
            return
        before_pm = self.grab()
        self.setCurrentIndex(index)
        direction = "left" if index > cur else "right"
        play_slide_transition(self, before_pm, direction=direction, duration_ms=duration_ms)


__all__ = [
    "CLICK_EFFECT_CATALOG",
    "CLICK_INTENSITY_CATALOG",
    "active_click_effect",
    "set_active_click_effect",
    "active_click_intensity",
    "set_active_click_intensity",
    "HoverPressMotion",
    "install_motion",
    "ClickSparkleOverlay",
    "play_slide_transition",
    "AnimatedStackedWidget",
]
