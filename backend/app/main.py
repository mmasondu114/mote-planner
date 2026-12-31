"""REST entry point for Uvicorn and the embedded desktop backend."""

import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from . import db, intake, pet_engine, scheduler
from . import schemas as s
from .agent_framework.adapters import (
    AgentError, _parse_local_cli_endpoint, chat_change_guard, chat_wants_tasks, check_connection,
    check_chat_additions, image_review_only, metadata_matches, reset_agy_session, same_captures, warm_agy_session,
)
from .agent_framework.benchmark import run_benchmark
from .agent_framework.enforcer import plan, suggested_starts
from .agent_framework.protocol import get_protocol_spec


_BUILTIN_PROVIDERS = {"builtin_reference", "mock_noisy_agent"}


def visible_tasks(conn):
    now = s.local_now()
    return [scheduler.evaluate_risk(task, now) for task in db.tasks(conn)]


def bootstrap(conn):
    return s.Bootstrap(tasks=visible_tasks(conn), preferences=db.preferences(conn),
                       pet=pet_engine.get_pet_state(conn), messages=db.messages(conn),
                       agents=db.agents(conn), **db.undo_state(conn))


def _existing_targets(proposal):
    # New split parts can be flagged as conflicts even though they had no previous task row.
    return {d.task_id for d in proposal.diffs if d.before_summary and d.task_id != "preferences"} - {
        op.task_id for op in proposal.operations if op.op == "CREATE_TASK"
    }


def _require_verified(agent):
    if agent.provider not in _BUILTIN_PROVIDERS and not (agent.last_check and agent.last_check.status == "ok"):
        raise db.StateChanged("Agent must pass a connection check before use.")


def update_prefs(conn, changes):
    old = db.preferences(conn)
    prefs = s.UserPreferences.model_validate({**old.model_dump(), **changes})
    target, _ = db.agent_with_key(conn, prefs.active_agent_id)
    if prefs.active_agent_id != old.active_agent_id:
        _require_verified(target)
    if db.planning_signature([], old) != db.planning_signature([], prefs):
        db.expire_previews(conn)
    db.put_preferences(conn, prefs)
    return s.PetPreferences(preferences=prefs, pet=pet_engine.get_pet_state(conn))


def sync_agent_preferences(conn, active_id: str):
    prefs = db.preferences(conn)
    unlocked = {a.id: pet_engine.agent_avatar_id(a.model_dump()) for a in db.agents(conn)
                if a.last_check and a.last_check.status == "ok"}
    avatar = unlocked.get(active_id, "none")
    pins = [pin for pin in prefs.pinned_avatars if pin in unlocked.values()]
    if avatar != "none" and avatar not in pins:
        pins.append(avatar)
    keep_custom = (prefs.active_agent_id == active_id and prefs.avatar_id == "custom"
                   and bool(prefs.custom_avatar_path) and active_id in unlocked)
    update_prefs(conn, {"active_agent_id": active_id,
                        "avatar_id": "custom" if keep_custom else avatar,
                        "custom_avatar_path": prefs.custom_avatar_path if keep_custom else None,
                        "pinned_avatars": pins})


def save_manual_edit(conn, task):
    # A full-list undo would otherwise discard an intervening manual edit.
    conn.execute("DELETE FROM snapshots")
    db.expire_previews(conn)
    task = scheduler.evaluate_risk(task)
    db.put_task(conn, task)
    return task


def apply_task_patch(conn, existing, changes):
    if all(getattr(existing, key) == value for key, value in changes.items()):
        return scheduler.evaluate_risk(existing)
    values = {**existing.model_dump(), **changes}
    if "scheduled_end" not in changes and {"scheduled_start", "estimated_minutes"} & changes.keys():
        start = values["scheduled_start"]
        if values["estimated_minutes"] is not None:
            values["scheduled_end"] = start + timedelta(minutes=values["estimated_minutes"]) if start else None
    if {"deadline", "scheduled_start", "scheduled_end", "estimated_minutes"} & changes.keys():
        values.update(risk_flag="none", risk_reason="")
    version = db.next_task_version(existing, s.local_now())
    task = s.Task.model_validate({**values, "updated_at": version})
    task = save_manual_edit(conn, task)
    if task.status == "done" and existing.status != "done":
        pet_engine.record_completion(conn, task_id=task.id)
    return task


