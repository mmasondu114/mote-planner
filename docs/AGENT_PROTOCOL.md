# Mote Agent Constraint Protocol (MACP v1.0)

> **Core Design Question:** When users plug in their own heterogeneous AI Agents (OpenAI, Anthropic, DeepSeek, local Ollama models, or custom LangGraph/Dify/Webhook agents), how do we constrain them so that different agents achieve consistent, safe, and comparable scheduling efficacy inside Mote Planner?

---

## 1. Why Unconstrained Agents Fail in DDL Planning

In real-world personal scheduling, letting an external LLM / AI Agent respond with free-form text or directly mutate task state causes five recurring failure modes:

| Failure Mode | Typical Behavior of Unconstrained Agents | Impact on User |
|---|---|---|
| **Format Drift** | Wraps JSON in chatty prose, invents fields, omits ISO timestamps | App crashes or drops tasks silently |
| **Hard DDL Violation** | Pushes a task past its deadline during a busy-day replan without warning | Missed assignment / broken trust |
| **Locked-Slot Ignorance** | Moves fixed classes, exams, or pinned commitments when shifting schedules | Unusable plan that user abandons |
| **Destructive Overreach** | Deletes or drops lower-priority tasks instead of deferring/splitting them | Silent data loss |
| **Capacity Hallucination** | Packs 9 hours of deep work into a 3-hour evening window or overlaps blocks | Burnout and immediate abandonment |

---

## 2. Five-Layer Constraint Architecture

Mote Planner solves cross-agent parity by separating **reasoning** (delegated to the user's chosen AI Agent) from **constraint satisfaction & state transition** (enforced deterministically by the Mote runtime).

```mermaid
flowchart TD
    User["User Input (Text / Voice / Photo / Quick Signal)"] --> L1["Layer 1: Canonical Context Envelope"]
    L1 --> Adapter["Pluggable Agent Adapter (Builtin / OpenAI / Anthropic / Webhook / Custom)"]
    Adapter --> L2["Layer 2: Typed Action DSL (AgentActionPlan JSON)"]
    L2 --> L3["Layer 3: ConstraintEnforcer & Auto-Repair Loop"]
    L3 -->|"Schema Error or Invariant Violation"| Repair["Targeted Diagnostic Repair Prompt / Deterministic Solver Fallback"]
    Repair --> L3
    L3 -->|"Verified Action Plan + ComplianceReport"| L4["Layer 4: Staged Proposal Diff & Snapshot Undo"]
    L4 -->|"New tasks only or confirmed changes"| State["SQLite Schedule State + Mote Pet Mood"]
    L3 --> L5["Layer 5: 5-Case Parity Benchmark Suite"]
```

### Layer 1 — Canonical Context Envelope (`AgentContextSnapshot`)
Every external agent receives an identical normalized JSON snapshot containing:
- Current reference time (`now_iso`) & timezone
- User rhythm budget (`daily_focus_minutes`, `preferred_window`, `max_block_minutes`, `break_minutes`, `energy_mode`)
- Complete structured task list with explicit `id`, `priority`, `deadline`, `scheduled_start`, `scheduled_end`, `estimated_minutes`, `energy_required`, and `locked` flags
- The normalized user intent or quick disruption event (`running_late`, `low_energy`, `urgent_dropin`, `finished_early`, `push_tomorrow`)

### Layer 2 — Strict Typed Action DSL (`AgentActionPlan`)
Agents are never allowed to execute arbitrary SQL/mutations. Every agent must emit a structured payload with:
- `assistant_message`: concise human-readable explanation
- `pet_mood`: one of `calm | focused | cheering | cozy_tired | alert | thinking`
- `pet_whisper`: short companion status text (`<= 60` chars)
- `operations[]`: strictly typed atomic operations:
  - `CREATE_TASK`
  - `UPDATE_TASK`
  - `RESCHEDULE_TASK`
  - `SPLIT_TASK`
  - `COMPLETE_TASK`
  - `DELETE_TASK`
  - `SET_ENERGY_MODE`
  - `FLAG_CONFLICT`

### Layer 3 — Deterministic Guardrail Validator & Auto-Repair (`ConstraintEnforcer`)
Every proposed operation passes through hard invariants before reaching the user:
1. **`SCHEMA_REPAIR`**: Extracts JSON embedded in markdown/prose and normalizes minor syntax/field mismatches.
2. **`LOCKED_TASK_GUARD`**: Blocks any `RESCHEDULE_TASK`, `DELETE_TASK`, or time-slot `UPDATE_TASK` targeting a `locked=True` task and reroutes schedule adjustments to flexible tasks.
3. **`DDL_PRESERVATION`**: Checks every scheduled end time against the task's hard `deadline`. If violated, either pulls the slot earlier into a valid window or emits an explicit `FLAG_CONFLICT` warning with trade-off options.
4. **`NON_DESTRUCTIVE_GUARD`**: Blocks unrequested `DELETE_TASK` operations during rescheduling turns so tasks are deferred/split instead of silently erased.
5. **`CAPACITY_GUARD`**: Passes resulting blocks through Mote's deterministic time-block solver so daily focus budgets and non-overlapping slots remain physically feasible.
6. **`REPAIR_AND_FALLBACK`**: When an external agent still emits broken output after targeted repair diagnostics, the deterministic reference solver steps in gracefully so the user always gets a valid, actionable proposal—while the `ComplianceReport` transparently records every violation caught and repaired.

### Layer 4 — Transactional Staged Proposals & 1-Click Undo
- Each `ScheduleProposal` carries `ProposalDiffItem[]` and a compliance report for agent plans. The chat UI shows the affected tasks. Clear additions can apply immediately. Changes to existing tasks require one confirmation for the entire batch.
- Applying a proposal persists a full schedule snapshot in SQLite. The latest card can undo its own batch with a transactionally checked proposal ID. Manual task changes invalidate prior snapshots.

### Layer 5 — Standardized 5-Case Parity Benchmark (`POST /api/agents/{id}/benchmark`)
To prove and measure cross-agent equivalence empirically, Mote ships with a built-in 5-scenario conformance benchmark executed on an isolated synthetic state:
- `C1_ONBOARDING_PARSE`: Multi-task 1–3 minute natural-language extraction
- `C2_URGENT_DROPIN`: Inserting a surprise P0 task without breaking existing hard DDLs
- `C3_LOW_ENERGY_PIVOT`: Switching to low-energy recovery mode and deferring heavy tasks
- `C4_LOCKED_TASK_GUARD`: Attempting a reschedule around a fixed locked commitment
- `C5_OVERCAPACITY_CONFLICT`: Handling impossible over-capacity demands via explicit conflict flagging

Each case is scored both **Raw (`strict_constraints=False`)** and **Constrained (`strict_constraints=True`)**, reporting:
- `raw_average_score`
- `constrained_average_score`
- `parity_delta` (`constrained - raw`)

In live testing, even the built-in adversarial `Unconstrained Noisy Agent (Demo)` jumps from low raw compliance (~25–45/100) to **>=90/100** under MACP v1.0—matching the reliability of the Reference Planner.
