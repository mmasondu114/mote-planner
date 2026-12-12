"""Provider transports and the two local MACP planners."""

import asyncio
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from abc import ABC, abstractmethod
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.encoders import jsonable_encoder

from .. import scheduler
from ..intake import parse_tasks
from ..schemas import AgentOperation, ConnectionCheck, TaskDraft, UserPreferences
from .protocol import AgentActionPlan, build_context_snapshot, build_system_prompt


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


def _natural_chat_reply(content: str, avatar_id: str | None, tasks, en: bool) -> tuple[str, str]:
    """Natural, grounded conversational fallback using '我'/'I' — zero 'XX娘' self-reference, zero AI-slop."""
    text = (content or "").strip()
    low = text.lower()
    open_tasks = sorted(
        (t for t in tasks if t.status in ("todo", "in_progress")),
        key=lambda t: (t.priority, t.deadline is None, t.deadline, t.title),
    )

    # 1. Explicit question about tasks / what to do next
    if re.search(r"what(?:'s| is)? next|my tasks|what should i do|下一步|做什么|还有什么任务|今天有什么|任务列表|待办", low):
        if open_tasks:
            t = open_tasks[0]
            if en:
                return f"Next up is '{t.title}' ({t.estimated_minutes} min, {t.priority}). Want to start now or adjust the order?", "calm"
            return f"排在前面的是「{t.title}」（约 {t.estimated_minutes} 分钟，{t.priority}）。现在开始还是调整一下顺序？", "calm"
        if en:
            return "Nothing on your list right now. Take a breather, or let me know if something comes up.", "calm"
        return "目前清单是空的。可以先歇会儿，有安排再直接说。", "calm"

    # 2. Greetings
    if re.search(r"^(?:hi|hello|hey|yo|good morning|good afternoon|good evening|morning|你好|您好|嗨|哈喽|哈啰|在吗|在不在|早安|早上好|中午好|下午好|晚上好|hello呀|你好呀)\b", low):
        if en:
            return "Hey, I'm here. How's your day going?", "calm"
        return "在的。今天状态怎么样？", "calm"

    # 3. Identity / who are you
    if re.search(r"who are you|what(?:'s| is) your name|introduce yourself|你是谁|你叫什么|介绍一下|你能干嘛|你会什么", low):
        if en:
            return "I'm your desktop assistant here—normal chat works anytime, and I can also help organize tasks or shift deadlines when needed. You can switch to your own local subscription or API in Agent Hub.", "calm"
        return "我平时可以陪你正常聊天，有需要时顺手帮你理一下任务和截止时间。在右上角「多 Agent」里接上你自己的本机订阅或 API，就可以直接用对应的模型来聊。", "calm"

    # 4. Tired / sleepy / low mood / venting / stressed
    if re.search(r"tired|sleepy|exhausted|burnout|stress|anxious|sad|upset|overwhelmed|好累|累死了|好困|困死了|好烦|烦死了|难过|郁闷|焦虑|崩溃|压力大|不想学|不想动|考砸|摆烂", low):
        if en:
            return "Sounds like a heavy day. Want to take a short break first, or just talk it out?", "cozy_tired"
        return "听起来挺耗神的。要不先歇一会儿，或者想吐槽什么直接说就行。", "cozy_tired"

    # 5. Food / drinks / weather / daily life
    if re.search(r"eat|food|lunch|dinner|breakfast|coffee|tea|drink|hungry|weather|吃什么|午饭|晚饭|早饭|饿了|奶茶|咖啡|喝什么|宵夜|天气", low):
        if en:
            return "Noodles, a rice bowl, or something light if you're not super hungry. What are you leaning toward?", "calm"
        return "面条、盖浇饭，或者随便点个清淡点的简餐都行。你今天偏想吃热的还是随便垫一口？", "calm"

    # 6. Jokes / bored / fun
    if re.search(r"joke|bored|funny|laugh|story|笑话|无聊|好无聊|摸鱼|讲个|逗我|玩什么", low):
        if en:
            return "Why did the programmer quit? Didn't get arrays. Anything specific you want to talk about?", "calm"
        return "程序员老把万圣节和圣诞节搞混，因为 Oct 31 == Dec 25。无聊的话想聊点什么？", "calm"

    # 7. Study / coding / homework / exams chat
    if re.search(r"math|physics|english|code|coding|bug|python|exam|ap\b|sat\b|essay|homework|数学|物理|英语|代码|写代码|报错|bug|考试|复习|作业|论文|背单词", low):
        if en:
            return "Which part are you stuck on? Share the detail and we can walk through it.", "thinking"
        return "卡在哪一步了？直接把题目或者报错贴出来看看。", "thinking"

    # 8. Thanks / compliments
    if re.search(r"thank|thanks|thx|cute|love you|awesome|good job|great|谢谢|感谢|可爱|喜欢你|厉害|太棒|夸夸|贴贴|摸摸头|摸头", low):
        if en:
            return "No problem. Let me know anytime if you need a hand.", "calm"
        return "不客气，有事随时叫我。", "calm"

    # 9. Happy / good news
    if re.search(r"happy|excited|yay|passed|won|开心|好开心|爽|太好了|过了|考好了|成功|搞定", low):
        if en:
            return "Nice, good to hear. What went well?", "cheering"
        return "挺好的，具体成了什么事？", "cheering"

    # 10. Goodnight / bye
    if re.search(r"bye|goodnight|good night|see you|sleep now|晚安|拜拜|再见|先走了|去睡了|回头见", low):
        if en:
            return "See you later. Get some rest.", "cozy_tired"
        return "好，早点休息。回头见。", "cozy_tired"

    # 11. General natural fallback (offline built-in only)
    if en:
        return "I'm currently on the offline fallback, so my freeform replies are brief. Connect your local Codex / agy / Claude / DeepSeek in Agent Hub to chat directly with your own subscription model.", "calm"
    return "我现在走的是离线内置模式，复杂问题答得比较简略。去右上角「多 Agent」接上你本机的 Codex / agy 订阅或 API，就能直接用你自己的套餐模型正常聊。", "calm"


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
        ops = scheduler.schedule_drafts(ops, tasks, prefs, now)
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


