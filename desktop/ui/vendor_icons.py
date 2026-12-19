"""Clean vector brand icons for Standard (non-AI-chan) mode and app brand badge."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .theme import COLORS, asset_root

_RENDERER_CACHE: dict[str, QSvgRenderer] = {}
_PIXMAP_CACHE: dict[tuple, QPixmap] = {}
_MOTE_PNG_CACHE: QPixmap | None = None

# Subtle brand metadata for standard-mode badges: (accent, tint_bg)
VENDOR_META: dict[str, tuple[str, str]] = {
    "ai_gemini": ("#4285F4", "#EEF4FF"),
    "ai_chatgpt": ("#10A37F", "#EBF9F4"),
    "ai_claude": ("#D97757", "#FDF2EE"),
    "ai_deepseek": ("#4D6BFE", "#EEF1FF"),
    "ai_grok": ("#111827", "#F1F3F5"),
    "ai_kimi": ("#111827", "#F1F3F5"),
    "ai_glm": ("#2B5BF5", "#EEF2FF"),
    "ai_qwen": ("#615CED", "#F1F0FE"),
    "ai_doubao": ("#3B82F6", "#EFF6FF"),
    "ai_minimax": ("#E94265", "#FDF0F3"),
    "ai_mote": ("#1D9A7C", "#E8F7F3"),
}


def _svg_wrap(body: str, vb: str = "0 0 24 24") -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}">{body}</svg>'


def _claude_rays() -> str:
    # 12 organic tapered starburst rays matching Claude's unmistakable terracotta mark.
    specs = [
        (0, 9.6, 1.55), (30, 8.2, 1.25), (60, 9.2, 1.45), (90, 9.4, 1.50),
        (120, 8.0, 1.25), (150, 9.5, 1.45), (180, 9.1, 1.45), (210, 7.9, 1.20),
        (240, 9.4, 1.50), (270, 8.8, 1.40), (300, 9.3, 1.40), (330, 8.1, 1.25),
    ]
    parts = ['<circle cx="12" cy="12" r="2.2" fill="#D97757"/>']
    for deg, length, w in specs:
        parts.append(
            f'<g transform="rotate({deg} 12 12)">'
            f'<path d="M{12 - w * 0.42:.2f} 11.4 L{12 - w * 0.56:.2f} {12 - length:.2f} '
            f'A{w * 0.56:.2f} {w * 0.56:.2f} 0 0 1 {12 + w * 0.56:.2f} {12 - length:.2f} '
            f'L{12 + w * 0.42:.2f} 11.4 Z" fill="#D97757"/></g>'
        )
    return "".join(parts)


def _openai_blossom() -> str:
    # 6-fold interlocking rounded-lobe OpenAI hexagonal knot.
    return "".join(
        f'<g transform="rotate({k * 60} 12 12)">'
        '<path d="M9.75 13.3 L9.75 5.85 C9.75 3.35 11.75 1.85 14.0 2.05 '
        'C16.15 2.25 17.75 3.95 17.75 6.05 C17.75 6.95 17.4 7.8 16.8 8.45" '
        'fill="none" stroke="#10A37F" stroke-width="1.95" stroke-linecap="round" stroke-linejoin="round"/>'
        "</g>"
        for k in range(6)
    )


def _qwen_star() -> str:
    # 3 rotated rounded-diamond/hex ribbons forming Qwen's signature purple braided hexagram.
    parts = []
    for deg in (0, 60, 120):
        parts.append(
            f'<rect x="7.4" y="3.0" width="9.2" height="18.0" rx="4.6" '
            f'fill="none" stroke="#615CED" stroke-width="2.05" transform="rotate({deg} 12 12)"/>'
        )
    return "".join(parts)


_VENDOR_SVGS: dict[str, str] = {
    "ai_gemini": _svg_wrap(
        '<defs><linearGradient id="g" x1="2" y1="22" x2="22" y2="2" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="#1C73E8"/>'
        '<stop offset="48%" stop-color="#5E7FF2"/>'
        '<stop offset="82%" stop-color="#9B72CB"/>'
        '<stop offset="100%" stop-color="#D96570"/>'
        '</linearGradient></defs>'
        '<path fill="url(#g)" d="M12 1.8C12.35 7.45 16.55 11.65 22.2 12'
        'C16.55 12.35 12.35 16.55 12 22.2'
        'C11.65 16.55 7.45 12.35 1.8 12'
        'C7.45 11.65 11.65 7.45 12 1.8Z"/>'
    ),
    "ai_chatgpt": _svg_wrap(_openai_blossom()),
    "ai_claude": _svg_wrap(_claude_rays()),
    "ai_deepseek": _svg_wrap(
        '<path fill="#4D6BFE" d="M21.2 9.1c-.45-.1-.95.22-1.45.78-.38.43-.74.5-1.15.28'
        '-.58-.31-1.35-.72-2.25-.4-.62.22-1.02.72-1.28 1.25-.22.44-.56.55-1.0.35'
        'C12.7 10.75 11.45 9.8 10.2 8.2c-.35-.44-.82-.48-1.1-.15-.38.46-.45 1.32-.12 2.02'
        '.15.32.02.52-.32.45-1.1-.22-2.35-.15-3.45.42-1.85.96-2.95 2.72-2.9 4.72'
        '.06 2.55 2.15 4.45 5.35 4.72 3.85.32 7.55-1.05 9.75-4.15.95-1.34 1.52-2.85 1.98-4.25'
        '.24-.72.62-1.12 1.25-1.35.65-.24.98-.66.92-1.08-.04-.25-.18-.4-.36-.45Z"/>'
        '<circle cx="7.45" cy="14.35" r="0.95" fill="#FFFFFF"/>'
        '<path d="M5.2 17.0c1.35.75 3.1.92 4.65.48" fill="none" stroke="#FFFFFF" stroke-width="1.05" stroke-linecap="round" opacity="0.75"/>'
    ),
    "ai_grok": _svg_wrap(
        '<path d="M18.6 9.8A7.2 7.2 0 1 1 13.8 4.9" fill="none" stroke="#111827" stroke-width="2.45" stroke-linecap="round"/>'
        '<path d="M7.2 16.9L19.4 4.2" fill="none" stroke="#111827" stroke-width="2.55" stroke-linecap="round"/>'
        '<path d="M15.4 13.2L19.2 18.6" fill="none" stroke="#111827" stroke-width="2.35" stroke-linecap="round"/>'
    ),
    "ai_kimi": _svg_wrap(
        '<path d="M6.4 4.6V19.4M16.2 4.8L8.1 12.1L16.8 19.4" fill="none" stroke="#111827" '
        'stroke-width="2.65" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="18.2" cy="5.2" r="2.0" fill="#2F6BFF"/>'
    ),
    "ai_glm": _svg_wrap(
        '<path d="M5.2 6.2H18.8L5.2 17.8H18.8" fill="none" stroke="#2B5BF5" '
        'stroke-width="2.75" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="18.4" cy="12.0" r="1.7" fill="#60A5FA"/>'
    ),
    "ai_qwen": _svg_wrap(_qwen_star()),
    "ai_doubao": _svg_wrap(
        '<defs><linearGradient id="db" x1="3" y1="3" x2="21" y2="21" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="#38BDF8"/><stop offset="100%" stop-color="#4F46E5"/>'
        '</linearGradient></defs>'
        '<path fill="url(#db)" d="M12 3.2C6.9 3.2 3.2 6.6 3.2 11.2c0 2.5 1.15 4.7 3.05 6.1'
        'L5.4 20.6l3.6-1.35c.95.28 1.95.42 3 .42 5.1 0 8.8-3.4 8.8-8.47 0-4.6-3.7-8.0-8.8-8.0Z"/>'
        '<circle cx="9.2" cy="11.2" r="1.35" fill="#FFFFFF"/>'
        '<circle cx="14.8" cy="11.2" r="1.35" fill="#FFFFFF"/>'
    ),
    "ai_minimax": _svg_wrap(
        '<defs><linearGradient id="mm" x1="3" y1="12" x2="21" y2="12" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="#FF5A36"/><stop offset="55%" stop-color="#F02D65"/>'
        '<stop offset="100%" stop-color="#9B38F5"/></linearGradient></defs>'
        '<rect x="3.2" y="9.2" width="2.4" height="5.6" rx="1.2" fill="url(#mm)"/>'
        '<rect x="7.0" y="5.6" width="2.4" height="12.8" rx="1.2" fill="url(#mm)"/>'
        '<rect x="10.8" y="8.0" width="2.4" height="8.0" rx="1.2" fill="url(#mm)"/>'
        '<rect x="14.6" y="5.6" width="2.4" height="12.8" rx="1.2" fill="url(#mm)"/>'
        '<rect x="18.4" y="9.2" width="2.4" height="5.6" rx="1.2" fill="url(#mm)"/>'
    ),
}

def _renderer_for(brand_id: str) -> QSvgRenderer | None:
    svg = _VENDOR_SVGS.get(brand_id)
    if not svg:
        return None
    r = _RENDERER_CACHE.get(brand_id)
    if r is None:
        r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        _RENDERER_CACHE[brand_id] = r
    return r if r.isValid() else None


def app_logo_pixmap(size: int = 32, dpr: float = 2.0) -> QPixmap:
    """Crisp MotePlanner application icon pixmap loaded from ``assets/mote.png``."""
    global _MOTE_PNG_CACHE
    key = ("__app_logo__", size, round(dpr, 2))
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached
    if _MOTE_PNG_CACHE is None:
        path = asset_root() / "mote.png"
        _MOTE_PNG_CACHE = QPixmap(str(path)) if path.is_file() else QPixmap()
    px = max(8, int(round(size * dpr)))
    if not _MOTE_PNG_CACHE.isNull():
        pm = _MOTE_PNG_CACHE.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        _PIXMAP_CACHE[key] = pm
        return pm
    # Minimal fallback if assets/mote.png is absent
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#16363D"))
    p.drawRoundedRect(QRectF(0, 0, px, px), px * 0.24, px * 0.24)
    pen = QPen(QColor("#FFFFFF"), px * 0.12)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    path = QPainterPath(QPointF(px * 0.28, px * 0.72))
    path.lineTo(px * 0.28, px * 0.30)
    path.lineTo(px * 0.50, px * 0.56)
    path.lineTo(px * 0.72, px * 0.30)
    path.lineTo(px * 0.72, px * 0.72)
    p.drawPath(path)
    p.end()
    pm.setDevicePixelRatio(dpr)
    _PIXMAP_CACHE[key] = pm
    return pm


def paint_vendor_badge(
    p: QPainter,
    center: QPointF,
    radius: float,
    brand_id: str | None,
    *,
    framed: bool = True,
    shape: str = "circle",
    ring: float = 2.0,
    depth: float = 0.0,
) -> None:
    """Paint a crisp vendor brand badge in Mote's 2D stationery sticker style."""
    bid = str(brand_id or "none")
    ink = QColor(COLORS["line"])
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    if bid in ("none", "ai_mote", "custom", ""):
        side = radius * 2.0
        logo = app_logo_pixmap(max(16, int(round(side))), 2.0)
        p.drawPixmap(QRectF(center.x() - radius, center.y() - radius, side, side), logo, QRectF(logo.rect()))
        p.restore()
        return

    _accent, tint = VENDOR_META.get(bid, (COLORS["brand"], COLORS["soft"]))
    if framed:
        half = ring / 2.0
        rect = QRectF(center.x() - radius + half, center.y() - radius + half, radius * 2 - ring, radius * 2 - ring)
        r_corner = radius * 0.52
        if depth > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ink)
            if shape == "squircle":
                p.drawRoundedRect(rect.translated(0, depth), r_corner, r_corner)
            else:
                p.drawEllipse(QPointF(center.x(), center.y() + depth), radius, radius)
        p.setBrush(QColor(tint))
        p.setPen(QPen(ink, ring))
        if shape == "squircle":
            p.drawRoundedRect(rect, r_corner, r_corner)
        else:
            p.drawEllipse(rect)

    renderer = _renderer_for(bid)
    glyph_r = radius * ((0.64 if bid in ("ai_gemini", "ai_deepseek") else 0.58) if framed else 0.92)
    target = QRectF(center.x() - glyph_r, center.y() - glyph_r, glyph_r * 2, glyph_r * 2)
    if renderer is not None:
        renderer.render(p, target)
    else:
        logo = app_logo_pixmap(max(16, int(round(glyph_r * 2))), 2.0)
        p.drawPixmap(target, logo, QRectF(logo.rect()))
    p.restore()


