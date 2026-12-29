"""Native glass material, grouped controls and window chrome.

Only an explicitly supplied Qt content layer is sampled. The window manager
and other applications never enter the backdrop. Coordinates are in DIP.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import (
    QEvent,
    QEasingCurve,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QScrollArea,
    QScrollBar,
    QStyle,
    QStyleOptionSlider,
    QWidget,
)

from .theme import COLORS, make_icon, reduced_motion, reduced_transparency

BAR = 48
CONTROL = 32
INSET = 8
RADIUS = 22


def shadow(widget: QWidget, blur: int = 22, offset: int = 5, alpha: int = 32):
    """One soft shadow per group. A button never changes layout when pressed."""
    effect = QGraphicsDropShadowEffect(widget)
    dpr = widget.devicePixelRatioF()
    effect.setBlurRadius(blur * dpr)
    effect.setOffset(0, offset * dpr)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)
    return effect


def animate(anim, start, end, duration=220, curve=QEasingCurve.Type.OutCubic):
    anim.stop()
    anim.setStartValue(float(start))
    anim.setEndValue(float(end))
    anim.setDuration(0 if reduced_motion() else duration)
    anim.setEasingCurve(curve)
    anim.start()


@lru_cache(maxsize=12)
def _edge_map(width: int, height: int, radius: int):
    """Refract along the normal of a rounded rectangle, only in its bevel."""
    import numpy as np

    y, x = np.ogrid[:height, :width]
    cx, cy = width / 2.0, height / 2.0
    r = min(radius, cx, cy)
    dx = x + 0.5 - np.clip(x + 0.5, r, width - r)
    dy = y + 0.5 - np.clip(y + 0.5, r, height - r)
    d = np.hypot(dx, dy)
    row, col = np.nonzero(d > max(0.0, r - 8))
    radial = d[row, col]
    t = np.clip((r - radial) / min(8.0, r), 0.0, 1.0)
    # A flat center flows into a steep convex lip. Distortion falls to zero
    # at the inside of the lip, so there is no discontinuity across a label.
    delta = (1.0 - np.sqrt(t * (2.0 - t))) * min(14.0, r) / radial
    sx = np.rint(col - dx[0, col] * delta).astype(np.int32).clip(0, width - 1)
    sy = np.rint(row - dy[row, 0] * delta).astype(np.int32).clip(0, height - 1)
    return row, col, sy, sx


def lens(source: QPixmap, size: QSize, radius: int, diffusion: int = 10) -> QImage:
    """Downsample the material, never the text, glyphs or specular rim."""
    if source.isNull() or size.isEmpty() or reduced_transparency():
        return QImage()
    import numpy as np

    w, h = size.width(), size.height()
    smooth = Qt.TransformationMode.SmoothTransformation
    ignore = Qt.AspectRatioMode.IgnoreAspectRatio
    # A QWidget grab can contain transparent holes (for example between
    # year tiles). Converting ARGB to RGB directly turns these holes black.
    base = QImage(source.size(), QImage.Format.Format_RGB32)
    base.fill(Qt.GlobalColor.white)
    painter = QPainter(base)
    painter.drawPixmap(base.rect(), source)
    painter.end()
    blur = base.scaled(max(1, w // diffusion), max(1, h // diffusion), ignore, smooth)
    buf = blur.scaled(w, h, ignore, smooth)
    buf.setDevicePixelRatio(1.0)
    data = np.frombuffer(buf.bits(), dtype=np.uint8).reshape(h, w, 4)
    row, col, sy, sx = _edge_map(w, h, radius)
    data[row, col] = data[sy, sx]
    return buf


def paint_glass(
    p: QPainter,
    rect: QRectF,
    radius: float,
    sample=None,
    *,
    panel=False,
    position: QPointF | None = None,
    intensity=0.0,
):
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = rect.adjusted(0.55, 0.55, -0.55, -0.55)
    path = QPainterPath()
    path.addRoundedRect(r, radius, radius)
    glass = not reduced_transparency()
    if glass and sample is not None and not sample.isNull():
        p.setClipPath(path)
        p.drawImage(r, sample)
        p.setClipping(False)
    if not glass:
        p.fillPath(path, QColor("#F9F4EC" if panel else "#F5EEE6"))
    else:
        tint = QLinearGradient(r.topLeft(), r.bottomRight())
        if panel:
            tint.setColorAt(0.0, QColor(253, 249, 242, 222))
            tint.setColorAt(0.53, QColor(248, 241, 232, 194))
            tint.setColorAt(1.0, QColor(253, 249, 243, 212))
        else:
            tint.setColorAt(0.0, QColor(255, 255, 255, 229))
            tint.setColorAt(0.6, QColor(252, 251, 249, 208))
            tint.setColorAt(1.0, QColor(250, 249, 247, 222))
        p.fillPath(path, tint)
        if position is not None and intensity > 0:
            glint = QRadialGradient(position, 80 if panel else 46)
            glint.setColorAt(0, QColor(255, 255, 255, int(190 * min(intensity, 1))))
            glint.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillPath(path, glint)
        rim = QLinearGradient(r.topLeft(), r.bottomRight())
        for pos, alpha in ((0.0, 250), (0.25, 115), (0.48, 44), (0.86, 220), (1.0, 100)):
            rim.setColorAt(pos, QColor(255, 255, 255, alpha))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(rim, 1.2))
        p.drawPath(path)
    p.setPen(QPen(QColor(0, 0, 0, 15 if not glass else 9), 0.75))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect.adjusted(0.4, 0.4, -0.4, -0.4), radius + 0.2, radius + 0.2)
    p.restore()


class _ScrollThumb(QScrollBar):
    """A fading overlay. The real range, keyboard and wheel remain Qt's."""

    def __init__(self, area):
        super().__init__(Qt.Orientation.Vertical, area.viewport())
        self.source = area.verticalScrollBar()
        self._amount = 0.0
        self._motion = QVariantAnimation(self)
        self._motion.valueChanged.connect(self._fade)
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(self._rest)
        self.hide()
        self.source.rangeChanged.connect(self.sync)
        self.source.valueChanged.connect(self._scroll)
        self.valueChanged.connect(self.source.setValue)

    def sync(self):
        self.setPageStep(self.source.pageStep())
        self.setSingleStep(self.source.singleStep())
        self.setRange(self.source.minimum(), self.source.maximum())
        self.setValue(self.source.value())
        if self.maximum() <= self.minimum():
            self.hide()

    def _scroll(self, value):
        self.setValue(value)
        if self.parentWidget().isVisible():
            self.reveal()

    def reveal(self):
        if self.maximum() <= self.minimum():
            return
        self.setPageStep(self.source.pageStep())
        self._motion.stop()
        self._fade(1.0)
        self.show()
        self.raise_()
        self._hide.start(800)

    def _rest(self):
        if self.isSliderDown() or self.underMouse():
            return
        animate(self._motion, self._amount, 0.0, 200)

    def _fade(self, amount):
        self._amount = amount
        if amount < 0.01:
            self.hide()
        self.update()

    def leaveEvent(self, event):
        self._hide.start(400)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self._hide.start(550)

    def paintEvent(self, event):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        rect = self.style().subControlRect(
            QStyle.ComplexControl.CC_ScrollBar, option, QStyle.SubControl.SC_ScrollBarSlider, self
        )
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        active = self.underMouse() or self.isSliderDown()
        p.setBrush(QColor(54, 54, 58, round(self._amount * (130 if active else 83))))
        width = 8 if active else 5
        p.drawRoundedRect(
            QRectF(self.width() - width - 2, rect.y(), width, rect.height()), width / 2, width / 2
        )
        p.end()


