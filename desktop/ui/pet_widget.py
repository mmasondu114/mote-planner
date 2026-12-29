"""2D anime AI-chan companion — real transparent character PNGs on a cute stationery sticker badge.

Pure QPainter (PySide6 QtWidgets / QtCore / QtGui), ~60fps while visible:
gentle floating bob + breathing micro-scale, crisp ``#2D2638`` ink ring with hard sticker depth,
pop-out character cut by the badge's lower arc, mood sticker in the corner, ambient mood doodles
(sparkles / sleepy z / thinking dots) and a click-to-pat spring bounce with floating hearts & ✦ sparkles.
No WebView / WebEngine anywhere.
"""
from __future__ import annotations

import json
import math
import os
import random

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from backend.app.pet_engine import agent_avatar_id
from .theme import COLORS, MOOD_PALETTES, avatars_dir, blend, heart_path, icon_pixmap, normalize_ui_mode, reduced_motion, sparkle_path
from .vendor_icons import paint_vendor_badge

_TAU = math.tau

# ---------------------------------------------------------------------------
# Avatar catalog
# ---------------------------------------------------------------------------
#: Face crops for the ``mini`` badge / :class:`MoteOrbAvatar` are located automatically from each PNG's
#: alpha mask, so swapping the bundled art (or importing a custom cut-out) never needs code changes.
AVATAR_CATALOG: list[dict] = [
    {
        "id": "ai_deepseek", "call_zh": "DeepSeek", "call_en": "DeepSeek",
        "name_zh": "DeepSeek", "name_en": "DeepSeek",
        "tag_zh": "ZipZipPipe · 蓝鲸造型", "tag_en": "ZipZipPipe · Whale Style",
        "accent": "#4B9EFF", "soft_bg": "#EDF6FF", "filename": "ai_deepseek.png",
    },
    {
        "id": "ai_claude", "call_zh": "Claude", "call_en": "Claude",
        "name_zh": "Claude", "name_en": "Claude",
        "tag_zh": "ZipZipPipe · 暖橘书卷", "tag_en": "ZipZipPipe · Amber Book",
        "accent": "#FF8C42", "soft_bg": "#FFF4E4", "filename": "ai_claude.png",
    },
    {
        "id": "ai_chatgpt", "call_zh": "ChatGPT", "call_en": "ChatGPT",
        "name_zh": "ChatGPT", "name_en": "ChatGPT",
        "tag_zh": "ZipZipPipe · 白龙造型", "tag_en": "ZipZipPipe · White Dragon",
        "accent": "#2EB897", "soft_bg": "#E8FBF4", "filename": "ai_chatgpt.png",
    },
    {
        "id": "ai_gemini", "call_zh": "Gemini", "call_en": "Gemini",
        "name_zh": "Gemini", "name_en": "Gemini",
        "tag_zh": "ZipZipPipe · 紫星造型", "tag_en": "ZipZipPipe · Starlight",
        "accent": "#8B6EFF", "soft_bg": "#F3EEFF", "filename": "ai_gemini.png",
    },
    {
        "id": "ai_grok", "call_zh": "Grok", "call_en": "Grok",
        "name_zh": "Grok", "name_en": "Grok",
        "tag_zh": "ZipZipPipe · 黑金双马尾", "tag_en": "ZipZipPipe · Black-Gold",
        "accent": "#E85D75", "soft_bg": "#FFF0F3", "filename": "ai_grok.png",
    },
    {
        "id": "ai_kimi", "call_zh": "Kimi", "call_en": "Kimi",
        "name_zh": "Kimi", "name_en": "Kimi",
        "tag_zh": "ZipZipPipe · 月牙白发", "tag_en": "ZipZipPipe · Crescent",
        "accent": "#7C7CE6", "soft_bg": "#F2F1FF", "filename": "ai_kimi.png",
    },
    {
        "id": "ai_glm", "call_zh": "GLM", "call_en": "GLM",
        "name_zh": "GLM", "name_en": "GLM",
        "tag_zh": "ZipZipPipe · 黑白哥特", "tag_en": "ZipZipPipe · Gothic",
        "accent": "#5A657D", "soft_bg": "#F2F4F8", "filename": "ai_glm.png",
    },
    {
        "id": "ai_qwen", "call_zh": "千问", "call_en": "Qwen",
        "name_zh": "千问", "name_en": "Qwen",
        "tag_zh": "ZipZipPipe · 青花折扇", "tag_en": "ZipZipPipe · Porcelain Fan",
        "accent": "#4E7CF6", "soft_bg": "#EEF3FF", "filename": "ai_qwen.png",
    },
    {
        "id": "ai_doubao", "call_zh": "豆包", "call_en": "Doubao",
        "name_zh": "豆包", "name_en": "Doubao",
        "tag_zh": "ZipZipPipe · 紫蓝双马尾", "tag_en": "ZipZipPipe · Violet Style",
        "accent": "#7F8BFF", "soft_bg": "#F0F2FF", "filename": "ai_doubao.png",
    },
    {
        "id": "ai_minimax", "call_zh": "MiniMax", "call_en": "MiniMax",
        "name_zh": "MiniMax", "name_en": "MiniMax",
        "tag_zh": "ZipZipPipe · 海螺贝雷帽", "tag_en": "ZipZipPipe · Shell Beret",
        "accent": "#FF7A59", "soft_bg": "#FFF1EC", "filename": "ai_minimax.png",
    },
    {
        "id": "ai_mote", "call_zh": "Mote", "call_en": "Mote",
        "name_zh": "自定义 Agent", "name_en": "Custom agent",
        "tag_zh": "Mote", "tag_en": "Mote", "accent": "#2EB897", "soft_bg": "#E8FBF4",
        "filename": "../mote.png",
    },
]

_LEGACY_AVATAR_MAP: dict[str, str] = {
    "ai_mint": "ai_chatgpt",
    "ai_peach": "ai_claude",
    "ai_star": "ai_gemini",
    "ai_deepseek_art": "ai_deepseek",
    "ai_claude_art": "ai_claude",
}

CUSTOM_AVATAR_META: dict = {
    "id": "custom", "call_zh": "我的 AI", "call_en": "My AI",
    "name_zh": "自定义形象", "name_en": "Custom 2D",
    "tag_zh": "导入你自己的 2D 立绘 / Q版图", "tag_en": "Import your own 2D PNG",
    "accent": "#FF5E7E", "soft_bg": "#FFF0F3", "filename": "",
}

_CATALOG_BY_ID = {a["id"]: a for a in AVATAR_CATALOG}
DEFAULT_AVATAR_ID = "none"
_CATALOG_BY_ID["none"] = dict(id="none", name_zh="未接入 Agent", name_en="No agent",
                              call_zh="Mote", call_en="Mote", accent="#2EB897", soft_bg="#E8FBF4")


def is_connected(agent: dict) -> bool:
    return (agent.get("id") not in {"agent_builtin", "agent_noisy"}
            and (agent.get("last_check") or {}).get("status") == "ok")


def avatar_meta(avatar_id: str | None) -> dict:
    """Catalog entry for ``avatar_id`` (maps legacy ids cleanly; unknown -> default)."""
    aid = _LEGACY_AVATAR_MAP.get(str(avatar_id or ""), str(avatar_id or ""))
    if aid == "custom":
        return CUSTOM_AVATAR_META
    return _CATALOG_BY_ID.get(aid, _CATALOG_BY_ID[DEFAULT_AVATAR_ID])


def avatar_display_name(avatar_id: str | None, lang: str = "zh") -> str:
    meta = avatar_meta(avatar_id)
    return meta["name_en"] if str(lang).startswith("en") else meta["name_zh"]


def avatar_call_name(avatar_id: str | None, lang: str = "zh") -> str:
    """Short brand call-name used in '一键告诉 DeepSeek / Claude / ChatGPT...'."""
    meta = avatar_meta(avatar_id)
    return meta.get("call_en" if str(lang).startswith("en") else "call_zh", "DeepSeek")


