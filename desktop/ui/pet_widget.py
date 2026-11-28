"""2D anime AI-chan companion — real transparent character PNGs on a cute stationery sticker badge.

Pure QPainter (PySide6 QtWidgets / QtCore / QtGui), ~60fps while visible:
gentle floating bob + breathing micro-scale, crisp ``#2D2638`` ink ring with hard sticker depth,
pop-out character cut by the badge's lower arc, mood sticker in the corner, ambient mood doodles
(sparkles / sleepy z / thinking dots) and a click-to-pat spring bounce with floating hearts & ✦ sparkles.
No WebView / WebEngine anywhere.
"""
from __future__ import annotations

import math
import os
import random

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from .theme import COLORS, MOOD_PALETTES, avatars_dir, blend, heart_path, icon_pixmap, sparkle_path

_TAU = math.tau

# ---------------------------------------------------------------------------
# Avatar catalog
# ---------------------------------------------------------------------------
#: Face crops for the ``mini`` badge / :class:`MoteOrbAvatar` are located automatically from each PNG's
#: alpha mask, so swapping the bundled art (or importing a custom cut-out) never needs code changes.
AVATAR_CATALOG: list[dict] = [
    {
        "id": "ai_deepseek", "call_zh": "DeepSeek", "call_en": "DeepSeek",
        "name_zh": "DeepSeek 娘", "name_en": "DeepSeek-tan",
        "tag_zh": "ZipZipPipe · 蓝鲸女仆", "tag_en": "ZipZipPipe · Whale Maid",
        "accent": "#4B9EFF", "soft_bg": "#EDF6FF", "filename": "ai_deepseek.png",
        "keywords": ("deepseek", "鲸", "dafeiyu"),
    },
    {
        "id": "ai_claude", "call_zh": "Claude", "call_en": "Claude",
        "name_zh": "Claude 娘", "name_en": "Claude-tan",
        "tag_zh": "ZipZipPipe · 暖橘文学少女", "tag_en": "ZipZipPipe · Amber Scholar",
        "accent": "#FF8C42", "soft_bg": "#FFF4E4", "filename": "ai_claude.png",
        "keywords": ("claude", "anthropic", "opus", "sonnet", "haiku"),
    },
    {
        "id": "ai_chatgpt", "call_zh": "ChatGPT", "call_en": "ChatGPT",
        "name_zh": "ChatGPT 娘", "name_en": "ChatGPT-tan",
        "tag_zh": "ZipZipPipe · 白龙前辈", "tag_en": "ZipZipPipe · White Dragon",
        "accent": "#2EB897", "soft_bg": "#E8FBF4", "filename": "ai_chatgpt.png",
        "keywords": ("chatgpt", "openai", "codex", "gpt", "astra", "o1", "o3", "o4"),
    },
    {
        "id": "ai_gemini", "call_zh": "Gemini", "call_en": "Gemini",
        "name_zh": "Gemini 娘", "name_en": "Gemini-tan",
        "tag_zh": "ZipZipPipe · 紫星猫耳娘", "tag_en": "ZipZipPipe · Star Catgirl",
        "accent": "#8B6EFF", "soft_bg": "#F3EEFF", "filename": "ai_gemini.png",
        "keywords": ("gemini", "google", "neon", "vertex"),
    },
    {
        "id": "ai_grok", "call_zh": "Grok", "call_en": "Grok",
        "name_zh": "Grok 娘", "name_en": "Grok-tan",
        "tag_zh": "ZipZipPipe · 黑金战斧双马尾", "tag_en": "ZipZipPipe · Black-Gold Axe",
        "accent": "#E85D75", "soft_bg": "#FFF0F3", "filename": "ai_grok.png",
        "keywords": ("grok", "xai"),
    },
    {
        "id": "ai_kimi", "call_zh": "Kimi", "call_en": "Kimi",
        "name_zh": "Kimi 娘", "name_en": "Kimi-tan",
        "tag_zh": "ZipZipPipe · 月牙白发女仆", "tag_en": "ZipZipPipe · Crescent Maid",
        "accent": "#7C7CE6", "soft_bg": "#F2F1FF", "filename": "ai_kimi.png",
        "keywords": ("kimi", "moonshot"),
    },
    {
        "id": "ai_glm", "call_zh": "GLM", "call_en": "GLM",
        "name_zh": "GLM 娘", "name_en": "GLM-tan",
        "tag_zh": "ZipZipPipe · 黑白哥特大小姐", "tag_en": "ZipZipPipe · Gothic Lady",
        "accent": "#5A657D", "soft_bg": "#F2F4F8", "filename": "ai_glm.png",
        "keywords": ("glm", "zhipu", "bigmodel", "chatglm", "智谱"),
    },
    {
        "id": "ai_qwen", "call_zh": "千问", "call_en": "Qwen",
        "name_zh": "千问 娘", "name_en": "Qwen-tan",
        "tag_zh": "ZipZipPipe · 青花折扇大小姐", "tag_en": "ZipZipPipe · Porcelain Fan",
        "accent": "#4E7CF6", "soft_bg": "#EEF3FF", "filename": "ai_qwen.png",
        "keywords": ("qwen", "dashscope", "tongyi", "alibaba", "千问", "通义"),
    },
    {
        "id": "ai_doubao", "call_zh": "豆包", "call_en": "Doubao",
        "name_zh": "豆包 娘", "name_en": "Doubao-tan",
        "tag_zh": "ZipZipPipe · 紫蓝双马尾", "tag_en": "ZipZipPipe · Violet Twin-tail",
        "accent": "#7F8BFF", "soft_bg": "#F0F2FF", "filename": "ai_doubao.png",
        "keywords": ("doubao", "volces", "bytedance", "ark", "豆包"),
    },
    {
        "id": "ai_minimax", "call_zh": "MiniMax", "call_en": "MiniMax",
        "name_zh": "MiniMax 娘", "name_en": "MiniMax-tan",
        "tag_zh": "ZipZipPipe · 海螺贝雷帽", "tag_en": "ZipZipPipe · Shell Director",
        "accent": "#FF7A59", "soft_bg": "#FFF1EC", "filename": "ai_minimax.png",
        "keywords": ("minimax", "hailuo", "abab"),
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
    "keywords": (),
}

_CATALOG_BY_ID = {a["id"]: a for a in AVATAR_CATALOG}
DEFAULT_AVATAR_ID = "ai_deepseek"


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
        haystack = " ".join(
            str(agent.get(k) or "")
            for k in ("name", "model_name", "endpoint_url", "description", "provider")
        ).lower()
        for meta in AVATAR_CATALOG:
            if any(kw in haystack for kw in meta.get("keywords", ())):
                return meta["id"], meta["call_zh"], meta["call_en"]
        # Provider fallback when custom name doesn't contain brand keyword
        prov = str(agent.get("provider") or "")
        if prov == "anthropic_compatible":
            m = _CATALOG_BY_ID["ai_claude"]
            return m["id"], m["call_zh"], m["call_en"]
        if prov == "openai_compatible":
            m = _CATALOG_BY_ID["ai_chatgpt"]
            return m["id"], m["call_zh"], m["call_en"]
    # Built-in / generic agent: follow currently chosen AI-chan!
    meta = avatar_meta(fallback_avatar_id)
    return None, meta.get("call_zh", "DeepSeek"), meta.get("call_en", "DeepSeek")


def _valid_avatar_id(avatar_id: str | None) -> str:
    aid = _LEGACY_AVATAR_MAP.get(str(avatar_id or ""), str(avatar_id or ""))
    return aid if (aid == "custom" or aid in _CATALOG_BY_ID) else DEFAULT_AVATAR_ID


def _valid_avatar_style(style: str | None) -> str:
    return "chibi" if str(style or "").strip().lower() == "chibi" else "standard"


_PIX_CACHE: dict[tuple, QPixmap] = {}
_CUTOUT_CACHE: dict[int, bool] = {}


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
) -> QPixmap:
    """Full-resolution transparent 2D character PNG for ``avatar_id`` in ``standard`` or ``chibi`` style."""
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
    key = ("bundled", meta["id"], st)
    cached = _PIX_CACHE.get(key)
    if cached is not None:
        return cached
    base_dir = avatars_dir()
    path = (base_dir / "chibi" / meta["filename"]) if st == "chibi" else (base_dir / meta["filename"])
    if not path.is_file():
        path = base_dir / meta["filename"]
    pm = QPixmap(str(path))
    if pm.isNull():
        pm = _placeholder_pixmap()
    _PIX_CACHE[key] = pm
    return pm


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