class OverlayScrollArea(QScrollArea):
    """Scroll without reserving a persistent white strip over the last day."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._thumb = _ScrollThumb(self)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.HoverMove and event.position().x() >= self.viewport().width() - 11:
            self._thumb.reveal()
        return super().viewportEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        vp = self.viewport()
        self._thumb.setGeometry(vp.width() - 12, 0, 12, vp.height())
        self._thumb.sync()


class GlassPanel(QFrame):
    """A frosted surface. set_sample is called after content changes, never in paintEvent."""

    def __init__(self, parent=None, *, radius=16, panel=True, elevated=True):
        super().__init__(parent)
        self.radius = radius
        self.panel = panel
        self._backdrop = QImage()
        self._light = QPointF()
        self._amount = 0.0
        self._hover = QVariantAnimation(self)
        self._hover.valueChanged.connect(self._on_hover)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        if elevated:
            shadow(self, 26 if panel else 22, 5, 29 if panel else 34)

    def set_sample(self, pm: QPixmap):
        self._backdrop = lens(pm, self.size(), self.radius, 14 if self.panel else 5)
        self.update()

    def _on_hover(self, amount):
        self._amount = amount
        self.update()

    def event(self, event):
        if event.type() == QEvent.Type.HoverMove:
            if not reduced_motion() and not reduced_transparency():
                self._light = event.position()
                self.update()
        elif event.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            animate(self._hover, self._amount, float(event.type() == QEvent.Type.HoverEnter), 145)
        return super().event(event)

    def paintEvent(self, event):
        p = QPainter(self)
        paint_glass(
            p,
            QRectF(self.rect()),
            self.radius,
            self._backdrop,
            panel=self.panel,
            position=self._light,
            intensity=self._amount,
        )
        p.end()


def tool_button(icon, text, parent=None, size=18):
    btn = QPushButton(parent)
    btn.setObjectName("Flat")
    btn.setIcon(make_icon(icon, COLORS["ink"], size))
    btn.setIconSize(QSize(size, size))
    btn.setToolTip(text)
    btn.setAccessibleName(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFixedSize(CONTROL, CONTROL)
    btn.setAutoDefault(False)
    return btn


class GlassGroup(GlassPanel):
    """A toolbar group or a segmented picker with an interruptible sliding lens."""

    chosen = Signal(int)

    def __init__(self, parent=None, *, segmented=False, width=63):
        super().__init__(parent, radius=9, panel=False, elevated=False)
        self.buttons: list[QPushButton] = []
        self._segmented = segmented
        self._width = width if segmented else CONTROL
        self._value = 0.0
        self._active = 0
        self._drag = None
        self._stress = 0.0
        self._motion = QVariantAnimation(self)
        self._motion.valueChanged.connect(self._move)
        self._compression = QVariantAnimation(self)
        self._compression.valueChanged.connect(self._deform)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self.setFixedHeight(CONTROL)
        self.setStyleSheet("""
            QPushButton#Flat {background:transparent; border:1px solid transparent;
                border-radius:6px; margin:2px; padding:0; font-size:13px; font-weight:500;}
            QPushButton#Flat:hover {background:rgba(0,0,0,10);}
            QPushButton#Flat:pressed {background:rgba(0,0,0,25);}
            QPushButton#Flat:checked {background:transparent; color:#2B2927; font-weight:600;}
            QPushButton#Flat:focus {border-color:#A34837;}
        """)

    def add(self, icon="", name="", callback=None):
        index = len(self.buttons)
        btn = tool_button(icon, name, self) if icon else QPushButton(name, self)
        btn.setObjectName("Flat")
        btn.setFixedSize(self._width, CONTROL)
        btn.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        btn.setAutoDefault(False)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if callback:
            btn.clicked.connect(callback)
        if self._segmented:
            btn.setCheckable(True)
            btn.setChecked(index == self._active)
            btn.installEventFilter(self)
            btn.clicked.connect(lambda checked=False, i=index: self.choose(i))
        self._layout.addWidget(btn)
        self.buttons.append(btn)
        self.setFixedWidth(self._width * len(self.buttons))
        return btn

    def set_section_width(self, width):
        if self._width != width:
            self._width = width
            for button in self.buttons:
                button.setFixedWidth(width)
            self.setFixedWidth(width * len(self.buttons))

    def set_index(self, index: int):
        self._active = index
        for i, button in enumerate(self.buttons):
            button.setChecked(i == index)
        if self.isVisible() and index >= 0:
            animate(self._motion, self._value, index, 170, QEasingCurve.Type.OutCubic)
        else:
            self._motion.stop()
            self._move(float(max(0, index)))
        self.update()

    def choose(self, index):
        self.set_index(index)
        self.chosen.emit(index)

    def _move(self, value):
        self._value = value
        self.update()

    def _deform(self, value):
        self._stress = value
        self.update()

    def eventFilter(self, btn, event):
        et = event.type()
        if et == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            i = (self.buttons.index(btn) + (1 if event.key() == Qt.Key.Key_Right else -1)) % len(self.buttons)
            self.buttons[i].setFocus(Qt.FocusReason.TabFocusReason)
            self.choose(i)
            return True
        if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._drag = self.buttons.index(btn)
            self._motion.stop()
            animate(self._compression, self._stress, 1.0, 110)
            if self._drag != self._active:
                animate(self._motion, self._value, self._drag, 145)
        elif et == QEvent.Type.MouseMove and self._drag is not None:
            x = event.position().x() + btn.x()
            if abs(x - (self._drag + 0.5) * self._width) > 4:
                self._motion.stop()
                self._move(min(len(self.buttons) - 1, max(0.0, x / self._width - 0.5)))
        elif et == QEvent.Type.MouseButtonRelease and self._drag is not None:
            self._drag = None
            animate(self._compression, self._stress, 0.0, 160, QEasingCurve.Type.OutCubic)
            pos = event.position() + QPointF(btn.pos())
            if not btn.rect().contains(event.position().toPoint()):
                btn.setDown(False)
                if self.rect().adjusted(0, -8, 0, 8).contains(pos.toPoint()):
                    self.choose(int(pos.x() // self._width))
                else:
                    self.set_index(self._active)
                return True
        return False

    def paintEvent(self, event):
        if not self._segmented:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(COLORS["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 9, 9)
        if self._active >= 0:
            x = min(len(self.buttons) - 1, max(0.0, self._value)) * self._width
            press = self._stress * 0.7
            rect = QRectF(x + 3 - press, 3 - press, self._width - 6 + 2 * press, CONTROL - 6 + 2 * press)
            p.setPen(QPen(QColor(47, 33, 25, 17), 1))
            p.setBrush(QColor(255, 255, 255, 247))
            p.drawRoundedRect(rect, 6, 6)
        p.end()


def _presenter_lens(widget, radius, diffusion):
    """Sample a menu or sheet's presenting Qt window, leaving off-window pixels white."""
    if not widget.isVisible() or reduced_transparency() or not widget.parentWidget():
        return QImage()
    owner = widget.parentWidget().window()
    while isinstance(owner, QMenu) and owner.parentWidget():
        owner = owner.parentWidget().window()
    if owner is widget or not owner.isVisible():
        return QImage()
    rect = QRect(owner.mapFromGlobal(widget.mapToGlobal(QPoint())), widget.size())
    visible = owner.rect().intersected(rect)
    if visible.isEmpty():
        return QImage()
    backdrop = QPixmap(widget.size())
    backdrop.fill(Qt.GlobalColor.white)
    painter = QPainter(backdrop)
    painter.drawPixmap(visible.translated(-rect.topLeft()), owner.grab(visible))
    painter.end()
    return lens(backdrop, widget.size(), radius, diffusion)


