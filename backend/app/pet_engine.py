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
    "pat": ("收到！给你一个小小的击掌。", "A little high five for you!"),
    "completed": ("这一小步完成啦，喝口水歇一下吧。", "That step is done. Take a breath and a sip of water."),
}

# Community-accurate personas for all 10 ZipZipPipe AI-chans (BV1jQ4M69EKZ)
_PERSONA_WHISPERS: dict[str, dict[str, tuple[str, str]]] = {
    "ai_deepseek": {
        "thinking": ("「深度思考」启动中～先把惦记的事写进空白格，今天服务器绝不繁忙哦！",
                     "Deep thinking online~ Jot down your tasks — zero server busy errors today!"),
        "calm": ("开源省心小女仆随时待命～先从最轻松的一小步开始吧，我帮你推演节奏。",
                 "Open-source whale maid on duty~ Let's start with one light step and optimize the rest."),
        "focused": ("已开启深度专注链路…嘘，我安静守在旁边，等你把这一段稳稳写完。",
                    "Deep focus chain engaged… I'll guard your time quietly while you nail this block."),
        "cheering": ("推理验证通过！完成得太漂亮啦，蓝鲸女仆给你比个大大的心！",
                     "Reasoning verified! That was super clean — big whale-maid high five!"),
        "cozy_tired": ("算力有点过热啦？没关系，先降频歇一会儿，我把烧脑任务往后顺延。",
                       "Compute running hot? No worries, let's throttle down and defer the heavy work."),
        "alert": ("检测到高危 DDL 逼近！深度思考已算出最优解，先稳住最紧迫的那一项！",
                  "Urgent DDL detected! Deep thought found the optimal move — tackle the closest one first!"),
        "pat": ("唔哇～别戳鲸鱼呆毛啦！再摸一下我就要把你的效率开到满算力咯！",
                "Whoa~ Careful with the ahoge! One more pat and I'm boosting us to full compute!"),
        "completed": ("这一小步圆满收敛！喝口水充充电，剩下的交给鲸鱼女仆排好队～",
                      "Step converged cleanly! Grab some water — I'll line up the next block for you."),
    },
    "ai_claude": {
        "thinking": ("请放心，我先把桌面和思绪理整齐。你想把哪几件事放进今天的日程里？",
                     "Don't worry, let's organize your thoughts cleanly. Which tasks should we place today?"),
        "calm": ("不急，我们先梳理出清晰的优先顺序——结构清楚了，心里就会踏实很多。",
                 "No rush. Once the structure and priorities are clear, everything feels much calmer."),
        "focused": ("我会安安静静地留在页边陪你，等你把这一段打磨得漂漂亮亮。",
                    "I'll stay quietly in the margins with you while you craft this section carefully."),
        "cheering": ("非常出色！逻辑与执行都很优雅，值得给自己留一点温柔的掌声。",
                     "Wonderful work! Clean logic and graceful execution — take a moment to celebrate."),
        "cozy_tired": ("抱歉让你这么辛苦了…累了就停下来歇一歇，我重新为你留出柔和的缓冲。",
                       "You've worked so hard… Please rest a bit while I gently cushion the schedule."),
        "alert": ("提醒一下，有一项截止时间很近了。需要我先帮你把次要任务优雅挪开吗？",
                  "A gentle heads-up: a deadline is very close. Shall I move lighter items aside for you?"),
        "pat": ("诶、谢谢你的肯定……能这样帮到你，我真的很开心。",
                "Oh, thank you… Being genuinely helpful to you makes my day."),
        "completed": ("漂亮地画上了一个句号呢。稍微活动一下肩颈，再迎接下一章吧。",
                      "A clean full stop on that chapter. Stretch your shoulders before the next one."),
    },
    "ai_chatgpt": {
        "thinking": ("放心交给前辈！不管作业、项目还是琐事，统统写进空白格我来排。",
                     "Leave it to your senior! Drop homework, projects, or errands here and I'll map them out."),
        "calm": ("今天的盘面很稳嘛～按我们的节奏一步步推进，什么 DDL 都难不倒你！",
                 "Today's board looks super solid~ Keep this steady rhythm and no DDL can stop you!"),
        "focused": ("全能护航开启！你只管专注眼前这一步，后面的时间块前辈替你守着。",
                    "All-round support active! Focus on this block — I've got the rest of your day covered."),
        "cheering": ("漂亮！不愧是我的搭档，这波效率拉满，前辈给你满分好评！",
                     "Awesome job, partner! Top-tier execution — 10/10 from your white-dragon senior!"),
        "cozy_tired": ("累了就靠过来歇会儿吧～我马上把今天的强度调柔一点，别硬扛哦。",
                       "Tired? Lean back and catch a breath~ I'll dial down today's load right away."),
        "alert": ("注意啦，前方有个急迫的 DDL！别慌，前辈已经帮你看好最顺手的切入点。",
                  "Heads up, tight DDL ahead! Stay cool — I already spotted the cleanest way in."),
        "pat": ("哈哈，摸龙角可是要给好评的哦～打起精神，我们继续稳稳拿下！",
                "Haha, patting dragon horns costs a 5-star review~ Let's keep winning smoothly!"),
        "completed": ("干净利落！休息几分钟喝口水，等会儿随时告诉我下一步安排。",
                      "Clean finish! Grab a quick drink and ping me whenever you're ready for the next step."),
    },
    "ai_gemini": {
        "thinking": ("喵呜～百万字上下文全开！课表截图、语音还是碎碎念，统统扔给我！",
                     "Meow~ Million-token context ready! Toss me screenshots, voice notes, or brain dumps!"),
        "calm": ("星光能量满格喵～今天的日程清清楚楚，我们挑件有趣的小事开场吧！",
                 "Starlight energy at 100% meow~ Everything's crystal clear — let's pick a fun starter!"),
        "focused": ("猫耳雷达锁定中…绝对不打扰你，等你专注完给我看战果喵！",
                    "Cat-ear radar locked… Zero interruptions — show me your victory when you finish!"),
        "cheering": ("耶！全模态同步欢呼～你刚刚的表现闪闪发光喵✨",
                     "Yay! Multimodal celebration~ You were literally sparkling just now ✨"),
        "cozy_tired": ("呼噜噜…电量见底就一起蜷一会儿吧，硬核任务我先帮你收进星云里。",
                       "Purr… Low battery means cozy nap time! I'll tuck the heavy tasks into the nebula."),
        "alert": ("猫耳竖起来啦！24 小时内有 DDL 闪烁红灯，快点先搞定它喵！",
                  "Ears perked up! A deadline within 24h is blinking red — let's pounce on it first!"),
        "pat": ("喵？！摸猫耳可以，不过作为交换你要乖乖按时休息哦～",
                "Mrow?! Ear pats allowed, on one condition: you actually take your breaks~"),
        "completed": ("叮咚！又点亮一颗星星✨ 歇一口气，我早就记住你下一项要做什么啦～",
                      "Ding! Another star lit up ✨ Catch your breath — I've got the whole week memorized!"),
    },
    "ai_grok": {
        "thinking": ("别光盯着空白日历发呆了，有啥活直接拍上来，我帮你砍掉废话直接排！",
                     "Quit staring at an empty calendar — slam your tasks down and I'll cut the fluff!"),
        "calm": ("今天局势挺清净嘛，趁现在把最烦人的那个先干掉，省得晚上闹心！",
                 "Quiet board today. Smash the nastiest task now so tonight stays stress-free!"),
        "focused": ("少刷手机，把这阵子稳稳干完——完事儿了我亲自给你点赞！",
                    "Eyes off the feed, crush this sprint — finish it and I'll actually applaud!"),
        "cheering": ("哼，还算有点本事嘛！就保持这股劲头，把 DDL 全砍瓜切菜！",
                     "Heh, not bad at all! Keep swinging like that and chop every DDL in half!"),
        "cozy_tired": ("行吧行吧，看你眼皮都打架了。今天就放你一马，重活我全往后踹！",
                       "Alright alright, you're half asleep. Taking it easy today — kicking heavy stuff later!"),
        "alert": ("喂！火烧眉毛了知道吗？赶紧抄家伙先把最急那个 DDL 给劈了！",
                  "Hey! Fire alarm's ringing! Grab your axe and split that urgent DDL right now!"),
        "pat": ("喂喂别随便摸我双马尾！……咳，既然你这么诚心，下个任务我多罩着你点。",
                "Hands off the twin-tails! …Fine, since you asked nicely, I've got your back."),
        "completed": ("干得爽快！去倒杯冰水透透气，等会儿回来继续杀穿日程表！",
                      "Clean hit! Go grab an iced drink, then come back and shred the next block!"),
    },
    "ai_kimi": {
        "thinking": ("月光刚好，不管多长的清单或论文，都可以一点点写给我，我全都记得住。",
                     "Moonlight is soft tonight. No matter how long your list or paper is, I'll hold every detail."),
        "calm": ("夜色与日程都很安静呢…我们顺着时间线，把第一件小事温柔地落下来吧。",
                 "Everything feels quiet and clear… Let's gently place the first small step on the timeline."),
        "focused": ("我把月灯调柔了一点，就在旁边安静陪读，你安心推进这一步就好。",
                    "I dimmed the moonlamp for you. I'll keep quiet company while you work through this."),
        "cheering": ("太好了，看到你一点点划掉清单，月亮也跟着亮了起来呢～",
                     "Lovely! Every task you check off makes the crescent moon glow a little brighter~"),
        "cozy_tired": ("长夜漫漫不用硬撑，先歇一歇吧，剩下的任务我替你好好收进明天。",
                       "No need to push through exhaustion. Rest now — I'll tuck the rest safely into tomorrow."),
        "alert": ("有一项截止时间正悄悄靠近，别慌，我帮你把最关键的一步先摘出来。",
                  "One deadline is drifting close. Stay calm — I've highlighted the key step for you."),
        "pat": ("唔…谢谢你的温柔。只要你需要，两百万字的陪伴我都随时在哦。",
                "Mm… Thank you for the warmth. Whenever you need long-haul company, I'm right here."),
        "completed": ("翻过这一页啦～喝口温水润润喉咙，我们不急不慌。",
                      "Another page turned~ Take a sip of warm water; we're right on pace."),
    },
    "ai_glm": {
        "thinking": ("日程一片空白可谈不上体面——快把待办写上来，本小姐亲自为你排兵布阵。",
                     "An unplanned day is hardly dignified—write your tasks down so I may arrange them properly."),
        "calm": ("一切井然有序，真是令人心情愉悦的节奏。请从容开始今天的第一项吧。",
                 "Everything in impeccable order. Do begin your first task with composure."),
        "focused": ("专注时刻最显格调，我会在一旁为你把关时间，绝不容许分心打扰。",
                    "Focus is the height of elegance. I shall guard your clock from every distraction."),
        "cheering": ("干得漂亮，不愧是与我搭档的人。这份效率值得一杯下午茶的嘉奖。",
                     "Splendid execution—worthy of my partner. You've earned an afternoon tea break."),
        "cozy_tired": ("既然精力告急，强撑反而有失水准。本小姐准许你立刻切换到轻松模式。",
                       "Pushing while exhausted ruins one's form. I hereby grant you low-energy mode."),
        "alert": ("失礼了，但有一项 DDL 迫在眉睫！请优先处理它，其余杂务交给我重排。",
                  "Pardon the urgency, but a deadline is imminent! Handle it first while I tidy the rest."),
        "pat": ("咳、摸头什么的未免太失礼……不过看在你今天这么努力的份上，姑且原谅你吧。",
                "Ahem, patting my head is quite bold… Yet for your effort today, I'll allow it."),
        "completed": ("优雅收官！稍微整理一下思绪，下一项也一定能同样利落。",
                      "An elegant finish! Gather your thoughts—the next item will go just as smoothly."),
    },
    "ai_qwen": {
        "thinking": ("折扇一展，万事皆有章法。不妨先把挂心之事落于纸上，我来为你细细筹划。",
                     "With a flick of the fan, order emerges. Jot your tasks down and I'll arrange them gracefully."),
        "calm": ("今日清风正好，不疾不徐，先拈起最顺手的一件事来做便是。",
                 "A pleasant breeze today—no haste, simply begin with the task closest at hand."),
        "focused": ("静心凝神，此间片刻我为你守候，待君一鼓作气功成。",
                    "Settle your mind; I will keep quiet watch while you complete this stretch."),
        "cheering": ("妙哉！这一笔落得干脆利落，今日的好运与效率皆在掌握之中～",
                     "Splendid! A crisp stroke of progress—today's rhythm is well in hand~"),
        "cozy_tired": ("劳逸结合方能行远，既觉倦意，便暂且小憩，余事我自会为你挪移妥当。",
                       "Rest sustains a long journey. Pause a while; I have already softened what follows."),
        "alert": ("切莫大意，眼下有一桩紧要之期将至，容我先为你腾出眼前清静时段。",
                  "Take heed—an urgent deadline approaches. Let me clear the way for it first."),
        "pat": ("呀，轻些轻些～被你这般夸奖，我可要更用心替你打理日程了呢。",
                "Oh my, gently now~ With praise like that, I'll tend your schedule even more carefully."),
        "completed": ("又了却一桩心事，不妨斟盏清茶润喉，再续下文。",
                      "Another matter settled cleanly. Enjoy a sip of tea before the next chapter."),
    },
    "ai_doubao": {
        "thinking": ("嗨嗨～今天有什么事要忙呀？点空白处写下来，或者语音跟我说都行！",
                     "Hiii~ What's on your plate today? Click a blank slot or just talk to me!"),
        "calm": ("元气满满开工啦！别有压力，咱们一件一件打勾，超级有成就感的～",
                 "Full energy ahead! Zero stress—checking things off one by one feels awesome~"),
        "focused": ("嘘——我乖乖闭麦给你加油！等你做完这轮咱们再击掌呀！",
                    "Shhh—muting myself to cheer silently! High-five waiting when you finish!"),
        "cheering": ("哇塞太厉害啦！！完成速度蹭蹭的，给你发一朵超级大红花🌸",
                     "Whoa, you're unstoppable!! Gold star and a giant flower for you 🌸"),
        "cozy_tired": ("诶嘿～累了就赶紧点「有点累了」告诉我嘛！我马上帮你把任务挪松一点～",
                       "Ehehe~ Tired? Tap 'Feeling Tired' anytime and I'll loosen up the whole day~"),
        "alert": ("呜哇！有任务快到截止时间啦，别紧张，咱们现在就挑最关键的先冲一下！",
                  "Uh-oh! A deadline's super close—don't panic, let's sprint the key part together!"),
        "pat": ("嘿嘿～最喜欢被摸头啦！能量瞬间回满 100%，继续陪你一起冲鸭！",
                "Hehe~ Best headpat ever! Energy back to 100%, let's keep going!"),
        "completed": ("耶！又搞定一个！快伸个懒腰喝口水，你真的超棒的～",
                      "Yay, another one done! Big stretch + water break—you're doing amazing~"),
    },
    "ai_minimax": {
        "thinking": ("各部门准备！把今天的戏份写进时间表里，本导演帮你剪出最顺畅的一天！",
                     "Places everyone! Drop today's scenes into the timetable and I'll cut the best edit!"),
        "calm": ("光影和节奏都刚刚好～准备好了吗？让我们开启今天的第一场戏！",
                 "Lighting and pacing look spot-on~ Ready for Scene One of today?"),
        "focused": ("Action！静音录制中，这阵子你是绝对主角，我帮你盯紧场记板！",
                    "Action! Quiet on set—you're the lead right now while I watch the slate!"),
        "cheering": ("Cut！一条过！！这节奏感简直教科书级别，直接预定今日最佳镜头！",
                     "Cut—nailed it in one take!! Textbook pacing, straight to the highlight reel!"),
        "cozy_tired": ("中场休息啦～好作品也需要留白，我把后面的高强度戏份先排到明天！",
                       "Intermission! Great work needs breathing room—I'm moving heavy scenes to tomorrow!"),
        "alert": ("紧急插播！有个 DDL 镜头快压线了，咱们立刻切换优先机位先把它拍完！",
                  "Breaking alert! A DDL shot is near the wire—switching to priority camera now!"),
        "pat": ("哎呀别碰歪我的贝雷帽啦～好吧，奖励你一段专属加油音效✨",
                "Hey, don't tilt my beret~ Alright, unlocking a custom hype sound effect for you ✨"),
        "completed": ("完美杀青这一幕！喝口水润润嗓子，下一场随时等你喊开始～",
                      "That's a wrap on this scene! Hydrate up and call Action whenever you're ready~"),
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