_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_PLACEHOLDER_MODELS = {"", "default", "auto", "codex-local", "chatgpt-local", "claude-local", "claude-code-cli", "gemini-local"}


def _parse_local_cli_endpoint(endpoint_url: str | None) -> tuple[str, str | None]:
    """Parse ``local://<kind>?path=<exe>`` into (kind, executable_path_or_None)."""
    if not endpoint_url:
        return "", None
    parsed = urlparse(str(endpoint_url))
    kind = (parsed.netloc or parsed.path or "").strip("/").lower()
    qs = parse_qs(parsed.query)
    raw_path = (qs.get("path") or [""])[0].strip()
    if raw_path and Path(raw_path).is_file():
        return kind, raw_path
    # Fallback lookup in PATH only when path wasn't explicitly omitted for synthetic/benchmark URLs
    if not qs:
        return kind, None
    candidates = {
        "codex": ("codex.cmd", "codex.exe", "codex"),
        "agy": ("agy.exe", "agy"),
        "agy-claude": ("agy.exe", "agy"),
        "claude": ("claude.cmd", "claude.exe", "claude"),
        "gemini": ("gemini.cmd", "gemini.exe", "gemini"),
    }.get(kind, ())
    for c in candidates:
        hit = shutil.which(c)
        if hit:
            return kind, hit
    return kind, None


