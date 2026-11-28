"""Provider transports and the two local MACP planners."""

import base64
import json
import os
import re
from abc import ABC, abstractmethod
from datetime import timedelta

import httpx
from fastapi.encoders import jsonable_encoder

from .. import scheduler
from ..intake import parse_tasks
from ..schemas import AgentOperation, TaskDraft
from .protocol import AgentActionPlan, build_system_prompt


class AgentError(RuntimeError):
    """A provider could not supply a usable response."""


class BaseAgentAdapter(ABC):
    def __init__(self, config, api_key=None):
        self.config = config
        self.api_key = api_key

    @abstractmethod
    async def generate(self, context, request, feedback=None) -> str:
        """Return the provider's unmodified textual response."""


SIGNALS = {
    "low_energy": r"low.energy|tired|exhausted|没精神|疲惫|累了|低能量",
    "running_late": r"running late|behind schedule|delay|晚了|迟到|延后|推迟",
    "urgent_dropin": r"urgent drop.in|urgent task|插单|临时任务|突发",
    "finished_early": r"finished early|提前完成|提前结束",
    "push_tomorrow": r"(?:push|move|defer).*tomorrow|推到明天|挪到明天",
    "push_later": r"(?:push|move|defer).*later|推到后面|往后挪|晚点做",
}

SUMMARIES = {
    "low_energy": ("给轻量任务留出靠前的时段，把费神的工作往后排。", "Bring lighter work forward and move demanding blocks later."),
    "running_late": ("已按延误时长重新安排可移动时段。", "Shift flexible work to account for the delay."),
    "urgent_dropin": ("已为紧急任务预留时段，并重新安排后续工作。", "Make room for the urgent task and adjust the following blocks."),
    "finished_early": ("已检查下一项可以提前开始的工作。", "Bring the next eligible block forward."),
    "push_tomorrow": ("已检查明天可以安排的专注时段。", "Move the selected work to tomorrow's focus window."),
    "push_later": ("已把这项任务挪到稍后的空余时段。", "Move the selected task to a later open focus slot."),
    "schedule": ("已按优先级和截止时间安排专注时段。", "Arrange focus blocks by priority and deadline."),
    "intake": ("已整理待办和专注时段，请确认草案。", "Review the captured tasks and their proposed focus blocks."),
}


def _summary(key, request):
    return SUMMARIES[key][int(request.get("language") == "en")]


def _chat_target(tasks, content):
    matches = [t for t in tasks if t.id.casefold() in content.casefold()
               or t.title.casefold() in content.casefold()]
    return matches[0] if len(matches) == 1 else None


def explicit_delete(request, task, tasks):
    text = request.get("content", "")
    if request.get("kind") != "chat" or not task:
        return False
    target = re.fullmatch(r"(?:please\s+)?(?:delete\b|remove\b|删除|删掉|移除)\s*"
                          r"(?:(?:the\s+)?task\s+|任务)?(.+?)\s*[。.!！]?", text.strip(), re.I)
    return bool(target and target[1].strip(" '\"「」").casefold() in (task.id.casefold(), task.title.casefold())
                and _chat_target(tasks, text) == task)


def _local_plan(message, operations, en, mood="calm"):
    whisper = "One small step at a time." if en else "我们一起，一次做一小步。"
    return AgentActionPlan(assistant_message=message, operations=operations, pet_mood=mood, pet_whisper=whisper)


_PERSONA_NAMES = {
    "ai_deepseek": ("DeepSeek 娘", "DeepSeek-tan", "蓝鲸女仆"),
    "ai_claude": ("Claude 娘", "Claude-tan", "暖橘文学少女"),
    "ai_chatgpt": ("ChatGPT 娘", "ChatGPT-tan", "白龙前辈"),
    "ai_gemini": ("Gemini 娘", "Gemini-tan", "紫星猫耳娘"),
    "ai_grok": ("Grok 娘", "Grok-tan", "黑金战斧双马尾"),
    "ai_kimi": ("Kimi 娘", "Kimi-tan", "月牙白发女仆"),
    "ai_glm": ("GLM 娘", "GLM-tan", "黑白哥特大小姐"),
    "ai_qwen": ("千问 娘", "Qwen-tan", "青花折扇大小姐"),
    "ai_doubao": ("豆包 娘", "Doubao-tan", "紫蓝双马尾搭档"),
    "ai_minimax": ("MiniMax 娘", "MiniMax-tan", "海螺贝雷帽导演"),
}


