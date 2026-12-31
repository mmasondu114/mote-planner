import asyncio
import json

import httpx
import pytest

from backend.app.agent_framework import adapters
from backend.app.agent_framework.benchmark import BASE_TIME, _fixture, run_benchmark
from backend.app.agent_framework.enforcer import plan
from backend.app.agent_framework.protocol import AgentActionPlan, get_protocol_spec
from backend.app.schemas import AgentConfig, UserPreferences


def agent(provider, strict=True):
    return AgentConfig(id="test", name="Test adapter", provider=provider, strict_constraints=strict,
                       endpoint_url="https://provider.invalid", model_name="demo")


def capture_http(monkeypatch, handler):
    real_client = httpx.AsyncClient
    monkeypatch.setattr(adapters.httpx, "AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))


@pytest.mark.parametrize("code,body,status", [
    (200, {"choices": [{"message": {"content": "OK"}}]}, "ok"),
    (401, {"error": "expired"}, "auth"),
    (404, {"error": {"code": "model_not_found"}}, "model"),
    (404, {"error": "route missing"}, "failed"),
    (200, {}, "failed"),
])
def test_direct_connection_check_without_planner_fallback(monkeypatch, code, body, status):
    calls = []
    def handle(req):
        calls.append(json.loads(req.content))
        return httpx.Response(code, json=body)
    capture_http(monkeypatch, handle)
    result = asyncio.run(adapters.check_connection(agent("openai_compatible"), "test-key"))
    assert result.status == status and len(calls) == 1
    assert calls[0]["messages"][-1]["content"] == "Please reply OK."


@pytest.mark.parametrize("provider,path", [
    ("openai_compatible", "/chat/completions"),
    ("anthropic_compatible", "/v1/messages"),
    ("webhook_macp", "/"),
])
def test_external_transport_and_schema(monkeypatch, provider, path):
    def handle(req):
        assert req.url.path == path and req.method == "POST"
        body = json.loads(req.content)
        reply = {"assistant_message": "Ready.", "pet_mood": "calm", "pet_whisper": "Ready.", "operations": []}
        if provider == "anthropic_compatible":
            assert req.headers["x-api-key"] == "private" and "anthropic-version" in req.headers
            assert '"action_schema"' in body["system"]
            envelope = json.loads(body["messages"][0]["content"])
            response = {"content": [{"type": "text", "text": json.dumps(reply)}]}
        else:
            assert req.headers["Authorization"] == "Bearer private"
            if provider == "openai_compatible":
                assert "MACP/1.0" in body["messages"][0]["content"]
                envelope = json.loads(body["messages"][1]["content"])
                response = {"choices": [{"message": {"content": json.dumps(reply)}}]}
            else:
                envelope, response = body, reply
        assert envelope["context"]["protocol_version"] == "MACP/1.0"
        assert envelope["context"]["now_iso"] == BASE_TIME.isoformat()
        assert envelope["context"]["timezone"]
        assert envelope["context"]["intent"] == {"kind": "chat", "content": "Hello"}
        assert envelope["request"]["content"] == "Hello"
        assert "private" not in req.content.decode()
        return httpx.Response(200, json=response)
    capture_http(monkeypatch, handle)
    summary, ops, report = asyncio.run(plan(agent(provider), "private", [], UserPreferences(),
                                             {"kind": "chat", "content": "Hello"}, now=BASE_TIME))
    assert summary == "Ready." and not ops and report.raw_valid_json and report.score == 100
    assert not report.fallback_used and not report.repair_attempts


@pytest.mark.parametrize("provider", ["openai_compatible", "anthropic_compatible"])
def test_vision_wire_format(monkeypatch, provider):
    def handle(req):
        body = json.loads(req.content)
        image = body["messages"][-1]["content"][0]
        if provider == "openai_compatible":
            assert image["image_url"]["url"] == "data:image/png;base64,YWJj"
            return httpx.Response(200, json={"choices": [{"message": {"content": "Read chapter 1"}}]})
        assert image["source"] == {"type": "base64", "media_type": "image/png", "data": "YWJj"}
        return httpx.Response(200, json={"content": [{"type": "text", "text": "Read chapter 1"}]})
    capture_http(monkeypatch, handle)
    assert asyncio.run(adapters.extract_vision_text(agent(provider), "key", b"abc", "image/png")) == "Read chapter 1"


def test_retry_then_deterministic_fallback(monkeypatch):
    attempts = []
    def handle(req):
        attempts.append(json.loads(req.content))
        if len(attempts) == 1:
            return httpx.Response(503, json={"error": "failure"})
        return httpx.Response(200, json={"summary": "Invalid empty plan", "operations": []})
    capture_http(monkeypatch, handle)
    tasks, prefs, request = _fixture("C3_LOW_ENERGY_PIVOT")
    _, ops, report = asyncio.run(plan(agent("webhook_macp"), None, tasks, prefs, request, now=BASE_TIME))
    assert len(attempts) == 2 and "repair_feedback" in attempts[1]
    assert report.repair_attempts == 1 and report.fallback_used and not report.raw_valid_json
    assert "PROVIDER_ERROR" in {v.rule_id for v in report.violations}
    assert any(op.energy_mode == "low_energy" for op in ops)


def test_correction_is_used_without_fallback(monkeypatch):
    attempts = []
    def handle(req):
        attempts.append(json.loads(req.content))
        reply = "Here: {'summary':'a reply','operations':[],}" if len(attempts) == 1 else {
            "assistant_message": "Corrected.", "pet_mood": "calm", "pet_whisper": "Ready.", "operations": []}
        return httpx.Response(200, json=reply)
    capture_http(monkeypatch, handle)
    summary, _, report = asyncio.run(plan(agent("webhook_macp"), None, [], UserPreferences(),
                                          {"kind": "chat", "content": "hello"}, now=BASE_TIME))
    assert len(attempts) == 2 and report.repair_attempts == 1 and not report.fallback_used
    assert not report.raw_valid_json and report.violations[0].rule_id == "SCHEMA_REPAIR"
    assert summary == "Corrected."


def test_benchmark_scores_actual_case_results_for_both_providers():
    for provider in ("builtin_reference", "mock_noisy_agent"):
        result = asyncio.run(run_benchmark(agent(provider)))
        assert all(c.passed and c.constrained_score == 100 for c in result.cases)
        assert result.raw_average_score == sum(c.raw_score for c in result.cases) / 5
        if provider == "mock_noisy_agent":
            assert 25 <= result.raw_average_score <= 45
            assert result.parity_delta == result.constrained_average_score - result.raw_average_score
        else:
            assert result.raw_average_score == 100


def test_protocol_exposes_strict_schema():
    spec = get_protocol_spec()
    assert len(spec["layers"]) == 5
    assert spec["action_schema"]["additionalProperties"] is False
    assert set(spec["action_schema"]["required"]) == {"assistant_message", "pet_mood", "pet_whisper", "operations"}
    assert len(spec["action_schema"]["$defs"]["AgentOperation"]["allOf"]) >= 8
    with pytest.raises(ValueError, match="needs a task_id"):
        AgentActionPlan(assistant_message="Delete", pet_mood="alert", pet_whisper="Check the task",
                       operations=[{"op": "DELETE_TASK", "reason": "explicit"}])


def test_agent_cannot_turn_a_requested_event_into_a_different_fixed_slot(monkeypatch):
    from datetime import timedelta

    from backend.app.scheduler import project_operations

    requested = (BASE_TIME + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    payload = {"assistant_message": "Scheduled.", "pet_mood": "calm", "pet_whisper": "Done.",
               "operations": [{"op": "CREATE_TASK", "task_id": "event", "title": "开会",
                               "priority": "P2", "estimated_minutes": 60, "energy_required": "medium",
                               "fixed_start": (requested + timedelta(hours=3)).isoformat(), "reason": "Meeting"}]}
    capture_http(monkeypatch, lambda _: httpx.Response(200, json=payload))
    request = {"kind": "intake", "text": "明天上午9点到10点开会"}
    prefs = UserPreferences()
    _, ops, report = asyncio.run(plan(agent("webhook_macp"), None, [], prefs, request, now=BASE_TIME))
    tasks, _ = project_operations([], prefs, ops, BASE_TIME)
    assert report.fallback_used and len(tasks) == 1
    assert tasks[0].locked and tasks[0].scheduled_start == requested


def test_urgent_request_keeps_its_deadline_and_open_tasks(monkeypatch):
    from backend.app.scheduler import project_operations

    tasks, prefs, request = _fixture("C2_URGENT_DROPIN")
    payload = {"assistant_message": "Make room.", "pet_mood": "thinking", "pet_whisper": "Let's plan.",
               "operations": [
                   {"op": "COMPLETE_TASK", "task_id": "lab", "reason": "Release the slot."},
                   {"op": "CREATE_TASK", "task_id": "new", "title": request["urgent_title"], "priority": "P0",
                    "estimated_minutes": request["minutes_delta"], "reason": "Add the urgent work."}]}
    capture_http(monkeypatch, lambda _: httpx.Response(200, json=payload))
    _, ops, report = asyncio.run(plan(agent("webhook_macp"), None, tasks, prefs, request, now=BASE_TIME))
    after = {t.id: t for t in project_operations(tasks, prefs, ops, BASE_TIME)[0]}
    assert after["lab"].status == "todo"
    assert after["new"].scheduled_end <= after["new"].deadline == request["urgent_deadline"]
    assert {"DDL_PRESERVATION", "NON_DESTRUCTIVE_GUARD", "CAPACITY_GUARD"} <= {v.rule_id for v in report.violations}


@pytest.mark.parametrize("provider", ["openai_compatible", "anthropic_compatible"])
def test_casual_chat_accepts_natural_plain_text_and_history(monkeypatch, provider):
    captured = {}

    def handle(req):
        body = json.loads(req.content)
        captured["body"] = body
        prose = "中午不如来碗热腾腾的番茄牛腩面，顺便配杯冰柠檬茶～"
        if provider == "anthropic_compatible":
            return httpx.Response(200, json={"content": [{"type": "text", "text": prose}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": prose}}]})

    capture_http(monkeypatch, handle)
    history = [
        {"role": "user", "content": "你好呀"},
        {"role": "assistant", "content": "嗨呀～今天过得怎么样？"},
    ]
    summary, ops, report = asyncio.run(
        plan(
            agent(provider, strict=True),
            "private",
            [],
            UserPreferences(avatar_id="ai_deepseek"),
            {"kind": "chat", "content": "中午吃什么好呢", "language": "zh", "history": history},
            now=BASE_TIME,
        )
    )
    assert summary == "中午不如来碗热腾腾的番茄牛腩面，顺便配杯冰柠檬茶～"
    assert ops == [] and report.score == 100 and not report.violations and not report.fallback_used
    assert report.repair_attempts == 0
    # Verify multi-turn history was forwarded in messages without leaking into intent
    msgs = captured["body"]["messages"]
    assert any(m["content"] == "你好呀" for m in msgs)
    last_env = json.loads(msgs[-1]["content"])
    assert "history" not in last_env["request"] and "history" not in last_env["context"]["intent"]


def test_builtin_casual_chat_replies_naturally_without_forcing_schedule():
    from backend.app.pet_engine import _PERSONA_WHISPERS, persona_whisper
    from backend.app.agent_framework.protocol import build_system_prompt

    prefs = UserPreferences(avatar_id="ai_gemini")
    for text in ("你好呀", "中午吃什么好呢", "今天好累啊", "谢谢你", "你是谁"):
        summary, ops, report = asyncio.run(
            plan(agent("builtin_reference"), None, [], prefs, {"kind": "chat", "content": text, "language": "zh"}, now=BASE_TIME)
        )
        assert ops == [] and report.score == 100
        assert "你想先安排哪件事" not in summary
        assert "目前没有需要移动的时段" not in summary
        assert "娘" not in summary

    # Ensure zero 'XX娘' self-reference in all persona whispers and system prompts
    for aid in _PERSONA_WHISPERS:
        for key in ("thinking", "calm", "focused", "cheering", "cozy_tired", "alert", "pat", "completed"):
            zh, _en = persona_whisper(aid, key)
            assert "娘" not in zh and "本小姐" not in zh and "喵呜" not in zh
    prompt = build_system_prompt(UserPreferences(avatar_id="ai_deepseek"))
    assert "NEVER call yourself" in prompt


def test_local_cli_adapter_uses_selected_subscription_model(monkeypatch, tmp_path):
    import queue
    fake_agy = tmp_path / "agy.exe"
    fake_agy.write_text("stub", encoding="utf-8")
    spawned = []

    class _FakeStdin:
        def __init__(self, out_q):
            self._q = out_q
            self.closed = False
        def write(self, data):
            msg = json.loads(data)
            self._q.put(json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "今天天气挺舒服，出去走走不错。"}}) + "\n")
            return len(data)
        def flush(self): pass
        def close(self):
            if not self.closed:
                self.closed = True
                self._q.put(None)

    class _FakeStdout:
        def __init__(self, out_q):
            self._q = out_q
        def __iter__(self):
            while True:
                item = self._q.get()
                if item is None:
                    return
                yield item

    class _FakeProc:
        def __init__(self, cmd):
            self.cmd = list(cmd)
            self._rc = None
            q = queue.Queue()
            q.put(json.dumps({"event": "init"}) + "\n")
            self.stdin = _FakeStdin(q)
            self.stdout = _FakeStdout(q)
        def poll(self): return self._rc
        def terminate(self):
            self._rc = 0
            self.stdin.close()
        def kill(self): self.terminate()
        def wait(self, timeout=None): return 0

    def fake_popen(cmd, **kwargs):
        proc = _FakeProc(cmd)
        spawned.append(proc)
        return proc

    adapters.reset_agy_session()
    monkeypatch.delenv("MOTE_DISABLE_LOCAL_CLI", raising=False)
    monkeypatch.setattr(adapters.subprocess, "Popen", fake_popen)
    try:
        cfg = AgentConfig(
            id="agent_local_gemini",
            name="Gemini (本地订阅)",
            provider="local_cli",
            endpoint_url=f"local://agy?path={fake_agy}",
            model_name="gemini-4-neon-high",
            strict_constraints=True,
        )
        for _ in range(2):
            summary, ops, report = asyncio.run(
                plan(cfg, None, [], UserPreferences(avatar_id="ai_gemini"), {"kind": "chat", "content": "今天天气怎么样", "language": "zh"}, now=BASE_TIME)
            )
            assert summary == "今天天气挺舒服，出去走走不错。"
            assert ops == [] and report.score == 100 and not report.violations
        # Both turns reuse the single warm stream-json process.
        assert len(spawned) == 1
        assert "--model" in spawned[0].cmd and "gemini-4-neon-high" in spawned[0].cmd
        # Switching model spawns a fresh process and terminates the old one.
        cfg2 = cfg.model_copy(update={"model_name": "gemini-4-hydrogen-low"})
        asyncio.run(plan(cfg2, None, [], UserPreferences(avatar_id="ai_gemini"), {"kind": "chat", "content": "hi", "language": "zh"}, now=BASE_TIME))
        assert len(spawned) == 2 and spawned[0].poll() == 0
    finally:
        adapters.reset_agy_session()


def test_anthropic_roles_and_enforcer_edge_cases(monkeypatch):
    from datetime import timedelta
    from backend.app.schemas import Task

    captured = {}
    responder = [None]
    capture_http(monkeypatch, lambda req: responder[0](req))

    def handle(req):
        body = json.loads(req.content)
        captured["roles"] = [m["role"] for m in body["messages"]]
        return httpx.Response(200, json={"content": [{"type": "text", "text": 'A dict is `{"a": 1}`.'}]})

    responder[0] = handle
    history = [
        {"role": "assistant", "content": "welcome"},
        {"role": "user", "content": "u1"},
        {"role": "user", "content": "u2"},
    ]
    summary, ops, report = asyncio.run(plan(
        agent("anthropic_compatible"), "k", [], UserPreferences(),
        {"kind": "chat", "content": "Python 字典怎么写？", "history": history}, now=BASE_TIME,
    ))
    assert captured["roles"] == ["user"] and summary == 'A dict is `{"a": 1}`.' and ops == []

    # Chat fixed_start allows the model to choose a meeting duration without matching intake's default.
    tomorrow_3pm = (BASE_TIME + timedelta(days=1)).replace(hour=15, minute=0).isoformat()
    meet = json.dumps({"assistant_message": "好", "pet_mood": "calm", "pet_whisper": "好", "operations": [
        {"op": "CREATE_TASK", "title": "开会", "fixed_start": tomorrow_3pm, "estimated_minutes": 60, "reason": "r"}]})
    responder[0] = lambda _: httpx.Response(200, json={"choices": [{"message": {"content": meet}}]})
    _, ops, _ = asyncio.run(plan(agent("openai_compatible"), "k", [], UserPreferences(),
                                 {"kind": "chat", "content": "明天下午3点开会"}, now=BASE_TIME))
    assert len(ops) == 1 and ops[0].estimated_minutes == 60

    # Clean retry preserves assistant_message even though attempt 0 recorded a violation.
    r1 = json.dumps({"assistant_message": "bad", "pet_mood": "calm", "pet_whisper": "ok", "operations": []})
    slot = BASE_TIME.replace(hour=18, minute=0)
    r2 = json.dumps({"assistant_message": "已为你安排好阅读！", "pet_mood": "calm", "pet_whisper": "好", "operations": [
        {"op": "CREATE_TASK", "title": "Read", "estimated_minutes": 30, "reason": "r",
         "scheduled_start": slot.isoformat(), "scheduled_end": (slot + timedelta(minutes=30)).isoformat()}]})
    replies = iter([r1, r2])
    responder[0] = lambda _: httpx.Response(200, json={"choices": [{"message": {"content": next(replies)}}]})
    summary, ops, report = asyncio.run(plan(agent("openai_compatible"), "k", [], UserPreferences(),
                                            {"kind": "chat", "content": "添加阅读30分钟"}, now=BASE_TIME))
    assert summary == "已为你安排好阅读！" and report.repair_attempts == 1 and report.violations

    # Cosmetic schema repair (e.g. missing pet_whisper/pet_mood, extra key, markdown fence) skips redundant retry.
    calls_n = 0
    fenced = '```json\n' + json.dumps({"assistant_message": "一次搞定！", "operations": [
        {"op": "CREATE_TASK", "title": "Read", "estimated_minutes": 30, "reason": "r", "locked": False,
         "scheduled_start": slot.isoformat(), "scheduled_end": (slot + timedelta(minutes=30)).isoformat()}]}) + '\n```'
    def once(_):
        nonlocal calls_n
        calls_n += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": fenced}}]})
    responder[0] = once
    summary, ops, report = asyncio.run(plan(agent("openai_compatible"), "k", [], UserPreferences(),
                                            {"kind": "chat", "content": "添加阅读30分钟"}, now=BASE_TIME))
    assert calls_n == 1 and report.repair_attempts == 0 and summary == "一次搞定！" and len(ops) == 1

    # Benchmark scores unusable C5 response as 0 instead of raising AgentError.
    responder[0] = lambda _: httpx.Response(200, json={"choices": [{"message": {"content": '{"bad": 1}'}}]})
    bench = asyncio.run(run_benchmark(agent("openai_compatible"), "k"))
    c5 = next(c for c in bench.cases if c.case_id == "C5_OVERCAPACITY_CONFLICT")
    assert not c5.passed and c5.raw_score == 0 and c5.constrained_score == 0

    # Enforcer push_tomorrow repair matches scheduler.quick_operations (already tomorrow -> day after, keeps other task).
    tom = (BASE_TIME + timedelta(days=1)).replace(hour=18, minute=0)
    t_move = Task(id="m", title="Move", estimated_minutes=30, scheduled_start=tom, scheduled_end=tom + timedelta(minutes=30), created_at=BASE_TIME, updated_at=BASE_TIME)
    t_stay = Task(id="s", title="Stay", estimated_minutes=30, scheduled_start=slot, scheduled_end=slot + timedelta(minutes=30), created_at=BASE_TIME, updated_at=BASE_TIME)
    bad_push = json.dumps({"assistant_message": "ok", "pet_mood": "calm", "pet_whisper": "ok", "operations": [
        {"op": "RESCHEDULE_TASK", "task_id": "m", "scheduled_start": slot.isoformat(), "reason": "r"}]})
    responder[0] = lambda _: httpx.Response(200, json={"choices": [{"message": {"content": bad_push}}]})
    _, ops, _ = asyncio.run(plan(agent("openai_compatible"), "k", [t_move, t_stay], UserPreferences(),
                                 {"kind": "quick", "signal": "push_tomorrow", "task_id": "m"}, now=BASE_TIME))
    assert len(ops) == 1 and ops[0].task_id == "m" and ops[0].scheduled_start.date() == (BASE_TIME + timedelta(days=2)).date()

    # Global push_tomorrow (task_id=None) also repairs via quick_operations using base context preferences.
    from backend.app import scheduler as _sched
    seen_modes = []
    orig_quick = _sched.quick_operations
    with monkeypatch.context() as mp:
        mp.setattr(_sched, "quick_operations", lambda t, p, r, n=None: (seen_modes.append(p.energy_mode), orig_quick(t, p, r, n))[1])
        bad_global = json.dumps({"assistant_message": "ok", "pet_mood": "calm", "pet_whisper": "ok", "operations": [
            {"op": "SET_ENERGY_MODE", "energy_mode": "low_energy", "reason": "r"},
            {"op": "RESCHEDULE_TASK", "task_id": "m", "scheduled_start": slot.isoformat(), "reason": "r"},
        ]})
        responder[0] = lambda _: httpx.Response(200, json={"choices": [{"message": {"content": bad_global}}]})
        _, ops, _ = asyncio.run(plan(agent("openai_compatible"), "k", [t_move, t_stay], UserPreferences(),
                                     {"kind": "quick", "signal": "push_tomorrow"}, now=BASE_TIME))
    assert seen_modes and all(m == "normal" for m in seen_modes)
    assert len(ops) == 1 and ops[0].task_id == "s" and ops[0].scheduled_start.date() == tom.date()

    # Multi-turn merge + refix: "不要拆开 改成14：00-15" and "写入" resolve date from history and allow deleting (part 2).
    from backend.app.intake import parse_tasks
    assert adapters.chat_wants_tasks("明天下午上sat课 一小时") and not adapters.chat_blocks_tasks("不要拆开 改成14：00-15")
    assert adapters.chat_blocks_tasks("不要添加任务")
    parsed_short = parse_tasks("明天下午14：00-15上SAT课", now=BASE_TIME, chat=True)
    assert parsed_short[0].estimated_minutes == 60 and parsed_short[0].fixed_start.hour == 14
    parsed_dur = parse_tasks("明天14:00-15分钟开会", now=BASE_TIME, chat=True)
    assert parsed_dur[0].estimated_minutes == 15
    p1 = Task(id="sat1", title="上 SAT 课", estimated_minutes=45, scheduled_start=tom, scheduled_end=tom + timedelta(minutes=45), created_at=BASE_TIME, updated_at=BASE_TIME)
    p2 = Task(id="sat2", title="上 SAT 课 (part 2)", estimated_minutes=15, scheduled_start=tom + timedelta(hours=1), scheduled_end=tom + timedelta(hours=1, minutes=15), created_at=BASE_TIME, updated_at=BASE_TIME)
    tom_14 = tom.replace(hour=14, minute=0).isoformat()
    merge_reply = json.dumps({"assistant_message": "已合并并固定在明天 14:00-15:00。", "pet_mood": "calm", "pet_whisper": "好", "operations": [
        {"op": "UPDATE_TASK", "task_id": "sat1", "estimated_minutes": 60, "fixed_start": tom_14, "reason": "merge"},
        {"op": "DELETE_TASK", "task_id": "sat2", "reason": "remove merged part"},
    ]})
    responder[0] = lambda _: httpx.Response(200, json={"choices": [{"message": {"content": merge_reply}}]})
    hist = [{"role": "user", "content": "明天下午上sat课 一小时"}]
    _, ops, rep = asyncio.run(plan(agent("openai_compatible"), "k", [p1, p2], UserPreferences(max_block_minutes=45),
                                   {"kind": "chat", "content": "不要拆开 改成14：00-15", "history": hist}, now=BASE_TIME))
    assert not rep.violations and {o.op for o in ops} == {"UPDATE_TASK", "DELETE_TASK"}
    # Follow-up "写入" pulls confirmed time from history.
    hist2 = hist + [{"role": "user", "content": "不要拆开 改成14：00-15"}]
    _, ops2, rep2 = asyncio.run(plan(agent("openai_compatible"), "k", [p1, p2], UserPreferences(max_block_minutes=45),
                                     {"kind": "chat", "content": "写入", "history": hist2}, now=BASE_TIME))
    assert not rep2.violations and {o.op for o in ops2} == {"UPDATE_TASK", "DELETE_TASK"}


def test_local_cli_cmd_uses_stdin_handles_shims_ps1_and_url_encoding(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from backend.app.agent_framework import discovery

    seen = []

    def fake_run(cmd, **kwargs):
        seen.append((list(cmd), kwargs.get("input")))
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(adapters.subprocess, "run", fake_run)
    raw_cmd = tmp_path / "gemini.cmd"
    raw_cmd.write_text("@echo off\r\n", encoding="utf-8")
    adapters._run_local_cli_sync("gemini", str(raw_cmd), "gemini-2.5", 'Data:\n{"a":"b" & calc}')
    assert seen[-1][0][:3] == ["cmd.exe", "/c", str(raw_cmd)] and 'calc' not in " ".join(seen[-1][0])
    assert seen[-1][1] == 'Data:\n{"a":"b" & calc}'
    with pytest.raises(adapters.AgentError):
        adapters._run_local_cli_sync("gemini", str(raw_cmd), "bad&model", "hi")

    js = tmp_path / "node_modules" / "pkg" / "cli.js"
    js.parent.mkdir(parents=True)
    js.write_text("", encoding="utf-8")
    shim = tmp_path / "claude.cmd"
    shim.write_text('"%_prog%" "%dp0%\\node_modules\\pkg\\cli.js" %*\r\n', encoding="utf-8")
    assert adapters._cli_cmd(str(shim)) == ["node", str(js)]

    ps1 = tmp_path / "codex.ps1"
    ps1.write_text("", encoding="utf-8")
    assert adapters._cli_cmd(str(ps1))[0] == "powershell.exe" and adapters._cli_cmd(str(ps1))[-1] == str(ps1)
    for bad_agy in (raw_cmd, ps1):
        with pytest.raises(adapters.AgentError):
            adapters._run_local_cli_sync("agy", str(bad_agy), "gemini-1", "hi")

    tricky = tmp_path / "a+b#c&d" / "agy.exe"
    tricky.parent.mkdir()
    tricky.touch()
    monkeypatch.setattr(discovery, "_find_cli", lambda name, *a, **kw: str(tricky) if name == "agy" else None)
    monkeypatch.setattr(discovery, "_discover_agy_models", lambda p: [{"id": "gemini-1"}])
    tools = discovery.discover_local_agents()
    ep = next(t["endpoint_url"] for t in tools if t["tool_id"] == "gemini")
    assert adapters._parse_local_cli_endpoint(ep) == ("agy", str(tricky))
    assert adapters._parse_local_cli_endpoint(f"local://agy?path={tricky}") == ("agy", str(tricky))

    # Legacy unencoded Windows path matches newly percent-encoded discovery endpoint in check_connection.
    plain = tmp_path / "agy.exe"
    plain.touch()
    monkeypatch.delenv("MOTE_DISABLE_LOCAL_CLI", raising=False)
    monkeypatch.setattr(discovery, "_find_cli", lambda name, *a, **kw: str(plain) if name == "agy" else None)
    monkeypatch.setattr(adapters, "_run_local_cli_sync", lambda *a, **kw: "OK")
    legacy = AgentConfig(id="agent_local_gemini", name="Gemini", provider="local_cli",
                         endpoint_url=f"local://agy?path={plain}", model_name="gemini-1")
    assert asyncio.run(adapters.check_connection(legacy, None)).status == "ok"

    # Concurrent _cli_catalog calls for the same command only spawn one subprocess.
    import time
    from concurrent.futures import ThreadPoolExecutor
    catalog_calls = 0
    def slow_catalog(*a, **kw):
        nonlocal catalog_calls
        catalog_calls += 1
        time.sleep(0.05)
        return SimpleNamespace(returncode=0, stdout="gemini-1\tG1\n")
    discovery._CLI_CATALOGS.pop(("fake_agy_dedup", "models"), None)
    monkeypatch.setattr(discovery.subprocess, "run", slow_catalog)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: discovery._cli_catalog("fake_agy_dedup", "models"), range(3)))
    assert catalog_calls == 1 and results == ["gemini-1\tG1\n"] * 3

    # CLI failure writes agent_errors.log and TimeoutExpired surfaces a clear timeout message.
    log_file = tmp_path / "agent_errors.log"
    monkeypatch.setattr(adapters, "_ERROR_LOG", log_file)
    monkeypatch.setattr(adapters, "_run_local_cli_sync", lambda *a, **kw: (_ for _ in ()).throw(adapters.subprocess.TimeoutExpired("agy", 90)))
    with pytest.raises(adapters.AgentError, match="超时"):
        asyncio.run(adapters.LocalCLIAdapter(legacy, None).generate(
            adapters.build_context_snapshot([], UserPreferences(), BASE_TIME, request={"kind": "chat", "content": "hi"}),
            {"kind": "chat", "content": "hi"},
        ))
    assert "timeout>90s" in log_file.read_text(encoding="utf-8")