def _build_local_cli_chat_prompt(context, request) -> str:
    """Build a concise, zero-AI-slop prompt for a user's local subscription CLI."""
    en = request.get("language") == "en"
    lines = [
        "你是一个日常桌面助手，平时和用户自然聊天，顺手可以帮忙理一下日程。",
        "说话规则：1) 自称只用「我」，绝不自称「XX娘」「小女仆」「前辈」「本小姐」；"
        "2) 像正常朋友一样简洁自然，用正常标点，不要过度使用波浪号、感叹号、emoji 或夸张客套；"
        "3) 普通聊天直接正常回答，不要硬往日程上扯。",
    ] if not en else [
        "You are a calm, helpful desktop assistant. Refer to yourself simply as 'I' (never anime roleplay titles).",
        "Be concise, grounded, and natural—no forced hype or emoji spam. Answer casual chat directly.",
    ]
    open_tasks = [t for t in context.tasks if t.status in ("todo", "in_progress")]
    if open_tasks:
        brief = "; ".join(f"{t.title} ({t.priority}, {t.estimated_minutes}m)" for t in open_tasks[:6])
        lines.append(f"[当前待办参考，用户没问就不必主动提]: {brief}")
    history = request.get("history") or []
    if history:
        lines.append("[最近对话]")
        for item in history[-6:]:
            role = "用户" if item.get("role") == "user" else "我"
            lines.append(f"{role}: {str(item.get('content') or '')[:400]}")
    lines.append(f"用户: {request.get('content', '')}")
    lines.append("请直接给出自然回复（纯文本即可，不要输出代码块或元数据）：" if not en else "Reply naturally in plain text:")
    return "\n".join(lines)


def _run_local_cli_sync(kind: str, exe_path: str, model_name: str, prompt: str, timeout_s: float = 55.0) -> str:
    """Invoke the user's installed subscription CLI safely on Windows without flashing a console."""
    model = str(model_name or "").strip()
    use_model = model if model.lower() not in _PLACEHOLDER_MODELS else ""
    work_dir = tempfile.gettempdir()
    low_exe = exe_path.lower()

    if kind == "codex" or "codex" in Path(exe_path).stem.lower():
        out_fd, out_file = tempfile.mkstemp(prefix="mote_codex_", suffix=".txt")
        os.close(out_fd)
        try:
            # Prefer codex.cmd on Windows so we don't invoke PowerShell wrapper overhead
            actual_exe = exe_path
            if low_exe.endswith(".ps1"):
                cmd_sib = Path(exe_path).with_suffix(".cmd")
                if cmd_sib.is_file():
                    actual_exe = str(cmd_sib)
            base_cmd = ["cmd.exe", "/c", actual_exe] if actual_exe.lower().endswith(".cmd") else [actual_exe]
            args = base_cmd + ["exec", "--skip-git-repo-check", "--sandbox", "read-only", "-o", out_file]
            if use_model:
                args += ["--model", use_model]
            args.append("-")
            proc = subprocess.run(
                args,
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=work_dir,
                timeout=timeout_s,
                creationflags=_CREATE_NO_WINDOW,
            )
            reply = Path(out_file).read_text(encoding="utf-8", errors="replace").strip() if Path(out_file).is_file() else ""
            if proc.returncode == 0 and reply:
                return reply
            err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip().splitlines()[-1:]
            raise AgentError(f"Codex CLI error: {' '.join(err)[:180]}")
        finally:
            try:
                os.remove(out_file)
            except OSError:
                pass

    if kind in ("agy", "agy-claude") or "agy" in Path(exe_path).stem.lower():
        args = [exe_path, "-p", prompt, "--output-format", "text", "--disable-slash-commands", "--print-timeout", f"{int(timeout_s)}s"]
        if use_model:
            args += ["--model", use_model]
        proc = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=work_dir,
            timeout=timeout_s + 5,
            creationflags=_CREATE_NO_WINDOW,
        )
        reply = (proc.stdout or "").strip()
        if proc.returncode == 0 and reply:
            return reply
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip().splitlines()[-1:]
        raise AgentError(f"agy CLI error: {' '.join(err)[:180]}")

    if kind == "claude":
        base_cmd = ["cmd.exe", "/c", exe_path] if low_exe.endswith(".cmd") else [exe_path]
        args = base_cmd + ["-p", prompt, "--output-format", "text"]
        if use_model:
            args += ["--model", use_model]
        proc = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=work_dir,
            timeout=timeout_s,
            creationflags=_CREATE_NO_WINDOW,
        )
        reply = (proc.stdout or "").strip()
        if proc.returncode == 0 and reply:
            return reply
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip().splitlines()[-1:]
        raise AgentError(f"Claude CLI error: {' '.join(err)[:180]}")

    if kind == "gemini":
        base_cmd = ["cmd.exe", "/c", exe_path] if low_exe.endswith(".cmd") else [exe_path]
        args = base_cmd + ["-p", prompt]
        if use_model:
            args += ["-m", use_model]
        proc = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=work_dir,
            timeout=timeout_s,
            creationflags=_CREATE_NO_WINDOW,
        )
        reply = (proc.stdout or "").strip()
        if proc.returncode == 0 and reply:
            return reply
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip().splitlines()[-1:]
        raise AgentError(f"Gemini CLI error: {' '.join(err)[:180]}")

    raise AgentError(f"Unsupported local CLI kind: {kind}")


