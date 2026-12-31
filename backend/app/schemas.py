"""Shared wire types for the desktop client and the MACP planner."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PrivateAttr, StringConstraints, model_validator


Priority = Literal["P0", "P1", "P2", "P3"]
TaskStatus = Literal["todo", "in_progress", "done", "deferred"]
EnergyLevel = Literal["low", "medium", "high"]
RiskFlag = Literal["none", "tight", "overdue", "conflict"]
PetMood = Literal["calm", "focused", "cheering", "cozy_tired", "alert", "thinking"]
QuickSignal = Literal["running_late", "low_energy", "urgent_dropin", "finished_early", "push_tomorrow", "push_later"]
AgentProvider = Literal["builtin_reference", "mock_noisy_agent", "local_cli", "openai_compatible", "anthropic_compatible", "webhook_macp"]
InputMode = Literal["text", "voice", "image", "quick_signal"]
OpName = Literal["CREATE_TASK", "UPDATE_TASK", "RESCHEDULE_TASK", "SPLIT_TASK", "COMPLETE_TASK",
                 "DELETE_TASK", "SET_ENERGY_MODE", "FLAG_CONFLICT"]
Language = Literal["zh", "en"]
Nonblank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Minutes = Annotated[int, Field(gt=0)]


def local_now() -> datetime:
    return datetime.now().astimezone()


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.astimezone()


Timestamp = Annotated[datetime, AfterValidator(aware)]


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class TaskFields(Model):
    title: Nonblank
    category: Nonblank = "study"
    priority: Priority = "P2"
    deadline: Timestamp | None = None
    estimated_minutes: Minutes = 30
    energy_required: EnergyLevel = "medium"
    notes: str = ""


class TaskDraft(TaskFields):
    _estimated_clock: bool = PrivateAttr(default=False)
    fixed_start: Timestamp | None = None
    confidence: float = Field(default=0.8, ge=0, le=1)


class TaskCreate(TaskFields):
    locked: bool = False
    scheduled_start: Timestamp | None = None
    source: str = "manual"


class WorkStep(Model):
    title: Nonblank
    minutes: Minutes
    done: bool = False


class Task(TaskCreate):
    steps: list[WorkStep] = Field(default_factory=list, max_length=3)
    id: Nonblank = Field(default_factory=lambda: new_id("tsk"))
    status: TaskStatus = "todo"
    scheduled_end: Timestamp | None = None
    risk_flag: RiskFlag = "none"
    risk_reason: str = ""
    created_at: Timestamp = Field(default_factory=local_now)
    updated_at: Timestamp = Field(default_factory=local_now)

    @model_validator(mode="after")
    def valid_interval(self):
        if bool(self.scheduled_start) != bool(self.scheduled_end):
            raise ValueError("scheduled_start and scheduled_end must both be set or both be null")
        if self.scheduled_end and self.scheduled_end <= self.scheduled_start:
            raise ValueError("scheduled_end must follow scheduled_start")
        return self


class TaskPatch(Model):
    steps: list[WorkStep] = Field(default_factory=list, max_length=3)
    title: Nonblank | None = None
    category: Nonblank | None = None
    priority: Priority | None = None
    status: TaskStatus | None = None
    deadline: Timestamp | None = None
    estimated_minutes: Minutes | None = None
    energy_required: EnergyLevel | None = None
    notes: str | None = None
    locked: bool | None = None
    source: str | None = None
    scheduled_start: Timestamp | None = None
    scheduled_end: Timestamp | None = None


class Rhythm(Model):
    daily_focus_minutes: int = Field(gt=0, le=1440)
    preferred_window: Nonblank
    max_block_minutes: Minutes
    break_minutes: int = Field(ge=0, le=1440)


class OnboardingRequest(Rhythm):
    elapsed_seconds: float | None = Field(default=None, ge=0)

    def preference_changes(self):
        return {**self.model_dump(exclude={"elapsed_seconds"}), "onboarding_completed": True,
                "onboarding_seconds": self.elapsed_seconds}


class BatchPreviewRequest(Model):
    drafts: list[TaskDraft]
    start: Timestamp | None = None
    onboarding: OnboardingRequest | None = None
    source: Literal["text", "voice", "image"] = "text"
    language: Language = "zh"


class DraftTiming(Model):
    priority: Priority
    estimated_minutes: Minutes
    deadline: Timestamp | None
    fixed_start: Timestamp | None = None


ClickEffect = Literal["sparkle", "hearts", "petals", "bubbles", "confetti", "none"]
ClickIntensity = Literal["low", "medium", "high"]
AvatarStyle = Literal["standard", "chibi"]
LayoutPreset = Literal["balanced", "compact", "companion_left", "focus_wide"]
UiMode = Literal["standard", "companion"]



class UserPreferences(Rhythm):
    daily_focus_minutes: int = Field(default=240, gt=0, le=1440)
    preferred_window: Nonblank = "evening"
    max_block_minutes: Minutes = 60
    break_minutes: int = Field(default=15, ge=0, le=1440)
    energy_mode: Nonblank = "normal"
    onboarding_completed: bool = False
    onboarding_seconds: float | None = Field(default=None, ge=0)
    active_agent_id: Nonblank = "agent_builtin"
    week_start: Literal["sunday", "monday"] = "sunday"
    calendar_orientation: Literal["vertical", "horizontal"] = "vertical"
    timetable_orientation: Literal["vertical", "horizontal"] = "vertical"
    layout_preset: LayoutPreset = "balanced"
    avatar_id: Nonblank = "none"
    avatar_style: AvatarStyle = "standard"
    custom_avatar_path: str | None = None
    click_effect: ClickEffect = "sparkle"
    click_effect_intensity: ClickIntensity = "medium"
    pinned_avatars: list[str] = Field(default_factory=list)
    ui_mode: UiMode = "standard"


class PreferencesPatch(Model):
    daily_focus_minutes: int | None = None
    preferred_window: Nonblank | None = None
    max_block_minutes: Minutes | None = None
    break_minutes: int | None = None
    energy_mode: Nonblank | None = None
    onboarding_completed: bool | None = None
    onboarding_seconds: float | None = None
    active_agent_id: Nonblank | None = None
    week_start: Literal["sunday", "monday"] | None = None
    calendar_orientation: Literal["vertical", "horizontal"] | None = None
    timetable_orientation: Literal["vertical", "horizontal"] | None = None
    layout_preset: LayoutPreset | None = None
    avatar_id: Nonblank | None = None
    avatar_style: AvatarStyle | None = None
    custom_avatar_path: str | None = None
    click_effect: ClickEffect | None = None
    click_effect_intensity: ClickIntensity | None = None
    pinned_avatars: list[str] | None = None
    ui_mode: UiMode | None = None


class ToolActionRequest(Model):
    tool_id: Nonblank


class QuickConnectRequest(ToolActionRequest):
    model_name: Nonblank | None = None


class SuggestedAction(Model):
    label: str
    label_en: str
    action_type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class PetStats(Model):
    total_open: int
    due_within_24h: int
    overdue: int
    completed_today: int


class PetState(Model):
    name: str = "Mote"
    mood: PetMood
    whisper: str
    whisper_en: str
    energy: int = Field(ge=0, le=100)
    affinity: int = Field(ge=0)
    level: int = Field(ge=1)
    streak_days: int = Field(ge=0)
    suggested_action: SuggestedAction
    stats: PetStats


class AgentOperation(Model):
    op: OpName
    task_id: Nonblank | None = None
    fixed_start: Timestamp | None = None
    title: Nonblank | None = None
    priority: Priority | None = None
    deadline: Timestamp | None = None
    scheduled_start: Timestamp | None = None
    scheduled_end: Timestamp | None = None
    estimated_minutes: Minutes | None = None
    energy_required: EnergyLevel | None = None
    category: str | None = None
    notes: str | None = None
    energy_mode: str | None = None
    reason: str = ""


class ProposalDiffItem(Model):
    task_id: str
    title: str
    before_title: str | None = None
    change_type: Literal["added", "rescheduled", "updated", "deleted", "completed", "split", "conflict_flagged"]
    before_summary: str
    after_summary: str
    risk_flag: RiskFlag = "none"
    suggested_start: Timestamp | None = None


class ComplianceViolation(Model):
    rule_id: str
    severity: Literal["blocked", "repaired", "warning"]
    message: str
    resolution: str


class ComplianceReport(Model):
    agent_id: str
    agent_name: str
    protocol_version: Literal["MACP/1.0"] = "MACP/1.0"
    raw_valid_json: bool
    repair_attempts: int = Field(ge=0)
    fallback_used: bool
    score: int = Field(ge=0, le=100)
    latency_ms: int = Field(ge=0)
    violations: list[ComplianceViolation] = Field(default_factory=list)


class ScheduleProposal(Model):
    id: str = Field(default_factory=lambda: new_id("prop"))
    summary: str
    status: Literal["pending", "applied", "dismissed", "undone"] = "pending"
    operations: list[AgentOperation]
    diffs: list[ProposalDiffItem]
    compliance: ComplianceReport | None = None
    onboarding: OnboardingRequest | None = None
    batch_start: Timestamp | None = None
    replaced_by: str | None = None
    stale: bool = False
    refreshable: bool = False
    created_at: Timestamp = Field(default_factory=local_now)

    def timing_expired(self) -> bool:
        """Only a boundary crossed since planning can invalidate a preview.

        A slot offered for "now" is still reviewable until its end. An overdue
        deadline already shown as a conflict is not a new change.
        """
        now = local_now()
        return any(
            moment is not None and self.created_at < moment <= now
            for operation in self.operations
            for moment in (operation.scheduled_start, operation.scheduled_end, operation.deadline)
        )


class ChatMessage(Model):
    id: str = Field(default_factory=lambda: new_id("msg"))
    role: Literal["user", "assistant", "system"]
    content: str
    reply_status: Literal["pending", "failed", "complete"] = "complete"
    reply_error: str = ""
    input_mode: InputMode = "text"
    attachment_preview: str | None = None
    proposal: ScheduleProposal | None = None
    pet_mood: PetMood = "calm"
    agent_name: str | None = None
    model_name: str | None = None
    created_at: Timestamp = Field(default_factory=local_now)


class AgentFields(Model):
    name: Nonblank
    provider: AgentProvider
    description: str = ""
    endpoint_url: str | None = None
    model_name: str | None = None
    strict_constraints: bool = True


class AgentCreate(AgentFields):
    api_key: str | None = Field(default=None, repr=False)


class AgentPatch(Model):
    name: Nonblank | None = None
    provider: AgentProvider | None = None
    description: str | None = None
    endpoint_url: str | None = None
    model_name: str | None = None
    strict_constraints: bool | None = None
    api_key: str | None = Field(default=None, repr=False)


class ConnectionCheck(Model):
    status: Literal["ok", "auth", "model", "unavailable", "failed"]
    checked_at: Timestamp = Field(default_factory=local_now)


class AgentConfig(AgentFields):
    id: str
    has_api_key: bool = False
    is_active: bool = False
    last_benchmark_score: float | None = None
    last_check: ConnectionCheck | None = None


class BenchmarkCaseResult(Model):
    case_id: str
    title: str
    passed: bool
    raw_score: float = Field(ge=0, le=100)
    constrained_score: float = Field(ge=0, le=100)
    violations_caught: int = Field(ge=0)
    details: str


class BenchmarkResult(Model):
    agent_id: str
    agent_name: str
    protocol_version: Literal["MACP/1.0"] = "MACP/1.0"
    raw_average_score: float
    constrained_average_score: float
    parity_delta: float
    cases: list[BenchmarkCaseResult]
    ran_at: Timestamp = Field(default_factory=local_now)


class AgentRequest(Model):
    agent_id: str | None = None
    language: Language = "zh"


class TextRequest(AgentRequest):
    text: Nonblank
    auto_propose: bool = True


class VoiceRequest(AgentRequest):
    transcript: Nonblank
    duration_sec: float | None = Field(default=None, ge=0)
    auto_propose: bool = True


class ImageRequest(AgentRequest):
    from_chat: bool = False
    message_id: str | None = Field(default=None, pattern=r"^msg_[0-9a-f]{32}$")
    filename: Nonblank
    image_base64: str | None = None
    hint: str | None = None
    auto_propose: bool = True


class QuickRequest(AgentRequest):
    signal: QuickSignal
    minutes_delta: Minutes | None = None
    urgent_title: Nonblank | None = None
    urgent_deadline: Timestamp | None = None
    task_id: str | None = None
    note: str | None = None


class ChatRequest(AgentRequest):
    content: Nonblank
    input_mode: InputMode = "text"
    message_id: str | None = Field(default=None, pattern=r"^msg_[0-9a-f]{32}$")


class PetRequest(Model):
    action: Literal["pat", "nudge", "focus_start", "focus_end"]


class ResetRequest(Model):
    mode: Literal["fresh_onboarding", "realistic_week"]


class TaskList(Model):
    tasks: list[Task]


class PetPreferences(Model):
    preferences: UserPreferences
    pet: PetState


class BootstrapV1(PetPreferences, TaskList):
    messages: list[ChatMessage]
    agents: list[AgentConfig]
    can_undo: bool


class Bootstrap(BootstrapV1):
    undoable_proposal_id: str | None = None


class AutoScheduleResponse(Model):
    state: Bootstrap
    method: Literal["ai", "local", "fallback"]
    scheduled: int
    remaining: int
    first_task_id: str | None = None


class IntakeResponse(Model):
    verify_deadlines: list[int] = Field(default_factory=list)
    extracted_tasks: list[TaskDraft]
    proposal: ScheduleProposal | None
    message: ChatMessage
    pet: PetState


class ImageResponse(IntakeResponse):
    extracted_text: str


class ChatResponse(Model):
    user_message: ChatMessage
    assistant_message: ChatMessage
    proposal: ScheduleProposal | None
    pet: PetState


class QuickResponse(ChatResponse):
    proposal: ScheduleProposal


class ProposalResponse(Model):
    proposal: ScheduleProposal


class ApplyResponse(TaskList, ProposalResponse):
    pet: PetState
    can_undo: bool
    undoable_proposal_id: str | None = None


class UndoRequest(Model):
    expected_proposal_id: Nonblank | None = None


class UndoResponse(TaskList):
    pet: PetState
    can_undo: bool
    undoable_proposal_id: str | None = None
    undone: bool


class TaskResponse(Model):
    task: Task


class CompleteResponse(TaskResponse):
    pet: PetState


class TaskEditResponse(CompleteResponse):
    can_undo: bool
    undoable_proposal_id: str | None = None


class DeletedResponse(Model):
    deleted: bool
    id: str


class MessagesResponse(Model):
    messages: list[ChatMessage]


class ClearedResponse(Model):
    cleared: bool


class AgentsResponse(Model):
    agents: list[AgentConfig]
    protocol_version: Literal["MACP/1.0"] = "MACP/1.0"


class ActivatedResponse(Model):
    active_agent_id: str
    agents: list[AgentConfig]


class HealthResponse(Model):
    status: Literal["ok"] = "ok"
    version: Literal["1.0.0"] = "1.0.0"
    protocol: Literal["MACP/1.0"] = "MACP/1.0"


class ProtocolResponse(Model):
    protocol_version: Literal["MACP/1.0"]
    layers: list[Any]
    action_schema: dict[str, Any]
    invariants: list[Any]
