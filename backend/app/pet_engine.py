"""Mote's state is read from the same transaction as the visible task list."""

from datetime import datetime, timedelta
from sqlite3 import Connection

from . import db
from .schemas import PetState, PetStats, SuggestedAction, local_now


_WHISPERS = {
    "calm": ("慢慢来，我们可以先做一件小事。", "Take your time. We can start with one small thing."),
    "focused": ("我会在这儿安静地陪你，把眼前这一小步做完。", "I'll sit here quietly while you take this step."),
    "cheering": ("收到！给你一个小小的击掌。", "A little high five for you!"),
    "cozy_tired": ("累了也没关系，我们挑件轻松的事吧。", "It's okay to feel tired. Let's pick something light."),
    "alert": ("有个期限需要照顾。我们一起看看哪一步能先做。", "A deadline needs a little care. Let's look at the next step together."),
    "thinking": ("让我陪你理一理，先把心里惦记的事写下来。", "Let's make a little room in your head. What would you like to capture?"),
}
_REWARDS = {"pat": 2, "nudge": 1, "focus_start": 1, "focus_end": 4, "completed": 6}


def _record_event(conn: Connection, action: str, now: datetime, task_id: str | None = None) -> None:
    meta = db.pet_meta(conn)
    if action not in _REWARDS:
        raise ValueError("Unknown Mote interaction")
    # Starting a running timer or stopping an idle one must not award focus twice.
    if action in ("focus_start", "focus_end") and bool(meta.get("focus_active")) == (action == "focus_start"):
        return
    if action.startswith("focus_"):
        meta["focus_active"] = action == "focus_start"
    if task_id:
        meta.setdefault("completions", {})[task_id] = now.isoformat()
    today = now.date()
    last_day = meta.get("last_activity_date")
    if last_day != today.isoformat():
        continued = last_day == (today - timedelta(days=1)).isoformat()
        meta["streak_days"] = meta.get("streak_days", 0) + 1 if continued else 1
    meta.update(affinity=meta.get("affinity", 0) + _REWARDS[action], last_event=action,
                last_event_at=now.isoformat(), last_activity_date=today.isoformat())
    db.put_pet_meta(conn, meta)


def record_completion(conn: Connection, now: datetime | None = None, *, task_id: str | None = None) -> None:
    _record_event(conn, "completed", now or local_now(), task_id)


def interact(conn: Connection, action: str, now: datetime | None = None) -> PetState:
    now = now or local_now()
    _record_event(conn, action, now)
    return get_pet_state(conn, now)


def get_pet_state(conn: Connection, now: datetime | None = None) -> PetState:
    now = now or local_now()
    prefs, meta, tasks = db.preferences(conn), db.pet_meta(conn), db.tasks(conn)
    today = now.date()
    open_tasks = [t for t in tasks if t.status in ("todo", "in_progress")]
    completed = []
    for task in tasks:
        if task.status == "done":
            stamp = meta.get("completions", {}).get(task.id)
            completed_at = datetime.fromisoformat(stamp) if stamp else task.updated_at
            if completed_at.astimezone(now.tzinfo).date() == today:
                completed.append(task)
    stats = PetStats(
        total_open=len(open_tasks),
        due_within_24h=sum(1 for t in open_tasks if t.deadline and now <= t.deadline <= now + timedelta(days=1)),
        overdue=sum(1 for t in open_tasks if t.deadline and t.deadline < now),
        completed_today=len(completed),
    )
    recent = ""
    if meta.get("last_event_at"):
        age = now - datetime.fromisoformat(meta["last_event_at"])
        if timedelta() <= age < timedelta(minutes=5):
            recent = meta.get("last_event", "")
    if meta.get("focus_active"):
        mood = "focused"
    elif recent in ("pat", "focus_end", "completed"):
        mood = "cheering"
    elif recent == "nudge":
        mood = "thinking"
    elif prefs.energy_mode == "low_energy":
        mood = "cozy_tired"
    elif stats.overdue or stats.due_within_24h or any(t.risk_flag == "conflict" for t in open_tasks):
        mood = "alert"
    elif not open_tasks and not prefs.onboarding_completed:
        mood = "thinking"
    elif completed and not open_tasks:
        mood = "cheering"
    else:
        mood = "calm"

    whisper, whisper_en = _WHISPERS[mood]
    if mood == "focused":
        action = SuggestedAction(label="结束本次专注", label_en="Finish this focus session", action_type="focus_end")
    elif not open_tasks:
        action = SuggestedAction(label="记下一件事", label_en="Capture a task", action_type="intake")
    else:
        far_future = datetime.max.replace(tzinfo=now.tzinfo)
        target = min(open_tasks, key=lambda t: (
            prefs.energy_mode == "low_energy" and t.energy_required != "low", t.status != "in_progress",
            t.priority, t.deadline or far_future, t.scheduled_start or far_future, t.id,
        ))
        duration = min(target.estimated_minutes, prefs.max_block_minutes, prefs.daily_focus_minutes)
        action = SuggestedAction(label=f"开始 {duration} 分钟专注", label_en=f"Start {duration}m focus",
                                 action_type="focus_next", payload={"task_id": target.id})
        if recent == "nudge":
            whisper = f"要不要先从「{target.title}」开始？我陪你。"
            whisper_en = f'How about starting with “{target.title}”? I’m here with you.'
    if recent in ("completed", "focus_end") and mood == "cheering":
        whisper, whisper_en = "这一小步完成啦，喝口水歇一下吧。", "That step is done. Take a breath and a sip of water."
    load = sum(t.estimated_minutes for t in open_tasks if t.scheduled_start
               and t.scheduled_start.astimezone(now.tzinfo).date() == today)
    energy = 88 - min(24, round(16 * load / prefs.daily_focus_minutes)) + min(len(completed), 3) * 2
    if prefs.energy_mode == "low_energy":
        energy -= 32
    if mood == "focused":
        energy += 4
    streak = meta.get("streak_days", 0)
    if meta.get("last_activity_date") not in (today.isoformat(), (today - timedelta(days=1)).isoformat()):
        streak = 0
    affinity = meta.get("affinity", 0)
    return PetState(mood=mood, whisper=whisper, whisper_en=whisper_en, energy=max(0, min(100, energy)),
                    affinity=affinity, level=1 + affinity // 100, streak_days=streak,
                    stats=stats, suggested_action=action)
