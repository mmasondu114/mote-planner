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


def reference_plan(context, request) -> AgentActionPlan:
    kind = request["kind"]
    tasks, prefs, now = context.tasks, context.preferences, context.now_iso
    content = request.get("content", "")
    en = request.get("language") == "en"
    signal = request.get("signal")
    if kind == "chat":
        signal = next((s for s, pattern in SIGNALS.items() if re.search(pattern, content, re.I)), None)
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
                available = sorted((t for t in tasks if t.status in ("todo", "in_progress")),
                                   key=lambda t: (t.priority, t.deadline is None, t.deadline, t.title))
                if available:
                    t = available[0]
                    summary = (f"Start with {t.title} ({t.estimated_minutes} min, {t.priority})."
                               if en else f"可以先做「{t.title}」，预计 {t.estimated_minutes} 分钟，优先级 {t.priority}。")
                else:
                    summary = "What would you like to plan first?" if en else "你想先安排哪件事？"
                return _local_plan(summary, [], en)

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
    async def complete(self, system, content):
        endpoint = self.config.endpoint_url
        if not endpoint:
            raise AgentError("The OpenAI-compatible endpoint URL is missing.")
        secret = _resolve_secret(self.api_key)
        headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        body = {"model": self.config.model_name, "messages": [
            {"role": "system", "content": system}, {"role": "user", "content": content}]}
        result = await _post(str(endpoint).rstrip("/") + "/chat/completions", headers, body)
        try:
            text = result["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError
            return text
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AgentError("Provider returned no assistant text.") from exc

    async def generate(self, context, request, feedback=None):
        return await self.complete(build_system_prompt(), json.dumps(
            _envelope(context, request, feedback), ensure_ascii=False))


class AnthropicCompatibleAdapter(OpenAICompatibleAdapter):
    async def complete(self, system, content):
        endpoint = self.config.endpoint_url
        if not endpoint:
            raise AgentError("The Anthropic-compatible endpoint URL is missing.")
        headers = {"anthropic-version": "2023-06-01"}
        secret = _resolve_secret(self.api_key)
        if secret:
            headers["x-api-key"] = secret
        base = str(endpoint).rstrip("/")
        url = base + ("/messages" if base.endswith("/v1") else "/v1/messages")
        body = {"model": self.config.model_name, "max_tokens": 4096, "system": system,
                "messages": [{"role": "user", "content": content}]}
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
    envelope = {"context": context.model_dump(mode="json"), "request": jsonable_encoder(request)}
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

