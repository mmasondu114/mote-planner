"""Validate and preview untrusted action plans before a proposal can be stored."""

import ast
import json
import re
from collections import Counter
from datetime import datetime, timedelta
from time import perf_counter

from pydantic import ValidationError

from .. import scheduler
from ..intake import chat_plan_start, chat_plan_window, chat_wants_split, normalize_chat_end_limits, parse_tasks
from ..schemas import AgentOperation, ComplianceReport, ComplianceViolation, TaskDraft
from .adapters import ADAPTERS, AgentError, asks_for_new_plan, chat_blocks_tasks, chat_wants_tasks, explicit_delete, reference_plan
from .protocol import AgentActionPlan, build_context_snapshot


def _read_object(raw):
    """Prefer exact JSON, then recover a fenced/prose-wrapped or lightly damaged object."""
    try:
        return json.loads(raw), True
    except (TypeError, ValueError):
        pass
    if not isinstance(raw, str) or "{" not in raw:
        return None, False
    candidate = raw[raw.find("{"):raw.rfind("}") + 1]
    # raw_decode also tolerates trailing commentary containing unrelated braces.
    for text in (candidate, candidate.translate(str.maketrans("“”‘’", "\"\"''"))):
        try:
            return json.JSONDecoder().raw_decode(text)[0], False
        except ValueError:
            pass
        try:
            # Python literal containers allow single quotes and trailing commas.
            return ast.literal_eval(text), False
        except (ValueError, SyntaxError, RecursionError):
            pass
        try:
            return json.loads(re.sub(r",\s*([}\]])", r"\1", text)), False
        except ValueError:
            pass
    return None, False


def _normalize(data):
    """Recover representable operations for diagnostics and the raw demo."""
    if not isinstance(data, dict) or not isinstance(data.get("operations"), list):
        raise ValueError("Expected a JSON object with an operations array.")
    try:
        return AgentActionPlan.model_validate(data), False
    except ValidationError:
        pass
    summary = data.get("assistant_message") or data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        summary = "Review the proposed task changes."
    mood = data.get("pet_mood")
    if mood not in ("calm", "focused", "cheering", "cozy_tired", "alert", "thinking"):
        mood = "thinking"
    whisper = data.get("pet_whisper")
    fields_for_plan = {"assistant_message": summary, "pet_mood": mood,
                       "pet_whisper": whisper.strip()[:60] if isinstance(whisper, str) and whisper.strip()
                       else "One small step at a time."}
    ops = []
    for item in data["operations"]:
        if not isinstance(item, dict):
            continue
        fields = {k: v for k, v in item.items() if k in AgentOperation.model_fields}
        if not fields.get("reason"):
            fields["reason"] = "Review this change suggested by the agent."
        try:
            validated = AgentActionPlan(**fields_for_plan, operations=[fields])
            ops += validated.operations
        except ValidationError:
            continue
    return AgentActionPlan(**fields_for_plan, operations=ops), True