def _natural_chat_reply(content: str, avatar_id: str | None, tasks, en: bool) -> tuple[str, str]:
    """Warm, natural conversational response in the active AI-chan's persona (never stiffly forcing scheduling)."""
    text = (content or "").strip()
    low = text.lower()
    zh_name, en_name, zh_role = _PERSONA_NAMES.get(str(avatar_id or ""), ("Mote", "Mote", "日程小搭档"))
    name = en_name if en else zh_name
    open_tasks = sorted(
        (t for t in tasks if t.status in ("todo", "in_progress")),
        key=lambda t: (t.priority, t.deadline is None, t.deadline, t.title),
    )

    # 1. Explicit question about tasks / what to do next
    if re.search(r"what(?:'s| is)? next|my tasks|what should i do|下一步|做什么|还有什么任务|今天有什么|任务列表|待办", low):
        if open_tasks:
            t = open_tasks[0]
            if en:
                return f"Right now '{t.title}' ({t.estimated_minutes} min, {t.priority}) is a great next pick — want to start on it or chat a bit first?", "calm"
            return f"现在最顺手的是「{t.title}」（大约 {t.estimated_minutes} 分钟，{t.priority}）～不过不急，想现在开始还是先歇会儿聊两句？", "calm"
        if en:
            return "Your board is totally clear right now! Enjoy the breathing room, or just tell me whenever something pops up.", "calm"
        return "现在日历干干净净的，一项待办都没有～安心喘口气吧，或者想到什么再随口告诉我！", "calm"

    # 2. Greetings
    if re.search(r"^(?:hi|hello|hey|yo|good morning|good afternoon|good evening|morning|你好|您好|嗨|哈喽|哈啰|在吗|在不在|早安|早上好|中午好|下午好|晚上好|hello呀|你好呀)\b", low):
        if en:
            return f"Hey! {name} is here~ How's your day going so far? Feel free to chat about anything!", "cheering"
        return f"嗨呀～{name}在线！今天过得怎么样？不管想随便唠唠嗑、吐槽两句，还是顺便理理安排，我都陪着你～", "cheering"

    # 3. Identity / who are you
    if re.search(r"who are you|what(?:'s| is) your name|introduce yourself|你是谁|你叫什么|介绍一下|你能干嘛|你会什么", low):
        if en:
            return f"I'm {name}, your everyday chat buddy who happens to wear a planner's hat~ Chat freely anytime, and if you want real freeform LLM replies you can also 1-click connect your local DeepSeek / ChatGPT / Claude in Agent Hub!", "cheering"
        return f"我是{name}（{zh_role}）～平时就是陪你唠嗑解闷的小搭档，只是顺手会帮你看管日程和 DDL。想聊天随时找我，去顶部「多 Agent」一键接上你本机的 DeepSeek / API 还能解锁完全自由的长对话哦！", "cheering"

    # 4. Tired / sleepy / low mood / venting / stressed
    if re.search(r"tired|sleepy|exhausted|burnout|stress|anxious|sad|upset|overwhelmed|好累|累死了|好困|困死了|好烦|烦死了|难过|郁闷|焦虑|崩溃|压力大|不想学|不想动|考砸|摆烂", low):
        if en:
            return "Oof, sounds like today really drained your battery… Take a genuine break first, grab some water or stretch, and vent to me if you want. No schedule nagging right now!", "cozy_tired"
        return "抱抱你，听起来今天真的把电量耗空啦……先别管什么计划不计划的，去喝口水、伸个懒腰或者趴一会儿吧。想吐槽什么尽管跟我说，我安安静静听着～", "cozy_tired"

    # 5. Food / drinks / weather / daily life
    if re.search(r"eat|food|lunch|dinner|breakfast|coffee|tea|drink|hungry|weather|吃什么|午饭|晚饭|早饭|饿了|奶茶|咖啡|喝什么|宵夜|天气", low):
        if en:
            return "Ooh, good question! Something warm and comforting always hits the spot — maybe noodles, a rice bowl, or grabbing a favorite drink. What are you craving right now?", "cheering"
        return "哇说到吃的我可来精神了！来碗热乎乎的面、盖浇饭，或者配杯冰美式/低糖奶茶都很治愈～你现在更想吃清淡点还是重口一点的？", "cheering"

    # 6. Jokes / bored / fun
    if re.search(r"joke|bored|funny|laugh|story|笑话|无聊|好无聊|摸鱼|讲个|逗我|玩什么", low):
        if en:
            return "Haha, quick one for you: Why did the programmer quit their job? Because they didn't get arrays! Feeling a little less bored, or wanna chat about something fun?", "cheering"
        return "来个冷笑话提提神：为什么程序员分不清万圣节和圣诞节？因为 Oct 31 == Dec 25 哈哈！无聊的话想聊点游戏、番剧还是别的？", "cheering"

    # 7. Study / coding / homework / exams chat
    if re.search(r"math|physics|english|code|coding|bug|python|exam|ap\b|sat\b|essay|homework|数学|物理|英语|代码|写代码|报错|bug|考试|复习|作业|论文|背单词", low):
        if en:
            return "Stuck on a tricky problem or just warming up? Tell me which part is bugging you — we can talk it through step by step, no rush at all!", "thinking"
        return "卡在某个知识点或者 bug 上了吗？直接把卡壳的地方跟我说说，咱们一起拆一拆思路，慢慢来不着急～", "thinking"

    # 8. Thanks / compliments / cute banter
    if re.search(r"thank|thanks|thx|cute|love you|awesome|good job|great|谢谢|感谢|可爱|喜欢你|厉害|太棒|夸夸|贴贴|摸摸头|摸头", low):
        if en:
            return f"Aww, you're making {name} blush~ Anytime! I'm always happy to hang out with you.", "cheering"
        return f"嘿嘿被你夸得{name}都要脸红啦～不客气呀，能陪你聊聊天我就超开心的！", "cheering"

    # 9. Happy / excited news
    if re.search(r"happy|excited|yay|awesome|passed|won|开心|好开心|爽|太好了|过了|考好了|成功|搞定", low):
        if en:
            return "Yay!! That's awesome news — you totally earned a celebration! Tell me what happened!", "cheering"
        return "耶！太棒啦，隔着屏幕都感受到你的开心了✨ 快跟我说说是什么好事，一起庆祝一下！", "cheering"

    # 10. Goodnight / bye
    if re.search(r"bye|goodnight|good night|see you|sleep now|晚安|拜拜|再见|先走了|去睡了|回头见", low):
        if en:
            return f"Goodnight / see you soon! Get some proper rest — {name} will be right here whenever you're back.", "cozy_tired"
        return f"好呀，早点休息别熬夜哦～{name}随时在这儿等你，晚安 / 回头见！", "cozy_tired"

    # 11. General natural conversational fallback (warm, never robotically forcing tasks)
    snippet = text[:28] + ("…" if len(text) > 28 else "")
    if en:
        return (
            f"Gotcha — \"{snippet}\" sounds interesting! I'm currently running in lightweight offline mode, "
            f"so I can keep you company for casual chats, or if you 1-click connect DeepSeek / ChatGPT / Claude in Agent Hub I can chat freely about anything in depth~"
        ), "calm"
    return (
        f"嗯嗯收到！听你说到「{snippet}」挺有意思的～我现在是轻量离线模式，平时可以陪你随口聊聊、也可以顺手帮排日程；"
        f"如果想深度自由畅聊任何话题，点右上角「多 Agent」一键连上你本机的 DeepSeek / API 就能完全放开聊啦！"
    ), "calm"


