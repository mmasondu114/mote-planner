# Mote Planner — Shared API & Protocol Contract (MACP v1.0)

Single source of truth shared between the FastAPI backend (`backend/`) and the native PySide6 desktop client (`desktop/`). No WebView / WebEngine is used anywhere in the desktop client.

## Base URL
- Local embedded backend: `http://127.0.0.1:8765`
- All API routes are prefixed with `/api`.
- The PySide6 app launches the backend automatically in a background daemon thread (`run_mote.py`) and communicates via asynchronous `httpx` workers (`QThread`).

## Core Enums & Types

### Priority
`"P0" | "P1" | "P2" | "P3"`

### TaskStatus
`"todo" | "in_progress" | "done" | "deferred"`

### EnergyLevel
`"low" | "medium" | "high"`

### RiskFlag
`"none" | "tight" | "overdue" | "conflict"`

### PetMood
`"calm" | "focused" | "cheering" | "cozy_tired" | "alert" | "thinking"`

### QuickSignal
`"running_late" | "low_energy" | "urgent_dropin" | "finished_early" | "push_tomorrow"`

### AgentProvider
`"builtin_reference" | "mock_noisy_agent" | "openai_compatible" | "anthropic_compatible" | "webhook_macp"`

---

## Core Data Models (JSON)

### Task
```json
{
  "id": "tsk_01",
  "title": "Finish Statistics Lab Report",
  "notes": "Include two-proportion CI section",
  "category": "study",
  "priority": "P0",
  "status": "todo",
  "deadline": "2026-11-30T23:59:00+08:00",
  "scheduled_start": "2026-11-28T16:00:00+08:00",
  "scheduled_end": "2026-11-28T17:30:00+08:00",
  "estimated_minutes": 90,
  "energy_required": "high",
  "locked": false,
  "source": "text",
  "risk_flag": "tight",
  "risk_reason": "Due within 48h",
  "created_at": "2026-11-28T14:00:00+08:00",
  "updated_at": "2026-11-28T14:00:00+08:00"
}
```

### TaskDraft (used during onboarding / intake preview)
```json
{
  "title": "Read Chapter 7",
  "category": "study",
  "priority": "P1",
  "deadline": "2026-12-01T20:00:00+08:00",
  "estimated_minutes": 45,
  "energy_required": "medium",
  "confidence": 0.92,
  "notes": ""
}
```

### UserPreferences
```json
{
  "daily_focus_minutes": 240,
  "preferred_window": "evening",
  "max_block_minutes": 60,
  "break_minutes": 15,
  "energy_mode": "normal",
  "onboarding_completed": false,
  "onboarding_seconds": null,
  "active_agent_id": "agent_builtin"
}
```

### PetState
```json
{
  "name": "Mote",
  "mood": "calm",
  "whisper": "今天节奏很稳，先拿下最轻的一小步吧。",
  "whisper_en": "Steady rhythm today — let's start with one light step.",
  "energy": 84,
  "affinity": 120,
  "level": 2,
  "streak_days": 3,
  "suggested_action": {
    "label": "开始 45 分钟专注",
    "label_en": "Start 45m focus",
    "action_type": "focus_next",
    "payload": { "task_id": "tsk_01" }
  },
  "stats": {
    "total_open": 4,
    "due_within_24h": 1,
    "overdue": 0,
    "completed_today": 1
  }
}
```

### AgentOperation (MACP v1.0 Typed Action DSL)
```json
{
  "op": "CREATE_TASK | UPDATE_TASK | RESCHEDULE_TASK | SPLIT_TASK | COMPLETE_TASK | DELETE_TASK | SET_ENERGY_MODE | FLAG_CONFLICT",
  "task_id": "tsk_01",
  "title": "Optional string",
  "priority": "P1",
  "deadline": "ISO8601 or null",
  "scheduled_start": "ISO8601 or null",
  "scheduled_end": "ISO8601 or null",
  "estimated_minutes": 60,
  "energy_required": "medium",
  "category": "study",
  "notes": "",
  "energy_mode": "low_energy",
  "reason": "Human-readable rationale"
}
```

