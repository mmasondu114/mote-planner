"""Generate a multi-resolution Windows .ico featuring the Mote companion orb."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QRadialGradient
from PySide6.QtWidgets import QApplication


def render_orb(size: int) -> Image.Image:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    cx, cy = size * 0.5, size * 0.5
    r = size * 0.44

    # Soft rounded background tile for crisp taskbar readability
    bg = QPainterPath()
    bg.addRoundedRect(size * 0.04, size * 0.04, size * 0.92, size * 0.92, size * 0.24, size * 0.24)
    tile_grad = QRadialGradient(QPointF(size * 0.35, size * 0.28), size * 0.85)
    tile_grad.setColorAt(0.0, QColor("#F5FBF9"))
    tile_grad.setColorAt(1.0, QColor("#DDF2EB"))
    p.fillPath(bg, tile_grad)

    # Ambient aura
    aura = QRadialGradient(QPointF(cx, cy), r * 1.1)
    aura.setColorAt(0.0, QColor(78, 197, 168, 130))
    aura.setColorAt(0.7, QColor(78, 197, 168, 40))
    aura.setColorAt(1.0, QColor(78, 197, 168, 0))
    p.setBrush(aura)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(cx, cy), r * 1.05, r * 1.05)

    # Orb body
    orb_r = size * 0.33
    body = QRadialGradient(QPointF(cx - orb_r * 0.28, cy - orb_r * 0.32), orb_r * 1.35)
    body.setColorAt(0.0, QColor("#7CE4C9"))
    body.setColorAt(0.55, QColor("#36B093"))
    body.setColorAt(1.0, QColor("#1E7560"))
    p.setBrush(body)
    p.drawEllipse(QPointF(cx, cy + size * 0.01), orb_r, orb_r * 0.96)

    # Specular highlight
    hl = QRadialGradient(QPointF(cx - orb_r * 0.34, cy - orb_r * 0.36), orb_r * 0.48)
    hl.setColorAt(0.0, QColor(255, 255, 255, 195))
    hl.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(hl)
    p.drawEllipse(QPointF(cx - orb_r * 0.32, cy - orb_r * 0.34), orb_r * 0.34, orb_r * 0.22)

    # Minimalist expressive eyes
    eye_dx = orb_r * 0.30
    eye_y = cy + orb_r * 0.02
    eye_rx = orb_r * 0.095
    eye_ry = orb_r * 0.13
    p.setBrush(QColor("#112621"))
    p.drawEllipse(QPointF(cx - eye_dx, eye_y), eye_rx, eye_ry)
    p.drawEllipse(QPointF(cx + eye_dx, eye_y), eye_rx, eye_ry)

    # Tiny eye glints
    p.setBrush(QColor(255, 255, 255, 230))
    glint_r = max(1.0, orb_r * 0.038)
    p.drawEllipse(QPointF(cx - eye_dx - eye_rx * 0.25, eye_y - eye_ry * 0.3), glint_r, glint_r)
    p.drawEllipse(QPointF(cx + eye_dx - eye_rx * 0.25, eye_y - eye_ry * 0.3), glint_r, glint_r)

    p.end()

    ptr = img.constBits()
    raw = bytes(ptr)
    pil_img = Image.frombytes("RGBA", (size, size), raw, "raw", "BGRA")
    return pil_img


def main() -> None:
    _app = QApplication(sys.argv)
    out_dir = ROOT / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    sizes = [256, 128, 64, 48, 32, 16]
    base = render_orb(256)
    base.save(out_dir / "mote.png", format="PNG")
    base.save(
        out_dir / "mote.ico",
        format="ICO",
        sizes=[(s, s) for s in sizes],
    )
    print(f"Generated {out_dir / 'mote.ico'} ({(out_dir / 'mote.ico').stat().st_size} bytes)")


if __name__ == "__main__":
    main()