def detect_agent_persona(agent: dict | None, fallback_avatar_id: str | None = None) -> tuple[str | None, str, str]:
    """Detect (matched_avatar_id_or_None, call_name_zh, call_name_en) from an active Agent config."""
    if isinstance(agent, dict):
        aid = agent_avatar_id(agent)
        if aid == "ai_mote":
            name = agent.get("name") or "Mote"
            return aid, name, name
        meta = avatar_meta(aid)
        return aid, meta["call_zh"], meta["call_en"]
    meta = avatar_meta(fallback_avatar_id)
    return None, meta.get("call_zh", "DeepSeek"), meta.get("call_en", "DeepSeek")


def _valid_avatar_id(avatar_id: str | None) -> str:
    aid = _LEGACY_AVATAR_MAP.get(str(avatar_id or ""), str(avatar_id or ""))
    return aid if (aid == "custom" or aid in _CATALOG_BY_ID) else DEFAULT_AVATAR_ID


def _valid_avatar_style(style: str | None) -> str:
    return "chibi" if str(style or "").strip().lower() == "chibi" else "standard"


EXPRESSION_NAMES: tuple[str, ...] = ("neutral", "blink", "happy", "shy", "sleepy", "surprised", "wink")

_MOOD_TO_EXPRESSION: dict[str, str] = {
    "calm": "neutral",
    "focused": "neutral",
    "cheering": "happy",
    "cozy_tired": "sleepy",
    "alert": "surprised",
    "thinking": "neutral",
}

_ACTION_TO_EXPRESSION: dict[str, str] = {
    "neutral": "neutral",
    "blink": "blink",
    "happy": "happy",
    "happy_hop": "happy",
    "cheer_wiggle": "happy",
    "shy": "shy",
    "shy_blush": "shy",
    "sleepy": "sleepy",
    "sleepy_nod": "sleepy",
    "surprised": "surprised",
    "shock_shake": "surprised",
    "wink": "wink",
    "head_tilt": "wink",
}

_PIX_CACHE: dict[tuple, QPixmap] = {}
_CUTOUT_CACHE: dict[int, bool] = {}
_EXPR_MANIFEST: dict[str, list[int]] | None = None


def _valid_expression(expr: str | None) -> str:
    e = str(expr or "neutral").strip().lower()
    return e if e in EXPRESSION_NAMES else "neutral"


def _load_expr_manifest() -> dict[str, list[int]]:
    global _EXPR_MANIFEST
    if _EXPR_MANIFEST is None:
        mpath = avatars_dir() / "expressions" / "manifest.json"
        if mpath.is_file():
            try:
                data = json.loads(mpath.read_text(encoding="utf-8"))
                _EXPR_MANIFEST = data if isinstance(data, dict) else {}
            except Exception:
                _EXPR_MANIFEST = {}
        else:
            _EXPR_MANIFEST = {}
    return _EXPR_MANIFEST


def has_expression_pack(avatar_id: str, style: str | None = None) -> bool:
    """True when real hand-drawn facial expression patches exist for ``avatar_id`` in ``style``."""
    aid = _valid_avatar_id(avatar_id)
    if aid == "custom":
        return False
    st = _valid_avatar_style(style if style is not None else active_avatar_style())
    key = f"{st}/{aid}"
    if key in _load_expr_manifest():
        return (avatars_dir() / "expressions" / st / aid / "happy.png").is_file()
    return False


def _placeholder_pixmap() -> QPixmap:
    """Drawn fallback if even the bundled PNG is missing (never crash the UI)."""
    pm = QPixmap(360, 480)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(COLORS["line"]), 8))
    p.setBrush(QColor("#FFE9D6"))
    p.drawEllipse(QPointF(180, 150), 110, 110)
    p.setBrush(QColor(COLORS["brand_soft"]))
    p.drawRoundedRect(QRectF(70, 270, 220, 220), 90, 90)
    p.setBrush(QColor(COLORS["line"]))
    p.drawEllipse(QPointF(140, 160), 12, 18)
    p.drawEllipse(QPointF(220, 160), 12, 18)
    p.end()
    return pm