class ConstraintEnforcer:
    def __init__(self, context, request, strict):
        self.context = context
        self.request = request
        self.strict = strict
        self.violations = []
        content = str(request.get("content") or "") if request.get("kind") == "chat" else ""
        self.split_blocks = chat_wants_split(content)
        self.window_override = chat_plan_window(content)

    def _allowed_chat_fixed_starts(self, tasks, now):
        cur_drafts = parse_tasks(self.request["content"], now=now, chat=True)
        allowed = {d.fixed_start for d in cur_drafts if d.fixed_start}
        dates = {t.scheduled_start.astimezone(now.tzinfo).date() for t in tasks if t.scheduled_start}
        for msg in self.request.get("history", [])[-4:]:
            for d in parse_tasks(str(msg.get("content") or ""), now=now, chat=True):
                if d.fixed_start:
                    allowed.add(d.fixed_start)
                    dates.add(d.fixed_start.astimezone(now.tzinfo).date())
                if d.deadline:
                    dates.add(d.deadline.astimezone(now.tzinfo).date())
        # Pair a bare clock time (e.g. "改成14:00-15") with a date from recent history or existing tasks.
        for fs in list(allowed):
            local_fs = fs.astimezone(now.tzinfo)
            for day in dates:
                allowed.add(local_fs.replace(year=day.year, month=day.month, day=day.day))
        return allowed

    def _is_merge_part_delete(self, task, proposed) -> bool:
        if self.request["kind"] != "chat" or not task:
            return False
        match = re.search(r" \(part \d+\)$", task.title)
        if not match:
            return False
        content = self.request.get("content", "").strip()
        if content in {"写入", "确认", "确认写入"}:
            content = next((msg["content"] for msg in reversed(self.request.get("history", []))
                            if msg.get("role") == "user"), "")
        if not re.search(r"合并|不要拆开|不要拆分|\bmerge\b|\bcombine\b", content, re.I):
            return False
        base = task.title[:match.start()]
        group = {t.id: t for t in self.context.tasks
                 if t.title == base or re.fullmatch(re.escape(base) + r" \(part \d+\)", t.title)}
        deleted = {op.task_id for op in proposed if op.op == "DELETE_TASK" and op.task_id in group}
        remaining = group.keys() - deleted
        if len(remaining) != 1 or any(t.locked for t in group.values()):
            return False
        survivor, = remaining
        updates = [op for op in proposed if op.task_id == survivor and op.op == "UPDATE_TASK"]
        return len(updates) == 1 and updates[0].estimated_minutes == sum(t.estimated_minutes for t in group.values())

    def record(self, rule, severity, problem, resolution):
        entry = ComplianceViolation(rule_id=rule, severity=severity, message=problem, resolution=resolution)
        if entry not in self.violations:
            self.violations.append(entry)

    def inspect(self, candidate):
        tasks, prefs, now = self.context.tasks, self.context.preferences, self.context.now_iso
        ops = []
        reroute_locked = False
        proposed = scheduler.ensure_operation_ids(candidate.operations)
        if self.request["kind"] == "chat":
            # A blocked deletion must not leave behind the other half of a merge or mixed command.
            by_id = {t.id: t for t in tasks}
            for op in proposed:
                if op.op != "DELETE_TASK":
                    continue
                task = by_id.get(op.task_id)
                if not (explicit_delete(self.request, task, tasks) or self._is_merge_part_delete(task, proposed)):
                    self.record("NON_DESTRUCTIVE_GUARD", "blocked", "Unrequested deletion.", "Kept the whole plan unchanged.")
                    return [], tasks, prefs
        fixed = {op.task_id for op in proposed if op.fixed_start}
        if fixed:
            if self.strict:
                if self.request["kind"] == "chat":
                    # shortcut: chat fixed_start checks start time against current turn + recent history
                    # (and pairs bare clock times with known dates) so follow-ups like "改成14:00-15" / "写入" work.
                    allowed = self._allowed_chat_fixed_starts(tasks, now)
                    if any(op.fixed_start not in allowed for op in proposed if op.fixed_start):
                        raise ValueError("Only user-specified time ranges may be fixed.")
                else:
                    drafts = [TaskDraft.model_validate(d) for d in self.request.get("drafts", [])]
                    requested = Counter((d.fixed_start, d.estimated_minutes) for d in drafts if d.fixed_start)
                    supplied = Counter((op.fixed_start, op.estimated_minutes) for op in proposed if op.fixed_start)
                    if supplied - requested:
                        raise ValueError("Only user-specified time ranges may be fixed.")
            proposed = scheduler.reserve_fixed(proposed, tasks, now)
        fixed_seen = set()
        for op in proposed:
            task = next((t for t in tasks if t.id == op.task_id), None)
            if self.strict:
                # Chat deletion was checked against the entire original batch before projecting it.
                destructive = op.op == "DELETE_TASK" and self.request["kind"] != "chat"
                explicit_refix = (self.request["kind"] == "chat" and bool(op.fixed_start)
                                  and op.op in {"UPDATE_TASK", "RESCHEDULE_TASK"})
                locked = (task and (task.locked or task.id in fixed_seen) and not explicit_refix and op.op in
                          {"RESCHEDULE_TASK", "UPDATE_TASK", "DELETE_TASK", "SPLIT_TASK"})
                if destructive:
                    self.record("NON_DESTRUCTIVE_GUARD", "blocked", f"Unrequested deletion of {op.task_id}.",
                                "Kept the task in the plan.")
                if locked:
                    self.record("LOCKED_TASK_GUARD", "blocked", f"Agent targeted locked task '{task.title}'.",
                                "Preserved the locked task and considered flexible slots.")
                    reroute_locked = True
                if destructive or locked:
                    continue
                if op.op == "COMPLETE_TASK" and self.request["kind"] in {"quick", "schedule", "intake"}:
                    self.record("NON_DESTRUCTIVE_GUARD", "blocked", f"Unrequested completion of {op.task_id}.",
                                "Kept the task open while planning its time.")
                    continue
                if op.op == "CREATE_TASK" and self.request.get("signal") == "urgent_dropin":
                    deadline = self.request.get("urgent_deadline")
                    if isinstance(deadline, str):
                        deadline = datetime.fromisoformat(deadline)
                    if deadline and op.deadline != deadline:
                        self.record("DDL_PRESERVATION", "repaired", "The urgent task's hard deadline was changed.",
                                    "Used the deadline supplied with the urgent request.")
                        op = op.model_copy(update={"deadline": deadline})
                clears_deadline = op.op == "UPDATE_TASK" and "deadline" in op.model_fields_set and op.deadline is None
                if task and task.deadline and (clears_deadline or (op.deadline and op.deadline > task.deadline)):
                    self.record("DDL_PRESERVATION", "repaired", f"Agent loosened the deadline of '{task.title}'.",
                                "Restored the original hard deadline.")
                    op = op.model_copy(update={"deadline": task.deadline})
            try:
                tasks, prefs = scheduler.project_operations(tasks, prefs, [op], now)
            except (ValueError, OverflowError):
                self.record("SCHEMA_REPAIR", "repaired", f"{op.op} cannot apply to {op.task_id or 'this context'}.",
                            "Omitted the operation with invalid fields or a missing target.")
                continue
            ops.append(op)
            if op.fixed_start and op.task_id:
                fixed_seen.add(op.task_id)
        if not self.strict or (not ops and not reroute_locked):
            return ops, tasks, prefs
        check_prefs = prefs.model_copy(update={"preferred_window": self.window_override}) if self.window_override else prefs
        existing_ids = {t.id for t in self.context.tasks}
        only_creates = (self.request["kind"] == "chat" and bool(ops) and not reroute_locked
                        and all(op.op in {"CREATE_TASK", "RESCHEDULE_TASK", "SPLIT_TASK", "FLAG_CONFLICT"}
                                and op.task_id not in existing_ids for op in ops))
        # Fitting an unscheduled addition must not repack every existing event in
        # a mixed command. A rename, note or priority edit keeps its original slot.
        fixed_existing = set()
        if self.request["kind"] == "chat":
            slot_fields = {"fixed_start", "scheduled_start", "scheduled_end", "estimated_minutes", "deadline"}
            movable = {op.task_id for op in ops if op.op in {"RESCHEDULE_TASK", "SPLIT_TASK", "FLAG_CONFLICT"}
                       or (op.op == "UPDATE_TASK" and op.model_fields_set & slot_fields)}
            fixed_existing = existing_ids - movable
        check_tasks = [t.model_copy(update={"locked": True}) if t.id in fixed_existing else t for t in tasks]
        late = [t for t in check_tasks if t.status in scheduler.OPEN and not t.locked and t.deadline
                and t.scheduled_end and t.scheduled_end > t.deadline]
        capacity = (scheduler.schedule_violations(check_tasks, check_prefs, now, enforce_max_block=self.split_blocks)
                    if ops or reroute_locked else {})
        created = {op.task_id for op in ops if op.op == "CREATE_TASK"}
        for task in tasks:
            if task.id in created and not task.scheduled_start and task.risk_flag != "conflict":
                capacity[task.id] = "The new task has no focus block."
        for t in late:
            self.record("DDL_PRESERVATION", "repaired", f"'{t.title}' finishes past its hard deadline.",
                        "Refit the work before its deadline or flag the unschedulable remainder.")
        for task_id, problem in capacity.items():
            self.record("CAPACITY_GUARD", "repaired", f"{task_id}: {problem}",
                        "Repacked flexible work within focus and break limits.")
        if late or capacity or (reroute_locked and self.request.get("kind") in ("quick", "schedule")):
            sig = self.request.get("signal")
            if sig in ("push_tomorrow", "push_later"):
                base_prefs = self.context.preferences
                placement = scheduler.quick_operations(self.context.tasks, base_prefs, self.request, now)
                tasks, prefs = scheduler.project_operations(self.context.tasks, base_prefs, placement, now)
                return placement, tasks, prefs
            earliest = {}
            if sig == "running_late":
                delta = timedelta(minutes=self.request.get("minutes_delta") or 45)
                earliest = {t.id: max(now, t.scheduled_start or now) + delta
                            for t in self.context.tasks if not t.locked}
            unavailable = {op.task_id for op in ops if op.fixed_start and not op.scheduled_start}
            plan_now = chat_plan_start(self.request.get("content", ""), now) if only_creates else now
            placement = scheduler.schedule_tasks([t for t in check_tasks if t.id not in unavailable], check_prefs,
                                                 plan_now, earliest=earliest, split_blocks=self.split_blocks)
            tasks, prefs = scheduler.project_operations(tasks, prefs, placement, now)
            # Remove superseded, infeasible slots from the actual proposal, including
            # times attached to a newly created task. Keep metadata and split actions.
            replaced = {op.task_id for op in placement if op.op in ("RESCHEDULE_TASK", "SPLIT_TASK")}
            cleaned = []
            for original in ops:
                if original.task_id in replaced and original.op in ("CREATE_TASK", "RESCHEDULE_TASK", "UPDATE_TASK"):
                    fields = original.model_dump(exclude_unset=True, exclude={"scheduled_start", "scheduled_end"})
                    if original.op != "CREATE_TASK" and not fields.keys() - {"op", "task_id", "reason"}:
                        continue
                    if original.op == "RESCHEDULE_TASK":
                        fields["op"] = "UPDATE_TASK"
                    original = AgentOperation.model_validate(fields)
                cleaned.append(original)
            # Retain necessary intermediate steps when later operations depend on them.
            try:
                rebuilt, _ = scheduler.project_operations(self.context.tasks, self.context.preferences,
                                                           cleaned + placement, now)
                if {t.id: t for t in tasks} == {t.id: t for t in rebuilt}:
                    ops = cleaned
            except (ValueError, OverflowError):
                pass
            ops += placement
        return ops, tasks, prefs

    def unmet_request(self, ops):
        kind = self.request["kind"]
        creates = [op for op in ops if op.op == "CREATE_TASK"]
        if kind == "intake":
            drafts = [TaskDraft.model_validate(d) for d in self.request.get("drafts", [])]
            if drafts:
                fields = ("title", "deadline", "estimated_minutes", "priority", "energy_required", "fixed_start")
                expected = [tuple(getattr(d, key) for key in fields) for d in drafts]
                actual = [tuple(getattr(op, key) for key in fields) for op in creates]
                if Counter(expected) != Counter(actual):
                    return "Intake operations do not preserve the supplied task drafts."
        if kind == "quick":
            signal = self.request["signal"]
            if signal == "urgent_dropin":
                if len(creates) != 1 or creates[0].priority != "P0":
                    return "An urgent drop-in needs one new P0 task."
                if self.request.get("urgent_title") and creates[0].title != self.request["urgent_title"]:
                    return "The urgent task title was changed."
                if self.request.get("minutes_delta") and creates[0].estimated_minutes != self.request["minutes_delta"]:
                    return "The urgent task's requested duration was changed."
            elif creates:
                return "This replan created unrelated tasks."
            if signal == "low_energy" and not any(
                op.op == "SET_ENERGY_MODE" and op.energy_mode == "low_energy" for op in ops
            ):
                return "The requested low energy mode was missing."
        if kind == "schedule" and creates:
            return "The schedule request created an unrelated task."
        if kind == "chat" and creates:
            if chat_blocks_tasks(self.request["content"]) and not any(
                    op.op == "CREATE_TASK" for op in reference_plan(self.context, self.request).operations):
                return "The request did not ask to add tasks."
            requested = parse_tasks(self.request["content"], now=self.context.now_iso, chat=True)
            if normalize_chat_end_limits(self.request["content"]) != self.request["content"]:
                if Counter(d.deadline for d in requested if d.deadline) - Counter(op.deadline for op in creates):
                    return "Preserve the user's requested end limits using deadline."
            req_times = [d.fixed_start for d in requested if d.fixed_start]
            if req_times:
                has_day = bool(re.search(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}月\d{1,2}[日号]|今天|明天|后天|今早|明早|明晚|后晚|周[一二三四五六日天]|tomorrow|today|next ", self.request["content"], re.I))
                if has_day:
                    missing = Counter(req_times) - Counter(op.fixed_start for op in creates if op.fixed_start)
                else:
                    missing = Counter((t.hour, t.minute) for t in req_times) - Counter(
                        (op.fixed_start.astimezone(self.context.now_iso.tzinfo).hour,
                         op.fixed_start.astimezone(self.context.now_iso.tzinfo).minute)
                        for op in creates if op.fixed_start)
                if missing:
                    return "Preserve the user's requested start times using fixed_start."
        if not ops and reference_plan(self.context, self.request).operations:
            return "The agent returned no applicable operations for the request."
        return ""

    async def run(self, adapter):
        started = perf_counter()
        raw_valid_json, retries, fallback = False, 0, False
        feedback = None
        accepted = False
        external_chat = (self.request["kind"] == "chat"
                         and adapter.config.provider not in {"builtin_reference", "mock_noisy_agent"})
        content = self.request.get("content", "")
        needs_plan = external_chat and asks_for_new_plan(content) and chat_wants_tasks(content)
        readable_reply = ""
        summary, operations = "", []
        for attempt in range(2 if self.strict else 1):
            retries = attempt
            prior_violations = len(self.violations)
            try:
                raw = await adapter.generate(self.context, self.request, feedback)
                data, exact_json = _read_object(raw)
                is_action = isinstance(data, dict) and isinstance(data.get("operations"), list)
                if external_chat and isinstance(raw, str) and raw.strip():
                    # Prose, clarifying questions and code/LaTeX answers are valid chat; keep action payloads strict.
                    text = data.strip() if isinstance(data, str) else raw.strip()
                    casual = not needs_plan and not chat_wants_tasks(content) and not reference_plan(self.context, self.request).operations
                    if casual and text and text != "null" and not is_action and not (exact_json and isinstance(data, (dict, list))):
                        raw_valid_json = not attempt
                        summary, operations, accepted = text, [], True
                        break
                    if (text and text != "null" and "{" not in text and not text.startswith(("[", "```json"))
                            and not isinstance(data, (dict, list))):
                        readable_reply = text
                    elif isinstance(data, dict):
                        reply = data.get("assistant_message") or data.get("summary")
                        if isinstance(reply, str) and reply.strip():
                            readable_reply = reply.strip()
                if not attempt:
                    raw_valid_json = exact_json
                candidate, repaired = _normalize(data)
                if repaired or not exact_json:
                    self.record("SCHEMA_REPAIR", "repaired", "Agent output did not satisfy the MACP action schema.",
                                "Extracted the object and normalized recoverable fields.")
                operations, _, _ = self.inspect(candidate)
                problem = self.unmet_request(operations) if self.strict else ""
                if needs_plan and not any(op.op == "CREATE_TASK" for op in operations):
                    problem = "Return the new plan as CREATE_TASK operations, one per task."
                if self.strict and len(candidate.operations) != len(data["operations"]):
                    problem = "One or more requested operations could not be represented."
                cosmetic_only = external_chat and bool(operations) and not problem and len(candidate.operations) == len(data["operations"])
                if self.strict and (problem or (not attempt and (repaired or not exact_json) and not cosmetic_only)):
                    feedback = problem or ("Return assistant_message, pet_mood, pet_whisper and operations "
                                           "with a reason for every action.")
                    self.record("REPAIR_AND_FALLBACK", "warning", feedback,
                                "Requested a corrected plan from the adapter.")
                    if attempt and problem:
                        break
                    continue
                summary = candidate.assistant_message
                if self.strict and any(v.rule_id != "SCHEMA_REPAIR" for v in self.violations[prior_violations:]) and operations:
                    # The original prose may claim that a now-blocked action was performed.
                    summary = ("Review the corrected schedule proposal." if self.request.get("language") == "en"
                               else "请确认已校正的计划草案。")
                accepted = True
                break
            except (AgentError, ValueError, RecursionError, OverflowError) as exc:
                if isinstance(exc, AgentError) and self.request.get("kind") == "chat":
                    if readable_reply:
                        break
                    raise
                feedback = str(exc)
                self.record("PROVIDER_ERROR" if isinstance(exc, AgentError) else "SCHEMA_REPAIR",
                            "warning", feedback, "Requested a corrected action plan." if self.strict
                            else "No usable raw proposal was returned.")
                summary, operations = feedback, []
        if not accepted and external_chat and readable_reply:
            notice = ("No calendar changes were made." if self.request.get("language") == "en"
                      else "这次没有写入日历。")
            summary, operations, accepted = f"{notice}\n\n{readable_reply}", [], True
        if not accepted and external_chat:
            raise AgentError("The agent returned an unusable response. No tasks were added." if self.request.get("language") == "en"
                             else "模型没有返回可用的结果，日历未改动。请重试或补充任务和时间。")
        if self.strict and not accepted:
            fallback = True
            corrected = reference_plan(self.context, self.request)
            operations, _, _ = self.inspect(corrected)
            summary = corrected.assistant_message
            self.record("REPAIR_AND_FALLBACK", "repaired", "The repair attempt did not produce a usable plan.",
                        "Used the deterministic reference planner.")
        score = max(0, 100 - min(len(self.violations), 7) - 3 * fallback)
        if not self.strict:
            score = max(0, (100 if raw_valid_json else 55) - 10 * len(self.violations))
            if not operations and feedback:
                score = 0
        report = ComplianceReport(agent_id=adapter.config.id, agent_name=adapter.config.name,
                                  raw_valid_json=raw_valid_json, repair_attempts=retries,
                                  fallback_used=fallback, score=score,
                                  latency_ms=round((perf_counter() - started) * 1000),
                                  violations=self.violations)
        return summary, operations, report


async def suggested_starts(agent, api_key, tasks, prefs, now):
    """Only start times for the unlocked backlog can influence one-click scheduling."""
    request = {"kind": "schedule", "scope": "unscheduled", "instructions": (
        "Suggest the earliest suitable start for each unscheduled, unlocked task. Use RESCHEDULE_TASK only. "
        "Respect deadlines, priority, busy intervals, breaks, focus limits and the preferred window. "
        "Match demanding work to high energy and favor lighter work in low energy mode.")}
    context = build_context_snapshot(tasks, prefs, now, request=request)
    adapter = ADAPTERS[agent.provider](agent, api_key)
    try:
        data, _ = _read_object(await adapter.generate(context, request))
        candidate, _ = _normalize(data)
        eligible = {t.id for t in tasks if not t.locked}
        return {op.task_id: op.scheduled_start for op in candidate.operations
                if op.op == "RESCHEDULE_TASK" and op.task_id in eligible
                and op.scheduled_start and op.scheduled_start >= now}
    except (AgentError, ValueError, RecursionError, OverflowError):
        return {}


async def plan(agent, api_key, tasks, prefs, request, *, now=None):
    now = now or datetime.now().astimezone()
    if request["kind"] == "intake" and request.get("text") and not request.get("drafts"):
        request = {**request, "drafts": parse_tasks(request["text"], request.get("language"), now)}
    context = build_context_snapshot(tasks, prefs, now, request=request)
    enforcer = ConstraintEnforcer(context, request, agent.strict_constraints)
    return await enforcer.run(ADAPTERS[agent.provider](agent, api_key))

