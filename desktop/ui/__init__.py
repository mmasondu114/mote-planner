"""Pure PySide6 UI components for Mote Planner (no WebView / WebEngine).

Import ``APP_QSS`` (or call ``apply_theme(app)``) once at startup, then compose the widgets.
Every widget exposes ``set_language('zh' | 'en')`` and communicates only through Qt Signals.
"""
from .theme import (
    APP_QSS,
    COLORS,
    MOOD_PALETTES,
    PRIORITY_STYLES,
    RISK_STYLES,
    apply_shadow,
    apply_theme,
    make_icon,
)
from .pet_widget import MoteOrbAvatar, MotePetWidget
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

__all__ = [
    "APP_QSS",
    "COLORS",
    "MOOD_PALETTES",
    "PRIORITY_STYLES",
    "RISK_STYLES",
    "apply_shadow",
    "apply_theme",
    "make_icon",
    "MotePetWidget",
    "MoteOrbAvatar",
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
]
