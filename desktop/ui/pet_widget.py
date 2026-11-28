"""Mote — the ambient companion orb, rendered at ~60fps with pure QPainter.

Features: organic wobbling blob body with multi-stop radial gradient and specular highlight,
breathing aura, hover bob, natural (sometimes double) blinks, cursor-tracking eyes, damped
spring squash-and-stretch bounce with sparkle particles, and six mood-specific animations.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from .theme import COLORS, MOOD_PALETTES, blend

_TAU = math.tau

# breath period (s), breath amplitude, bob period (s), bob amplitude (×r), wobble amount
_MOOD_MOTION: dict[str, tuple[float, float, float, float, float]] = {
    "calm": (4.2, 0.032, 3.6, 0.060, 0.013),
    "focused": (3.4, 0.018, 4.4, 0.030, 0.008),
    "cheering": (1.5, 0.040, 1.05, 0.095, 0.019),
    "cozy_tired": (5.8, 0.036, 5.2, 0.040, 0.011),
    "alert": (1.1, 0.026, 0.9, 0.040, 0.012),
    "thinking": (2.8, 0.026, 3.0, 0.050, 0.016),
}

_SIZE_MAP = {"compact": 78, "hero": 118, "mini": 34}
_RADIUS_RATIO = {"compact": 0.28, "hero": 0.29, "mini": 0.34}
_JUMP_DURATION = 0.48


def _with_alpha(color: QColor, alpha: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


def _star_path(cx: float, cy: float, size: float) -> QPainterPath:
    path = QPainterPath(QPointF(cx, cy - size))
    k = size * 0.22
    path.quadTo(cx + k, cy - k, cx + size, cy)
    path.quadTo(cx + k, cy + k, cx, cy + size)
    path.quadTo(cx - k, cy + k, cx - size, cy)
    path.quadTo(cx - k, cy - k, cx, cy - size)
    return path


class MotePetWidget(QWidget):
    """Animated companion pet. Click to pat (emits ``clicked`` and bounces)."""

    clicked = Signal()

    def __init__(self, size_mode: str = "compact", parent: QWidget | None = None):
        super().__init__(parent)
        self._size_mode = size_mode if size_mode in _SIZE_MAP else "compact"
        side = _SIZE_MAP[self._size_mode]
        self.setFixedSize(side, side)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self._r = side * _RADIUS_RATIO[self._size_mode]
        self._rng = random.Random()

        self._mood = "calm"
        pal = MOOD_PALETTES["calm"]
        self._from = (QColor(pal["start"]), QColor(pal["end"]), QColor(pal["aura"]))
        self._to = self._from
        self._mood_t = 1.0
        self._mood_since = 0.0

        self._clock = QElapsedTimer()
        self._clock.start()
        self._last = 0.0
        self._now = 0.0
        self._breath_phase = 0.0
        self._bob_phase = 0.0

        self._next_blink = self._rng.uniform(1.0, 3.0)
        self._blink_start = -1.0
        self._blink_dur = 0.16
        self._double_pending = False

        self._look = QPointF(0.0, 0.0)
        self._hover = 0.0
        self._hover_target = 0.0
        self._pressed = False

        self._sq = 0.0
        self._sq_v = 0.0
        self._jump_t = -1.0
        self._particles: list[dict] = []
        self._zs: list[dict] = []
        self._next_z = 0.0
        self._motes: list[dict] = [self._new_mote(initial=True) for _ in range(3)]

        self._animated = True
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ API
    def sizeHint(self) -> QSize:  # noqa: N802
        side = _SIZE_MAP[self._size_mode]
        return QSize(side, side)

    def size_mode(self) -> str:
        return self._size_mode

    def mood(self) -> str:
        return self._mood

    def set_mood(self, mood: str) -> None:
        mood = mood if mood in MOOD_PALETTES else "calm"
        if mood == self._mood:
            return
        self._from = self._current_colors()
        pal = MOOD_PALETTES[mood]
        self._to = (QColor(pal["start"]), QColor(pal["end"]), QColor(pal["aura"]))
        self._mood_t = 0.0
        self._mood = mood
        self._mood_since = self._now
        self._sq_v -= 1.4  # small "pop" stretch to sell the change
        if mood == "cheering":
            self._burst(6, upward=True)
        if mood == "cozy_tired":
            self._next_z = self._now + 0.3
        self.update()

    def trigger_bounce(self) -> None:
        """Celebratory spring squash-and-stretch hop with sparkle particles."""
        self._sq = 0.16
        self._sq_v = -2.0
        self._jump_t = 0.0
        self._burst(12 if self._size_mode != "mini" else 6, upward=True)
        self._blink_start = -1.0
        self.update()

    def set_animated(self, animated: bool) -> None:
        """Pause/resume the 60fps loop (e.g. for battery saver)."""
        self._animated = bool(animated)
        if self._animated and self.isVisible():
            self._start_timer()
        else:
            self._timer.stop()

    # -------------------------------------------------------------- events
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._animated:
            self._start_timer()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover_target = 1.0
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_target = 0.0
        self._pressed = False
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self._sq = max(self._sq, 0.09)
            self._sq_v = 0.0
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            if self.rect().contains(event.position().toPoint()):
                self.trigger_bounce()
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # ----------------------------------------------------------- animation
    def _start_timer(self) -> None:
        self._last = self._clock.elapsed() / 1000.0
        if not self._timer.isActive():
            self._timer.start()

    def _current_colors(self) -> tuple[QColor, QColor, QColor]:
        t = self._mood_t
        t = t * t * (3 - 2 * t)
        return tuple(blend(a, b, t) for a, b in zip(self._from, self._to))  # type: ignore[return-value]

    def _new_mote(self, initial: bool = False) -> dict:
        r = self._r
        return {
            "x": self._rng.uniform(-r * 1.1, r * 1.1),
            "y": self._rng.uniform(-r * 0.6, r * 1.0) if initial else r * self._rng.uniform(0.6, 1.0),
            "vy": -r * self._rng.uniform(0.10, 0.22),
            "life": self._rng.uniform(2.5, 4.5),
            "age": self._rng.uniform(0, 2.0) if initial else 0.0,
            "size": r * self._rng.uniform(0.035, 0.06),
        }

    def _burst(self, count: int, upward: bool = True) -> None:
        r = self._r
        start, end, aura = self._current_colors()
        palette = [QColor(COLORS["gold"]), QColor("#FFFFFF"), start.lighter(130), aura]
        for _ in range(count):
            ang = self._rng.uniform(-math.pi * 0.92, -math.pi * 0.08) if upward else self._rng.uniform(0, _TAU)
            speed = r * self._rng.uniform(2.6, 4.6)
            self._particles.append({
                "x": math.cos(ang) * r * 0.7,
                "y": math.sin(ang) * r * 0.7,
                "vx": math.cos(ang) * speed,
                "vy": math.sin(ang) * speed,
                "life": self._rng.uniform(0.6, 1.0),
                "age": 0.0,
                "size": r * self._rng.uniform(0.07, 0.12),
                "star": self._rng.random() < 0.55,
                "color": self._rng.choice(palette),
                "spin": self._rng.uniform(-6, 6),
            })

    def _tick(self) -> None:
        now = self._clock.elapsed() / 1000.0
        dt = max(0.0, min(0.05, now - self._last))
        self._last = now
        self._now = now
        r = self._r
        breath_p, _ba, bob_p, _bo, _w = _MOOD_MOTION[self._mood]
        self._breath_phase = (self._breath_phase + dt * _TAU / breath_p) % _TAU
        self._bob_phase = (self._bob_phase + dt * _TAU / bob_p) % _TAU
        self._mood_t = min(1.0, self._mood_t + dt / 0.45)

        # blinking (cozy blinks slower, cheering keeps happy eyes)
        if self._blink_start < 0 and now >= self._next_blink:
            self._blink_start = now
            self._blink_dur = 0.30 if self._mood == "cozy_tired" else 0.15
        if self._blink_start >= 0 and now - self._blink_start > self._blink_dur:
            self._blink_start = -1.0
            if self._double_pending:
                self._double_pending = False
                self._next_blink = now + self._rng.uniform(2.2, 5.5)
            elif self._rng.random() < 0.22:
                self._double_pending = True
                self._next_blink = now + 0.10
            else:
                lo, hi = (1.8, 3.6) if self._mood == "cozy_tired" else (2.4, 5.8)
                self._next_blink = now + self._rng.uniform(lo, hi)

        # cursor tracking — eyes follow the global cursor, easing back when far
        target = QPointF(0.0, 0.0)
        try:
            local = self.mapFromGlobal(QCursor.pos())
            dx = local.x() - self.width() / 2
            dy = local.y() - self.height() / 2
            dist = math.hypot(dx, dy)
            if dist > 0.5:
                reach = min(1.0, dist / (self.width() * 2.0))
                reach = reach * (2 - reach)
                if dist > 1400:
                    reach *= max(0.0, 1 - (dist - 1400) / 600)
                max_off = r * 0.14
                target = QPointF(dx / dist * max_off * reach, dy / dist * max_off * reach * 0.8)
        except RuntimeError:
            pass
        if self._mood == "thinking":
            drift = r * 0.10
            target = QPointF(target.x() * 0.3 + drift * math.cos(now * 0.7), target.y() * 0.3 - drift * 0.9)
        elif self._mood == "cozy_tired":
            target = QPointF(target.x() * 0.45, target.y() * 0.45 + r * 0.03)
        elif self._mood == "focused":
            target = QPointF(target.x() * 0.6, target.y() * 0.6)
        k = min(1.0, dt * 9.0)
        self._look = QPointF(self._look.x() + (target.x() - self._look.x()) * k,
                             self._look.y() + (target.y() - self._look.y()) * k)
        self._hover += (self._hover_target - self._hover) * min(1.0, dt * 8.0)

        # damped spring for squash & stretch
        stiffness, damping = 320.0, 12.0
        accel = -stiffness * self._sq - damping * self._sq_v
        self._sq_v += accel * dt
        self._sq += self._sq_v * dt
        if self._jump_t >= 0:
            self._jump_t += dt
            if self._jump_t >= _JUMP_DURATION:
                self._jump_t = -1.0
                self._sq_v += 2.4  # landing squash

        # particles
        alive = []
        for pt in self._particles:
            pt["age"] += dt
            if pt["age"] >= pt["life"]:
                continue
            pt["vy"] += r * 7.5 * dt
            pt["vx"] *= 1 - 1.6 * dt
            pt["x"] += pt["vx"] * dt
            pt["y"] += pt["vy"] * dt
            alive.append(pt)
        self._particles = alive

        # floating z's for cozy_tired
        if self._mood == "cozy_tired" and self._size_mode != "mini" and now >= self._next_z:
            self._zs.append({"age": 0.0, "life": 2.4, "sway": self._rng.uniform(0, _TAU)})
            self._next_z = now + 1.15
        zs = []
        for z in self._zs:
            z["age"] += dt
            if z["age"] < z["life"]:
                zs.append(z)
        self._zs = zs

        # drifting dust motes (calm)
        for i, m in enumerate(self._motes):
            m["age"] += dt
            m["y"] += m["vy"] * dt
            if m["age"] >= m["life"]:
                self._motes[i] = self._new_mote()

        self.update()

    # ------------------------------------------------------------- painting
    def _blob_path(self, r: float, wobble: float) -> QPainterPath:
        t = self._now
        n = 12
        pts = []
        for i in range(n):
            th = _TAU * i / n
            rad = r * (1 + wobble * math.sin(3 * th + t * 1.15) + wobble * 0.6 * math.sin(2 * th - t * 0.83 + 1.3))
            x = math.cos(th) * rad
            y = math.sin(th) * rad
            if y > 0:  # slightly wider, flatter base — a grounded mochi silhouette
                x *= 1 + 0.045 * math.sin(th)
                y *= 0.96
            pts.append(QPointF(x, y))
        path = QPainterPath(pts[0])
        for i in range(n):
            p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
            c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6, p1.y() + (p2.y() - p0.y()) / 6)
            c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6, p2.y() - (p3.y() - p1.y()) / 6)
            path.cubicTo(c1, c2, p2)
        path.closeSubpath()
        return path

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(Qt.PenStyle.NoPen)

        r = self._r
        mini = self._size_mode == "mini"
        start, end, aura = self._current_colors()
        _bp, breath_amp, _bobp, bob_amp, wobble = _MOOD_MOTION[self._mood]
        breath = math.sin(self._breath_phase)
        bscale = 1 + breath_amp * breath + self._hover * 0.035
        bob = bob_amp * r * math.sin(self._bob_phase + 0.6)
        jump = 0.0
        if self._jump_t >= 0:
            u = self._jump_t / _JUMP_DURATION
            jump = -math.sin(math.pi * u) * r * 0.42
        tremble = 0.0
        if self._mood == "alert" and (self._now - self._mood_since) < 0.7:
            tremble = math.sin(self._now * 46) * r * 0.035 * (1 - (self._now - self._mood_since) / 0.7)

        cx = self.width() / 2 + tremble
        base_cy = self.height() / 2 + r * 0.08
        cy = base_cy + bob + jump
        lift = max(0.0, min(1.0, (base_cy - cy) / (r * 0.45)))
        t = self._now

        # ---- ambient aura halo (serene breathing glow)
        glow = 0.55 + (0.30 if self._mood == "calm" else 0.16) * breath + self._hover * 0.15
        aura_r = r * (1.55 + 0.05 * breath)
        grad = QRadialGradient(QPointF(cx, cy), aura_r)
        grad.setColorAt(0.0, _with_alpha(aura, 0.95 * glow))
        grad.setColorAt(0.55, _with_alpha(aura, 0.55 * glow))
        grad.setColorAt(1.0, _with_alpha(aura, 0.0))
        p.setBrush(grad)
        p.drawEllipse(QPointF(cx, cy), aura_r, aura_r)

        # ---- mood back layers
        if self._mood == "alert":
            for k in range(2):
                u = ((t / 1.25) + k * 0.5) % 1.0
                rad = r * (1.04 + 0.55 * u)
                pen = QPen(_with_alpha(end, 0.75 * (1 - u) ** 1.5), max(1.0, r * 0.06 * (1 - u) + 0.8))
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, cy), rad, rad)
            p.setPen(Qt.PenStyle.NoPen)
        if self._mood == "thinking":
            self._paint_orbit(p, cx, cy, r, start, end, front=False)
        if self._mood == "calm" and not mini:
            for m in self._motes:
                fade = math.sin(math.pi * min(1.0, m["age"] / m["life"]))
                p.setBrush(_with_alpha(QColor("#FFFFFF"), 0.85 * fade))
                p.drawEllipse(QPointF(cx + m["x"], cy + m["y"]), m["size"], m["size"])
                p.setBrush(_with_alpha(end, 0.35 * fade))
                p.drawEllipse(QPointF(cx + m["x"], cy + m["y"]), m["size"] * 0.55, m["size"] * 0.55)

        # ---- ground contact shadow
        sh_w = r * 1.45 * (1 - 0.35 * lift) * bscale
        sh_h = r * 0.22 * (1 - 0.3 * lift)
        sh = QRadialGradient(QPointF(cx, base_cy + r * 1.04), sh_w / 2)
        sh.setColorAt(0.0, QColor(21, 32, 29, int(42 * (1 - 0.55 * lift))))
        sh.setColorAt(1.0, QColor(21, 32, 29, 0))
        p.setBrush(sh)
        p.drawEllipse(QPointF(cx, base_cy + r * 1.04), sh_w / 2, sh_h / 2)

        # ---- body (squash anchored at the base)
        sq = max(-0.22, min(0.22, self._sq))
        sx = bscale * (1 + sq * 0.85)
        sy = bscale * (1 - sq)
        p.save()
        p.translate(cx, cy + r)
        p.scale(sx, sy)
        p.translate(0, -r)

        body = self._blob_path(r, wobble)
        body_grad = QRadialGradient(QPointF(0, 0), r * 1.3, QPointF(-r * 0.38, -r * 0.48))
        body_grad.setColorAt(0.0, start.lighter(138))
        body_grad.setColorAt(0.32, start)
        body_grad.setColorAt(0.82, end)
        body_grad.setColorAt(1.0, end.darker(118))
        p.setBrush(body_grad)
        p.drawPath(body)

        p.save()
        p.setClipPath(body)
        # subsurface bounce light from the aura at the bottom
        sub = QRadialGradient(QPointF(r * 0.18, r * 0.95), r * 0.75)
        sub.setColorAt(0.0, _with_alpha(aura, 0.55))
        sub.setColorAt(1.0, _with_alpha(aura, 0.0))
        p.setBrush(sub)
        p.drawEllipse(QPointF(r * 0.18, r * 0.95), r * 0.75, r * 0.75)
        # soft rim on the right edge
        rim = QRadialGradient(QPointF(r * 0.95, -r * 0.1), r * 0.55)
        rim.setColorAt(0.0, QColor(255, 255, 255, 46))
        rim.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(rim)
        p.drawEllipse(QPointF(r * 0.95, -r * 0.1), r * 0.55, r * 0.55)
        p.restore()

        # specular highlight (top-left)
        p.save()
        p.translate(-r * 0.36, -r * 0.46)
        p.rotate(-32)
        spec = QRadialGradient(QPointF(0, 0), r * 0.36)
        spec.setColorAt(0.0, QColor(255, 255, 255, 205))
        spec.setColorAt(0.55, QColor(255, 255, 255, 70))
        spec.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(spec)
        p.drawEllipse(QPointF(0, 0), r * 0.36, r * 0.24)
        p.restore()
        p.setBrush(QColor(255, 255, 255, 225))
        p.drawEllipse(QPointF(-r * 0.52, -r * 0.40), r * 0.065, r * 0.065)

        self._paint_face(p, r, start, end, mini)
        p.restore()

        # ---- mood front layers
        if self._mood == "focused":
            ring_r = r * 1.30 * bscale
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(_with_alpha(end, 0.28), max(1.0, r * 0.05)))
            p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)
            arc = QPen(_with_alpha(end, 0.85), max(1.2, r * 0.07))
            arc.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(arc)
            rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2, ring_r * 2)
            angle = int((-(t * 0.30) % 1.0) * 360 * 16)
            p.drawArc(rect, angle, 64 * 16)
            p.drawArc(rect, angle + 180 * 16, 26 * 16)
            p.setPen(Qt.PenStyle.NoPen)
        if self._mood == "thinking":
            self._paint_orbit(p, cx, cy, r, start, end, front=True)
        if self._mood == "cheering":
            for i in range(5):
                ang = t * 0.9 + i * _TAU / 5
                rad = r * (1.30 + 0.06 * math.sin(t * 3 + i))
                twinkle = 0.5 + 0.5 * math.sin(t * 5.2 + i * 1.7)
                size = r * (0.08 + 0.09 * twinkle)
                x = cx + math.cos(ang) * rad
                y = cy + math.sin(ang) * rad * 0.92
                p.setBrush(_with_alpha(QColor(COLORS["gold"]), 0.35 + 0.55 * twinkle))
                p.drawPath(_star_path(x, y, size * 1.25))
                p.setBrush(_with_alpha(QColor("#FFFFFF"), 0.6 + 0.4 * twinkle))
                p.drawPath(_star_path(x, y, size * 0.55))
        if self._mood == "cozy_tired" and self._zs:
            font = QFont(self.font())
            font.setBold(True)
            for z in self._zs:
                u = z["age"] / z["life"]
                font.setPixelSize(max(6, int(r * (0.30 + 0.24 * u))))
                p.setFont(font)
                alpha = math.sin(math.pi * min(1.0, u * 1.1)) * 0.9
                x = cx + r * (0.62 + 0.45 * u) + math.sin(z["sway"] + u * 5) * r * 0.10
                y = cy - r * (0.70 + 0.85 * u)
                p.setPen(_with_alpha(end.darker(110), alpha))
                p.drawText(QPointF(x, y), "z")
            p.setPen(Qt.PenStyle.NoPen)

        # ---- bounce particles
        for pt in self._particles:
            u = pt["age"] / pt["life"]
            alpha = (1 - u) ** 1.2
            x, y = cx + pt["x"], cy + pt["y"]
            size = pt["size"] * (1 - 0.4 * u)
            p.setBrush(_with_alpha(pt["color"], alpha))
            if pt["star"]:
                p.save()
                p.translate(x, y)
                p.rotate(pt["spin"] * pt["age"] * 57.3)
                p.drawPath(_star_path(0, 0, size * 1.5))
                p.restore()
            else:
                p.drawEllipse(QPointF(x, y), size * 0.7, size * 0.7)
        p.end()

    def _paint_orbit(self, p: QPainter, cx: float, cy: float, r: float, start: QColor, end: QColor, front: bool) -> None:
        t = self._now
        rx, ry = r * 1.36, r * 0.40
        tilt = math.radians(-16)
        for i in range(3):
            a = t * 1.7 + i * _TAU / 3
            depth = math.sin(a)
            if (depth >= 0) != front:
                continue
            ox, oy = math.cos(a) * rx, math.sin(a) * ry
            x = cx + ox * math.cos(tilt) - oy * math.sin(tilt)
            y = cy - r * 0.1 + ox * math.sin(tilt) + oy * math.cos(tilt)
            size = r * 0.085 * (0.72 + 0.28 * (depth + 1) / 2)
            col = blend(start, end, (math.cos(a) + 1) / 2)
            halo = QRadialGradient(QPointF(x, y), size * 3.2)
            halo.setColorAt(0.0, _with_alpha(col, 0.55 if front else 0.35))
            halo.setColorAt(1.0, _with_alpha(col, 0.0))
            p.setBrush(halo)
            p.drawEllipse(QPointF(x, y), size * 3.2, size * 3.2)
            p.setBrush(_with_alpha(QColor("#FFFFFF"), 0.95 if front else 0.7))
            p.drawEllipse(QPointF(x, y), size, size)

    def _paint_face(self, p: QPainter, r: float, start: QColor, end: QColor, mini: bool) -> None:
        mood = self._mood
        look = self._look
        eye_col = QColor(COLORS["eye"])

        openness = 1.0
        if self._blink_start >= 0:
            u = min(1.0, (self._now - self._blink_start) / self._blink_dur)
            openness = 1 - math.sin(math.pi * u)
        lid = {"cozy_tired": 0.46, "focused": 0.80, "alert": 1.12}.get(mood, 1.0)
        if self._hover > 0.05 and mood not in ("cozy_tired",):
            lid *= 1 + 0.06 * self._hover

        eye_w = r * (0.21 if mood == "alert" else 0.19)
        eye_full_h = r * 0.30
        ex, ey = r * 0.34, -r * 0.05
        face_dx, face_dy = look.x() * 0.35, look.y() * 0.35

        # cheeks
        if not mini and mood in ("calm", "cheering", "cozy_tired", "thinking"):
            blush = QColor("#FF8E7A")
            blush.setAlphaF(0.30 if mood == "cheering" else 0.20)
            p.setBrush(blush)
            for s in (-1, 1):
                p.drawEllipse(QPointF(s * r * 0.55 + face_dx, r * 0.20 + face_dy), r * 0.12, r * 0.07)

        for s in (-1, 1):
            ecx = s * ex + look.x()
            ecy = ey + look.y()
            if mood == "cheering" and openness > 0.3:
                pen = QPen(eye_col, max(1.2, r * 0.075))
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                arc = QPainterPath(QPointF(ecx - eye_w * 0.8, ecy + eye_full_h * 0.12))
                arc.quadTo(QPointF(ecx, ecy - eye_full_h * 0.62), QPointF(ecx + eye_w * 0.8, ecy + eye_full_h * 0.12))
                p.drawPath(arc)
                p.setPen(Qt.PenStyle.NoPen)
                continue
            h = max(eye_full_h * lid * openness, r * 0.045)
            bottom = ecy + eye_full_h * 0.5
            if mood == "cozy_tired":
                rect = QRectF(ecx - eye_w / 2, bottom - h, eye_w, h)
            else:
                rect = QRectF(ecx - eye_w / 2, ecy - h / 2, eye_w, h)
            rad = min(rect.width(), rect.height()) / 2
            p.setBrush(eye_col)
            p.drawRoundedRect(rect, rad, rad)
            if openness > 0.55 and h > r * 0.12:
                p.setBrush(QColor(255, 255, 255, 235))
                p.drawEllipse(QPointF(rect.center().x() - eye_w * 0.16 + look.x() * 0.15,
                                      rect.top() + h * 0.30), eye_w * 0.22, eye_w * 0.22)
                if not mini:
                    p.setBrush(QColor(255, 255, 255, 150))
                    p.drawEllipse(QPointF(rect.center().x() + eye_w * 0.18, rect.top() + h * 0.68),
                                  eye_w * 0.10, eye_w * 0.10)

        if mini:
            return
        # minimalist mouth
        mx, my = face_dx, r * 0.24 + face_dy
        pen = QPen(_with_alpha(eye_col, 0.85), max(1.0, r * 0.05))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if mood == "cheering":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_with_alpha(eye_col, 0.88))
            path = QPainterPath(QPointF(mx - r * 0.13, my - r * 0.02))
            path.quadTo(QPointF(mx, my + r * 0.20), QPointF(mx + r * 0.13, my - r * 0.02))
            path.closeSubpath()
            p.drawPath(path)
        elif mood == "alert":
            p.drawEllipse(QPointF(mx, my + r * 0.02), r * 0.05, r * 0.065)
        elif mood == "cozy_tired":
            p.drawLine(QPointF(mx - r * 0.05, my + r * 0.02), QPointF(mx + r * 0.05, my + r * 0.02))
        elif mood == "thinking":
            path = QPainterPath(QPointF(mx - r * 0.06, my + r * 0.03))
            path.quadTo(QPointF(mx + r * 0.02, my - r * 0.01), QPointF(mx + r * 0.09, my + r * 0.01))
            p.drawPath(path)
        elif mood == "focused":
            p.drawLine(QPointF(mx - r * 0.06, my + r * 0.01), QPointF(mx + r * 0.06, my + r * 0.01))
        else:  # calm
            path = QPainterPath(QPointF(mx - r * 0.08, my))
            path.quadTo(QPointF(mx, my + r * 0.08), QPointF(mx + r * 0.08, my))
            p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)


class MoteOrbAvatar(QWidget):
    """Lightweight *static* Mote orb (no timer) — for chat avatars and list rows."""

    def __init__(self, size: int = 28, mood: str = "calm", parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._mood = mood if mood in MOOD_PALETTES else "calm"

    def set_mood(self, mood: str) -> None:
        self._mood = mood if mood in MOOD_PALETTES else "calm"
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        pal = MOOD_PALETTES[self._mood]
        start, end, aura = QColor(pal["start"]), QColor(pal["end"]), QColor(pal["aura"])
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        w = float(self.width())
        c = QPointF(w / 2, w / 2)
        p.setBrush(_with_alpha(aura, 0.9))
        p.drawEllipse(c, w / 2, w / 2)
        r = w * 0.36
        g = QRadialGradient(c, r * 1.3, QPointF(c.x() - r * 0.4, c.y() - r * 0.5))
        g.setColorAt(0.0, start.lighter(135))
        g.setColorAt(0.35, start)
        g.setColorAt(1.0, end)
        p.setBrush(g)
        p.drawEllipse(c, r, r)
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawEllipse(QPointF(c.x() - r * 0.45, c.y() - r * 0.45), r * 0.16, r * 0.11)
        p.setBrush(QColor(COLORS["eye"]))
        eh = r * (0.16 if self._mood == "cozy_tired" else 0.32)
        for s in (-1, 1):
            rect = QRectF(c.x() + s * r * 0.34 - r * 0.09, c.y() - eh / 2, r * 0.18, eh)
            p.drawRoundedRect(rect, r * 0.09, min(r * 0.09, eh / 2))


__all__ = ["MotePetWidget", "MoteOrbAvatar"]
