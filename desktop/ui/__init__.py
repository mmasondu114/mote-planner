"""Pure PySide6 UI components for Mote Planner (no WebView / WebEngine).

Import ``APP_QSS`` (or call ``apply_theme(app)``) once at startup, then compose the widgets.
Every widget exposes ``set_language('zh' | 'en')`` and communicates only through Qt Signals.
"""
from .animations import (
    AnimatedStackedWidget,
    ClickSparkleOverlay,
    HoverPressMotion,
    install_motion,
    play_slide_transition,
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
)
from .pet_widget import (
    AVATAR_CATALOG,
    MoteOrbAvatar,
    MotePetWidget,
    active_avatar,
    avatar_call_name,
    avatar_display_name,
    detect_agent_persona,
    set_active_avatar,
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

__all__ = [
    "AnimatedStackedWidget",
    "ClickSparkleOverlay",
    "HoverPressMotion",
    "install_motion",
    "play_slide_transition",
    "APP_QSS",
    "COLORS",
    "MOOD_PALETTES",
    "PRIORITY_STYLES",
    "RISK_STYLES",
    "PaperCanvas",
    "apply_shadow",
    "apply_theme",
    "make_icon",
    "AVATAR_CATALOG",
    "MotePetWidget",
    "MoteOrbAvatar",
    "active_avatar",
    "avatar_call_name",
    "avatar_display_name",
    "detect_agent_persona",
    "set_active_avatar",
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
]