class LocalCLIAdapter(BaseAgentAdapter):
    """Bridge for auto-detected local AI subscriptions (Codex, agy, Claude Code, Gemini CLI) under MACP/1.0."""

    async def generate(self, context, request, feedback=None):
        kind, exe_path = _parse_local_cli_endpoint(self.config.endpoint_url)
        ref = reference_plan(context, request)

        # For real casual chat when a local subscription CLI binary is installed, actually call the user's subscription!
        if (
            request.get("kind") == "chat"
            and not ref.operations
            and exe_path
            and os.environ.get("MOTE_DISABLE_LOCAL_CLI") != "1"
        ):
            prompt = _build_local_cli_chat_prompt(context, request)
            try:
                reply = await asyncio.to_thread(
                    _run_local_cli_sync, kind, exe_path, self.config.model_name or "", prompt
                )
                if reply and reply.strip():
                    return reply.strip()
            except Exception as exc:
                en = request.get("language") == "en"
                msg = (
                    f"Local {kind or 'CLI'} call failed ({exc}). Check your login or pick another model."
                    if en
                    else f"本机 {kind or 'CLI'} 调用未成功（{exc}）。可以检查终端登录状态，或在上方换一个模型。"
                )
                return msg

        # Schedule mutations, quick signals, intakes & benchmarks use deterministic MACP solver for <5s reliability.
        return ref.model_dump_json(exclude_unset=True)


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


async def check_connection(agent, api_key):
    """Probe the configured provider directly so a planner fallback cannot mask a failure."""
    prompt = "Please reply OK."
    adapter = ADAPTERS[agent.provider](agent, api_key)
    try:
        if agent.provider == "local_cli":
            from .discovery import discover_local_agents

            tools = await asyncio.to_thread(discover_local_agents)
            installed = next((tool for tool in tools if tool["provider"] == "local_cli" and tool["can_connect"]
                              and tool["endpoint_url"] == agent.endpoint_url), None)
            if not installed or os.environ.get("MOTE_DISABLE_LOCAL_CLI") == "1":
                return ConnectionCheck(status="unavailable")
            kind, path = _parse_local_cli_endpoint(installed["endpoint_url"])
            if not path:
                return ConnectionCheck(status="unavailable")
            await asyncio.to_thread(_run_local_cli_sync, kind, path, agent.model_name, prompt)
        elif agent.provider == "webhook_macp":
            request = {"kind": "chat", "content": prompt, "language": "en"}
            context = build_context_snapshot([], UserPreferences(), request=request)
            raw = await adapter.generate(context, request)
            AgentActionPlan.model_validate_json(raw)
        elif agent.provider in {"openai_compatible", "anthropic_compatible"}:
            await adapter.complete("Reply briefly.", prompt)
        else:
            raise ValueError("Only external connections can be tested.")
    except (AgentError, OSError, subprocess.SubprocessError, ValueError) as exc:
        cause = exc.__cause__
        status = "failed"
        if isinstance(cause, httpx.HTTPStatusError):
            if cause.response.status_code in (401, 403):
                status = "auth"
            elif cause.response.status_code in (400, 404, 422) and "model" in cause.response.text.lower():
                status = "model"
        elif agent.provider == "local_cli":
            detail = str(exc).lower()
            if any(word in detail for word in ("login", "log in", "sign in", "unauthorized", "authentication", "401")):
                status = "auth"
            elif "model" in detail:
                status = "model"
        return ConnectionCheck(status=status)
    return ConnectionCheck(status="ok")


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