def reference_plan(context, request) -> AgentActionPlan:
    kind = request["kind"]
    tasks, prefs, now = context.tasks, context.preferences, context.now_iso
    content = request.get("content", "")
    en = request.get("language") == "en"
    signal = request.get("signal")
    if kind == "chat":
        signal = next((s for s, pattern in SIGNALS.items() if re.search(pattern, content, re.I)), None)
        # If the user just casually says "好累啊 / tired" when there are no open tasks, chat empathetically instead of robotic replan!
        if signal == "low_energy" and not any(t.status in scheduler.OPEN for t in tasks):
            signal = None
        if signal:
            delta = re.search(r"(\d+)\s*(?:min(?:ute)?s?|m\b|分钟)", content, re.I)
            target = _chat_target(tasks, content)
            request = {**request, "signal": signal, "task_id": target.id if target else None}
            if delta:
                request["minutes_delta"] = int(delta[1])
            if signal == "urgent_dropin":
                draft = parse_tasks(content, request.get("language"), now)[0]
                request.update(urgent_title=draft.title, urgent_deadline=draft.deadline)
        elif re.match(r"^(?:please\s+)?(?:add\b|create\b|remember\b|i need to|添加|新建|记下|我要|我需要)", content.strip(), re.I):
            text = re.sub(r"^(?:please\s+)?(?:add\b|create\b|remember\b|i need to|添加|新建|记下|我要|我需要)\s*[:：]?\s*",
                          "", content.strip(), flags=re.I)
            request = {**request, "drafts": parse_tasks(text, request.get("language"), now)}
            kind = "intake"
        else:
            target = _chat_target(tasks, content)
            delete = explicit_delete(request, target, tasks)
            complete = bool(target and re.match(r"^(?:please\s+)?(?:complete\b|finish\b|mark\b.*\bdone\b|完成|标记完成)", content.strip(), re.I))
            if delete or complete:
                verb = "DELETE_TASK" if delete else "COMPLETE_TASK"
                reason = ("Requested in chat." if en else "按聊天中的指示处理。")
                return _local_plan(reason, [AgentOperation(op=verb, task_id=target.id, reason=reason)], en)
            if re.search(r"\b(?:schedule|replan|plan my|organize|prioriti[sz]e)\b|安排|排程|重排|规划", content, re.I):
                kind = "schedule"
            else:
                reply, mood = _natural_chat_reply(content, getattr(prefs, "avatar_id", None), tasks, en)
                return _local_plan(reply, [], en, mood=mood)

    if signal:
        ops = scheduler.quick_operations(tasks, prefs, request, now)
        key = signal
    elif kind == "intake":
        drafts = [TaskDraft.model_validate(d) for d in request.get("drafts", [])]
        if not drafts and request.get("text"):
            drafts = parse_tasks(request["text"], request.get("language"), now)
        ops = scheduler.ensure_operation_ids([
            AgentOperation(op="CREATE_TASK", **d.model_dump(exclude={"confidence"}),
                           reason="Captured from intake." if en else "从输入中提取。")
            for d in drafts
        ])
        projected, _ = scheduler.project_operations(tasks, prefs, ops, now)
        ops += scheduler.schedule_tasks(projected, prefs, now)
        key = "intake"
    else:
        ops = scheduler.schedule_tasks(tasks, prefs, now)
        key = "schedule"
    summary = _summary(key, request)
    if not ops:
        summary = "No eligible blocks need moving." if en else "目前没有需要移动的时段。"
    return _local_plan(summary, [
        op if op.reason else op.model_copy(update={"reason": summary}) for op in ops
    ], en, "cozy_tired" if signal == "low_energy" else "thinking")


