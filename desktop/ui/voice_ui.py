"""The microphone and the recording state live in the message field."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame

from .glass import animate, shadow
from .theme import COLORS, pick, reduced_motion, ui_font


def _blend(start, end, value):
    a, b = QColor(start), QColor(end)
    return QColor(*(round(x + (y - x) * value) for x, y in zip(a.getRgb(), b.getRgb())))


class MessageField(QFrame):
    """A single glass field that warms while speech input is active."""

    def __init__(self, parent):
        super().__init__(parent)
        self._tint = 0.0
        self._active = False
        self._transition = QVariantAnimation(self)
        self._transition.valueChanged.connect(self._changed)
        shadow(self, 12, 2, 14)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)

    def set_active(self, active):
        if self._active == active:
            return
        self._active = active
        animate(self._transition, self._tint, float(active), 190)

    def _changed(self, value):
        self._tint = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        radius = 14 if self.height() > 70 else 12
        t = self._tint
        p.setBrush(_blend(COLORS["surface"], "#FBF5F1", t))
        focused = self.focusProxy() and self.focusProxy().hasFocus()
        line = "#B39A8E" if focused else "#DCD8D2"
        p.setPen(QPen(_blend(line, COLORS["brand"], t), 1.25 if focused else 1))
        p.drawRoundedRect(rect, radius, radius)
        p.end()


class DictationButton(QAbstractButton):
    """One hit target. The live waveform and stop glyph replace the microphone."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 40)
        self._stage = "idle"
        self._primary = True
        self._lang = "zh"
        self._levels = [0.0] * 4
        self._target = [0.0] * 4
        self._tick = QTimer(self)
        self._tick.setInterval(30)
        self._tick.timeout.connect(self._advance)
        self._phase = 0

    def set_primary(self, primary: bool):
        if self._primary != primary:
            self._primary = primary
            self.set_stage(self._stage, self._lang)

    def set_stage(self, stage, lang):
        self._lang = lang
        live = stage == "recording"
        preparing = stage in ("preparing", "downloading", "transcribing")
        if self._stage != stage:
            self._stage = stage
            self._levels = [0.0] * 4
            self._target = [0.0] * 4
            self._tick.stop()
            self._phase = 0
            if preparing and self.isVisible() and not reduced_motion():
                self._tick.start()
        self._captioned = stage in ("idle", "review", "conversation")
        self._prominent = self._primary or stage == "conversation"
        if stage == "conversation":
            label = pick(lang, "结束", "End")
            hint = pick(
                lang,
                "停顿后自动发送。点此或按 Esc 结束语音对话。",
                "Pauses send automatically. Click or press Esc to end voice chat.",
            )
        elif self._captioned and self._primary:
            label = pick(lang, "语音对话", "Voice chat")
            hint = pick(
                lang,
                "点一次开始。停顿后自动发给助手，继续听下一句。再点一次结束。",
                "Start a conversation. Pauses send each turn to your assistant. Click again to end.",
            )
        elif live:
            label = pick(lang, "结束听写", "Finish dictation")
            hint = pick(lang, "点击停止，按 Esc 取消", "Click to stop or press Esc to cancel")
        elif preparing:
            label = pick(lang, "取消", "Cancel")
            hint = ""
        else:
            label = pick(lang, "听写", "Dictate")
            hint = pick(lang, "追加到当前草稿，按回车发送。", "Append to the draft. Press Enter to send.")
        self.setText(label)
        self.setAccessibleName(
            pick(lang, "结束语音对话", "End voice chat") if stage == "conversation" else label
        )
        self.setAccessibleDescription(hint)
        self.setToolTip(label + ("  Esc" if preparing else "  Ctrl+M") + ("\n" + hint if hint else ""))
        if self._captioned:
            self.setFixedWidth(108 if self._prominent else (70 if lang == "zh" else 76))
        else:
            self.setFixedWidth(78 if live else 40)
        self.update()

    def push_level(self, level):
        if self._stage not in ("recording", "conversation"):
            return
        self._target = [*self._target[1:], min(1.0, max(0.0, level))]
        if reduced_motion():
            self._levels = self._target.copy()
            self.update()
        elif self.isVisible() and not self._tick.isActive():
            self._tick.start()

    def _advance(self):
        if self._stage in ("recording", "conversation"):
            self._levels = [x + (y - x) * 0.43 for x, y in zip(self._levels, self._target)]
            if max(abs(x - y) for x, y in zip(self._levels, self._target)) < 0.01:
                self._tick.stop()
        else:
            self._phase = (self._phase + 12) % 360
        self.update()

    def hideEvent(self, event):
        self._tick.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self._stage in ("preparing", "downloading", "transcribing") and not reduced_motion():
            self._tick.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        live = self._stage == "recording"
        conversation = self._stage == "conversation"
        ink = QColor(COLORS["brand_text"] if live else COLORS["muted"])
        x = 20 if self._captioned else self.width() - 20
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(COLORS["brand"]), 1.5))
            p.drawRoundedRect(
                QRectF(self.rect()).adjusted(1, 1, -1, -1) if self._captioned else QRectF(x - 19, 1, 38, 38),
                10,
                10,
            )
        p.setPen(Qt.PenStyle.NoPen)
        if self._captioned:
            if self._prominent:
                bg = (
                    COLORS["brand_pressed"]
                    if self.isDown()
                    else COLORS["brand_hover"]
                    if self.underMouse()
                    else COLORS["brand"]
                )
                ink = QColor("#FFFFFF")
            else:
                bg = COLORS["cream_deep"] if self.underMouse() or self.isDown() else COLORS["soft"]
            p.setBrush(QColor(bg))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 8, 8)
            p.setFont(ui_font(13 if self._lang == "zh" else 12, 600))
            p.setPen(ink)
            tx = 62 if conversation else 32
            p.drawText(
                QRectF(tx, 0, self.width() - tx - 3, 40),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.text(),
            )
            p.setPen(Qt.PenStyle.NoPen)
        elif live or self.underMouse() or self.isDown():
            p.setBrush(QColor(COLORS["brand_tint"]) if self.isDown() else QColor(255, 255, 255, 233))
            p.drawEllipse(QPointF(x, 20), 17.3, 17.3)
        if live or conversation:
            for i, level in enumerate(self._levels):
                h = 4 + 19 * level
                p.setBrush(ink)
                p.drawRoundedRect(QRectF((15 if conversation else 6) + i * 6, 20 - h / 2, 3, h), 1.5, 1.5)
            if conversation:
                x = 50
        p.translate(x, 20)
        if live or conversation:
            p.setBrush(ink)
            p.drawRoundedRect(QRectF(-6, -6, 12, 12), 2.7, 2.7)
        else:
            pen = QPen(ink, 1.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self._stage in ("idle", "review"):
                p.drawRoundedRect(QRectF(-3.7, -10, 7.4, 12.5), 3.7, 3.7)
                arc = QPainterPath(QPointF(-7.4, -1.4))
                arc.cubicTo(-7.4, 8.9, 7.4, 8.9, 7.4, -1.4)
                p.drawPath(arc)
                p.drawLine(QPointF(0, 6.6), QPointF(0, 10.2))
            else:
                p.drawLine(QPointF(-3, -3), QPointF(3, 3))
                p.drawLine(QPointF(-3, 3), QPointF(3, -3))
                p.drawArc(QRectF(-10, -10, 20, 20), -self._phase * 16, 250 * 16)
        p.end()
