"""Mote's state is read from the same transaction as the visible task list."""

from datetime import datetime, timedelta
from sqlite3 import Connection

from . import db
from .schemas import PetState, PetStats, SuggestedAction, local_now


_AGENT_BRANDS = {
    "ai_deepseek": ("deepseek", "鲸", "dafeiyu"),
    "ai_claude": ("claude", "anthropic", "opus", "sonnet", "haiku"),
    "ai_chatgpt": ("chatgpt", "openai", "codex", "gpt", "astra"),
    "ai_gemini": ("gemini", "google", "neon", "vertex", "agy"),
    "ai_grok": ("grok", "xai"),
    "ai_kimi": ("kimi", "moonshot"),
    "ai_glm": ("glm", "zhipu", "bigmodel", "chatglm", "智谱"),
    "ai_qwen": ("qwen", "dashscope", "tongyi", "alibaba", "千问", "通义"),
    "ai_doubao": ("doubao", "volces", "bytedance", "豆包"),
    "ai_minimax": ("minimax", "hailuo", "abab"),
}


def agent_avatar_id(agent: dict) -> str:
    for key in ("model_name", "name", "endpoint_url"):
        value = str(agent.get(key) or "").lower()
        for avatar, keywords in _AGENT_BRANDS.items():
            if any(keyword in value for keyword in keywords):
                return avatar
    return "ai_claude" if agent.get("provider") == "anthropic_compatible" else "ai_mote"


_WHISPERS = {
    "calm": ("今天想先做哪件事？", "What do you want to start with today?"),
    "focused": ("计时开始了。", "Timer started."),
    "cheering": ("这件事做完了。", "That one's done."),
    "cozy_tired": ("要歇一会儿吗？", "Want to take a short break?"),
    "alert": ("有个截止时间很近了，先看它。", "A deadline is close—check this one first."),
    "thinking": ("有事直接写进空白格就行。", "Drop tasks into any blank slot whenever ready."),
    "pat": ("嗯，我在。", "Yep, I'm here."),
    "completed": ("做完一项，喝口水歇两分钟吧。", "One down. Grab some water."),
}