def vendor_pixmap(brand_id: str | None, size: int = 24, dpr: float = 2.0, *, framed: bool = True, shape: str = "circle",
                  depth: float = 0.0) -> QPixmap:
    key = (str(brand_id or "none"), size, round(dpr, 2), framed, shape, round(depth, 1))
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached
    px = max(8, int(round(size * dpr)))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.scale(dpr, dpr)
    ring = 2.0 if size >= 26 else 1.5
    paint_vendor_badge(p, QPointF(size / 2.0, size / 2.0 - depth / 2.0), size / 2.0 - 0.5 - depth / 2.0,
                       brand_id, framed=framed, shape=shape, ring=ring, depth=depth)
    p.end()
    pm.setDevicePixelRatio(dpr)
    _PIXMAP_CACHE[key] = pm
    return pm


def vendor_icon(brand_id: str | None, size: int = 18, *, framed: bool = False) -> QIcon:
    icon = QIcon()
    for dpr in (1.0, 2.0):
        icon.addPixmap(vendor_pixmap(brand_id, size, dpr, framed=framed))
    return icon


def vendor_id_for_message(agent_name: str | None, model_name: str | None) -> str | None:
    """Resolve a vendor brand id for a historical chat bubble if metadata identifies a brand."""
    if not (agent_name or model_name):
        return None
    from backend.app.pet_engine import agent_avatar_id

    payload = {"name": agent_name or "", "model_name": model_name or ""}
    return agent_avatar_id(payload)


def clear_vendor_icon_cache() -> None:
    global _MOTE_PNG_CACHE
    _MOTE_PNG_CACHE = None
    _PIXMAP_CACHE.clear()


__all__ = [
    "VENDOR_META",
    "app_logo_pixmap",
    "paint_vendor_badge",
    "vendor_pixmap",
    "vendor_icon",
    "vendor_id_for_message",
    "clear_vendor_icon_cache",
]
