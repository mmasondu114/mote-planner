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
  "fixed_start": null,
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
  "fixed_start": "ISO8601 or null",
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

An optional `fixed_start` on a draft or `CREATE_TASK` requests the entire duration as one appointment. Available appointments are saved with `locked=true`. Past, overlapping or late appointments remain unscheduled with a conflict. Strict intake checks the requested ranges against the original drafts. Actual placements are returned in `scheduled_start` and `scheduled_end`.

### ProposalDiffItem
```json
{
  "task_id": "tsk_01",
  "title": "Finish Statistics Lab Report",
  "change_type": "added | rescheduled | updated | completed | split | conflict_flagged",
  "before_summary": "Today 16:00 - 17:30",
  "after_summary": "Today 17:00 - 18:30 (+1h)",
  "suggested_start": null,
  "risk_flag": "none | tight | overdue | conflict"
}
```

When a fixed appointment conflicts in a batch preview, `suggested_start` is the earliest later start on the same date that preserves its entire duration, breaks and hard deadline while avoiding the current calendar and the other previewed blocks. It is null if no opening fits. Pass the suggested timestamp as `fixed_start` in a trial edit to see the effect.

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
  "onboarding": null,
  "batch_start": null,
  "replaced_by": null,
  "stale": false,
  "refreshable": false,
  "created_at": "2026-11-28T14:10:00+08:00"
}
```

For local batch previews, `compliance` is null. `batch_start` records the selected start time, which may precede the first free slot. `onboarding` holds any reviewed focus settings. Bootstrap and chat history compute `stale` for every pending preview from the current tasks and scheduling preferences. The apply endpoint checks the saved baseline again and returns HTTP 409 if it has changed.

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
- `GET /api/bootstrap` -> `{ "tasks": Task[], "preferences": UserPreferences, "pet": PetState, "messages": ChatMessage[], "agents": AgentConfig[], "can_undo": boolean, "undoable_proposal_id": string | null }`
- `POST /api/demo/reset` body: `{ "mode": "fresh_onboarding" | "realistic_week" }` -> same shape as `/api/bootstrap`

### Tasks
- `GET /api/tasks?sort=priority|deadline|scheduled&status=all|open|done` -> `{ "tasks": Task[] }`
- `POST /api/tasks` body: `{ "title", "notes?", "category?", "priority?", "deadline?", "estimated_minutes?", "energy_required?", "locked?", "scheduled_start?", "source?" }` -> `Task`
- `PATCH /api/tasks/{task_id}` -> `Task`
- `PATCH /api/tasks/{task_id}?include_state=true` returns the updated `task`, `pet`, `can_undo` and `undoable_proposal_id` from the same transaction.
- `POST /api/tasks/batch/preview` accepts `drafts: TaskDraft[]`, optional `start`, `source` (text, voice or image), `language` and optional `onboarding` rhythm settings. It returns an assistant message with a pending proposal. This local preview has null `compliance`. Applying, dismissing and undoing use the existing proposal endpoints. Task rows and onboarding preferences change together on apply.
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
- `POST /api/proposals/{proposal_id}/replan?language=zh` -> `{ "proposal": ScheduleProposal }`. Accepts `zh` or `en`. Recalculates a pending local batch or onboarding preview using its original create operations, start and source. This appends a pending preview to chat and dismisses the old one with `replaced_by` set to the new ID in the same transaction. A retry on the old ID returns that replacement. Agent proposals, other closed previews and cleared chats return HTTP 409. No tasks, settings or undo snapshots change until apply.
- Pass `preview_only=true` for a read-only trial. Its proposal ID cannot be applied. Send the same edits without that flag to save a new preview against the latest calendar. The optional JSON body maps original task IDs to timing edits, for example `{"tsk_01":{"priority":"P0","estimated_minutes":45,"deadline":null,"fixed_start":"2029-04-03T10:15:00+08:00"}}`. The first three fields are required. Omit `fixed_start` to preserve the requested start or send null to return the task to flexible scheduling. Unrecognized IDs and split remainder IDs return HTTP 422. Conflicting edits on an already replaced preview return HTTP 409.
- The recalculated `diffs` group split blocks by original task ID. Only changed slots have a nonempty `before_summary`. For older batch entries without a saved start, the scheduler uses the earliest previous slot if available, otherwise the current focus window.
- `POST /api/proposals/{proposal_id}/refresh` returns a new pending preview for a pending chat or quick proposal with `refreshable=true`. It uses the original request and agent against the latest calendar. Confirmation is still required. A superseded proposal, cleared conversation, missing task or changed set of target tasks returns HTTP 409. Older proposals without a saved request require a new message.
- `POST /api/proposals/{proposal_id}/apply` -> `{ "proposal": ScheduleProposal, "tasks": Task[], "pet": PetState, "can_undo": boolean, "undoable_proposal_id": string | null }`
- `POST /api/proposals/{proposal_id}/dismiss` -> `{ "proposal": ScheduleProposal }`
- Each card sends `{"expected_proposal_id":"prop_..."}` when undoing. The ID must match the latest snapshot inside the transaction. HTTP 409 leaves the stack unchanged on mismatch or replay. The toolbar can still call without a body to undo the latest batch. An empty stack then returns `undone=false`.
- `POST /api/schedule/undo` -> `{ "undone": boolean, "tasks": Task[], "pet": PetState, "can_undo": boolean, "undoable_proposal_id": string | null }`

### AI Chat
- `GET /api/chat/messages` -> `{ "messages": ChatMessage[] }`
- Explicit additions can apply immediately if they only affect newly created tasks. Any edits to existing tasks keep the entire proposal pending, including additions in the same request. A pending preview does not create a snapshot. Deletion uses `change_type="deleted"` and the original task summary. Older deletion rows can be identified by a matching `DELETE_TASK` and task ID.
- `POST /api/chat/send` body: `{ "content": string, "input_mode?": "text" | "voice" | "image" | "quick_signal", "agent_id?": string, "language?": "zh" | "en" }` -> `{ "user_message": ChatMessage, "assistant_message": ChatMessage, "proposal": ScheduleProposal | null, "pet": PetState }`
- `DELETE /api/chat/messages` -> `{ "cleared": true }`

### Scenario 3: Companion Pet (Mote)
- `GET /api/pet/state` -> `PetState`
- `POST /api/pet/interact` body: `{ "action": "pat" | "nudge" | "focus_start" | "focus_end" }` -> `PetState`

### Multi-AI Agent Framework (MACP v1.0)
- `GET /api/agents/discover` returns `tools` and `models`. Each tool has a `detected` flag for local presence and a `can_connect` flag for an available CLI or configured API key. Provider login and model access are checked on use.
- `POST /api/agents/quick-connect` accepts `{ "tool_id": string }` and returns `active_agent_id`, `agent`, and `agents`. A launch-only tool returns HTTP 409 and leaves the active agent in place.
- `GET /api/agents` -> `{ "agents": AgentConfig[], "protocol_version": "MACP/1.0" }`
- `GET /api/agents/protocol` -> `{ "protocol_version": "MACP/1.0", "layers": [...], "action_schema": {...}, "invariants": [...] }`
- `POST /api/agents` body: `{ "name", "provider", "description?", "endpoint_url?", "model_name?", "api_key?", "strict_constraints?" }` -> `AgentConfig`
- `PATCH /api/agents/{agent_id}` body: partial agent fields -> `AgentConfig`
- `POST /api/agents/{agent_id}/activate` -> `{ "active_agent_id": string, "agents": AgentConfig[] }`
- `DELETE /api/agents/{agent_id}` -> `{ "deleted": true, "id": string }`
- `POST /api/agents/{agent_id}/benchmark` -> `BenchmarkResult`
- `POST /api/agents/{agent_id}/check` tests the configured external provider using a synthetic message and returns its updated `AgentConfig`. The optional `last_check` contains `checked_at` and a status of `ok`, `auth`, `model`, `unavailable` or `failed`. Changing the model, provider, endpoint or credentials clears this result.

### Preferences
- `PATCH /api/preferences` -> `{ "preferences": UserPreferences, "pet": PetState }`