def _auto_face(pm: QPixmap) -> tuple[float, float, float]:
    """Locate the head of a cut-out character from its alpha mask (works for any bundled / custom PNG).

    Takes the opaque silhouette's top, measures the head width on rows 6–20 % down the figure and
    returns (centre x, centre y, radius) in source pixels.
    """
    key = pm.cacheKey()
    cached = _FACE_CACHE.get(key)
    if cached is not None:
        return cached
    img = pm.toImage()
    w, h = img.width(), img.height()
    step = max(1, min(w, h) // 220)
    spans: list[tuple[int, int, int]] = []  # (y, left, right)
    for y in range(0, h, step):
        left = right = -1
        for x in range(0, w, step):
            if img.pixelColor(x, y).alpha() > 40:
                if left < 0:
                    left = x
                right = x
        if left >= 0:
            spans.append((y, left, right))
    if not spans:
        result = (w * 0.5, h * 0.3, min(w, h) * 0.3)
    else:
        max_w = max((r - l) for _y, l, r in spans)
        # Skip thin top ahoge/ears (< 30% of max silhouette width) so circular face crops center on eyes!
        head_spans = [s for s in spans if (s[2] - s[1]) >= max_w * 0.30] or spans
        top, bottom = head_spans[0][0], spans[-1][0]
        fig_h = max(1, bottom - top)
        band = [s for s in head_spans if top + fig_h * 0.10 <= s[0] <= top + fig_h * 0.28] or head_spans[:5]
        widths = sorted(r - l for _y, l, r in band)
        mids = sorted((l + r) / 2 for _y, l, r in band)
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
                     style: str | None = None) -> None:
    """Circular cropped cute anime face portrait with pastel backdrop + crisp ink ring."""
    meta = avatar_meta(avatar_id)
    pal = MOOD_PALETTES.get(mood, MOOD_PALETTES["calm"])
    pm = resolve_avatar_pixmap(avatar_id, custom_path, style=style)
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
    fx, fy, fr = _face_geometry(avatar_id, pm)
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
                       dpr: float = 2.0, style: str | None = None) -> QPixmap:
    """Static circular face-badge pixmap (for settings previews, menus, etc.)."""
    px = max(8, int(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.scale(dpr, dpr)
    paint_face_badge(p, QPointF(size / 2, size / 2), size / 2 - 1, avatar_id, custom_path, mood, ring=2.0, style=style)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


# ---------------------------------------------------------------------------
# App-wide active avatar & style (so every companion instance stays in sync)
# ---------------------------------------------------------------------------
class _AvatarHub(QObject):
    changed = Signal(str, str)  # avatar_id, custom_path ("" when none)
    style_changed = Signal(str)  # "standard" | "chibi"


_HUB: _AvatarHub | None = None
_ACTIVE: list = [DEFAULT_AVATAR_ID, None]
_ACTIVE_STYLE: str = "standard"


def avatar_hub() -> _AvatarHub:
    global _HUB
    if _HUB is None:
        _HUB = _AvatarHub()
    return _HUB


def active_avatar() -> tuple[str, str | None]:
    return _ACTIVE[0], _ACTIVE[1]


def active_avatar_style() -> str:
    return _ACTIVE_STYLE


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
        return "Let's plan today!" if str(lang).startswith("en") else "今天想先从哪件小事开始呀？"


# ---------------------------------------------------------------------------
# Animated companion
# ---------------------------------------------------------------------------
_SIZE_MAP = {"stage": 236, "hero": 124, "compact": 86, "mini": 40}
# badge centre-y (×h), badge radius (×w), visible fraction of the character height, bob amplitude (px)
_LAYOUT = {
    "stage": (0.585, 0.385, 1.00, 4.0),
    "hero": (0.56, 0.40, 0.60, 2.6),
    "compact": (0.56, 0.40, 0.60, 2.0),
}
# breath period (s), bob period (s), bob multiplier
_MOOD_MOTION: dict[str, tuple[float, float, float]] = {
    "calm": (4.2, 3.4, 1.0),
    "focused": (3.6, 4.4, 0.6),
    "cheering": (1.6, 1.25, 1.5),
    "cozy_tired": (5.6, 5.2, 0.7),
    "alert": (1.4, 1.0, 0.9),
    "thinking": (3.0, 3.0, 0.9),
}
_JUMP = 0.46


class MotePetWidget(QWidget):
    """2D anime AI-chan companion. Click to pat (emits ``clicked``, springs + hearts & sparkles)."""

    clicked = Signal()

    def __init__(self, size_mode: str = "stage", parent: QWidget | None = None):
        super().__init__(parent)
        self._size_mode = size_mode if size_mode in _SIZE_MAP else "stage"
        side = _SIZE_MAP[self._size_mode]
        self.setFixedSize(side, side)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self._rng = random.Random()

        self._avatar_id, self._custom_path = active_avatar()
        self._avatar_style = active_avatar_style()
        self._pix = resolve_avatar_pixmap(self._avatar_id, self._custom_path, style=self._avatar_style)
        self._cutout = is_cutout(self._pix)
        self._scaled: tuple | None = None
        avatar_hub().changed.connect(self._on_hub_changed)
        avatar_hub().style_changed.connect(self._on_style_changed)

        self._mood = "calm"
        self._mood_t = 1.0
        self._mood_from = QColor(MOOD_PALETTES["calm"]["soft"])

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
        self._action_dur = 0.9
        self._next_idle_action = self._rng.uniform(6.5, 10.5)
        self._pat_cycle = 0
        self._particles: list[dict] = []
        self._next_ambient = 0.6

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

    def set_avatar(self, avatar_id: str, custom_path: str | None = None, style: str | None = None) -> None:
        aid = _valid_avatar_id(avatar_id)
        path = custom_path or None
        st = _valid_avatar_style(style if style is not None else active_avatar_style())
        if aid == self._avatar_id and path == self._custom_path and st == self._avatar_style:
            return
        self._avatar_id, self._custom_path, self._avatar_style = aid, path, st
        self._pix = resolve_avatar_pixmap(aid, path, style=st)
        self._cutout = is_cutout(self._pix)
        self._scaled = None
        self._sq_v -= 1.6  # little "pop" to sell the swap
        self._burst(5, hearts=False)
        self.update()

    def _on_hub_changed(self, avatar_id: str, custom_path: str) -> None:
        self.set_avatar(avatar_id, custom_path or None, self._avatar_style)

    def _on_style_changed(self, style: str) -> None:
        self.set_avatar(self._avatar_id, self._custom_path, style)

    def set_mood(self, mood: str) -> None:
        mood = mood if mood in MOOD_PALETTES else "calm"
        if mood == self._mood:
            return
        self._mood_from = self._backdrop_mood_color()
        self._mood_t = 0.0
        self._mood = mood
        self._sq_v -= 1.2
        if mood == "cheering":
            self._burst(6, hearts=False)
        self.update()

    def trigger_bounce(self) -> None:
        """Click-to-pat: alternates cute differential expression & body actions with hearts/sparkles."""
        seq = ("shy_blush", "happy_hop", "cheer_wiggle", "head_tilt")
        act = seq[self._pat_cycle % len(seq)]
        self._pat_cycle += 1
        self.play_action(act)

    def play_action(self, action: str) -> None:
        """Trigger a named 2D differential expression & body motion action on the AI-chan."""
        kind = str(action or "shy_blush")
        self._action_kind = kind
        self._action_t = 0.0
        self._action_dur = {
            "shy_blush": 1.45,
            "happy_hop": 1.15,
            "cheer_wiggle": 1.35,
            "head_tilt": 1.40,
            "sleepy_nod": 1.55,
            "shock_shake": 1.05,
        }.get(kind, 1.2)
        if kind in ("happy_hop", "cheer_wiggle", "shy_blush"):
            self._sq = 0.14
            self._sq_v = -2.3
            self._jump_t = 0.0
            self._burst(4 if self._size_mode == "mini" else 9, hearts=(kind != "happy_hop"))
        elif kind == "head_tilt":
            self._sq = 0.06
            self._sq_v = -1.1
            self._burst(3 if self._size_mode == "mini" else 5, hearts=False)
        elif kind == "shock_shake":
            self._sq = -0.10
            self._sq_v = 1.8
            self._jump_t = 0.0
        elif kind == "sleepy_nod":
            self._sq = 0.08
            self._sq_v = 0.4
        self.update()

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
            self._sq = max(self._sq, 0.08)
            self._sq_v = 0.0
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.RightButton and self.rect().contains(event.position().toPoint()):
            self.play_action(self._rng.choice(("head_tilt", "happy_hop", "cheer_wiggle", "sleepy_nod")))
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
        self._last = self._clock.elapsed() / 1000.0
        if not self._timer.isActive():
            self._timer.start()

    def _backdrop_mood_color(self) -> QColor:
        t = self._mood_t * self._mood_t * (3 - 2 * self._mood_t)
        return blend(self._mood_from, MOOD_PALETTES[self._mood]["soft"], t)

    def _burst(self, count: int, hearts: bool) -> None:
        side = float(self.width())
        palette = [QColor(COLORS["lemon"]), QColor(COLORS["sky"]), QColor(COLORS["mint"]), QColor("#FFFFFF")]
        for i in range(count):
            heart = hearts and (i % 2 == 0)
            ang = self._rng.uniform(-math.pi * 0.85, -math.pi * 0.15)
            speed = side * self._rng.uniform(0.35, 0.65)
            self._particles.append({
                "x": side / 2 + self._rng.uniform(-side * 0.18, side * 0.18),
                "y": side * self._rng.uniform(0.30, 0.50),
                "vx": math.cos(ang) * speed * 0.55,
                "vy": math.sin(ang) * speed,
                "life": self._rng.uniform(0.9, 1.4),
                "age": 0.0,
                "size": side * (self._rng.uniform(0.045, 0.065) if heart else self._rng.uniform(0.035, 0.055)),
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
        elif self._size_mode == "stage" and now >= self._next_idle_action:
            idle_pool = {
                "cozy_tired": ("sleepy_nod",),
                "alert": ("shock_shake", "head_tilt"),
                "cheering": ("happy_hop", "cheer_wiggle"),
                "thinking": ("head_tilt",),
            }.get(self._mood, ("head_tilt", "happy_hop", "cheer_wiggle"))
            self.play_action(self._rng.choice(idle_pool))
            self._next_idle_action = now + self._rng.uniform(7.5, 12.0)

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
    def _scaled_pixmap(self, height: float) -> QPixmap:
        dpr = max(1.0, self.devicePixelRatioF())
        key = (int(round(height)), dpr, self._pix.cacheKey())
        if self._scaled is None or self._scaled[0] != key:
            pm = self._pix.scaledToHeight(max(1, int(round(height * dpr))), Qt.TransformationMode.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            self._scaled = (key, pm)
        return self._scaled[1]

    def paintEvent(self, _event) -> None:  # noqa: N802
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
        pm = self._scaled_pixmap(pix_h_logical)
        dpr = pm.devicePixelRatio()
        pw, ph = pm.width() / dpr, pm.height() / dpr
        fx, fy, fr = _face_geometry(self._avatar_id, self._pix)
        face_x_frac = fx / max(1, self._pix.width())
        face_y_frac = fy / max(1, self._pix.height())
        face_r_frac = fr / max(1, self._pix.height())

        # Differential body motion choreography (tilt, wiggle, double-hop, sleepy nod, alert tremble)
        tilt_deg = 0.0
        extra_dx = 0.0
        extra_dy = 0.0
        if self._mood == "calm":
            tilt_deg += math.sin(self._now * 1.45) * 2.2
        elif self._mood == "focused":
            tilt_deg -= 2.4
        elif self._mood == "cheering":
            tilt_deg += math.sin(self._now * 5.2) * 4.8
            extra_dy -= abs(math.sin(self._now * 5.2)) * h * 0.018
        elif self._mood == "cozy_tired":
            tilt_deg += math.sin(self._now * 0.9) * 3.6 - 2.0
            extra_dy += h * 0.018
        elif self._mood == "alert":
            extra_dx += math.sin(self._now * 34.0) * 1.5
            tilt_deg += math.sin(self._now * 17.0) * 1.8
        elif self._mood == "thinking":
            tilt_deg += 4.5 * (0.5 + 0.5 * math.sin(self._now * 1.6))

        if self._action_t >= 0 and self._action_dur > 0:
            au = min(1.0, self._action_t / self._action_dur)
            env = math.sin(math.pi * au)
            if self._action_kind == "shy_blush":
                tilt_deg -= 6.5 * env
            elif self._action_kind == "happy_hop":
                extra_dy -= abs(math.sin(au * math.pi * 2.0)) * h * 0.045
                tilt_deg += math.sin(au * math.pi * 4.0) * 6.0 * env
            elif self._action_kind == "cheer_wiggle":
                tilt_deg += math.sin(au * math.pi * 5.0) * 7.2 * env
                extra_dy -= abs(math.sin(au * math.pi * 2.5)) * h * 0.025
            elif self._action_kind == "head_tilt":
                tilt_deg += 8.8 * env
            elif self._action_kind == "sleepy_nod":
                extra_dy += h * 0.028 * env
                tilt_deg -= 5.2 * env
            elif self._action_kind == "shock_shake":
                extra_dx += math.sin(au * math.pi * 14.0) * 3.8 * (1.0 - au)
                tilt_deg += math.sin(au * math.pi * 10.0) * 3.2 * (1.0 - au)

        bob = -amp * bob_mul * (0.5 + 0.5 * math.sin(self._bob)) - self._hover * 2.0 + jump * h * 0.06 + extra_dy
        top = h * 0.035 + amp * 0.5 + bob
        if visible >= 1.0:
            top = (cy + R) - ph + R * 0.06 + bob
        x = cx - face_x_frac * pw + extra_dx
        bsx = 1 + 0.010 * breath + sq * 0.7
        bsy = 1 + 0.016 * breath - sq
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
        p.rotate(tilt_deg)
        p.scale(bsx, bsy)
        p.translate(-anchor.x(), -anchor.y())
        p.drawPixmap(QPointF(x, top), pm)

        # ---- Differential 2D manga expression overlays right on her face!
        if self._size_mode != "mini":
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
        bob = math.sin(self._bob) * 0.8
        paint_face_badge(p, c, r, self._avatar_id, self._custom_path, self._mood, ring=2.0, depth=2.0, bob=bob)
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
                 parent: QWidget | None = None, style: str | None = None):
        if isinstance(avatar_id, QWidget) and parent is None:
            parent, avatar_id = avatar_id, None
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._mood = mood if mood in MOOD_PALETTES else "calm"
        self._follow = avatar_id is None
        self._style_override = _valid_avatar_style(style) if style is not None else None
        if avatar_id is None:
            self._avatar_id, self._custom_path = active_avatar()
        else:
            self._avatar_id, self._custom_path = _valid_avatar_id(str(avatar_id)), custom_path
        avatar_hub().changed.connect(self._on_hub_changed)
        avatar_hub().style_changed.connect(self._on_style_changed)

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
        )
        if w >= 44:
            pal = MOOD_PALETTES[self._mood]
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(COLORS["line"]), 1.5))
            p.setBrush(QColor(pal["accent"]))
            p.drawEllipse(QPointF(w - w * 0.16, w - w * 0.18), w * 0.09, w * 0.09)
        p.end()


__all__ = [
    "AVATAR_CATALOG", "CUSTOM_AVATAR_META", "DEFAULT_AVATAR_ID", "avatar_meta", "avatar_display_name",
    "avatar_call_name", "detect_agent_persona", "persona_whisper_text",
    "resolve_avatar_pixmap", "avatar_face_pixmap", "paint_face_badge", "is_cutout",
    "avatar_hub", "active_avatar", "active_avatar_style", "set_active_avatar", "set_active_avatar_style",
    "MotePetWidget", "MoteOrbAvatar",
]
