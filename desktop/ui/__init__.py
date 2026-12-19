"""Pure PySide6 UI components for Mote Planner (no WebView / WebEngine).

Import ``APP_QSS`` (or call ``apply_theme(app)``) once at startup, then compose the widgets.
Every widget exposes ``set_language('zh' | 'en')`` and communicates only through Qt Signals.
"""
from .animations import (
    CLICK_EFFECT_CATALOG,
    CLICK_INTENSITY_CATALOG,
    AnimatedStackedWidget,
    ClickSparkleOverlay,
    HoverPressMotion,
    active_click_effect,
    active_click_intensity,
    install_motion,
    play_slide_transition,
    set_active_click_effect,
    set_active_click_intensity,
)
from .theme import (
    APP_QSS,
    COLORS,
    MOOD_PALETTES,
    PRIORITY_STYLES,
    RISK_STYLES,
    PaperCanvas,
    apply_shadow,
    apply_theme,
    make_icon,
    normalize_ui_mode,
)
from .pet_widget import (
    AVATAR_CATALOG,
    MoteOrbAvatar,
    MotePetWidget,
    active_avatar,
    active_avatar_style,
    active_ui_mode,
    avatar_call_name,
    avatar_display_name,
    detect_agent_persona,
    persona_whisper_text,
    set_active_avatar,
    set_active_avatar_style,
    set_active_ui_mode,
)
from .task_widgets import (
    PetCompanionBanner,
    QuickDisruptionBar,
    TaskCardWidget,
    TaskDialog,
    TaskListPage,
    UrgentDropInDialog,
)
from .chat_widgets import AIChatPage, ChatBubbleWidget, MultimodalInputBar, ProposalDiffCard
from .onboarding_dialog import OnboardingDialog
from .agent_drawer import AgentHubDialog
from .settings_dialog import SettingsDialog
from .welcome_dialog import QuickWelcomeDialog

__all__ = [
    "CLICK_EFFECT_CATALOG",
    "CLICK_INTENSITY_CATALOG",
    "AnimatedStackedWidget",
    "ClickSparkleOverlay",
    "HoverPressMotion",
    "active_click_effect",
    "active_click_intensity",
    "install_motion",
    "play_slide_transition",
    "set_active_click_effect",
    "set_active_click_intensity",
    "APP_QSS",
    "COLORS",
    "MOOD_PALETTES",
    "PRIORITY_STYLES",
    "RISK_STYLES",
    "PaperCanvas",
    "apply_shadow",
    "apply_theme",
    "make_icon",
    "normalize_ui_mode",
    "AVATAR_CATALOG",
    "MotePetWidget",
    "MoteOrbAvatar",
    "active_avatar",
    "active_avatar_style",
    "active_ui_mode",
    "avatar_call_name",
    "avatar_display_name",
    "detect_agent_persona",
    "persona_whisper_text",
    "set_active_avatar",
    "set_active_avatar_style",
    "set_active_ui_mode",
    "TaskDialog",
    "UrgentDropInDialog",
    "PetCompanionBanner",
    "QuickDisruptionBar",
    "TaskCardWidget",
    "TaskListPage",
    "ProposalDiffCard",
    "ChatBubbleWidget",
    "MultimodalInputBar",
    "AIChatPage",
    "OnboardingDialog",
    "AgentHubDialog",
    "SettingsDialog",
    "QuickWelcomeDialog",
]