### ProposalDiffItem
```json
{
  "task_id": "tsk_01",
  "title": "Finish Statistics Lab Report",
  "change_type": "added | rescheduled | updated | completed | split | conflict_flagged",
  "before_summary": "Today 16:00 - 17:30",
  "after_summary": "Today 17:00 - 18:30 (+1h)",
  "risk_flag": "none | tight | overdue | conflict"
}
```

### ComplianceViolation & ComplianceReport
```json
{
  "agent_id": "agent_noisy",
  "agent_name": "Unconstrained Noisy Agent (Demo)",
  "protocol_version": "MACP/1.0",
  "raw_valid_json": false,
  "repair_attempts": 1,
  "fallback_used": false,
  "score": 96,
  "latency_ms": 18,
  "violations": [
    {
      "rule_id": "LOCKED_TASK_GUARD",
      "severity": "blocked",
      "message": "Agent attempted to reschedule locked task 'Piano Practice'",
      "resolution": "Preserved locked time slot and shifted next flexible task instead."
    }
  ]
}
```

### ScheduleProposal
```json
{
  "id": "prop_01",
  "summary": "Shifted 2 flexible tasks by +60m while preserving hard deadlines and 1 locked slot.",
  "status": "pending | applied | dismissed | undone",
  "operations": [],
  "diffs": [],
  "compliance": {},
  "created_at": "2026-11-28T14:10:00+08:00"
}
```

### ChatMessage
```json
{
  "id": "msg_01",
  "role": "user | assistant | system",
  "content": "Text content",
  "input_mode": "text | voice | image | quick_signal",
  "attachment_preview": null,
  "proposal": null,
  "pet_mood": "calm",
  "created_at": "2026-11-28T14:10:00+08:00"
}
```

### AgentConfig
```json
{
  "id": "agent_builtin",
  "name": "Mote Reference Planner",
  "provider": "builtin_reference",
  "description": "Deterministic baseline planner adhering natively to MACP/1.0.",
  "endpoint_url": null,
  "model_name": "mote-deterministic-v1",
  "has_api_key": false,
  "strict_constraints": true,
  "is_active": true,
  "last_benchmark_score": 100
}
```

### BenchmarkResult
```json
{
  "agent_id": "agent_noisy",
  "agent_name": "Unconstrained Noisy Agent (Demo)",
  "protocol_version": "MACP/1.0",
  "raw_average_score": 32,
  "constrained_average_score": 94,
  "parity_delta": 62,
  "cases": [
    {
      "case_id": "C1_ONBOARDING_PARSE",
      "title": "1-3 Min Multi-Task Intake Parsing",
      "passed": true,
      "raw_score": 40,
      "constrained_score": 95,
      "violations_caught": 2,
      "details": "Wrapped prose JSON repaired; missing deadlines filled safely."
    }
  ],
  "ran_at": "2026-11-28T14:20:00+08:00"
}
```

---

## REST Endpoints

### Health & Bootstrap
- `GET /api/health` -> `{ "status": "ok", "version": "1.0.0", "protocol": "MACP/1.0" }`
- `GET /api/bootstrap` -> `{ "tasks": Task[], "preferences": UserPreferences, "pet": PetState, "messages": ChatMessage[], "agents": AgentConfig[], "can_undo": boolean }`
- `POST /api/demo/reset` body: `{ "mode": "fresh_onboarding" | "realistic_week" }` -> same shape as `/api/bootstrap`

### Tasks
- `GET /api/tasks?sort=priority|deadline|scheduled&status=all|open|done` -> `{ "tasks": Task[] }`
- `POST /api/tasks` body: `{ "title", "notes?", "category?", "priority?", "deadline?", "estimated_minutes?", "energy_required?", "locked?", "scheduled_start?", "source?" }` -> `Task`
- `PATCH /api/tasks/{task_id}` -> `Task`
- `DELETE /api/tasks/{task_id}` -> `{ "deleted": true, "id": string }`
- `POST /api/tasks/{task_id}/complete` -> `{ "task": Task, "pet": PetState }`
- `POST /api/tasks/{task_id}/lock` -> `{ "task": Task }`