# Grounded, zero-AI-slop, subtle character whispers (no 'XX娘' self-reference, no forced anime tics)
_PERSONA_WHISPERS: dict[str, dict[str, tuple[str, str]]] = {
    "ai_deepseek": {
        "thinking": ("今天想先做哪件事？", "What do you want to start with today?"),
        "calm": ("先挑一件短的开个头。", "Pick a short one to get moving."),
        "focused": ("计时开始了，我先不打扰。", "Timer's on. I'll stay quiet."),
        "cheering": ("这件事做完了。", "That one's done."),
        "cozy_tired": ("累了就歇一会儿，重的可以往后放。", "Take a break—heavy work can move later."),
        "alert": ("有个截止时间很近了，先处理它。", "A deadline is close. Handle that one first."),
        "pat": ("嗯，我在。", "Yep, I'm here."),
        "completed": ("又清掉一项，喝口水吧。", "Another one cleared. Have some water."),
    },
    "ai_claude": {
        "thinking": ("把要做的事记下来，顺序会清楚很多。", "Write them down—the order will feel clearer."),
        "calm": ("先从最顺手的一步开始。", "Start with the most straightforward step."),
        "focused": ("这段时间留给你专注。", "Leaving this block quiet for you."),
        "cheering": ("收尾很利落。", "Clean finish."),
        "cozy_tired": ("状态不好别硬撑，我把后面的挪松一点。", "Don't force it—I'll loosen what follows."),
        "alert": ("有一项快到截止了，要先看吗？", "One deadline is close. Want to look at it first?"),
        "pat": ("嗯，有事直接说。", "I'm here—just say the word."),
        "completed": ("这一段结束了，稍微活动一下。", "Section done. Stretch for a minute."),
    },
    "ai_chatgpt": {
        "thinking": ("有安排直接写进空白格就行。", "Drop anything you need into a blank slot."),
        "calm": ("节奏挺稳，按顺序推进吧。", "Pace looks steady—keep going in order."),
        "focused": ("专注中，后面的时间我帮你看着。", "Focused—I'll keep an eye on the rest."),
        "cheering": ("效率不错，继续保持。", "Good pace. Keep it up."),
        "cozy_tired": ("有点累的话先歇会，剩下的稍后再排。", "Take a breather—we can re-sort the rest later."),
        "alert": ("前面有个急迫的截止，先稳住它。", "Tight deadline ahead. Tackle it first."),
        "pat": ("嗯，我在。", "Here when you need me."),
        "completed": ("搞定一项，喘口气再接着来。", "Done. Catch your breath before the next one."),
    },
    "ai_gemini": {
        "thinking": ("文字、语音或截图都可以，发给我来理。", "Text, voice, or screenshots—send whatever's easiest."),
        "calm": ("日程挺清楚的，先选一件动手。", "Board is clear. Pick one to start."),
        "focused": ("专注中，不打扰你。", "Focus mode on. No interruptions."),
        "cheering": ("挺顺利的。", "Smooth progress."),
        "cozy_tired": ("累了就先停一会，费神的我往后挪。", "Pause for a bit—I'll push heavy blocks back."),
        "alert": ("24 小时内有个截止，优先看看。", "One task is due within 24h. Check it first."),
        "pat": ("嗯，我在听。", "Listening."),
        "completed": ("完成一项，休息两分钟吧。", "Checked off. Take two minutes."),
    },
    "ai_grok": {
        "thinking": ("有啥活直接写上来，省得老记在脑子里。", "Put it on the board so you don't have to hold it in your head."),
        "calm": ("先干掉最烦的那个，后面轻松。", "Knock out the annoying one first."),
        "focused": ("少分心，把这段做完。", "Eyes on this block—finish it clean."),
        "cheering": ("干得利索。", "Clean work."),
        "cozy_tired": ("太困就别硬扛，重活往后挪。", "Too tired to push—move the heavy stuff later."),
        "alert": ("这个截止快到了，别拖了。", "Deadline's right there—handle it now."),
        "pat": ("行，知道了，我在。", "Alright, I'm here."),
        "completed": ("划掉一个，去倒杯水。", "Crossed off. Grab some water."),
    },
    "ai_kimi": {
        "thinking": ("长清单也可以直接发来，我帮你拆。", "Long lists are fine—send them over and I'll break them down."),
        "calm": ("时间线挺安静的，先做第一件吧。", "Timeline's quiet. Start with the first item."),
        "focused": ("我安静看着时间，你安心写。", "I'll watch the clock while you work."),
        "cheering": ("又划掉一项。", "Another item checked off."),
        "cozy_tired": ("不用硬撑，剩下的可以留到明天。", "No need to push—the rest can wait for tomorrow."),
        "alert": ("有一项快到期限了，先把关键步拿出来。", "A deadline is near—pull out the key step first."),
        "pat": ("嗯，一直在。", "Still here."),
        "completed": ("翻过一页，喝口温水吧。", "Page turned. Have some warm water."),
    },
    "ai_glm": {
        "thinking": ("把待办列出来，好安排先后。", "List your tasks so we can order them cleanly."),
        "calm": ("安排还算整齐，按顺序来就行。", "Everything's in order—just follow the blocks."),
        "focused": ("专注时段已开始。", "Focus window active."),
        "cheering": ("完成得很干脆。", "Crisp finish."),
        "cozy_tired": ("精力不够就切轻松模式，别勉强。", "Low energy—switch to lighter blocks."),
        "alert": ("有一项截止很近，先优先处理它。", "One deadline is urgent—prioritize it."),
        "pat": ("嗯，需要改计划直接说。", "Here—tell me if plans change."),
        "completed": ("收尾不错，歇一会儿再继续。", "Good wrap-up. Rest before the next block."),
    },
    "ai_qwen": {
        "thinking": ("先把惦记的事落下来，再慢慢排。", "Jot down what's on your mind first."),
        "calm": ("不急，挑最顺手的一件开始。", "No rush—start with what's closest at hand."),
        "focused": ("专心做完这一段吧。", "Stay with this stretch."),
        "cheering": ("落得很利落。", "Nicely done."),
        "cozy_tired": ("倦了就歇歇，后面的我帮你挪开。", "Rest a bit—I'll shift what follows."),
        "alert": ("眼下有个紧要截止，先腾出时间给它。", "An urgent deadline is close—clear time for it."),
        "pat": ("嗯，我在。", "Right here."),
        "completed": ("了却一件，喝口茶缓一下。", "One settled. Take a sip and breathe."),
    },
    "ai_doubao": {
        "thinking": ("今天有啥安排？点空白处就能记。", "Anything planned today? Click any blank slot."),
        "calm": ("一件一件来，不用着急。", "One at a time, no pressure."),
        "focused": ("我不出声，你专心做完这段。", "Staying quiet while you finish this block."),
        "cheering": ("搞定得挺快。", "Done pretty fast."),
        "cozy_tired": ("累了就点「有点累了」，我帮你调松一点。", "Tap 'Feeling Tired' and I'll lighten the schedule."),
        "alert": ("有件事快截止了，先看一眼。", "Something's due soon—take a look."),
        "pat": ("嗯，在呢。", "Here."),
        "completed": ("又搞定一个，歇两分钟吧。", "Another one done. Take two minutes."),
    },
    "ai_minimax": {
        "thinking": ("把今天的安排写进来，我帮你理顺。", "Drop today's items in and I'll sort the flow."),
        "calm": ("节奏刚好，先开第一个时段。", "Good pacing—start the first block."),
        "focused": ("专注中，进度我记着。", "Focused—keeping track for you."),
        "cheering": ("这一段过得很顺。", "That part went smoothly."),
        "cozy_tired": ("中场歇会儿吧，重任务往后移。", "Take a break—moving heavy tasks back."),
        "alert": ("有个截止快压线了，先处理它。", "A deadline's near the wire—handle it first."),
        "pat": ("嗯，随时叫我。", "Here whenever."),
        "completed": ("这一块结束了，喝口水吧。", "Block finished. Grab some water."),
    },
}


def persona_whisper(avatar_id: str | None, key: str) -> tuple[str, str]:
    table = _PERSONA_WHISPERS.get(str(avatar_id or ""), {})
    if key in table:
        return table[key]
    return _WHISPERS.get(key, _WHISPERS["calm"])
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

    whisper, whisper_en = persona_whisper(prefs.avatar_id, "pat" if recent == "pat" else mood)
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
        whisper, whisper_en = persona_whisper(prefs.avatar_id, "completed")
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