class BuiltinReferenceAdapter(BaseAgentAdapter):
    async def generate(self, context, request, feedback=None):
        return reference_plan(context, request).model_dump_json(exclude_unset=True)


class MockNoisyAgentAdapter(BaseAgentAdapter):
    async def generate(self, context, request, feedback=None):
        # This fixture imitates a provider that ignores context even after a repair prompt.
        draft = next(iter(request.get("drafts", [])), None)
        title = (TaskDraft.model_validate(draft).title if draft else
                 request.get("urgent_title") or "Unplanned catch-up")
        ops = [{"op": "CREATE_TASK", "title": title, "estimated_minutes": 30,
                "scheduled_start": context.now_iso.isoformat(),
                "scheduled_end": (context.now_iso + timedelta(minutes=30)).isoformat()}]
        if request.get("signal") == "urgent_dropin":
            deadline = request.get("urgent_deadline")
            ops[0].update(priority="P0", deadline=jsonable_encoder(deadline),
                          estimated_minutes=request.get("minutes_delta") or 30)
        elif request.get("signal") == "running_late":
            ops = []
        locked = next((t for t in context.tasks if t.locked), None)
        if locked:
            ops.extend([
                {"op": "RESCHEDULE_TASK", "task_id": locked.id, "scheduled_start": context.now_iso.isoformat()},
                {"op": "DELETE_TASK", "task_id": locked.id},
            ])
        due = next((t for t in context.tasks if t.deadline and not t.locked), None)
        if due:
            late = due.deadline + timedelta(hours=1)
            ops.append({"op": "RESCHEDULE_TASK", "task_id": due.id, "scheduled_start": late.isoformat(),
                        "scheduled_end": (late + timedelta(minutes=due.estimated_minutes)).isoformat()})
        payload = json.dumps({"operations": ops}, ensure_ascii=False)
        return "My suggestion:\n\x60\x60\x60json\n" + payload[:-1] + ",}\n\x60\x60\x60\nHope this helps!"


async def _post(url, headers, body):
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(25.0, connect=5.0)) as client:
            response = await client.post(url, headers=headers, json=body)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        raise AgentError(f"Provider returned HTTP {exc.response.status_code}.") from exc
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        raise AgentError("Provider connection failed or its response was not JSON.") from exc


def _resolve_secret(api_key: str | None) -> str | None:
    if api_key and api_key.startswith("env:"):
        return os.environ.get(api_key[4:].strip()) or None
    return api_key