### Scenario 1: 1-3 Min Onboarding & Multimodal Intake
- `POST /api/intake/text` body: `{ "text": string, "language?": "zh" | "en", "auto_propose?": boolean, "agent_id?": string }` -> `{ "extracted_tasks": TaskDraft[], "proposal": ScheduleProposal | null, "message": ChatMessage, "pet": PetState }`
- `POST /api/intake/voice` body: `{ "transcript": string, "duration_sec?": number, "language?": "zh" | "en", "agent_id?": string }` -> `{ "extracted_tasks": TaskDraft[], "proposal": ScheduleProposal | null, "message": ChatMessage, "pet": PetState }`
- `POST /api/intake/image` accepts either JSON `{ "filename": string, "image_base64?": string, "hint?": string, "language?": "zh" | "en", "agent_id?": string }` OR `multipart/form-data` (`file`, `hint`, `language`, `agent_id`) -> `{ "extracted_text": string, "extracted_tasks": TaskDraft[], "proposal": ScheduleProposal | null, "message": ChatMessage, "pet": PetState }`
- `POST /api/onboarding/complete` body: `{ "daily_focus_minutes": number, "preferred_window": string, "max_block_minutes": number, "break_minutes": number, "elapsed_seconds?": number }` -> `{ "preferences": UserPreferences, "pet": PetState }`

### Scenario 2: Rapid Mid-Flight Replan & Undo
- `POST /api/replan/quick` body: `{ "signal": QuickSignal, "minutes_delta?": number, "urgent_title?": string, "urgent_deadline?": string, "task_id?": string, "note?": string, "agent_id?": string, "language?": "zh" | "en" }` -> `{ "user_message": ChatMessage, "assistant_message": ChatMessage, "proposal": ScheduleProposal, "pet": PetState }`
- `POST /api/proposals/{proposal_id}/apply` -> `{ "proposal": ScheduleProposal, "tasks": Task[], "pet": PetState, "can_undo": boolean }`
- `POST /api/proposals/{proposal_id}/dismiss` -> `{ "proposal": ScheduleProposal }`
- `POST /api/schedule/undo` -> `{ "undone": boolean, "tasks": Task[], "pet": PetState, "can_undo": boolean }`

### AI Chat
- `GET /api/chat/messages` -> `{ "messages": ChatMessage[] }`
- `POST /api/chat/send` body: `{ "content": string, "input_mode?": "text" | "voice" | "image" | "quick_signal", "agent_id?": string, "language?": "zh" | "en" }` -> `{ "user_message": ChatMessage, "assistant_message": ChatMessage, "proposal": ScheduleProposal | null, "pet": PetState }`
- `DELETE /api/chat/messages` -> `{ "cleared": true }`

### Scenario 3: Companion Pet (Mote)
- `GET /api/pet/state` -> `PetState`
- `POST /api/pet/interact` body: `{ "action": "pat" | "nudge" | "focus_start" | "focus_end" }` -> `PetState`

### Multi-AI Agent Framework (MACP v1.0)
- `GET /api/agents` -> `{ "agents": AgentConfig[], "protocol_version": "MACP/1.0" }`
- `GET /api/agents/protocol` -> `{ "protocol_version": "MACP/1.0", "layers": [...], "action_schema": {...}, "invariants": [...] }`
- `POST /api/agents` body: `{ "name", "provider", "description?", "endpoint_url?", "model_name?", "api_key?", "strict_constraints?" }` -> `AgentConfig`
- `PATCH /api/agents/{agent_id}` body: partial agent fields -> `AgentConfig`
- `POST /api/agents/{agent_id}/activate` -> `{ "active_agent_id": string, "agents": AgentConfig[] }`
- `DELETE /api/agents/{agent_id}` -> `{ "deleted": true, "id": string }`
- `POST /api/agents/{agent_id}/benchmark` -> `BenchmarkResult`

### Preferences
- `PATCH /api/preferences` -> `{ "preferences": UserPreferences, "pet": PetState }`