def create_app(db_path=None, *, auth_token: str | None = None):
    database = db.Database(db_path)
    if not database.memory:
        from .agent_framework import adapters
        adapters._ERROR_LOG = Path(database.path).with_name("agent_errors.log")
    expected_token = auth_token if auth_token is not None else os.environ.get("MOTE_API_TOKEN")

    @asynccontextmanager
    async def lifespan(_):
        database.initialize()
        if not database.memory and os.environ.get("MOTE_DISABLE_LOCAL_CLI") != "1":
            with database.transaction() as conn:
                active, _ = db.agent_with_key(conn, None)
            if active.provider == "local_cli" and active.last_check and active.last_check.status == "ok":
                kind, path = _parse_local_cli_endpoint(active.endpoint_url)
                if path and kind in ("agy", "agy-claude"):
                    import threading
                    threading.Thread(target=warm_agy_session, args=(path, active.model_name or ""),
                                     daemon=True, name="agy-warm").start()
        try:
            yield
        finally:
            reset_agy_session()
            database.close()

    app = FastAPI(title="Mote Planner", version="1.0.0", lifespan=lifespan)
    app.state.database = database

    @app.middleware("http")
    async def check_token(request: Request, call_next):
        if expected_token and request.url.path.startswith("/api/") and request.url.path != "/api/health" and request.method != "OPTIONS":
            if not secrets.compare_digest(request.headers.get("x-mote-token", ""), expected_token):
                return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?",
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(db.MissingRecord)
    async def missing(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(db.StateChanged)
    async def changed(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(AgentError)
    async def provider_failure(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=502)

    @app.exception_handler(ValidationError)
    async def invalid_model(_, exc):
        return JSONResponse({"detail": exc.errors(include_input=False, include_context=False, include_url=False)},
                            status_code=422)

    @app.exception_handler(ValueError)
    async def invalid(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(OverflowError)
    async def outside_calendar(_, exc):
        return JSONResponse({"detail": "The requested date or duration is outside the supported calendar."},
                            status_code=422)

    @app.get("/api/health")
    def health() -> s.HealthResponse:
        return s.HealthResponse()

    # A legacy client can request the original strict six-key response. The desktop
    # explicitly opts into v2, so its undo buttons always receive the batch id.
    bootstrap_version = "1" if os.getenv("MOTE_BOOTSTRAP_SCHEMA") == "1" else "2"

    def client_state(conn, version):
        state = bootstrap(conn)
        if version == "1":
            return s.BootstrapV1(**{key: getattr(state, key) for key in s.BootstrapV1.model_fields})
        return state

    @app.get("/api/bootstrap")
    def initial_state(schema_version: Literal["1", "2"] = bootstrap_version) -> s.Bootstrap | s.BootstrapV1:
        with database.transaction() as conn:
            return client_state(conn, schema_version)

    @app.post("/api/demo/reset")
    def reset(body: s.ResetRequest, schema_version: Literal["1", "2"] = bootstrap_version) -> s.Bootstrap | s.BootstrapV1:
        reset_agy_session()
        with database.transaction(write=True) as conn:
            db.seed(conn, body.mode)
            return client_state(conn, schema_version)

    @app.get("/api/tasks")
    def list_tasks(sort: Literal["priority", "deadline", "scheduled"] = "priority",
                   status: Literal["all", "open", "done"] = "all") -> s.TaskList:
        with database.transaction() as conn:
            items = visible_tasks(conn)
        if status == "open":
            items = [t for t in items if t.status in scheduler.OPEN]
        elif status == "done":
            items = [t for t in items if t.status == "done"]
        if sort == "priority":
            items.sort(key=lambda t: (t.priority, t.deadline is None, t.deadline, t.title))
        else:
            field = "deadline" if sort == "deadline" else "scheduled_start"
            items.sort(key=lambda t: (getattr(t, field) is None, getattr(t, field), t.priority, t.title))
        return s.TaskList(tasks=items)

    @app.post("/api/tasks")
    def add_task(body: s.TaskCreate) -> s.Task:
        end = body.scheduled_start + timedelta(minutes=body.estimated_minutes) if body.scheduled_start else None
        with database.transaction(write=True) as conn:
            return save_manual_edit(conn, s.Task(**body.model_dump(), scheduled_end=end))

    @app.patch("/api/tasks/{task_id}")
    def edit_task(task_id: str, body: s.TaskPatch, include_state: bool = False,
                  expected_updated_at: s.Timestamp | None = None) -> s.Task | s.TaskEditResponse:
        with database.transaction(write=True) as conn:
            current = db.get_task(conn, task_id, expected_updated_at=expected_updated_at)
            task = apply_task_patch(conn, current, body.model_dump(exclude_unset=True))
            if include_state:
                return s.TaskEditResponse(task=task, pet=pet_engine.get_pet_state(conn), **db.undo_state(conn))
            return task

    @app.delete("/api/tasks/{task_id}")
    def delete_task(task_id: str, expected_updated_at: s.Timestamp | None = None) -> s.DeletedResponse:
        with database.transaction(write=True) as conn:
            db.get_task(conn, task_id, expected_updated_at=expected_updated_at)
            conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
            conn.execute("DELETE FROM snapshots")
            db.expire_previews(conn)
        return s.DeletedResponse(deleted=True, id=task_id)

    @app.post("/api/tasks/{task_id}/complete")
    def complete_task(task_id: str, expected_updated_at: s.Timestamp | None = None) -> s.CompleteResponse:
        with database.transaction(write=True) as conn:
            task = db.get_task(conn, task_id, expected_updated_at=expected_updated_at)
            if task.status != "done":
                task = apply_task_patch(conn, task, {"status": "done"})
            return s.CompleteResponse(task=task, pet=pet_engine.get_pet_state(conn))

    @app.post("/api/tasks/{task_id}/lock")
    def toggle_lock(task_id: str, expected_updated_at: s.Timestamp | None = None) -> s.TaskResponse:
        with database.transaction(write=True) as conn:
            task = db.get_task(conn, task_id, expected_updated_at=expected_updated_at)
            return s.TaskResponse(task=apply_task_patch(conn, task, {"locked": not task.locked}))

    @app.patch("/api/preferences")
    def change_preferences(body: s.PreferencesPatch) -> s.PetPreferences:
        with database.transaction(write=True) as conn:
            return update_prefs(conn, body.model_dump(exclude_unset=True))

    @app.post("/api/onboarding/complete")
    def onboard(body: s.OnboardingRequest) -> s.PetPreferences:
        with database.transaction(write=True) as conn:
            return update_prefs(conn, body.preference_changes())

    def make_batch_preview(conn, creates, start, onboarding, source, language, previous=None, *, preview_only=False):
        now = s.local_now()
        existing, prefs = db.tasks(conn), db.preferences(conn)
        rhythm = prefs.model_copy(update=onboarding.preference_changes()) if onboarding else prefs
        fixed = [task.model_copy(update={"locked": True}) for task in existing]
        start = start.astimezone(now.tzinfo) if start else None
        # Keep the draft rows in input order while giving higher priorities the first available slots.
        order = [op.task_id for op in sorted(creates, key=lambda op: op.priority or "P2")]
        ops = scheduler.schedule_drafts(creates, fixed, rhythm, now, selected_start=start, order=order)
        diffs = scheduler.batch_diffs(ops, previous, rhythm, now, language, existing)
        count = len(creates)
        en = language == "en"
        summary = f"Review {count} tasks before saving." if en else f"请确认这 {count} 项任务的排期。"
        if not count:
            summary = "Review your focus settings." if en else "请确认专注节奏。"
        elif previous:
            changed = sum(bool(diff.before_summary) for diff in diffs)
            original = {op.task_id: op for op in previous.operations if op.op == "CREATE_TASK"}
            edited = sum(op != original[op.task_id] for op in creates)
            summary = (f"Updated {edited} tasks. " if en else f"已修改 {edited} 项任务。") if edited else ""
            summary += (f"Updated preview · {changed} of {count} tasks changed time slots." if en else
                        f"已按最新日历重新排期，{count} 项任务中有 {changed} 项的时段发生变化。")
            if "batch_start" not in previous.model_fields_set and not onboarding:
                if start:
                    summary += (" Using the first slot from the older preview." if en else " 旧版未记录所选时间，沿用原预览的首个时段。")
                else:
                    summary += (" Using your focus window because the old preview had no slots." if en else
                                " 旧版未记录所选时间且无可用时段，按当前专注节奏安排。")
        conflicts = sum(diff.risk_flag in ("conflict", "overdue") for diff in diffs)
        if conflicts:
            summary += (f" {conflicts} tasks have unscheduled time." if en else
                        f" 有 {conflicts} 项任务未排完，应用后剩余部分将保留为待办。")
        if onboarding:
            window_name = {"morning": "上午", "afternoon": "下午", "evening": "傍晚", "night": "晚上",
                           "flexible": "灵活"}.get(rhythm.preferred_window, rhythm.preferred_window)
            summary += (f" Focus: {rhythm.daily_focus_minutes} min/day, {rhythm.preferred_window}, "
                        f"{rhythm.max_block_minutes} min/block, {rhythm.break_minutes} min breaks."
                        if en else
                        f" 专注节奏：每天 {rhythm.daily_focus_minutes} 分钟，{window_name}，"
                        f"每段至多 {rhythm.max_block_minutes} 分钟，间隔 {rhythm.break_minutes} 分钟。")
        proposal = s.ScheduleProposal(summary=summary, operations=ops, onboarding=onboarding,
                                      batch_start=start, diffs=diffs, created_at=now)
        message = s.ChatMessage(role="assistant", input_mode=source, content=summary, proposal=proposal)
        if not preview_only:
            db.put_proposal(conn, proposal, db.planning_signature(existing, prefs), source)
            db.put_message(conn, message)
        return message

    @app.post("/api/tasks/batch/preview")
    def batch_preview(body: s.BatchPreviewRequest) -> s.ChatMessage:
        if not body.drafts and not body.onboarding:
            raise ValueError("The batch has no tasks.")
        creates = scheduler.ensure_operation_ids([
            s.AgentOperation(op="CREATE_TASK", **draft.model_dump(exclude={"confidence"}), reason="Batch entry")
            for draft in body.drafts
        ])
        with database.transaction(write=True) as conn:
            return make_batch_preview(conn, creates, body.start, body.onboarding, body.source, body.language)

    @app.post("/api/proposals/{proposal_id}/replan")
    def replan_batch(proposal_id: str, language: s.Language = "zh", preview_only: bool = False,
                     edits: dict[str, s.DraftTiming] | None = None) -> s.ProposalResponse:
        with database.transaction(write=not preview_only) as conn:
            old = db.get_proposal(conn, proposal_id)
            if old.compliance is not None or (old.status != "pending" and not old.replaced_by):
                raise db.StateChanged("Only pending batch previews can be rescheduled.")
            row = conn.execute("SELECT p.source, p.baseline FROM proposals p JOIN messages m ON m.proposal_id=p.id "
                               "WHERE p.id=?", (old.replaced_by or proposal_id,)).fetchone()
            if not row:
                raise db.StateChanged("This preview is no longer in chat.")
            # Edit original drafts only. Split blocks are derived again from the full duration.
            creates = [op for op in old.operations if op.op == "CREATE_TASK"]
            if edits:
                if edits.keys() - {op.task_id for op in creates}:
                    raise ValueError("Only original tasks in this preview can be edited.")
                for i, op in enumerate(creates):
                    if op.task_id in edits:
                        changes = edits[op.task_id].model_dump(exclude_unset=True)
                        if op.fixed_start and "fixed_start" in changes and changes["fixed_start"] is None:
                            changes.update(scheduled_start=None, scheduled_end=None)
                        creates[i] = op.model_copy(update=changes)
            if old.replaced_by:
                replacement = db.get_proposal(conn, old.replaced_by)
                actual = {op.task_id: s.DraftTiming.model_validate(op, from_attributes=True)
                          for op in replacement.operations if op.op == "CREATE_TASK"}
                if edits and any(s.DraftTiming.model_validate(op, from_attributes=True) != actual.get(op.task_id)
                                 for op in creates):
                    raise db.StateChanged("Another edit replaced this preview.")
                if replacement.status == "pending":
                    signature = db.planning_signature(db.tasks(conn), db.preferences(conn))
                    replacement.stale = row["baseline"] != signature or replacement.timing_expired()
                return s.ProposalResponse(proposal=replacement)
            start = old.batch_start
            if "batch_start" not in old.model_fields_set and not old.onboarding:
                start = min((op.scheduled_start for op in old.operations if op.scheduled_start), default=None)
            message = make_batch_preview(conn, creates, start, old.onboarding, row["source"], language,
                                         previous=old, preview_only=preview_only)
            if not preview_only:
                db.put_proposal(conn, old.model_copy(update={"status": "dismissed", "replaced_by": message.proposal.id}))
            return s.ProposalResponse(proposal=message.proposal)

    def read_planner_context(agent_id):
        with database.transaction() as conn:
            agent, key = db.agent_with_key(conn, agent_id)
            if agent_id is not None:
                _require_verified(agent)
            elif agent.provider not in _BUILTIN_PROVIDERS and not (agent.last_check and agent.last_check.status == "ok"):
                # Match the desktop UI: treat a legacy unverified default agent as inactive rather than failing with 409.
                agent, key = db.agent_with_key(conn, "agent_builtin")
            return db.tasks(conn), db.preferences(conn), agent, key, db.chat_generation(conn)

    async def conversation(context, request, content, mode, *, propose=True, attachment=None, outgoing=None,
                           refresh=None, read_only=False):
        tasks, prefs, agent, key, generation = context
        baseline = db.planning_signature(tasks, prefs)
        now = s.local_now()
        proposal = None
        auto_apply = False
        chat = request["kind"] == "chat"
        en = request.get("language") == "en"
        guard = chat_change_guard(tasks, content, en) if chat else None
        if read_only:
            summary = ("Calendar unchanged. Send edits as a separate message." if en else
                       "日历未改动。如需修改已有任务，请单独发送文字或语音指令。")
        elif chat and content.strip().casefold() in {"写入", "确认写入", "确认应用", "apply", "confirm"}:
            summary = ("Use the confirmation button on the preview you want to apply." if en else
                       "请在对应的预览卡片上确认，日历未改动。")
        elif guard:
            summary = guard
        elif propose:
            summary, operations, report = await plan(agent, key, tasks, prefs, request, now=now)
            if chat and any(v.severity == "blocked" for v in report.violations):
                # Never turn the remaining operations or a fallback from a blocked batch into an actionable card.
                operations = []
                summary = ("I couldn't verify the change. Nothing was applied." if en else "无法核对这次变更，日历未改动。")
            if chat and operations:
                guard = chat_change_guard(tasks, content, en, operations)
                if guard:
                    summary, operations = guard, []
            if request["kind"] == "quick" and request["signal"] in {"push_tomorrow", "push_later"}:
                selected = request.get("task_id")
                # Only a split can introduce a new ID here. Projection validates the continuation IDs.
                existing = {t.id: t for t in tasks}
                eligible = {t.id for t in tasks if not t.locked and t.status in scheduler.OPEN}
                permitted = {"RESCHEDULE_TASK", "SPLIT_TASK", "FLAG_CONFLICT"}
                if selected not in eligible or any(
                    op.op not in permitted or (op.task_id in existing and (
                        op.task_id != selected or not metadata_matches(existing[op.task_id], op, "")
                    )) for op in operations
                ):
                    raise db.StateChanged("The selected task changed. Select the task again.")
            if operations or request["kind"] == "quick":
                operations = scheduler.ensure_operation_ids(operations)
                creates = [op for op in operations if op.op == "CREATE_TASK"]
                existing_ids = {task.id for task in tasks}
                auto_add = bool(creates) and (request.get("from_chat") or (
                    chat and chat_wants_tasks(content))) and all(
                    op.op in {"CREATE_TASK", "RESCHEDULE_TASK", "SPLIT_TASK", "FLAG_CONFLICT"}
                    and op.task_id not in existing_ids for op in operations)
                if auto_add:
                    # Refit just the additions. Already scheduled items stay put, including flexible ones.
                    occupied = [task.model_copy(update={"locked": True}) for task in tasks]
                    creates = [s.AgentOperation.model_validate(op.model_dump(
                        exclude_unset=True, exclude={"scheduled_start", "scheduled_end"})) for op in creates]
                    if chat:
                        creates, verified = check_chat_additions(content, creates, request.get("language"), now)
                    else:
                        verified = (not report.fallback_used and not any(v.severity == "blocked" for v in report.violations)
                                    and same_captures(request["drafts"], creates, include_metadata=True))
                    start = intake.chat_plan_start(content, now) if request["kind"] == "chat" else now
                    win = intake.chat_plan_window(content) if request["kind"] == "chat" else None
                    plan_prefs = prefs.model_copy(update={"preferred_window": win}) if win else prefs
                    want_split = intake.chat_wants_split(content) if request["kind"] == "chat" else False
                    operations = scheduler.schedule_drafts(creates, occupied, plan_prefs, start,
                                                           order=[op.task_id for op in creates],
                                                           split_blocks=want_split)
                    diffs = scheduler.batch_diffs(operations, None, prefs, now, request.get("language"), tasks)
                    # Check the refitted result too. Secondary scheduling operations on new IDs are fine.
                    projected, projected_prefs = scheduler.project_operations(tasks, prefs, operations, now)
                    after = {t.id: t for t in projected}
                    auto_apply = (not refresh and projected_prefs == prefs and
                                  verified and
                                  all(after.get(t.id) == t for t in tasks))
                    pending = sum(d.risk_flag == "conflict" for d in diffs)
                    if request.get("language") == "en":
                        summary = f"Added {len(creates)} to your to-do list. " + (
                            f"{pending} still need a time." if pending else "Scheduled on your calendar.")
                    else:
                        summary = f"已加入 {len(creates)} 项待办，" + (
                            f"还有 {pending} 项待安排。" if pending else "已排入日历。")
                else:
                    diffs = scheduler.compute_proposal_diffs(tasks, prefs, operations, now)
                if chat and not diffs:
                    summary = "No changes needed." if en else "任务没有变化，日历未改动。"
                else:
                    if not auto_apply and (chat or request["kind"] == "quick" or request.get("from_chat")):
                        removed = sum(d.change_type == "deleted" for d in diffs)
                        if removed:
                            summary = (f"Review {len(diffs)} changes including {removed} to delete." if en else
                                       f"请核对 {len(diffs)} 项变更，其中将删除 {removed} 项。")
                        else:
                            summary = (f"Review {len(diffs)} proposed changes." if en else
                                       f"请核对以下 {len(diffs)} 项变更。")
                    proposal = s.ScheduleProposal(summary=summary, operations=operations, compliance=report,
                                                  diffs=diffs, created_at=now,
                                                  refreshable=not auto_apply and request["kind"] in {"chat", "quick"})
        elif request.get("language") == "en":
            summary = f"Found {len(request['drafts'])} tasks to review."
        else:
            summary = f"整理出了 {len(request['drafts'])} 项任务，可以逐项修改。"
        # No database transaction spans a provider call.
        with database.transaction(write=True) as conn:
            if db.chat_generation(conn) != generation:
                raise db.StateChanged("Chat was cleared. No changes were saved.")
            if proposal and proposal.timing_expired():
                raise db.StateChanged("The proposed time has passed. Request a new plan.")
            if proposal and db.planning_signature(db.tasks(conn), db.preferences(conn)) != baseline:
                raise db.StateChanged("Tasks or scheduling preferences changed. Please request a new plan.")
            if refresh:
                original_id, original_user = refresh
                old = db.get_proposal(conn, original_id)
                if old.status != "pending" or not proposal or not proposal.diffs:
                    raise db.StateChanged("This preview is no longer applicable. Send a new request.")
                db.preview_request(conn, original_id)  # Reject if chat was cleared while the provider ran.
                if _existing_targets(old) != _existing_targets(proposal):
                    raise db.StateChanged("The requested tasks have changed. Select them again.")
                db.put_proposal(conn, old.model_copy(update={"status": "dismissed", "replaced_by": proposal.id}))
            if proposal:
                db.put_proposal(conn, proposal, baseline, mode)
                if auto_apply:
                    proposal = scheduler.apply_operations_with_snapshot(conn, proposal, now, source=mode)
            pet = pet_engine.get_pet_state(conn)
            user = s.ChatMessage(role="user", content=content, input_mode=mode, attachment_preview=attachment,
                                 pet_mood=pet.mood)
            answer = s.ChatMessage(role="assistant", content=summary, input_mode=mode, proposal=proposal,
                                   pet_mood=pet.mood,
                                   agent_name=agent.name if propose else None,
                                   model_name=agent.model_name if propose else None)
            if refresh:
                user = original_user
            else:
                db.finish_chat(conn, outgoing, user)
            if proposal and proposal.refreshable:
                db.save_preview_request(conn, proposal.id, user, request, agent.id)
            db.put_message(conn, answer)
            return s.ChatResponse(user_message=user, assistant_message=answer, proposal=proposal, pet=pet)

    async def intake_response(context, drafts, content, mode, language, *, propose=True, attachment=None,
                              from_chat=False, outgoing=None, read_only=False):
        if not drafts:
            raise ValueError("No tasks could be extracted from the input.")
        result = await conversation(context, {"kind": "intake", "drafts": drafts, "source": mode, "from_chat": from_chat,
                                    "language": language}, content, mode, propose=propose, attachment=attachment,
                                    outgoing=outgoing, read_only=read_only)
        estimates = [i for i, draft in enumerate(drafts) if draft._estimated_clock]
        return s.IntakeResponse(extracted_tasks=drafts, verify_deadlines=estimates, message=result.assistant_message,
                                proposal=result.proposal, pet=result.pet)

    @app.post("/api/intake/text")
    async def text_intake(body: s.TextRequest) -> s.IntakeResponse:
        return await intake_response(read_planner_context(body.agent_id), intake.parse_tasks(body.text, body.language),
                                     body.text, "text", body.language, propose=body.auto_propose)

    @app.post("/api/intake/voice")
    async def voice_intake(body: s.VoiceRequest) -> s.IntakeResponse:
        return await intake_response(read_planner_context(body.agent_id), intake.parse_tasks(body.transcript, body.language),
                                     body.transcript, "voice", body.language, propose=body.auto_propose)

    image_types = {"requestBody": {"required": True, "content": {
        "application/json": {"schema": s.ImageRequest.model_json_schema()},
        "multipart/form-data": {"schema": {"type": "object", "required": ["file"], "properties": {
            "file": {"type": "string", "format": "binary"}, "hint": {"type": "string"},
            "language": {"type": "string", "enum": ["en", "zh"]}, "agent_id": {"type": "string"}}}}}}}

    @app.post("/api/intake/image", openapi_extra=image_types)
    async def image_intake(request: Request) -> s.ImageResponse:
        media = request.headers.get("content-type", "").partition(";")[0].lower().strip()
        if media == "multipart/form-data":
            async with request.form() as fields:
                file = fields.get("file")
                if not isinstance(file, UploadFile):
                    raise ValueError("Multipart image intake requires a file.")
                body = s.ImageRequest.model_validate({"filename": file.filename,
                     **{key: fields[key] for key in ("hint", "language", "agent_id") if key in fields}})
                data = await file.read()
        elif media == "application/json":
            body = s.ImageRequest.model_validate(await request.json())
            data = None
        else:
            raise HTTPException(415, "Send application/json or multipart/form-data.")
        with db.outgoing_chat(database, body.message_id if body.from_chat else None, body.hint or "",
                              "image", body.filename) as outgoing:
            if body.image_base64 is not None:
                data = intake.decode_image_base64(body.image_base64)
            context = read_planner_context(body.agent_id)
            extracted, drafts = await intake.extract_tasks_from_image(body.filename, data, body.hint, body.language,
                                                                     agent=context[2], api_key=context[3])
            result = await intake_response(context, drafts, extracted, "image", body.language,
                                           propose=body.auto_propose, attachment=body.filename, outgoing=outgoing,
                                           from_chat=body.from_chat and all(d.confidence > .45 for d in drafts),
                                           read_only=body.from_chat and image_review_only(body.hint or "", extracted))
            return s.ImageResponse(**{name: getattr(result, name) for name in s.IntakeResponse.model_fields},
                                   extracted_text=extracted)

    @app.post("/api/chat/send")
    async def send(body: s.ChatRequest) -> s.ChatResponse:
        with db.outgoing_chat(database, body.message_id, body.content, body.input_mode) as outgoing:
            context = read_planner_context(body.agent_id)
            with database.transaction() as conn:
                history = [
                    {"role": m.role, "content": m.content}
                    for m in db.messages(conn, limit=8)
                    if m.role in ("user", "assistant") and m.content.strip()
                ]
            return await conversation(
                context,
                {"kind": "chat", **body.model_dump(exclude={"message_id"}), "history": history},
                body.content, body.input_mode, outgoing=outgoing,
            )

    @app.get("/api/chat/messages")
    def chat_history() -> s.MessagesResponse:
        with database.transaction() as conn:
            return s.MessagesResponse(messages=db.messages(conn))

    @app.delete("/api/chat/messages")
    def clear_chat() -> s.ClearedResponse:
        reset_agy_session()
        with database.transaction(write=True) as conn:
            db.clear_messages(conn)
        return s.ClearedResponse(cleared=True)

    @app.post("/api/replan/quick")
    async def quick(body: s.QuickRequest) -> s.QuickResponse:
        context = read_planner_context(body.agent_id)
        if body.task_id and not any(task.id == body.task_id for task in context[0]):
            raise db.MissingRecord("Task not found")
        if body.signal in {"push_tomorrow", "push_later"}:
            eligible = [t.id for t in context[0] if not t.locked and t.status in scheduler.OPEN]
            if not body.task_id:
                if len(eligible) != 1:
                    raise db.StateChanged("Select one movable task on the calendar." if body.language == "en"
                                          else "请在日历上选择一项未锁定的任务，再预览改期。")
                body = body.model_copy(update={"task_id": eligible[0]})
            if body.task_id not in eligible:
                raise db.StateChanged("Select an unlocked task." if body.language == "en" else "请先解锁或重新选择任务。")
        en = body.language == "en"
        delay = body.minutes_delta or 45
        description = {
            "running_late": f"Running {delay} minutes late" if en else f"进度晚了 {delay} 分钟",
            "low_energy": "Low energy" if en else "精力不足，想先做轻松的任务",
            "urgent_dropin": "Urgent task" if en else "临时插入紧急任务",
            "push_tomorrow": "Move to tomorrow" if en else "推到明天",
            "push_later": "Move to later" if en else "推到后面",
            "finished_early": "Finished early" if en else "提前完成",
        }[body.signal]
        result = await conversation(context, {"kind": "quick", **body.model_dump(exclude_none=True)},
                                    body.note or body.urgent_title or description, "quick_signal")
        return s.QuickResponse(user_message=result.user_message, assistant_message=result.assistant_message,
                               proposal=result.proposal, pet=result.pet)

    @app.post("/api/proposals/{proposal_id}/refresh")
    async def refresh_proposal(proposal_id: str) -> s.ProposalResponse:
        # Replay the original typed/quick request with a fresh baseline. Never auto-apply a refresh.
        with database.transaction() as conn:
            old = db.get_proposal(conn, proposal_id)
            if old.status != "pending" or not old.refreshable:
                raise db.StateChanged("Only chat or quick previews can be refreshed here.")
            user, request = db.preview_request(conn, proposal_id)
            if request["kind"] == "quick":
                payload = s.QuickRequest.model_validate({k: v for k, v in request.items() if k != "kind"})
                request = {"kind": "quick", **payload.model_dump(exclude_none=True)}
        context = read_planner_context(request.get("agent_id"))
        if not _existing_targets(old).issubset({t.id for t in context[0]}):
            raise db.StateChanged("The original task is gone. Select a task again.")
        result = await conversation(context, request, user.content, user.input_mode, refresh=(proposal_id, user))
        return s.ProposalResponse(proposal=result.proposal)

    @app.post("/api/proposals/{proposal_id}/apply")
    def apply(proposal_id: str) -> s.ApplyResponse:
        with database.transaction(write=True) as conn:
            proposal = db.get_proposal(conn, proposal_id)
            if proposal.status == "pending":
                if not proposal.diffs and not proposal.onboarding:
                    raise db.StateChanged("Nothing to apply.")
                if proposal.refreshable:
                    db.preview_request(conn, proposal_id)  # Cleared or superseded chat cannot authorize a write.
                # This also protects old, non-refreshable previews cleared before the upgrade.
                row = conn.execute("""SELECT p.baseline, p.source FROM proposals p
                                      JOIN messages m ON m.proposal_id=p.id WHERE p.id=?""", (proposal_id,)).fetchone()
                if row is None:
                    raise db.StateChanged("The preview is no longer in chat.")
                signature = db.planning_signature(db.tasks(conn), db.preferences(conn))
                if proposal.timing_expired() or row["baseline"] != signature:
                    raise db.StateChanged("This proposal is stale. Request a new preview before applying.")
                proposal = scheduler.apply_operations_with_snapshot(conn, proposal, source=row["source"])
            elif proposal.status != "applied":
                raise db.StateChanged(f"The proposal is {proposal.status}.")
            return s.ApplyResponse(proposal=proposal, tasks=visible_tasks(conn), pet=pet_engine.get_pet_state(conn),
                                   **db.undo_state(conn))

    @app.post("/api/proposals/{proposal_id}/dismiss")
    def dismiss(proposal_id: str) -> s.ProposalResponse:
        with database.transaction(write=True) as conn:
            proposal = db.get_proposal(conn, proposal_id)
            if proposal.status not in {"pending", "dismissed"}:
                raise db.StateChanged(f"The proposal is {proposal.status}.")
            proposal = proposal.model_copy(update={"status": "dismissed"})
            db.put_proposal(conn, proposal)
            return s.ProposalResponse(proposal=proposal)

    @app.post("/api/schedule/auto")
    async def auto_schedule() -> s.AutoScheduleResponse:
        tasks, prefs, agent, key, _ = read_planner_context(None)
        baseline = db.planning_signature(tasks, prefs)
        pending = {t.id for t in tasks if t.status in scheduler.OPEN and not t.scheduled_start and not t.locked}
        # Treat even unlocked appointments as occupied without changing their actual lock flags.
        calendar = [t.model_copy(update={"locked": t.id not in pending, "notes": ""}) for t in tasks
                    if t.id in pending or (t.scheduled_start and t.status != "deferred")]
        external = agent.provider not in _BUILTIN_PROVIDERS
        hints = {}
        if pending and external:
            hints = await suggested_starts(agent, key, calendar, prefs, s.local_now())
        now = s.local_now()
        operations, used_ai = scheduler.schedule_backlog(calendar, prefs, now, hints)
        placed = [op for op in operations if op.scheduled_start]
        first = min(placed, key=lambda op: op.scheduled_start, default=None)
        with database.transaction(write=True) as conn:
            if baseline != db.planning_signature(db.tasks(conn), db.preferences(conn)):
                raise db.StateChanged("排期期间任务或偏好有变化，请重新点击 AI 排期。")
            if placed:
                proposal = s.ScheduleProposal(summary="Schedule pending tasks", operations=operations,
                                              diffs=scheduler.compute_proposal_diffs(tasks, prefs, operations, now))
                db.put_proposal(conn, proposal, baseline)
                scheduler.apply_operations_with_snapshot(conn, proposal, now)
            return s.AutoScheduleResponse(
                state=bootstrap(conn), method="ai" if used_ai else ("fallback" if pending and external else "local"),
                scheduled=len(placed), remaining=sum(op.op == "FLAG_CONFLICT" for op in operations),
                first_task_id=first.task_id if first else None)

    @app.post("/api/schedule/undo")
    def undo(body: s.UndoRequest | None = None) -> s.UndoResponse:
        with database.transaction(write=True) as conn:
            undone = scheduler.undo_last_snapshot(conn, body.expected_proposal_id if body else None)
            return s.UndoResponse(undone=undone, tasks=visible_tasks(conn), pet=pet_engine.get_pet_state(conn),
                                  **db.undo_state(conn))

    @app.get("/api/pet/state")
    def pet_state() -> s.PetState:
        with database.transaction() as conn:
            return pet_engine.get_pet_state(conn)

    @app.post("/api/pet/interact")
    def interact(body: s.PetRequest) -> s.PetState:
        with database.transaction(write=True) as conn:
            return pet_engine.interact(conn, body.action)

    @app.get("/api/agents")
    def list_agents() -> s.AgentsResponse:
        with database.transaction() as conn:
            return s.AgentsResponse(agents=db.agents(conn))

    @app.get("/api/agents/discover")
    def discover_agents() -> dict:
        from .agent_framework.discovery import discover_local_agents, list_model_catalog

        tools = discover_local_agents()
        return {"tools": tools, "models": list_model_catalog(tools)}

    @app.get("/api/agents/models")
    def agent_models() -> dict:
        from .agent_framework.discovery import list_model_catalog

        return {"models": list_model_catalog()}

    def require_connected(result, agent):
        if result.status == "auth" and (agent.endpoint_url or "").startswith("local://gemini?"):
            raise db.StateChanged("请在终端运行 gemini 完成 Gemini CLI 登录，再选择这个模型。")
        if result.status != "ok":
            raise db.StateChanged({
                "auth": "登录已失效，请先登录本机工具或检查 API Key。",
                "model": "当前模型不可用，请重新扫描并选择可用模型。",
                "unavailable": "本机工具不可用，请重新扫描。",
            }.get(result.status, "Agent 未返回有效响应，请检查连接后重试。"))

    @app.post("/api/agents/quick-connect")
    async def quick_connect(body: s.QuickConnectRequest) -> dict:
        from .agent_framework.discovery import find_discovered_tool

        tool = await asyncio.to_thread(find_discovered_tool, body.tool_id)
        if not tool:
            raise db.MissingRecord("Local AI tool not found")
        if not tool["can_connect"]:
            raise db.StateChanged("未找到可接入的 CLI 或 API Key。请先配置接口，或直接打开该工具。")
        model = body.model_name or tool["model_name"]
        if model not in tool["models"]:
            raise db.StateChanged("当前工具没有列出这个模型，请刷新后重新选择。")
        agent_id = f"agent_local_{tool['tool_id']}"
        env_var = tool.get("env_key_var")
        secret_ref = f"env:{env_var}" if env_var else None
        agent = s.AgentConfig(
            id=agent_id,
            name=tool["name"],
            provider=tool["provider"],
            description=tool["badge_zh"] if tool.get("model_endpoints") else f"{tool['badge_zh']} · {tool['detail']}",
            endpoint_url=tool.get("model_endpoints", {}).get(model, tool["endpoint_url"]),
            model_name=model,
            strict_constraints=True,
            has_api_key=bool(secret_ref),
        )
        result = await check_connection(agent, secret_ref)
        require_connected(result, agent)
        agent = agent.model_copy(update={"last_check": result})
        with database.transaction(write=True) as conn:
            db.put_agent(conn, agent, secret_ref)
            sync_agent_preferences(conn, agent_id)
            return {
                "active_agent_id": agent_id,
                "agent": agent.model_copy(update={"is_active": True}).model_dump(mode="json"),
                "agents": [a.model_dump(mode="json") for a in db.agents(conn)],
            }

    @app.post("/api/agents/launch")
    def launch_agent_tool(body: s.ToolActionRequest) -> dict:
        from .agent_framework.discovery import launch_local_tool

        return launch_local_tool(body.tool_id)

    @app.get("/api/agents/protocol")
    def protocol() -> s.ProtocolResponse:
        return s.ProtocolResponse(**get_protocol_spec())

    def _check_manual_agent(changes: dict, existing=None, existing_key: str | None = None):
        if changes.get("provider") == "local_cli" and (not existing or existing.provider != "local_cli"):
            raise ValueError("Local CLI agents must be added via quick-connect.")
        if existing and existing.provider == "local_cli" and "endpoint_url" in changes and changes["endpoint_url"] != existing.endpoint_url:
            raise ValueError("Local CLI endpoint cannot be edited manually.")
        new_key = changes.get("api_key")
        if isinstance(new_key, str) and new_key.startswith("env:"):
            raise ValueError("Environment variable key references are reserved for discovered tools.")
        # Prevent redirecting a discovered env-backed secret to a different provider or host.
        if (existing and isinstance(existing_key, str) and existing_key.startswith("env:")
                and "api_key" not in changes and (
                    ("endpoint_url" in changes and changes["endpoint_url"] != existing.endpoint_url)
                    or ("provider" in changes and changes["provider"] != existing.provider))):
            raise ValueError("Provide an explicit API key when changing the endpoint of an env-backed agent.")

    @app.post("/api/agents")
    async def add_agent(body: s.AgentCreate, connect: bool = False) -> s.AgentConfig:
        _check_manual_agent(body.model_dump())
        agent = s.AgentConfig(**body.model_dump(exclude={"api_key"}), id=s.new_id("agent"),
                              has_api_key=bool(body.api_key))
        if connect:
            result = await check_connection(agent, body.api_key)
            require_connected(result, agent)
            agent = agent.model_copy(update={"last_check": result, "is_active": True})
        with database.transaction(write=True) as conn:
            db.put_agent(conn, agent, body.api_key)
            if connect:
                sync_agent_preferences(conn, agent.id)
        return agent

    @app.patch("/api/agents/{agent_id}")
    async def edit_agent(agent_id: str, body: s.AgentPatch, verify: bool = False) -> s.AgentConfig:
        with database.transaction() as conn:
            agent, key = db.agent_with_key(conn, agent_id)
            changes = body.model_dump(exclude_unset=True)
            _check_manual_agent(changes, agent, key)
            previous, previous_key = agent, key
            key = changes.pop("api_key", key)
            if previous_key != key or any(k in changes and changes[k] != getattr(agent, k)
                                          for k in ("provider", "endpoint_url", "model_name")):
                changes["last_check"] = None
            agent = s.AgentConfig.model_validate({**agent.model_dump(), **changes, "has_api_key": bool(key)})
        if verify:
            if agent.id == "agent_local_gemini" and agent.provider == "local_cli" and "model_name" in changes:
                from .agent_framework.discovery import find_discovered_tool

                tool = await asyncio.to_thread(find_discovered_tool, "gemini")
                endpoint = (tool or {}).get("model_endpoints", {}).get(agent.model_name)
                if endpoint:
                    agent = agent.model_copy(update={"endpoint_url": endpoint, "description": tool["badge_zh"]})
            result = await check_connection(agent, key)
            require_connected(result, agent)
            agent = agent.model_copy(update={"last_check": result})
        with database.transaction(write=True) as conn:
            if db.agent_with_key(conn, agent_id) != (previous, previous_key):
                raise db.StateChanged("Connection settings changed. Retry the edit.")
            db.put_agent(conn, agent, key)
            if verify and agent.is_active:
                sync_agent_preferences(conn, agent_id)
            return agent

    @app.post("/api/agents/{agent_id}/activate")
    async def activate(agent_id: str) -> s.ActivatedResponse:
        with database.transaction() as conn:
            agent, _ = db.agent_with_key(conn, agent_id)
        if agent.provider not in _BUILTIN_PROVIDERS:
            if not agent.last_check or agent.last_check.status != "ok":
                require_connected((await check_agent(agent_id)).last_check, agent)
        with database.transaction(write=True) as conn:
            current, _ = db.agent_with_key(conn, agent_id)
            if current.provider not in _BUILTIN_PROVIDERS:
                require_connected(current.last_check or s.ConnectionCheck(status="unavailable"), current)
            sync_agent_preferences(conn, agent_id)
            return s.ActivatedResponse(active_agent_id=agent_id, agents=db.agents(conn))

    @app.delete("/api/agents/{agent_id}")
    def remove_agent(agent_id: str) -> s.DeletedResponse:
        with database.transaction(write=True) as conn:
            agent, _ = db.agent_with_key(conn, agent_id)
            if agent_id in {"agent_builtin", "agent_noisy"}:
                raise db.StateChanged("Demo agents are part of the built-in planner.")
            conn.execute("DELETE FROM agents WHERE id=?", (agent_id,))
            sync_agent_preferences(conn, "agent_builtin" if agent.is_active else db.preferences(conn).active_agent_id)
            return s.DeletedResponse(id=agent_id, deleted=True)

    @app.post("/api/agents/{agent_id}/check")
    async def check_agent(agent_id: str) -> s.AgentConfig:
        with database.transaction() as conn:
            agent, key = db.agent_with_key(conn, agent_id)
        if agent.provider in _BUILTIN_PROVIDERS:
            raise ValueError("This agent runs inside Mote.")
        result = await check_connection(agent, key)
        with database.transaction(write=True) as conn:
            current, current_key = db.agent_with_key(conn, agent_id)
            if current_key != key or any(getattr(current, k) != getattr(agent, k)
                                         for k in ("provider", "endpoint_url", "model_name")):
                raise db.StateChanged("Connection settings changed. Run the check again.")
            current = current.model_copy(update={"last_check": result})
            db.put_agent(conn, current, key)
            if current.is_active and result.status != "ok":
                sync_agent_preferences(conn, "agent_builtin")
                current = current.model_copy(update={"is_active": False})
            return current

    @app.post("/api/agents/{agent_id}/benchmark")
    async def benchmark(agent_id: str) -> s.BenchmarkResult:
        with database.transaction() as conn:
            agent, key = db.agent_with_key(conn, agent_id)
        result = await run_benchmark(agent, key)
        with database.transaction(write=True) as conn:
            current, current_key = db.agent_with_key(conn, agent_id)
            if (current.model_dump(exclude={"is_active", "last_benchmark_score", "last_check"}) !=
                    agent.model_dump(exclude={"is_active", "last_benchmark_score", "last_check"}) or key != current_key):
                raise db.StateChanged("Agent settings changed during the benchmark.")
            db.put_agent(conn, current.model_copy(update={"last_benchmark_score": result.constrained_average_score}),
                         current_key)
        return result

    return app


app = create_app()