def resolve_avatar_pixmap(
    avatar_id: str,
    custom_path: str | None = None,
    style: str | None = None,
    expression: str = "neutral",
) -> QPixmap:
    """Full-resolution transparent 2D character PNG for ``avatar_id`` in ``standard`` or ``chibi`` style,
    with optional pixel-locked hand-drawn facial expression (``neutral``, ``blink``, ``happy``, ``shy``,
    ``sleepy``, ``surprised``, ``wink``)."""
    if avatar_id == "custom" and custom_path and os.path.isfile(custom_path):
        try:
            mtime = os.path.getmtime(custom_path)
        except OSError:
            mtime = 0.0
        key = ("custom", os.path.abspath(custom_path), mtime)
        cached = _PIX_CACHE.get(key)
        if cached is not None:
            return cached
        img = QImage(custom_path)
        if not img.isNull():
            if img.height() > 1400 or img.width() > 1400:
                img = img.scaled(1400, 1400, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            pm = QPixmap.fromImage(img)
            _PIX_CACHE[key] = pm
            return pm
    st = _valid_avatar_style(style if style is not None else active_avatar_style())
    meta = _CATALOG_BY_ID.get(_valid_avatar_id(avatar_id), _CATALOG_BY_ID[DEFAULT_AVATAR_ID])
    if meta["id"] == "none":
        pm = QPixmap(64, 64)
        pm.fill(Qt.GlobalColor.transparent)
        return pm
    expr = _valid_expression(expression)

    base_key = ("bundled", meta["id"], st)
    base_pm = _PIX_CACHE.get(base_key)
    if base_pm is None:
        base_dir = avatars_dir()
        path = (base_dir / "chibi" / meta["filename"]) if st == "chibi" else (base_dir / meta["filename"])
        if not path.is_file():
            path = base_dir / meta["filename"]
        base_pm = QPixmap(str(path))
        if base_pm.isNull():
            base_pm = _placeholder_pixmap()
        _PIX_CACHE[base_key] = base_pm

    if expr == "neutral":
        return base_pm

    expr_key = ("bundled_expr", meta["id"], st, expr)
    cached_expr = _PIX_CACHE.get(expr_key)
    if cached_expr is not None:
        return cached_expr

    manifest = _load_expr_manifest()
    mkey = f"{st}/{meta['id']}"
    rect = manifest.get(mkey)
    patch_path = avatars_dir() / "expressions" / st / meta["id"] / f"{expr}.png"
    if rect and len(rect) == 4 and patch_path.is_file():
        patch_pm = QPixmap(str(patch_path))
        if not patch_pm.isNull():
            composed = base_pm.copy()
            painter = QPainter(composed)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.drawPixmap(int(rect[0]), int(rect[1]), patch_pm)
            painter.end()
            _PIX_CACHE[expr_key] = composed
            return composed

    return base_pm


def is_cutout(pm: QPixmap) -> bool:
    """True when the image has transparent corners (a real cut-out character) → may pop out of the badge."""
    key = pm.cacheKey()
    if key in _CUTOUT_CACHE:
        return _CUTOUT_CACHE[key]
    result = False
    if pm.hasAlphaChannel() and not pm.isNull():
        img = pm.toImage()
        w, h = img.width() - 1, img.height() - 1
        result = all(img.pixelColor(x, y).alpha() < 16 for x, y in ((0, 0), (w, 0), (0, h // 3), (w, h // 3)))
    _CUTOUT_CACHE[key] = result
    return result


_FACE_CACHE: dict[int, tuple[float, float, float]] = {}
_ALPHA_MASK = bytes(1 if i > 40 else 0 for i in range(256))


def _auto_face(pm: QPixmap) -> tuple[float, float, float]:
    """Locate the head of a cut-out character from its alpha mask (works for any bundled / custom PNG).

    Takes the opaque silhouette's top, measures the head width on rows 6–20 % down the figure and
    returns (centre x, centre y, radius) in source pixels.
    """
    key = pm.cacheKey()
    cached = _FACE_CACHE.get(key)
    if cached is not None:
        return cached
    img = pm.toImage().convertToFormat(QImage.Format.Format_Alpha8)
    w, h = img.width(), img.height()
    step = max(1, min(w, h) // 220)
    bpl = img.bytesPerLine()
    raw = bytes(img.constBits())
    spans: list[tuple[int, int, int]] = []  # (y, left, right)
    for y in range(0, h, step):
        row = raw[y * bpl : y * bpl + w : step].translate(_ALPHA_MASK)
        left = row.find(b"\x01")
        if left >= 0:
            spans.append((y, left * step, row.rfind(b"\x01") * step))
    if not spans:
        result = (w * 0.5, h * 0.3, min(w, h) * 0.3)
    else:
        max_w = max((right - left) for _y, left, right in spans)
        # Skip thin top ahoge/ears (< 30% of max silhouette width) so circular face crops center on eyes!
        head_spans = [s for s in spans if (s[2] - s[1]) >= max_w * 0.30] or spans
        top, bottom = head_spans[0][0], spans[-1][0]
        fig_h = max(1, bottom - top)
        band = [s for s in head_spans if top + fig_h * 0.10 <= s[0] <= top + fig_h * 0.28] or head_spans[:5]
        widths = sorted(right - left for _y, left, right in band)
        mids = sorted((left + right) / 2 for _y, left, right in band)
        head_w = widths[len(widths) // 2]
        fr = max(8.0, min(head_w * 0.46, fig_h * 0.30))
        result = (mids[len(mids) // 2], top + fr * 1.18, fr)
    _FACE_CACHE[key] = result
    return result


def _face_geometry(avatar_id: str, pm: QPixmap) -> tuple[float, float, float]:
    """Face centre (px) and radius (px) inside the source pixmap."""
    if avatar_id == "custom" and not is_cutout(pm):  # framed photo / illustration: centre crop
        return pm.width() * 0.5, pm.height() * 0.45, min(pm.width(), pm.height()) * 0.42
    return _auto_face(pm)


def paint_face_badge(p: QPainter, center: QPointF, radius: float, avatar_id: str, custom_path: str | None,
                     mood: str = "calm", ring: float = 2.0, depth: float = 0.0, bob: float = 0.0,
                     style: str | None = None, expression: str | None = None,
                     force_companion: bool = False) -> None:
    """Circular cropped cute anime face portrait (Companion) or clean vendor brand badge (Standard)."""
    if not force_companion and active_ui_mode() == "standard":
        paint_vendor_badge(p, center, radius, avatar_id, framed=True, shape="circle", ring=ring, depth=depth)
        return
    if avatar_id == "none":
        p.save()
        p.setPen(QPen(QColor(COLORS["brand"]), max(2, radius / 6)))
        p.drawEllipse(center, radius * .82, radius * .82)
        p.drawLine(center + QPointF(-radius*.38, 0), center + QPointF(radius*.38, 0))
        p.drawLine(center + QPointF(0, -radius*.38), center + QPointF(0, radius*.38))
        p.restore()
        return
    meta = avatar_meta(avatar_id)
    pal = MOOD_PALETTES.get(mood, MOOD_PALETTES["calm"])
    expr = _valid_expression(expression) if expression is not None else "neutral"
    pm = resolve_avatar_pixmap(avatar_id, custom_path, style=style, expression=expr)
    ink = QColor(COLORS["line"])
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    if depth > 0:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        p.drawEllipse(QPointF(center.x(), center.y() + depth), radius, radius)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(blend(meta["soft_bg"], pal["soft"], 0.35))
    p.drawEllipse(center, radius, radius)
    clip = QPainterPath()
    clip.addEllipse(center, radius - ring / 2, radius - ring / 2)
    p.setClipPath(clip)
    # Bundled expressions are patched onto the neutral silhouette, so reuse its cached face bounds.
    base_pm = pm if expr == "neutral" or avatar_id == "custom" else resolve_avatar_pixmap(
        avatar_id, custom_path, style=style, expression="neutral"
    )
    fx, fy, fr = _face_geometry(avatar_id, base_pm)
    st = _valid_avatar_style(style if style is not None else active_avatar_style())
    zoom = 1.04 if st == "chibi" else 1.12
    scale = (radius * zoom) / max(1.0, fr)
    tw, th = pm.width() * scale, pm.height() * scale
    x = center.x() - fx * scale
    y = center.y() + radius * (0.06 if st == "chibi" else 0.10) - fy * scale + bob
    p.drawPixmap(QRectF(x, y, tw, th), pm, QRectF(pm.rect()))
    p.setClipping(False)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(ink, ring))
    p.drawEllipse(center, radius - ring / 2, radius - ring / 2)
    p.restore()


def avatar_face_pixmap(avatar_id: str, custom_path: str | None = None, size: int = 64, mood: str = "calm",
                       dpr: float = 2.0, style: str | None = None, force_companion: bool = False) -> QPixmap:
    """Static circular face-badge pixmap (for settings previews, menus, etc.)."""
    px = max(8, int(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.scale(dpr, dpr)
    paint_face_badge(p, QPointF(size / 2, size / 2), size / 2 - 1, avatar_id, custom_path, mood,
                     ring=2.0, style=style, force_companion=force_companion)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


# ---------------------------------------------------------------------------
# App-wide active avatar & style (so every companion instance stays in sync)
# ---------------------------------------------------------------------------
class _AvatarHub(QObject):
    changed = Signal(str, str)  # avatar_id, custom_path ("" when none)
    style_changed = Signal(str)  # "standard" | "chibi"
    mode_changed = Signal(str)  # "standard" | "companion"


_HUB: _AvatarHub | None = None
_ACTIVE: list = [DEFAULT_AVATAR_ID, None]
_ACTIVE_STYLE: str = "standard"
_ACTIVE_UI_MODE: str = "standard"


def avatar_hub() -> _AvatarHub:
    global _HUB
    if _HUB is None:
        _HUB = _AvatarHub()
    return _HUB


def active_avatar() -> tuple[str, str | None]:
    return _ACTIVE[0], _ACTIVE[1]


def active_avatar_style() -> str:
    return _ACTIVE_STYLE


def active_ui_mode() -> str:
    return _ACTIVE_UI_MODE


def set_active_ui_mode(mode: str | None) -> None:
    """Switch globally between 'standard' (vendor icons, no AI-chan) and 'companion' (AI-chan)."""
    global _ACTIVE_UI_MODE
    um = normalize_ui_mode(mode)
    if um == _ACTIVE_UI_MODE:
        return
    _ACTIVE_UI_MODE = um
    avatar_hub().mode_changed.emit(um)


def set_active_avatar_style(style: str | None) -> None:
    """Switch globally between 'standard' (立绘风格) and 'chibi' (Q版萌系)."""
    global _ACTIVE_STYLE
    st = _valid_avatar_style(style)
    if st == _ACTIVE_STYLE:
        return
    _ACTIVE_STYLE = st
    avatar_hub().style_changed.emit(st)


def set_active_avatar(avatar_id: str | None, custom_path: str | None = None, style: str | None = None) -> None:
    """Switch the active 2D AI-chan everywhere (all MotePetWidget / MoteOrbAvatar instances follow)."""
    global _ACTIVE_STYLE
    aid = _valid_avatar_id(avatar_id)
    path = custom_path or None
    style_did_change = False
    if style is not None:
        st = _valid_avatar_style(style)
        if st != _ACTIVE_STYLE:
            _ACTIVE_STYLE = st
            style_did_change = True
    avatar_did_change = [aid, path] != _ACTIVE
    if avatar_did_change:
        _ACTIVE[0], _ACTIVE[1] = aid, path
        avatar_hub().changed.emit(aid, path or "")
    if style_did_change:
        avatar_hub().style_changed.emit(_ACTIVE_STYLE)


def persona_whisper_text(avatar_id: str | None, mood: str = "calm", lang: str = "zh") -> str:
    """Return immediate community-lore persona quote for ``avatar_id`` and ``mood``."""
    try:
        from backend.app.pet_engine import persona_whisper

        zh, en = persona_whisper(_valid_avatar_id(avatar_id), mood)
        return en if str(lang).startswith("en") else zh
    except Exception:
        return "What would you like to start with?" if str(lang).startswith("en") else "今天想先做什么？"


# ---------------------------------------------------------------------------
# Animated companion
# ---------------------------------------------------------------------------
_SIZE_MAP = {"stage": 236, "hero": 124, "compact": 86, "mini": 40}
_STANDARD_SIZE_MAP = {"stage": 80, "hero": 64, "compact": 44, "mini": 36}
# badge centre-y (×h), badge radius (×w), visible fraction of the character height, gentle breath bob (px)
_LAYOUT = {
    "stage": (0.585, 0.385, 1.00, 1.5),
    "hero": (0.56, 0.40, 0.60, 1.1),
    "compact": (0.56, 0.40, 0.60, 0.9),
}
# breath period (s), bob period (s), bob multiplier — calm, poised vertical breathing (NO sideways wobbling)
_MOOD_MOTION: dict[str, tuple[float, float, float]] = {
    "calm": (4.4, 3.8, 0.85),
    "focused": (4.0, 4.4, 0.60),
    "cheering": (2.8, 2.6, 1.05),
    "cozy_tired": (5.8, 5.4, 0.55),
    "alert": (2.6, 2.8, 0.70),
    "thinking": (3.8, 4.0, 0.70),
}
_JUMP = 0.38


class MotePetWidget(QWidget):
    """2D anime AI-chan companion with real hand-drawn facial expressions, natural blinking & poised breathing."""

    clicked = Signal()
    expression_changed = Signal(str)

    def __init__(self, size_mode: str = "stage", parent: QWidget | None = None):
        super().__init__(parent)
        self._size_mode = size_mode if size_mode in _SIZE_MAP else "stage"
        side = (_STANDARD_SIZE_MAP if active_ui_mode() == "standard" else _SIZE_MAP)[self._size_mode]
        self.setFixedSize(side, side)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.ArrowCursor if active_ui_mode() == "standard" else Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self._rng = random.Random()

        self._avatar_id, self._custom_path = active_avatar()
        self._avatar_style = active_avatar_style()
        self._pix = resolve_avatar_pixmap(self._avatar_id, self._custom_path, style=self._avatar_style, expression="neutral")
        self._cutout = is_cutout(self._pix)
        self._scaled_cache: dict[tuple, QPixmap] = {}
        avatar_hub().changed.connect(self._on_hub_changed)
        avatar_hub().style_changed.connect(self._on_style_changed)
        avatar_hub().mode_changed.connect(self._on_mode_changed)

        self._mood = "calm"
        self._mood_t = 1.0
        self._mood_from = QColor(MOOD_PALETTES["calm"]["soft"])

        # Real hand-drawn expression state machine (natural blink + smooth cross-fade)
        self._expr_locked: str | None = None
        self._expr_override: str | None = None
        self._expr_override_until: float = -1.0
        self._expr_cur: str = "neutral"
        self._expr_prev: str = "neutral"
        self._expr_fade: float = 1.0
        self._expr_fade_dur: float = 0.11

        self._clock = QElapsedTimer()
        self._clock.start()
        self._last = 0.0
        self._now = 0.0
        self._breath = 0.0
        self._bob = self._rng.uniform(0, _TAU)
        self._hover = 0.0
        self._hover_target = 0.0
        self._pressed = False
        self._sq = 0.0
        self._sq_v = 0.0
        self._jump_t = -1.0
        self._action_kind = ""
        self._action_t = -1.0
        self._action_dur = 0.55
        self._blink_rem = 0.0
        self._blink_double = False
        self._next_blink = self._rng.uniform(2.5, 4.8)
        self._pat_cycle = 0
        self._particles: list[dict] = []
        self._next_ambient = 0.8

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

    def avatar_id(self) -> str:
        return self._avatar_id

    def custom_path(self) -> str | None:
        return self._custom_path

    def expression(self) -> str:
        return self._expr_cur

    def locked_expression(self) -> str | None:
        return self._expr_locked

    def _base_expression(self) -> str:
        if self._expr_locked:
            return self._expr_locked
        if self._expr_override and self._now < self._expr_override_until:
            return self._expr_override
        return _MOOD_TO_EXPRESSION.get(self._mood, "neutral")

    def _effective_expression(self) -> str:
        base = self._base_expression()
        if self._blink_rem > 0.0 and base == "neutral":
            return "blink"
        return base

    def _apply_displayed_expression(self, target: str, *, fast: bool = False) -> None:
        target = _valid_expression(target)
        if target == self._expr_cur:
            return
        self._expr_prev = self._expr_cur
        self._expr_cur = target
        self._expr_fade_dur = 0.045 if (fast or target == "blink" or self._expr_prev == "blink") else 0.11
        self._expr_fade = 1.0 if reduced_motion() else 0.0
        self.expression_changed.emit(target)

    def set_avatar(self, avatar_id: str, custom_path: str | None = None, style: str | None = None) -> None:
        aid = _valid_avatar_id(avatar_id)
        path = custom_path or None
        st = _valid_avatar_style(style if style is not None else active_avatar_style())
        if aid == self._avatar_id and path == self._custom_path and st == self._avatar_style:
            return
        self._avatar_id, self._custom_path, self._avatar_style = aid, path, st
        self._pix = resolve_avatar_pixmap(aid, path, style=st, expression="neutral")
        self._cutout = is_cutout(self._pix)
        self._scaled_cache.clear()
        self._sq_v -= 1.2  # crisp subtle pop on avatar swap
        self._burst(4, hearts=False)
        self.update()

    def _on_hub_changed(self, avatar_id: str, custom_path: str) -> None:
        self.set_avatar(avatar_id, custom_path or None, self._avatar_style)

    def _on_style_changed(self, style: str) -> None:
        self.set_avatar(self._avatar_id, self._custom_path, style)

    def _on_mode_changed(self, _mode: str) -> None:
        std = active_ui_mode() == "standard"
        side = (_STANDARD_SIZE_MAP if std else _SIZE_MAP)[self._size_mode]
        if self._size_mode != "stage" or std:
            self.setFixedSize(side, side)
        self.setCursor(Qt.CursorShape.ArrowCursor if std else Qt.CursorShape.PointingHandCursor)
        if std:
            self._timer.stop()
            self._particles.clear()
        elif self._animated and self.isVisible():
            self._start_timer()
        self.update()

    def set_mood(self, mood: str) -> None:
        mood = mood if mood in MOOD_PALETTES else "calm"
        if mood == self._mood:
            return
        self._mood_from = self._backdrop_mood_color()
        self._mood_t = 1.0 if reduced_motion() else 0.0
        self._mood = mood
        self._sq_v -= 0.7
        if mood == "cheering":
            self._burst(5, hearts=False)
        self._apply_displayed_expression(self._effective_expression())
        self.update()

    def set_expression(self, expr: str | None, *, hold_seconds: float | None = None, animate: bool = True) -> None:
        """Switch to a real hand-drawn facial expression.

        - ``expr=None`` or ``"neutral"`` clears any locked/timed expression back to mood default.
        - ``hold_seconds=None`` locks the expression until cleared/toggled again.
        - ``hold_seconds>0`` displays the expression temporarily, then smoothly cross-fades back.
        """
        if active_ui_mode() == "standard":
            return
        if expr is None or str(expr).strip().lower() in ("", "neutral", "auto"):
            self._expr_locked = None
            self._expr_override = None
            self._expr_override_until = -1.0
            self._apply_displayed_expression(self._effective_expression())
            self.update()
            return

        mapped = _ACTION_TO_EXPRESSION.get(str(expr).strip().lower(), _valid_expression(expr))
        self._blink_rem = 0.0
        if hold_seconds is None:
            self._expr_locked = mapped
            self._expr_override = None
            self._expr_override_until = -1.0
        else:
            self._expr_locked = None
            self._expr_override = mapped
            self._expr_override_until = self._now + max(0.3, float(hold_seconds))
        self._apply_displayed_expression(mapped)
        if reduced_motion() and hold_seconds is not None:
            # Timed expressions must still clear without the animation loop.
            until = self._expr_override_until
            def release():
                if self._expr_override_until == until and self._expr_override == mapped:
                    self.set_expression(None)
            QTimer.singleShot(int(max(.3, hold_seconds)*1000), self, release)
        elif animate and not reduced_motion():
            self._trigger_expression_motion(mapped)
        self.update()

    def _trigger_expression_motion(self, expr: str) -> None:
        """Subtle, refined vertical-only response paired with each facial expression (NO sideways wobbling)."""
        self._action_kind = expr
        self._action_t = 0.0
        self._action_dur = {
            "shy": 0.52,
            "happy": 0.42,
            "wink": 0.34,
            "sleepy": 0.75,
            "surprised": 0.26,
        }.get(expr, 0.38)
        if expr == "happy":
            self._sq = 0.07
            self._sq_v = -1.6
            self._burst(3 if self._size_mode == "mini" else 6, hearts=False)
        elif expr == "shy":
            self._sq = 0.06
            self._sq_v = -0.6
            self._burst(2 if self._size_mode == "mini" else 5, hearts=True)
        elif expr == "wink":
            self._sq = 0.04
            self._sq_v = -1.0
            self._burst(2 if self._size_mode == "mini" else 4, hearts=False)
        elif expr == "surprised":
            self._sq = -0.05
            self._sq_v = 1.1
        elif expr == "sleepy":
            self._sq = 0.04
            self._sq_v = 0.2

    def trigger_bounce(self) -> None:
        """Click-to-pat: alternates cute real drawn facial expressions (shy -> happy -> wink) with gentle vertical cushion."""
        if active_ui_mode() == "standard":
            return
        seq = ("shy", "happy", "wink")
        expr = seq[self._pat_cycle % len(seq)]
        self._pat_cycle += 1
        self.set_expression(expr, hold_seconds=3.8, animate=True)

    def play_action(self, action: str) -> None:
        """Backwards-compatible trigger mapping action names or expression names to real drawn facial expressions."""
        expr = _ACTION_TO_EXPRESSION.get(str(action or "shy").strip().lower(), "shy")
        self.set_expression(expr, hold_seconds=4.2, animate=True)

    def set_animated(self, animated: bool) -> None:
        """Pause/resume the 60fps loop (e.g. battery saver)."""
        self._animated = bool(animated)
        if self._animated and self.isVisible():
            self._start_timer()
        else:
            self._timer.stop()
            self.update()

    def is_animated(self) -> bool:
        return self._animated

    # -------------------------------------------------------------- events
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._animated and active_ui_mode() != "standard":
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
        if active_ui_mode() == "standard":
            super().mousePressEvent(event)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self._sq = 0.0 if reduced_motion() else max(self._sq, 0.08)
            self._sq_v = 0.0
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if active_ui_mode() == "standard":
            super().mouseReleaseEvent(event)
            return
        if event.button() == Qt.MouseButton.RightButton and self.rect().contains(event.position().toPoint()):
            self.set_expression(self._rng.choice(("happy", "shy", "wink", "sleepy", "surprised")), hold_seconds=4.0)
            event.accept()
            return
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
        if reduced_motion():
            return
        self._last = self._clock.elapsed() / 1000.0
        if not self._timer.isActive():
            self._timer.start()

    def _backdrop_mood_color(self) -> QColor:
        t = self._mood_t * self._mood_t * (3 - 2 * self._mood_t)
        return blend(self._mood_from, MOOD_PALETTES[self._mood]["soft"], t)

    def _burst(self, count: int, hearts: bool) -> None:
        if reduced_motion():
            return
        side = float(self.width())
        palette = [QColor(COLORS["lemon"]), QColor(COLORS["sky"]), QColor(COLORS["mint"]), QColor("#FFFFFF")]
        for i in range(count):
            heart = hearts and (i % 2 == 0)
            # Spawn gracefully around the outer left/right halo so particles NEVER obscure her drawn face!
            side_sign = -1.0 if (i % 2 == 0) else 1.0
            ang = self._rng.uniform(-math.pi * 0.78, -math.pi * 0.22)
            speed = side * self._rng.uniform(0.28, 0.52)
            self._particles.append({
                "x": side / 2 + side_sign * self._rng.uniform(side * 0.28, side * 0.42),
                "y": side * self._rng.uniform(0.16, 0.44),
                "vx": side_sign * abs(math.cos(ang)) * speed * 0.45,
                "vy": math.sin(ang) * speed,
                "life": self._rng.uniform(0.85, 1.3),
                "age": 0.0,
                "size": side * (self._rng.uniform(0.032, 0.048) if heart else self._rng.uniform(0.026, 0.040)),
                "kind": "heart" if heart else "spark",
                "color": QColor(COLORS["coral"]) if heart else self._rng.choice(palette),
                "spin": self._rng.uniform(-3, 3),
                "sway": self._rng.uniform(0, _TAU),
            })

    def _ambient(self) -> None:
        side = float(self.width())
        if self._mood == "cheering":
            self._particles.append({
                "x": side * self._rng.uniform(0.12, 0.88), "y": side * self._rng.uniform(0.15, 0.55),
                "vx": 0.0, "vy": -side * 0.05, "life": 1.1, "age": 0.0, "size": side * self._rng.uniform(0.03, 0.05),
                "kind": "spark", "color": QColor(self._rng.choice([COLORS["lemon"], COLORS["peach"], "#FFFFFF"])),
                "spin": self._rng.uniform(-2, 2), "sway": 0.0,
            })
            self._next_ambient = self._now + self._rng.uniform(0.35, 0.7)
        elif self._mood == "cozy_tired":
            self._particles.append({
                "x": side * 0.70, "y": side * 0.30, "vx": side * 0.05, "vy": -side * 0.12, "life": 2.2, "age": 0.0,
                "size": side * 0.07, "kind": "z", "color": QColor(COLORS["lavender"]), "spin": 0.0,
                "sway": self._rng.uniform(0, _TAU),
            })
            self._next_ambient = self._now + 1.2
        else:
            self._next_ambient = self._now + 1.0

    def _tick(self) -> None:
        now = self._clock.elapsed() / 1000.0
        dt = max(0.0, min(0.05, now - self._last))
        self._last = now
        self._now = now
        breath_p, bob_p, _ = _MOOD_MOTION[self._mood]
        self._breath = (self._breath + dt * _TAU / breath_p) % _TAU
        self._bob = (self._bob + dt * _TAU / bob_p) % _TAU
        self._mood_t = min(1.0, self._mood_t + dt / 0.45)
        self._hover += (self._hover_target - self._hover) * min(1.0, dt * 9.0)

        stiffness, damping = 300.0, 11.0  # damped spring for squash & stretch
        self._sq_v += (-stiffness * self._sq - damping * self._sq_v) * dt
        self._sq += self._sq_v * dt
        if self._jump_t >= 0:
            self._jump_t += dt
            if self._jump_t >= _JUMP:
                self._jump_t = -1.0
                self._sq_v += 2.2  # landing squash

        if self._action_t >= 0:
            self._action_t += dt
            if self._action_t >= self._action_dur:
                self._action_t = -1.0
                self._action_kind = ""

        # Expire temporary expression overrides cleanly
        if self._expr_override and now >= self._expr_override_until:
            self._expr_override = None
            self._expr_override_until = -1.0

        # Natural periodic eye-blinking when neutral (zero body jitter, pure anime expression life!)
        if self._blink_rem > 0.0:
            self._blink_rem = max(0.0, self._blink_rem - dt)
            if self._blink_rem == 0.0 and self._blink_double:
                self._blink_double = False
                self._next_blink = now + 0.14
        elif now >= self._next_blink:
            if self._base_expression() == "neutral" and has_expression_pack(self._avatar_id, self._avatar_style):
                self._blink_rem = 0.135
                self._blink_double = self._rng.random() < 0.22
                self._next_blink = now + self._rng.uniform(3.0, 5.6)
            else:
                self._next_blink = now + self._rng.uniform(1.8, 3.2)

        self._apply_displayed_expression(self._effective_expression())
        if self._expr_fade < 1.0:
            self._expr_fade = min(1.0, self._expr_fade + dt / max(0.03, self._expr_fade_dur))

        if self._size_mode != "mini" and now >= self._next_ambient:
            self._ambient()

        side = float(self.width())
        alive = []
        for pt in self._particles:
            pt["age"] += dt
            if pt["age"] >= pt["life"]:
                continue
            if pt["kind"] == "heart":
                pt["vy"] += side * 0.10 * dt  # light gravity: hearts float up, then ease
                pt["vx"] *= 1 - 1.5 * dt
            elif pt["kind"] == "spark":
                pt["vy"] += side * 0.35 * dt
                pt["vx"] *= 1 - 1.2 * dt
            sway = math.sin(pt["sway"] + pt["age"] * 4) * side * 0.04 * dt if pt["kind"] == "z" else 0.0
            pt["x"] += pt["vx"] * dt + sway
            pt["y"] += pt["vy"] * dt
            alive.append(pt)
        self._particles = alive
        self.update()

    # ------------------------------------------------------------- painting
    def _scaled_pixmap(self, height: float, expression: str = "neutral") -> QPixmap:
        dpr = max(1.0, self.devicePixelRatioF())
        expr = _valid_expression(expression)
        src = resolve_avatar_pixmap(self._avatar_id, self._custom_path, style=self._avatar_style, expression=expr)
        key = (int(round(height)), dpr, src.cacheKey())
        cached = self._scaled_cache.get(key)
        if cached is None:
            if len(self._scaled_cache) > 16:
                self._scaled_cache.clear()
            pm = src.scaledToHeight(max(1, int(round(height * dpr))), Qt.TransformationMode.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            self._scaled_cache[key] = pm
            cached = pm
        return cached

    def paintEvent(self, _event) -> None:  # noqa: N802
        if active_ui_mode() == "standard":
            p = QPainter(self)
            w, h = float(self.width()), float(self.height())
            depth = 2.5 if w >= 38 else 1.5
            r = min(w, h) / 2.0 - 1.5 - depth / 2.0
            shape = "squircle" if self._size_mode in ("hero", "stage") else "circle"
            paint_vendor_badge(p, QPointF(w / 2.0, h / 2.0 - depth / 2.0), r, self._avatar_id,
                               framed=True, shape=shape, ring=2.0, depth=depth)
            p.end()
            return
        if self._avatar_id == "none":
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = float(self.width()), float(self.height())
        breath = math.sin(self._breath)
        _bp, _bobp, bob_mul = _MOOD_MOTION[self._mood]
        jump = 0.0
        if self._jump_t >= 0:
            jump = -math.sin(math.pi * self._jump_t / _JUMP)
        sq = max(-0.2, min(0.2, self._sq))

        if self._size_mode == "mini":
            self._paint_mini(p, w, h, breath, sq, jump)
            self._paint_particles(p)
            p.end()
            return

        cy_f, r_f, visible, amp = _LAYOUT[self._size_mode]
        meta = avatar_meta(self._avatar_id)
        ink = QColor(COLORS["line"])
        R = w * r_f
        cx, cy = w / 2, h * cy_f
        ring = 2.0 if self._size_mode != "stage" else 2.5

        # ---- hard sticker depth + pastel backdrop
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        p.drawEllipse(QPointF(cx, cy + 3.5), R, R)
        back = blend(meta["soft_bg"], self._backdrop_mood_color(), 0.45)
        back = blend(back, "#FFFFFF", 0.15 * self._hover)
        p.setBrush(back)
        p.drawEllipse(QPointF(cx, cy), R, R)
        circle = QPainterPath()
        circle.addEllipse(QPointF(cx, cy), R - ring / 2, R - ring / 2)
        p.save()
        p.setClipPath(circle)
        dot = QColor(meta["accent"])
        dot.setAlphaF(0.22)
        p.setBrush(dot)
        step = max(9.0, R / 4.2)
        yy = cy - R + step / 2
        row = 0
        while yy < cy + R:
            xx = cx - R + (step / 2 if row % 2 else 0)
            while xx < cx + R:
                p.drawEllipse(QPointF(xx, yy), R * 0.018 + 0.8, R * 0.018 + 0.8)
                xx += step
            yy += step
            row += 1
        floor = QColor("#FFFFFF")
        floor.setAlphaF(0.55)
        p.setBrush(floor)
        p.drawEllipse(QPointF(cx, cy + R * 0.92), R * 0.95, R * 0.30)  # paper floor highlight
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, ring))
        p.drawEllipse(QPointF(cx, cy), R - ring / 2, R - ring / 2)

        # little background doodles (stage only)
        if self._size_mode == "stage":
            tw = 0.5 + 0.5 * math.sin(self._now * 2.1)
            self._sticker_spark(p, cx - R * 1.02, cy - R * 0.55, R * (0.075 + 0.02 * tw), QColor(COLORS["lemon"]))
            self._sticker_spark(p, cx + R * 1.0, cy - R * 0.15, R * (0.055 + 0.02 * (1 - tw)), QColor(COLORS["sky"]))

        # ---- floating shadow on the floor (flat, un-blurred)
        lift = (0.5 + 0.5 * math.sin(self._bob)) * bob_mul + (-jump) * 2.2 + self._hover * 0.6
        sh = QColor(ink)
        sh.setAlphaF(0.10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sh)
        p.save()
        p.setClipPath(circle)
        sw = R * (0.95 - 0.10 * min(1.0, lift / 2.0))
        p.drawEllipse(QPointF(cx, cy + R * 0.94), sw, R * 0.13)
        p.restore()

        # ---- the 2D character (pop-out above the badge centre, cut by the lower arc)
        pix_h_logical = ((cy + R) - h * 0.035) / visible
        pm_cur = self._scaled_pixmap(pix_h_logical, self._expr_cur)
        dpr = pm_cur.devicePixelRatio()
        pw, ph = pm_cur.width() / dpr, pm_cur.height() / dpr
        fx, fy, fr = _face_geometry(self._avatar_id, self._pix)
        face_x_frac = fx / max(1, self._pix.width())
        face_y_frac = fy / max(1, self._pix.height())
        face_r_frac = fr / max(1, self._pix.height())

        # Refined, poised vertical-only micro-motion (ZERO goofy left-right cardboard wobbling!)
        extra_dy = 0.0
        if self._action_t >= 0 and self._action_dur > 0:
            au = min(1.0, self._action_t / self._action_dur)
            env = math.sin(math.pi * au)
            if self._action_kind == "shy":
                extra_dy += h * 0.016 * env  # soft head-pat cushion dip
            elif self._action_kind == "happy":
                extra_dy -= h * 0.032 * env  # single crisp happy hop
            elif self._action_kind == "wink":
                extra_dy -= h * 0.015 * env  # gentle playful lift
            elif self._action_kind == "sleepy":
                extra_dy += h * 0.015 * env  # soft drowsy settle
            elif self._action_kind == "surprised":
                extra_dy -= h * 0.026 * env  # single crisp startle pop

        bob = -amp * bob_mul * (0.5 + 0.5 * math.sin(self._bob)) - self._hover * 1.4 + jump * h * 0.04 + extra_dy
        top = h * 0.035 + amp * 0.5 + bob
        if visible >= 1.0:
            top = (cy + R) - ph + R * 0.06 + bob
        x = cx - face_x_frac * pw
        bsx = 1 + 0.005 * breath + sq * 0.45
        bsy = 1 + 0.009 * breath - sq * 0.65
        anchor = QPointF(cx, cy + R)

        if self._cutout:
            clip = QPainterPath()
            clip.addRect(QRectF(0, 0, w, cy))
            clip = clip.united(circle)
        else:
            clip = circle
        p.save()
        p.setClipPath(clip)
        p.translate(anchor)
        p.scale(bsx, bsy)
        p.translate(-anchor.x(), -anchor.y())
        if self._expr_fade < 0.99 and self._expr_prev != self._expr_cur:
            pm_prev = self._scaled_pixmap(pix_h_logical, self._expr_prev)
            p.drawPixmap(QPointF(x, top), pm_prev)
            p.save()
            p.setOpacity(self._expr_fade)
            p.drawPixmap(QPointF(x, top), pm_cur)
            p.restore()
        else:
            p.drawPixmap(QPointF(x, top), pm_cur)

        # Only draw fallback vector face doodles for custom user-imported PNGs lacking hand-drawn expressions
        if self._size_mode != "mini" and not has_expression_pack(self._avatar_id, self._avatar_style):
            self._paint_expression_overlay(
                p,
                x + face_x_frac * pw,
                top + face_y_frac * ph,
                max(10.0, face_r_frac * ph),
            )
        p.restore()

        # crisp lower arc redrawn over the character body (sticker cut line)
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(ink, ring)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        rect = QRectF(cx - R + ring / 2, cy - R + ring / 2, 2 * R - ring, 2 * R - ring)
        p.drawArc(rect, 180 * 16, 180 * 16)

        # ---- mood doodles + corner sticker
        self._paint_mood_extras(p, cx, cy, R)
        self._paint_mood_sticker(p, cx + R * 0.80, cy + R * 0.66, max(9.0, R * 0.21))
        self._paint_particles(p)
        p.end()

    def _paint_mini(self, p: QPainter, w: float, h: float, breath: float, sq: float, jump: float) -> None:
        c = QPointF(w / 2, h / 2 - 1 + jump * 2.0)
        r = w / 2 - 2.5
        p.save()
        p.translate(c)
        p.scale(1 + sq * 0.6 + 0.01 * breath, 1 - sq * 0.6 + 0.01 * breath)
        p.translate(-c.x(), -c.y())
        bob = math.sin(self._bob) * 0.45
        paint_face_badge(
            p, c, r, self._avatar_id, self._custom_path, self._mood,
            ring=2.0, depth=2.0, bob=bob, expression=self._expr_cur,
        )
        p.restore()
        pal = MOOD_PALETTES[self._mood]  # tiny mood dot
        p.setPen(QPen(QColor(COLORS["line"]), 1.5))
        p.setBrush(QColor(pal["accent"]))
        p.drawEllipse(QPointF(w - 6.5, h - 7.5), 4.2, 4.2)

    def _sticker_spark(self, p: QPainter, x: float, y: float, size: float, color: QColor) -> None:
        p.save()
        p.setPen(QPen(QColor(COLORS["line"]), max(1.2, size * 0.18)))
        p.setBrush(color)
        p.drawPath(sparkle_path(x, y, size, 0.24))
        p.restore()

    def _paint_mood_sticker(self, p: QPainter, x: float, y: float, r: float) -> None:
        pal = MOOD_PALETTES[self._mood]
        ink = QColor(COLORS["line"])
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        p.drawEllipse(QPointF(x, y + 2), r, r)
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(ink, 2))
        p.drawEllipse(QPointF(x, y), r, r)
        size = int(r * 1.15)
        pm = icon_pixmap(pal.get("icon", "sparkle"), pal["accent"], size)
        p.drawPixmap(QRectF(x - size / 2, y - size / 2, size, size), pm, QRectF(pm.rect()))
        p.restore()

    def _paint_expression_overlay(self, p: QPainter, face_x: float, face_y: float, face_r: float) -> None:
        """Crisp 2D anime differential expressions (blush ///, sweatdrop, shock lines, notes, lightbulb)."""
        t = self._now
        act = self._action_kind if self._action_t >= 0 else ""
        blush_on = (act in ("shy_blush", "happy_hop", "cheer_wiggle")) or (self._mood == "cheering")
        sweat_on = (act in ("sleepy_nod", "shock_shake")) or (self._mood in ("cozy_tired", "alert"))
        shock_on = (act == "shock_shake") or (self._mood == "alert")
        notes_on = (act in ("happy_hop", "cheer_wiggle")) or (self._mood == "cheering")
        bulb_on = (act == "head_tilt")

        p.save()
        # 1. Twin pink anime cheek blushes (soft oval + crisp /// manga hatch lines)
        if blush_on:
            alpha = 0.85 if act == "shy_blush" else 0.58
            for side in (-1.0, 1.0):
                bx = face_x + side * face_r * 0.46
                by = face_y + face_r * 0.22
                rw, rh = face_r * 0.22, face_r * 0.11
                pink = QColor("#FF6E91")
                pink.setAlphaF(alpha * 0.48)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(pink)
                p.drawEllipse(QPointF(bx, by), rw, rh)
                stroke = QColor("#FF4778")
                stroke.setAlphaF(alpha * 0.85)
                p.setPen(QPen(stroke, max(1.1, face_r * 0.045), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                for k in (-1, 0, 1):
                    ox = bx + k * rw * 0.42
                    p.drawLine(QPointF(ox - rw * 0.14, by + rh * 0.55), QPointF(ox + rw * 0.14, by - rh * 0.55))

        # 2. Classic 2D manga blue sweatdrop near temple
        if sweat_on:
            sx = face_x + face_r * 0.78
            sy = face_y - face_r * 0.22 + math.sin(t * 4.5) * 1.6
            dr = max(4.2, face_r * 0.20)
            drop = QPainterPath()
            drop.moveTo(sx, sy - dr * 1.15)
            drop.cubicTo(sx + dr * 0.9, sy, sx + dr * 0.85, sy + dr, sx, sy + dr)
            drop.cubicTo(sx - dr * 0.85, sy + dr, sx - dr * 0.9, sy, sx, sy - dr * 1.15)
            p.setPen(QPen(QColor("#2D4F85"), 1.3))
            p.setBrush(QColor("#82D4FF"))
            p.drawPath(drop)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 230))
            p.drawEllipse(QPointF(sx - dr * 0.22, sy + dr * 0.22), dr * 0.22, dr * 0.28)

        # 3. Manga shock vibration lines (( )) flanking head
        if shock_on:
            p.setPen(QPen(QColor(COLORS["coral"]), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for side in (-1.0, 1.0):
                for ring_i in (0, 1):
                    rad = face_r * (1.02 + ring_i * 0.18)
                    rect = QRectF(face_x - rad, face_y - rad * 0.65, rad * 2, rad * 1.3)
                    start_deg = 152 if side < 0 else -28
                    p.drawArc(rect, start_deg * 16, 56 * 16)

        # 4. Bouncing manga ♪ ♫ music notes when cheering / happy
        if notes_on:
            f = QFont(self.font())
            f.setBold(True)
            f.setPixelSize(max(11, int(face_r * 0.42)))
            p.setFont(f)
            for idx, (sym, ox, oy, col) in enumerate((
                ("♪", -face_r * 0.98, -face_r * 0.55, "#FF5E7E"),
                ("♫", face_r * 0.82, -face_r * 0.72, "#2EB897"),
            )):
                dy = math.sin(t * 6.0 + idx * 1.8) * 3.0
                p.setPen(QColor(col))
                p.drawText(QPointF(face_x + ox, face_y + oy + dy), sym)

        # 5. Curious manga lightbulb pop on head-tilt
        if bulb_on:
            lx = face_x + face_r * 0.82
            ly = face_y - face_r * 0.92
            lr = max(5.5, face_r * 0.22)
            p.setPen(QPen(QColor(COLORS["line"]), 1.4))
            p.setBrush(QColor(COLORS["lemon"]))
            p.drawEllipse(QPointF(lx, ly), lr, lr)
            p.setBrush(QColor("#CBD5E1"))
            p.drawRoundedRect(QRectF(lx - lr * 0.45, ly + lr * 0.75, lr * 0.9, lr * 0.45), 1.5, 1.5)
            p.setPen(QPen(QColor("#FFB800"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for ang in (-135, -90, -45):
                rad_a = math.radians(ang)
                p.drawLine(
                    QPointF(lx + math.cos(rad_a) * lr * 1.3, ly + math.sin(rad_a) * lr * 1.3),
                    QPointF(lx + math.cos(rad_a) * lr * 1.85, ly + math.sin(rad_a) * lr * 1.85),
                )
        p.restore()

    def _paint_mood_extras(self, p: QPainter, cx: float, cy: float, R: float) -> None:
        ink = QColor(COLORS["line"])
        t = self._now
        if self._mood == "thinking":
            bx, by = cx + R * 0.78, cy - R * 0.95
            p.save()
            p.setPen(QPen(ink, 2))
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(bx - R * 0.30, by - R * 0.17, R * 0.60, R * 0.34), R * 0.17, R * 0.17)
            p.drawEllipse(QPointF(bx - R * 0.30, by + R * 0.24), R * 0.05, R * 0.05)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(MOOD_PALETTES["thinking"]["accent"]))
            for i in range(3):
                lift = max(0.0, math.sin(t * 5 - i * 0.7)) * R * 0.04
                p.drawEllipse(QPointF(bx - R * 0.14 + i * R * 0.14, by - lift), R * 0.045, R * 0.045)
            p.restore()
        elif self._mood == "alert":
            pulse = 1 + 0.12 * max(0.0, math.sin(t * 7))
            x, y = cx - R * 0.86, cy - R * 0.78
            rr = R * 0.15 * pulse
            p.save()
            p.setPen(QPen(ink, 2))
            p.setBrush(QColor(COLORS["coral"]))
            p.drawEllipse(QPointF(x, y), rr, rr)
            f = QFont(self.font())
            f.setBold(True)
            f.setPixelSize(max(8, int(rr * 1.5)))
            p.setFont(f)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(x - rr, y - rr, 2 * rr, 2 * rr), Qt.AlignmentFlag.AlignCenter, "!")
            p.restore()
        elif self._mood == "focused":
            x, y = cx - R * 0.92, cy - R * 0.70
            p.save()
            p.setPen(QPen(ink, 2))
            p.setBrush(QColor(COLORS["sky_soft"]))
            p.drawEllipse(QPointF(x, y), R * 0.13, R * 0.13)
            p.setBrush(QColor(COLORS["sky"]))
            p.drawEllipse(QPointF(x, y), R * 0.05, R * 0.05)
            p.restore()

    def _paint_particles(self, p: QPainter) -> None:
        if not self._particles:
            return
        ink = QColor(COLORS["line"])
        for pt in self._particles:
            u = pt["age"] / pt["life"]
            alpha = 1.0 if u < 0.6 else max(0.0, 1 - (u - 0.6) / 0.4)
            pop = min(1.0, pt["age"] / 0.12)
            size = pt["size"] * (0.5 + 0.5 * pop)
            p.save()
            p.setOpacity(alpha)
            p.translate(pt["x"], pt["y"])
            if pt["kind"] == "heart":
                p.rotate(math.degrees(math.sin(pt["sway"] + pt["age"] * 5) * 0.25))
                p.setPen(QPen(ink, max(1.2, size * 0.22)))
                p.setBrush(pt["color"])
                p.drawPath(heart_path(0, 0, size))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 210))
                p.drawEllipse(QPointF(-size * 0.42, -size * 0.25), size * 0.18, size * 0.13)
            elif pt["kind"] == "spark":
                p.rotate(pt["spin"] * pt["age"] * 57.3)
                p.setPen(QPen(ink, max(1.0, size * 0.2)))
                p.setBrush(pt["color"])
                p.drawPath(sparkle_path(0, 0, size * 1.3, 0.22))
            else:  # sleepy z
                f = QFont(self.font())
                f.setBold(True)
                f.setPixelSize(max(8, int(size * (1.2 + 0.6 * u))))
                p.setFont(f)
                p.setPen(pt["color"])
                p.drawText(QPointF(0, 0), "z")
            p.restore()


class MoteOrbAvatar(QWidget):
    """Lightweight *static* circular 2D AI-chan face portrait (no timer) — chat bubbles, dialogs, list rows.

    Signature: ``MoteOrbAvatar(size=38, mood="calm", avatar_id=None, custom_path=None, parent=None)``.
    ``avatar_id=None`` follows the app-wide active avatar (initially ``"ai_mint"``, see
    :func:`set_active_avatar`). For backwards compatibility a ``QWidget`` passed as the 3rd positional
    argument is treated as ``parent``.
    """

    def __init__(self, size: int = 38, mood: str = "calm", avatar_id=None, custom_path: str | None = None,
                 parent: QWidget | None = None, style: str | None = None, force_companion: bool = False):
        if isinstance(avatar_id, QWidget) and parent is None:
            parent, avatar_id = avatar_id, None
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._mood = mood if mood in MOOD_PALETTES else "calm"
        self._follow = avatar_id is None
        self._force_companion = bool(force_companion)
        self._style_override = _valid_avatar_style(style) if style is not None else None
        if avatar_id is None:
            self._avatar_id, self._custom_path = active_avatar()
        else:
            self._avatar_id, self._custom_path = _valid_avatar_id(str(avatar_id)), custom_path
        avatar_hub().changed.connect(self._on_hub_changed)
        avatar_hub().style_changed.connect(self._on_style_changed)
        avatar_hub().mode_changed.connect(self._on_mode_changed)

    def set_force_companion(self, force: bool) -> None:
        self._force_companion = bool(force)
        self.update()

    def _on_mode_changed(self, _mode: str) -> None:
        self.update()

    def set_mood(self, mood: str) -> None:
        self._mood = mood if mood in MOOD_PALETTES else "calm"
        self.update()

    def set_avatar(self, avatar_id: str, custom_path: str | None = None, style: str | None = None) -> None:
        self._avatar_id, self._custom_path = _valid_avatar_id(avatar_id), custom_path or None
        if style is not None:
            self._style_override = _valid_avatar_style(style)
        self.update()

    def set_style(self, style: str | None) -> None:
        self._style_override = _valid_avatar_style(style) if style is not None else None
        self.update()

    def avatar_id(self) -> str:
        return self._avatar_id

    def _on_hub_changed(self, avatar_id: str, custom_path: str) -> None:
        if self._follow:
            self.set_avatar(avatar_id, custom_path or None)

    def _on_style_changed(self, _style: str) -> None:
        if self._style_override is None:
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        w = float(self.width())
        depth = 2.0 if w >= 30 else 0.0
        r = w / 2 - 1.5 - depth / 2
        paint_face_badge(
            p, QPointF(w / 2, w / 2 - depth / 2), r, self._avatar_id, self._custom_path, self._mood,
            ring=2.0 if w >= 26 else 1.5, depth=depth, style=self._style_override,
            force_companion=self._force_companion,
        )
        if w >= 44 and (self._force_companion or active_ui_mode() != "standard"):
            pal = MOOD_PALETTES[self._mood]
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(COLORS["line"]), 1.5))
            p.setBrush(QColor(pal["accent"]))
            p.drawEllipse(QPointF(w - w * 0.16, w - w * 0.18), w * 0.09, w * 0.09)
        p.end()


__all__ = [
    "AVATAR_CATALOG", "CUSTOM_AVATAR_META", "DEFAULT_AVATAR_ID", "EXPRESSION_NAMES",
    "avatar_meta", "avatar_display_name", "avatar_call_name", "detect_agent_persona", "persona_whisper_text",
    "has_expression_pack", "resolve_avatar_pixmap", "avatar_face_pixmap", "paint_face_badge", "is_cutout",
    "avatar_hub", "active_avatar", "active_avatar_style", "active_ui_mode",
    "set_active_avatar", "set_active_avatar_style", "set_active_ui_mode",
    "MotePetWidget", "MoteOrbAvatar",
]