class GlassMenu(QMenu):
    """Keep native QMenu input, keyboard traversal and dismissal."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("QMenu { background: transparent; border: 1px solid transparent; padding: 6px; }")
        self._sample = QImage()

    def submenu(self, title):
        child = GlassMenu(self)
        child.setTitle(title)
        self.addMenu(child)
        return child

    def showEvent(self, event):
        super().showEvent(event)
        self._sample = _presenter_lens(self, 14, 11)

    def paintEvent(self, event):
        painter = QPainter(self)
        paint_glass(painter, QRectF(self.rect()), 14, self._sample)
        painter.setPen(QPen(QColor(0, 0, 0, 35), 1))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        painter.end()
        super().paintEvent(event)


class GlassDialog(QDialog):
    """A draggable sheet, with a snapshot of the actual presenting window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("glass", True)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._sample = QImage()
        self._appearing = QVariantAnimation(self)
        self._appearing.valueChanged.connect(self.setWindowOpacity)
        self._resample = QTimer(self)
        self._resample.setSingleShot(True)
        self._resample.timeout.connect(self._capture)

    def _capture(self):
        self._sample = _presenter_lens(self, RADIUS, 15)
        self.update()

    def moveEvent(self, event):
        super().moveEvent(event)
        if self.isVisible():
            self._resample.start(65)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible():
            self._resample.start(65)

    def showEvent(self, event):
        super().showEvent(event)
        self._resample.start(0)
        if not reduced_motion() and not self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):
            animate(self._appearing, 0.35, 1.0, 155)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 80:
            self.windowHandle().startSystemMove()
        else:
            super().mousePressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        paint_glass(p, QRectF(self.rect()), RADIUS, self._sample)
        p.setPen(QPen(QColor(0, 0, 0, 26), 1))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        p.end()