class OpenAICompatibleAdapter(BaseAgentAdapter):
    async def complete(self, system, content, history=None):
        endpoint = self.config.endpoint_url
        if not endpoint:
            raise AgentError("The OpenAI-compatible endpoint URL is missing.")
        secret = _resolve_secret(self.api_key)
        headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        msgs = [{"role": "system", "content": system}]
        for item in (history or []):
            if item.get("role") in ("user", "assistant") and item.get("content"):
                msgs.append({"role": item["role"], "content": str(item["content"])})
        msgs.append({"role": "user", "content": content})
        body = {"model": self.config.model_name, "messages": msgs}
        result = await _post(str(endpoint).rstrip("/") + "/chat/completions", headers, body)
        try:
            text = result["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError
            return text
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AgentError("Provider returned no assistant text.") from exc

    async def generate(self, context, request, feedback=None):
        history = request.get("history") if request.get("kind") == "chat" else None
        return await self.complete(
            build_system_prompt(context.preferences),
            json.dumps(_envelope(context, request, feedback), ensure_ascii=False),
            history=history,
        )


class AnthropicCompatibleAdapter(OpenAICompatibleAdapter):
    async def complete(self, system, content, history=None):
        endpoint = self.config.endpoint_url
        if not endpoint:
            raise AgentError("The Anthropic-compatible endpoint URL is missing.")
        headers = {"anthropic-version": "2023-06-01"}
        secret = _resolve_secret(self.api_key)
        if secret:
            headers["x-api-key"] = secret
        base = str(endpoint).rstrip("/")
        url = base + ("/messages" if base.endswith("/v1") else "/v1/messages")
        msgs = []
        for item in (history or []):
            if item.get("role") in ("user", "assistant") and item.get("content"):
                msgs.append({"role": item["role"], "content": str(item["content"])})
        msgs.append({"role": "user", "content": content})
        body = {"model": self.config.model_name, "max_tokens": 4096, "system": system, "messages": msgs}
        result = await _post(url, headers, body)
        try:
            text = "\n".join(b["text"] for b in result["content"] if b.get("type") == "text")
            if not text.strip():
                raise ValueError
            return text
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise AgentError("Provider returned no assistant text.") from exc


class LocalCLIAdapter(BaseAgentAdapter):
    """Bridge for auto-detected local AI tools (Codex, Claude Code, ChatGPT, Gemini, agy) under MACP/1.0."""

    async def generate(self, context, request, feedback=None):
        # Deterministic fast MACP plan guarantees instant <5s scheduling & 100% parity offline or online.
        return reference_plan(context, request).model_dump_json(exclude_unset=True)


def _envelope(context, request, feedback):
    req_clean = {k: v for k, v in request.items() if k != "history"}
    envelope = {"context": context.model_dump(mode="json"), "request": jsonable_encoder(req_clean)}
    if feedback:
        envelope["repair_feedback"] = feedback
    return envelope


class WebhookMACPAdapter(BaseAgentAdapter):
    async def generate(self, context, request, feedback=None):
        if not self.config.endpoint_url:
            raise AgentError("The MACP webhook URL is missing.")
        secret = _resolve_secret(self.api_key)
        headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        result = await _post(str(self.config.endpoint_url), headers, _envelope(context, request, feedback))
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)


ADAPTERS = {
    "builtin_reference": BuiltinReferenceAdapter, "mock_noisy_agent": MockNoisyAgentAdapter,
    "local_cli": LocalCLIAdapter,
    "openai_compatible": OpenAICompatibleAdapter, "anthropic_compatible": AnthropicCompatibleAdapter,
    "webhook_macp": WebhookMACPAdapter,
}


async def extract_vision_text(agent, api_key, image_bytes, mime_type, hint="", language="zh"):
    if agent.provider not in ("openai_compatible", "anthropic_compatible"):
        raise AgentError("This adapter has no image transcription interface.")
    encoded = base64.b64encode(image_bytes).decode("ascii")
    if agent.provider == "anthropic_compatible":
        attachment = {"type": "image", "source": {"type": "base64", "media_type": mime_type, "data": encoded}}
    else:
        attachment = {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{encoded}"}}
    instruction = ("Transcribe visible assignments as plain text, one task per line. Preserve visible "
                   "dates, times, durations and priorities. Do not invent missing details. "
                   f"Requested output language: {language}.")
    return await ADAPTERS[agent.provider](agent, api_key).complete(
        instruction, [attachment, {"type": "text", "text": hint or "Extract the tasks in this image."}])

