"""Task placement, MACP operation projection and reversible SQLite commits."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from uuid import NAMESPACE_URL, uuid4, uuid5

from .schemas import AgentOperation, ProposalDiffItem, ScheduleProposal, Task, UserPreferences


MINUTE = timedelta(minutes=1)
OPEN = {"todo", "in_progress"}


def _now(value):
    return value or datetime.now().astimezone()


def evaluate_risk(task: Task, now=None) -> Task:
    now = _now(now)
    flag, reason = "none", ""
    if task.status in OPEN:
        if task.deadline and task.deadline < now:
            flag, reason = "overdue", "The hard deadline has passed."
        elif task.risk_flag == "conflict" and task.risk_reason:
            flag, reason = "conflict", task.risk_reason
        elif task.deadline and task.scheduled_end and task.scheduled_end > task.deadline:
            flag, reason = "conflict", "The scheduled block finishes after the hard deadline."
        elif task.deadline and task.deadline <= now + timedelta(hours=48):
            hours = 24 if task.deadline <= now + timedelta(hours=24) else 48
            flag, reason = "tight", f"Due within {hours} hours."
    return task.model_copy(update={"risk_flag": flag, "risk_reason": reason})


def _priority(task):
    return (task.priority, task.deadline is None, task.deadline,
            task.scheduled_start is None, task.scheduled_start, task.id)


def _window(day: date, window: str, tz):
    windows = {
        "morning": (8, 12), "afternoon": (13, 18), "evening": (18, 23),
        "night": (18, 23), "上午": (8, 12), "下午": (13, 18), "晚上": (18, 23),
    }
    midnight = datetime.combine(day, time.min, tz)
    clock_range = re.fullmatch(r"(\d\d?):(\d\d)\s*[-–]\s*(\d\d?):(\d\d)", window.strip())
    if clock_range:
        h1, m1, h2, m2 = map(int, clock_range.groups())
        if h1 < 24 and h2 <= 24 and m1 < 60 and m2 < 60 and (h2 < 24 or m2 == 0):
            start, end = h1 * 60 + m1, h2 * 60 + m2
            if start < end:
                return midnight + start * MINUTE, midnight + end * MINUTE
    start, end = windows.get(window.lower(), (8, 22))
    return midnight + timedelta(hours=start), midnight + timedelta(hours=end)


def _part_id(task_id, existing):
    index = 1
    while True:
        candidate = "tsk_" + uuid5(NAMESPACE_URL, f"mote-planner:{task_id}:{index}").hex
        if candidate not in existing:
            return candidate
        index += 1


def _remainder(task, minutes, now, existing):
    match = re.search(r" \(part (\d+)\)$", task.title)
    base = task.title[:match.start()] if match else task.title
    number = int(match[1]) + 1 if match else 2
    return task.model_copy(update={
        "id": _part_id(task.id, existing), "title": f"{base} (part {number})",
        "steps": [],  # A continuation must not duplicate the original checklist.
        "estimated_minutes": minutes, "scheduled_start": None, "scheduled_end": None,
        "created_at": now, "updated_at": now, "risk_flag": "none", "risk_reason": "",
    })


def ensure_operation_ids(operations):
    return [
        op.model_copy(update={"task_id": "tsk_" + uuid4().hex})
        if op.op == "CREATE_TASK" and not op.task_id else op
        for op in operations
    ]


def reserve_fixed(creates, tasks, now):
    """Reserve explicit clock ranges before flexible work, without displacing calendar entries."""
    by_id = {t.id: t for t in tasks}
    deleted = {op.task_id for op in creates if op.op == "DELETE_TASK" and op.task_id}
    batch_minutes = {op.task_id: op.estimated_minutes for op in creates if op.task_id and op.estimated_minutes}
    occupied = [(t.id, t.scheduled_start, t.scheduled_end) for t in tasks
                if t.status != "deferred" and t.scheduled_start and t.scheduled_end and t.id not in deleted]
    result = []
    for op in creates:
        if op.fixed_start:
            if op.op not in {"CREATE_TASK", "UPDATE_TASK", "RESCHEDULE_TASK"}:
                raise ValueError("Only task creation or rescheduling may request a fixed start.")
            existing = by_id.get(op.task_id) if op.task_id else None
            minutes = op.estimated_minutes or batch_minutes.get(op.task_id) or (existing.estimated_minutes if existing else 30)
            deadline = op.deadline if op.deadline is not None else (existing.deadline if existing else None)
            start = op.fixed_start.astimezone(now.tzinfo)
            end = start + minutes * MINUTE
            free = start >= now and (not deadline or end <= deadline) and not any(
                tid != op.task_id and left < end and start < right for tid, left, right in occupied)
            if free:
                occupied = [item for item in occupied if item[0] != op.task_id]
                occupied.append((op.task_id, start, end))
                op = op.model_copy(update={"scheduled_start": start, "scheduled_end": end})
            elif op.op == "CREATE_TASK":
                op = op.model_copy(update={"scheduled_start": None, "scheduled_end": None})
            else:
                raise ValueError("Requested fixed time overlaps an existing task or violates its deadline.")
        result.append(op)
    return result


def project_operations(tasks, prefs, operations, now=None, *, source="text"):
    """Pure preview. CREATE ids must already be assigned when persisting a proposal."""
    now = _now(now)
    projected = {task.id: task for task in tasks}
    for op in operations:
        kind = op.op
        if kind == "SET_ENERGY_MODE":
            if op.energy_mode is None:
                raise ValueError("SET_ENERGY_MODE requires energy_mode.")
            prefs = UserPreferences.model_validate({**prefs.model_dump(), "energy_mode": op.energy_mode})
            continue
        values = op.model_dump(exclude_none=True, exclude={"op", "task_id", "reason", "energy_mode", "fixed_start"})
        if kind == "UPDATE_TASK":
            for nullable in ("deadline", "scheduled_start", "scheduled_end"):
                if nullable in op.model_fields_set:
                    values[nullable] = getattr(op, nullable)
        if kind == "RESCHEDULE_TASK" and op.scheduled_start is None and op.scheduled_end is None:
            values.update(scheduled_start=None, scheduled_end=None)
        if kind == "CREATE_TASK":
            if not op.task_id or not op.title or op.task_id in projected:
                raise ValueError("CREATE_TASK requires a new task id and title.")
            if values.get("scheduled_start") and not values.get("scheduled_end"):
                values["scheduled_end"] = values["scheduled_start"] + MINUTE * (op.estimated_minutes or 30)
            if op.fixed_start:
                if op.scheduled_start:
                    end = op.fixed_start + (op.estimated_minutes or 30) * MINUTE
                    if op.scheduled_start != op.fixed_start or values["scheduled_end"] != end:
                        raise ValueError("A fixed event must match the requested time range.")
                    values["locked"] = True
                else:
                    values.update(risk_flag="conflict", risk_reason=f"Requested start {op.fixed_start:%Y-%m-%d %H:%M} unavailable.")
            task = Task(id=op.task_id, source=source, created_at=now, updated_at=now, **values)
        else:
            if op.task_id not in projected:
                raise ValueError(f"{kind} targets a missing task.")
            task = projected[op.task_id]
            if kind == "DELETE_TASK":
                del projected[task.id]
                continue
            if kind == "FLAG_CONFLICT":
                projected[task.id] = task.model_copy(update={
                    "risk_flag": "conflict", "risk_reason": op.reason or "Review the deadline or available hours.",
                    "updated_at": now,
                })
                continue
            if kind == "COMPLETE_TASK":
                values = {"status": "done"}
            elif kind == "SPLIT_TASK":
                first = op.estimated_minutes
                if not first or first >= task.estimated_minutes:
                    raise ValueError("SPLIT_TASK needs a first block shorter than the task.")
                rest = _remainder(task, task.estimated_minutes - first, now, projected)
                projected[rest.id] = evaluate_risk(rest, now)
            if {"scheduled_start", "scheduled_end", "estimated_minutes"} & values.keys():
                start = values.get("scheduled_start", task.scheduled_start)
                if values.get("scheduled_end") is None:
                    minutes = values.get("estimated_minutes", task.estimated_minutes)
                    values["scheduled_end"] = start + minutes * MINUTE if start else None
            if {"scheduled_start", "scheduled_end", "deadline"} & values.keys():
                values.update(risk_flag="none", risk_reason="")
            if op.fixed_start and op.scheduled_start and kind in {"UPDATE_TASK", "RESCHEDULE_TASK"}:
                values["locked"] = True
            task = Task.model_validate({**task.model_dump(), **values, "updated_at": now})
        projected[task.id] = evaluate_risk(task, now)
    # A no-op can be one step of a larger batch. If the net change is only the
    # update timestamp, keep the exact row the user saw before this proposal.
    for original in tasks:
        item = projected.get(original.id)
        if item is None or item is original:
            continue
        if item.model_copy(update={"updated_at": original.updated_at}) == original:
            projected[original.id] = original
    return list(projected.values()), prefs


def schedule_drafts(creates, tasks, prefs, now, *, selected_start=None, order=None, split_blocks=False):
    creates = reserve_fixed(creates, tasks, now)
    projected, _ = project_operations(tasks, prefs, creates, now)
    # An occupied appointment remains an unscheduled task until the user chooses a new time.
    unavailable = {op.task_id for op in creates if op.fixed_start and not op.scheduled_start}
    eligible = [task for task in projected if task.id not in unavailable]
    return creates + schedule_tasks(eligible, prefs, now, selected_start=selected_start, order=order,
                                    split_blocks=split_blocks)


def _day_usage(intervals, day, tz):
    midnight = datetime.combine(day, time.min, tz)
    tomorrow = midnight + timedelta(days=1)
    portions = (max(timedelta(), min(end, tomorrow) - max(start, midnight)) for start, end in intervals)
    return sum(portions, timedelta())


def _first_gap(intervals, cursor, right, pause, minimum=MINUTE):
    """Find the first continuous opening long enough for a split block or an entire appointment."""
    if cursor.second or cursor.microsecond:
        cursor = cursor.replace(second=0, microsecond=0) + MINUTE
    for taken_start, taken_end in sorted(intervals):
        if taken_end + pause <= cursor:
            continue
        gap = min(taken_start - pause, right) - cursor
        if gap >= minimum:
            return cursor, gap
        cursor = max(cursor, taken_end + pause)
        if cursor.second or cursor.microsecond:
            cursor = cursor.replace(second=0, microsecond=0) + MINUTE
        if cursor + minimum > right:
            return None
    if right - cursor >= minimum:
        return cursor, right - cursor
    return None


def _first_block(intervals, prefs, start, wanted, deadline, selected_start=None, *, whole_blocks=False, split_blocks=False):
    """Find the earliest usable portion, including gaps before a locked slot."""
    pause = prefs.break_minutes * MINUTE
    cap = min(wanted, prefs.max_block_minutes) * MINUTE if split_blocks else wanted * MINUTE
    day = start.date()
    while True:
        left, right = _window(day, prefs.preferred_window, start.tzinfo)
        if selected_start and day == selected_start.date():
            left = selected_start
            right = datetime.combine(day + timedelta(days=1), time.min, start.tzinfo)
        minimum = MINUTE
        if whole_blocks:
            # Keep the task intact whenever a single day's window/capacity can hold it.
            minimum = min(right - left, cap, prefs.daily_focus_minutes * MINUTE)
        cursor = max(start, left)
        if deadline and cursor >= deadline:
            return None
        if deadline:
            right = min(right, deadline)
        available = prefs.daily_focus_minutes * MINUTE - _day_usage(intervals, day, start.tzinfo)
        block = min(cap, available)
        if block >= minimum:
            slot = _first_gap(intervals, cursor, right, pause, minimum)
            if slot:
                return slot[0], int(min(block, slot[1]) // MINUTE)
        day += timedelta(days=1)


def schedule_tasks(tasks, prefs, now=None, *, earliest=None, order=None, selected_start=None,
                   whole_blocks=False, split_blocks=False):
    """Pack open work by urgency. Each split preserves its remaining minutes as a task."""
    now = _now(now)
    earliest = earliest or {}
    ranks = {task_id: rank for rank, task_id in enumerate(order or ())}
    movable = [task for task in tasks if task.status in OPEN and not task.locked]
    intervals = [
        (task.scheduled_start, task.scheduled_end) for task in tasks
        if (task.locked or task.status == "done") and task.status != "deferred"
        and task.scheduled_start and task.scheduled_end
    ]
    operations = []
    existing = {task.id for task in tasks}
    use_whole = whole_blocks or not split_blocks
    for task in sorted(movable, key=lambda t: (ranks.get(t.id, len(ranks)), _priority(t))):
        cursor = max(now, earliest.get(task.id, now), selected_start or now).astimezone(now.tzinfo)
        while True:
            slot = _first_block(intervals, prefs, cursor, task.estimated_minutes, task.deadline, selected_start,
                                whole_blocks=use_whole, split_blocks=split_blocks)
            if slot is None and use_whole and not whole_blocks:
                # Fall back to splitting only when no intact slot fits before the deadline.
                slot = _first_block(intervals, prefs, cursor, task.estimated_minutes, task.deadline, selected_start,
                                    whole_blocks=False, split_blocks=split_blocks)
            if slot is None:
                if task.scheduled_start or task.scheduled_end:
                    operations.append(AgentOperation(op="RESCHEDULE_TASK", task_id=task.id,
                        scheduled_start=None, scheduled_end=None, reason="Release the infeasible slot."))
                reason = "No focus time remains before the hard deadline. Reduce the work or extend the deadline."
                operations.append(AgentOperation(op="FLAG_CONFLICT", task_id=task.id, reason=reason))
                break
            start, minutes = slot
            end = start + minutes * MINUTE
            intervals.append((start, end))
            placement = dict(task_id=task.id, scheduled_start=start, scheduled_end=end)
            if minutes == task.estimated_minutes:
                if task.scheduled_start != start or task.scheduled_end != end or task.risk_flag == "conflict":
                    operations.append(AgentOperation(op="RESCHEDULE_TASK", **placement,
                        reason="Reserve available focus time within the preferred window."))
                break
            operations.append(AgentOperation(op="SPLIT_TASK", **placement, estimated_minutes=minutes,
                reason="Keep this focus block and schedule the remaining work separately."))
            task = _remainder(task, task.estimated_minutes - minutes, now, existing)
            existing.add(task.id)
            cursor = end + prefs.break_minutes * MINUTE
    return operations


def schedule_backlog(tasks, prefs, now, suggested):
    """Fit suggestions into free time. Never give up a feasible deadline for a model suggestion."""
    energy = ["low", "medium", "high"] if prefs.energy_mode == "low_energy" else ["high", "medium", "low"]
    pending = [t for t in tasks if not t.locked and t.status in OPEN]
    pending.sort(key=lambda t: (t.deadline is None, t.deadline, t.priority,
                                energy.index(t.energy_required), t.created_at, t.id))
    order = [t.id for t in pending]
    local = schedule_tasks(tasks, prefs, now, order=order, whole_blocks=True)
    # Only use suggestions that fit the task's first available day and focus window.
    starts = {}
    for op in local:
        hint = suggested.get(op.task_id)
        if hint and op.scheduled_start:
            left, right = _window(op.scheduled_start.date(), prefs.preferred_window, now.tzinfo)
            if left <= hint <= right - (op.scheduled_end - op.scheduled_start):
                starts[op.task_id] = hint
    if not starts:
        return local, False
    fitted = schedule_tasks(tasks, prefs, now, order=order, earliest=starts, whole_blocks=True)
    blocked = {op.task_id for op in local if op.op == "FLAG_CONFLICT"}
    if any(op.op == "FLAG_CONFLICT" and op.task_id not in blocked for op in fitted):
        return local, False
    return fitted, True


def schedule_violations(tasks, prefs, now=None, *, enforce_max_block=False):
    """Return problems with scheduled flexible blocks, including proximity to fixed work."""
    now = _now(now)
    result, by_day = {}, defaultdict(list)
    scheduled = [t for t in tasks if t.status != "deferred" and t.scheduled_start and t.scheduled_end]
    for task in scheduled:
        start = task.scheduled_start.astimezone(now.tzinfo)
        end = task.scheduled_end.astimezone(now.tzinfo)
        by_day[start.date()].append(task)
        if task.locked or task.status == "done":
            continue
        left, right = _window(start.date(), prefs.preferred_window, now.tzinfo)
        duration = end - start
        if start < left or end > right:
            result[task.id] = "Outside the preferred focus window."
        elif duration != task.estimated_minutes * MINUTE or (enforce_max_block and duration > prefs.max_block_minutes * MINUTE):
            result[task.id] = "Focus block length does not fit the task or maximum block size."
    intervals = [(task.scheduled_start, task.scheduled_end) for task in scheduled]
    for day, same_day in by_day.items():
        if _day_usage(intervals, day, now.tzinfo) > prefs.daily_focus_minutes * MINUTE:
            result.update({t.id: "The day exceeds focus capacity." for t in same_day if not t.locked and t.status != "done"})
    ordered = sorted(scheduled, key=lambda t: t.scheduled_start)
    for index, task in enumerate(ordered):
        for other in ordered[index + 1:]:
            if other.scheduled_start >= task.scheduled_end + prefs.break_minutes * MINUTE:
                break
            for overlapping in (task, other):
                if not overlapping.locked and overlapping.status != "done":
                    result[overlapping.id] = "The block overlaps another block or its break."
    return result


def quick_operations(tasks, prefs, request, now=None):
    now = _now(now)
    req = request.model_dump() if hasattr(request, "model_dump") else request
    signal = req["signal"]
    delta = req.get("minutes_delta") or (30 if signal == "urgent_dropin" else 45)
    moves = sorted(
        (t for t in tasks if t.status in OPEN and not t.locked),
        key=lambda t: (t.scheduled_start is None, t.scheduled_start, _priority(t)),
    )
    order = [t.id for t in moves]
    earliest = {t.id: t.scheduled_start for t in moves if t.scheduled_start}
    operations = []
    if signal == "running_late":
        earliest = {t.id: max(now, t.scheduled_start or now) + delta * MINUTE for t in moves}
    elif signal == "low_energy":
        operations.append(AgentOperation(op="SET_ENERGY_MODE", energy_mode="low_energy",
            reason="Bring lighter work into the next available focus blocks."))
        energy = {"low": 0, "medium": 1, "high": 2}
        order = [t.id for t in sorted(moves, key=lambda t: (energy[t.energy_required], _priority(t)))]
        earliest = {}
        for t in moves:
            if t.energy_required == "high" and t.scheduled_start:
                later = t.scheduled_start + max(1, prefs.break_minutes) * MINUTE
                if t.deadline:
                    later = min(later, t.deadline - t.estimated_minutes * MINUTE)
                earliest[t.id] = later
    elif signal == "urgent_dropin":
        urgent = AgentOperation(op="CREATE_TASK", task_id="tsk_" + uuid4().hex,
            title=req.get("urgent_title") or ("Urgent task" if req.get("language") == "en" else "临时紧急任务"),
            priority="P0", estimated_minutes=delta, deadline=req.get("urgent_deadline"),
            category="project", notes=req.get("note") or "", reason="Reserve time for the urgent request.")
        operations.append(urgent)
        tasks, prefs = project_operations(tasks, prefs, operations, now)
        order.insert(0, urgent.task_id)
    elif signal in {"push_tomorrow", "push_later", "finished_early"}:
        targets = [t for t in moves if not req.get("task_id") or t.id == req["task_id"]]
        for target in targets:
            # Leave other commitments in place when only one block was requested.
            occupied = [t if t.id == target.id else t.model_copy(update={"locked": True}) for t in tasks]
            if signal == "push_tomorrow":
                base_day = target.scheduled_start.astimezone(now.tzinfo).date() if target.scheduled_start else now.date()
                tomorrow = max(now.date() + timedelta(days=1), base_day + timedelta(days=1))
                start = _window(tomorrow, prefs.preferred_window, now.tzinfo)[0]
                return schedule_tasks(occupied, prefs, now, earliest={target.id: start})
            if signal == "push_later":
                cur_start = target.scheduled_start or now
                step_mins = max(delta, 30)
                start = max(now, cur_start + step_mins * MINUTE)
                if target.deadline:
                    latest_ok = target.deadline - target.estimated_minutes * MINUTE
                    if start > latest_ok and latest_ok > cur_start:
                        start = latest_ok
                return schedule_tasks(occupied, prefs, now, earliest={target.id: start})
            if target.scheduled_start and target.scheduled_start <= now:
                continue
            start = (target.scheduled_start or now) - delta * MINUTE
            proposed = schedule_tasks(occupied, prefs, now, earliest={target.id: start})
            if proposed and proposed[0].scheduled_start and (
                not target.scheduled_start or proposed[0].scheduled_start < target.scheduled_start
            ):
                return proposed
        return []
    else:
        raise ValueError(f"Unknown quick signal: {signal}")
    return operations + schedule_tasks(tasks, prefs, now, earliest=earliest, order=order)


def _task_summary(task):
    if task is None:
        return "No task"
    details = [task.title, task.priority, task.status, f"{task.estimated_minutes} min"]
    if task.scheduled_start and task.scheduled_end:
        end = task.scheduled_end
        last = f"{end:%H:%M}" if end.date() == task.scheduled_start.date() else f"{end:%Y-%m-%d %H:%M}"
        details.append(f"{task.scheduled_start:%Y-%m-%d %H:%M} – {last}")
    else:
        details.append("Unscheduled")
    if task.risk_flag == "conflict":
        details.append(task.risk_reason)
    return " · ".join(details)


def _batch_slots(operations, prefs, now):
    projected, _ = project_operations([], prefs, operations, now)
    tasks = {task.id: task for task in projected}
    groups = {op.task_id: [tasks[op.task_id]] for op in operations if op.op == "CREATE_TASK"}
    # schedule_tasks places all parts of a draft consecutively, including any unplaced remainder.
    parts = None
    for op in operations:
        if op.op == "CREATE_TASK":
            continue
        if op.task_id in groups:
            parts = groups[op.task_id]
            continue
        if parts is None:
            raise ValueError("Missing draft for the scheduled block.")
        parts.append(tasks[op.task_id])
    return groups


def batch_diffs(operations, previous, prefs, now, language, existing):
    """Compare slots per original draft even when a split is added or merged."""
    def describe(parts, fixed_start):
        slots = []
        for part in parts:
            if part.scheduled_start or fixed_start:
                start = part.scheduled_start or fixed_start.astimezone(now.tzinfo)
                end = part.scheduled_end or start + part.estimated_minutes * MINUTE
                finish = end.strftime("%H:%M" if end.date() == start.date() else "%Y-%m-%d %H:%M")
                slot = f"{start:%Y-%m-%d %H:%M} – {finish}"
                if not part.scheduled_start:
                    slot += " (unavailable)" if language == "en" else "（不可用）"
                slots.append(slot)
            else:
                slots.append(f"{part.estimated_minutes} min unscheduled" if language == "en"
                             else f"{part.estimated_minutes} 分钟无法在截止前排入")
        return "\n".join(slots)

    before = _batch_slots(previous.operations, prefs, now) if previous else {}
    old_starts = {op.task_id: op.fixed_start for op in previous.operations if op.fixed_start} if previous else {}
    starts = {op.task_id: op.fixed_start for op in operations if op.fixed_start}
    groups = _batch_slots(operations, prefs, now)
    occupied = [(t.scheduled_start, t.scheduled_end) for t in existing
                if t.status != "deferred" and t.scheduled_start and t.scheduled_end]
    occupied.extend((t.scheduled_start, t.scheduled_end) for parts in groups.values() for t in parts if t.scheduled_start)
    diffs = []
    for task_id, parts in groups.items():
        old = describe(before[task_id], old_starts.get(task_id)) if task_id in before else ""
        new = describe(parts, starts.get(task_id))
        changed = bool(old and old != new)
        change = "rescheduled" if changed else "added"
        risk = parts[0].risk_flag
        suggested = None
        if any(part.risk_flag == "conflict" for part in parts):
            risk, change = "conflict", "conflict_flagged"
            if task_id in starts:
                start = starts[task_id].astimezone(now.tzinfo)
                limit = datetime.combine(start.date() + timedelta(days=1), time.min, now.tzinfo)
                if parts[0].deadline:
                    limit = min(limit, parts[0].deadline)
                gap = _first_gap(occupied, max(start, now), limit, prefs.break_minutes * MINUTE,
                                 parts[0].estimated_minutes * MINUTE)
                if gap:
                    suggested = gap[0]
        elif len(parts) > 1:
            change = "split"
        diffs.append(ProposalDiffItem(task_id=task_id, title=parts[0].title, change_type=change,
                                      before_summary=old if changed else "", after_summary=new, risk_flag=risk,
                                      suggested_start=suggested))
    return diffs


def compute_proposal_diffs(tasks, prefs, operations, now=None):
    projected, new_prefs = project_operations(tasks, prefs, operations, now)
    before = {t.id: t for t in tasks}
    after = {t.id: t for t in projected}
    splits = {op.task_id for op in operations if op.op == "SPLIT_TASK"}
    diffs = []
    for task_id in dict.fromkeys([*before, *after]):
        old, new = before.get(task_id), after.get(task_id)
        if old == new:
            continue
        if new and new.risk_flag == "conflict":
            change = "conflict_flagged"
        elif old is None:
            change = "added"
        elif new is None:
            change = "deleted"
        elif task_id in splits:
            change = "split"
        elif old.status != new.status and new.status == "done":
            change = "completed"
        elif (old.scheduled_start, old.scheduled_end) != (new.scheduled_start, new.scheduled_end):
            change = "rescheduled"
        else:
            change = "updated"
        before_text = _task_summary(old) if old else ""
        after_text = _task_summary(new) if new else ""
        if old and new:
            # A simultaneous time and metadata change must expose both in the one review row.
            fields = ("notes", "category", "deadline", "energy_required", "locked")
            if change == "updated":
                fields = ("title", "priority", "estimated_minutes", "status", *fields)
            changes = [key for key in fields if getattr(old, key) != getattr(new, key)]
            if changes:
                def describe(task, summary):
                    parts = [] if change == "updated" else [summary]
                    parts.extend(f"{k} = {getattr(task, k)}" for k in changes)
                    return "\n".join(parts)
                before_text, after_text = describe(old, before_text), describe(new, after_text)
            elif before_text == after_text:
                continue
        diffs.append(ProposalDiffItem(task_id=task_id, title=(new or old).title, change_type=change,
            before_title=old.title if old and new and old.title != new.title else None,
            before_summary=before_text, after_summary=after_text, risk_flag=new.risk_flag if new else "none"))
    if new_prefs.energy_mode != prefs.energy_mode:
        diffs.append(ProposalDiffItem(task_id="preferences", title="Energy mode", change_type="updated",
            before_summary=prefs.energy_mode, after_summary=new_prefs.energy_mode, risk_flag="none"))
    return diffs


def apply_operations_with_snapshot(conn, proposal: ScheduleProposal, now=None, *, source="text"):
    """Caller owns the SQLite write transaction, including optimistic state checks."""
    from . import db

    proposal = db.get_proposal(conn, proposal.id)
    if proposal.status == "applied":
        return proposal
    if proposal.status != "pending":
        raise ValueError("Only pending proposals can be applied.")
    tasks, prefs = db.tasks(conn), db.preferences(conn)
    projected, new_prefs = project_operations(tasks, prefs, proposal.operations, now, source=source)
    if proposal.onboarding:
        new_prefs = new_prefs.model_copy(update=proposal.onboarding.preference_changes())
    conn.execute(
        "INSERT INTO snapshots (proposal_id, tasks_json, preferences_json) VALUES (?, ?, ?)",
        (proposal.id, json.dumps([t.model_dump(mode="json") for t in tasks]), prefs.model_dump_json()),
    )
    before = {task.id: task for task in tasks}
    for task in projected:
        previous = before.pop(task.id, None)
        if task == previous:
            continue
        if previous is not None:
            task = task.model_copy(update={"updated_at": db.next_task_version(previous, task.updated_at)})
        db.put_task(conn, task)
    conn.executemany("DELETE FROM tasks WHERE id = ?", [(task_id,) for task_id in before])
    if prefs != new_prefs:
        db.put_preferences(conn, new_prefs)
    applied = proposal.model_copy(update={"status": "applied"})
    db.put_proposal(conn, applied)
    db.expire_previews(conn)
    return applied


def undo_last_snapshot(conn, expected_proposal_id=None):
    from . import db

    row = conn.execute(
        "SELECT id, proposal_id, tasks_json, preferences_json FROM snapshots ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if expected_proposal_id is not None and (row is None or row[1] != expected_proposal_id):
        raise db.StateChanged("The latest undoable proposal changed. Refresh before undoing.")
    if row is None:
        return False
    version, proposal_id, tasks_json, prefs_json = row
    old_tasks = [Task.model_validate(t) for t in json.loads(tasks_json)]
    proposal = db.get_proposal(conn, proposal_id)
    conn.execute("DELETE FROM tasks")
    for task in old_tasks:
        db.put_task(conn, task)
    applied = proposal.onboarding.preference_changes() if proposal.onboarding else {}
    for op in proposal.operations:
        if op.op == "SET_ENERGY_MODE":
            applied["energy_mode"] = op.energy_mode
    if applied:
        current = db.preferences(conn)
        before = UserPreferences.model_validate_json(prefs_json)
        restore = {key: getattr(before, key) for key, value in applied.items()
                   if getattr(current, key) == value}
        db.put_preferences(conn, current.model_copy(update=restore))
    db.put_proposal(conn, proposal.model_copy(update={"status": "undone"}))
    conn.execute("DELETE FROM snapshots WHERE id = ?", (version,))
    db.expire_previews(conn)
    return True
