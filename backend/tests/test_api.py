import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from backend.app.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "mote.db")) as client:
        yield client


def post(client, path, body=None, **kwargs):
    response = client.post("/api/" + path, json=body, **kwargs)
    assert response.is_success, response.text
    return response.json()


def state(client):
    return client.get("/api/bootstrap").json()


def fresh(client):
    return post(client, "demo/reset", {"mode": "fresh_onboarding"})


def stamp(value):
    return datetime.fromisoformat(value)


def seeded_week(client):
    return post(client, "demo/reset", {"mode": "realistic_week"})


def test_bootstrap_seed_and_reset(client):
    assert client.get("/api/health").json() == {"status": "ok", "version": "1.0.0", "protocol": "MACP/1.0"}
    data = state(client)
    assert set(data) == {"tasks", "preferences", "pet", "messages", "agents", "can_undo", "undoable_proposal_id"}
    # Default boot starts clean with zero example tasks.
    assert data["tasks"] == [] and not data["preferences"]["onboarding_completed"]
    assert data["preferences"]["week_start"] == "sunday"
    assert data["preferences"]["calendar_orientation"] == "vertical"
    assert data["preferences"]["timetable_orientation"] == "vertical"
    assert data["preferences"]["avatar_id"] == "none"
    assert data["preferences"]["pinned_avatars"] == []
    assert [a["id"] for a in data["agents"] if a["is_active"]] == ["agent_builtin"]
    restored = seeded_week(client)
    assert 4 <= len(restored["tasks"]) <= 5 and sum(t["locked"] for t in restored["tasks"]) == 1
    assert restored["preferences"]["onboarding_completed"] and len(restored["messages"]) == 1
    empty = fresh(client)
    assert not empty["tasks"] and not empty["preferences"]["onboarding_completed"]
    assert empty["messages"][0]["content"] and empty["pet"]["stats"]["total_open"] == 0
    assert not empty["can_undo"]


def test_sqlite_survives_restart_and_respects_env(tmp_path, monkeypatch):
    path = tmp_path / "isolated.db"
    monkeypatch.setenv("MOTE_DB_PATH", str(path))
    with TestClient(create_app()) as first:
        fresh(first)
        task = post(first, "tasks", {"title": "Persist me"})
        assert path.exists()
    with TestClient(create_app()) as reopened:
        assert state(reopened)["tasks"] == [task]
        assert len(state(reopened)["messages"]) == 1


def test_task_crud_filters_and_risks(client):
    fresh(client)
    now = datetime.now().astimezone()
    later = (now + timedelta(hours=30)).isoformat()
    start = (now + timedelta(hours=31)).isoformat()
    loose = post(client, "tasks", {"title": "Book room", "priority": "P3"})
    hard = post(client, "tasks", {"title": "Proofread", "priority": "P0", "deadline": later,
                                  "scheduled_start": start, "estimated_minutes": 45})
    assert hard["risk_flag"] == "conflict" and hard["risk_reason"]
    assert stamp(hard["scheduled_end"]) - stamp(start) == timedelta(minutes=45)
    url = "/api/tasks/" + hard["id"]
    changed = client.patch(url, json={"scheduled_start": None, "notes": "Read twice"}).json()
    assert changed["scheduled_end"] is None and changed["risk_flag"] == "tight"
    assert client.post(url + "/lock").json()["task"]["locked"] is True
    assert client.post(url + "/lock").json()["task"]["locked"] is False
    past = client.patch(url, json={"deadline": (now - timedelta(hours=1)).isoformat()}).json()
    assert past["risk_flag"] == "overdue"
    for sort in ("priority", "deadline", "scheduled"):
        assert client.get("/api/tasks", params={"sort": sort}).json()["tasks"][0]["id"] == hard["id"]
    done = client.post(url + "/complete").json()
    assert done["task"]["status"] == "done" and done["task"]["risk_flag"] == "none"
    assert done["pet"]["stats"]["completed_today"] == 1
    assert client.post(url + "/complete").json()["pet"]["affinity"] == done["pet"]["affinity"]
    assert [t["id"] for t in client.get("/api/tasks?status=open").json()["tasks"]] == [loose["id"]]
    assert [t["id"] for t in client.get("/api/tasks?status=done").json()["tasks"]] == [hard["id"]]
    assert client.delete(url).json() == {"deleted": True, "id": hard["id"]}
    assert client.delete(url).status_code == 404
    assert client.get("/api/tasks?sort=bad").status_code == 422
    assert client.post("/api/tasks", json={"title": "  "}).status_code == 422
    assert client.patch("/api/tasks/" + loose["id"], json={"priority": None}).status_code == 422
    assert client.post("/api/tasks", json={"title": "oops", "priority": "P8"}).status_code == 422


def test_bilingual_text_voice_and_onboarding(client):
    fresh(client)
    text = post(client, "intake/text", {"text": "明天复习考试 45分钟；后天买牛奶 15分钟", "auto_propose": False})
    a, b = text["extracted_tasks"]
    assert [a["estimated_minutes"], b["estimated_minutes"]] == [45, 15]
    assert a["category"] == "exam" and a["priority"] in ("P0", "P1")
    assert stamp(b["deadline"]).date() - stamp(a["deadline"]).date() == timedelta(days=1)
    assert text["message"]["role"] == "assistant" and text["proposal"] is None
    submitted = post(client, "intake/voice", {"transcript": "Read chapter 7 tomorrow 45m; Buy milk Friday 15m",
                                              "duration_sec": 8, "language": "en"})
    assert len(submitted["extracted_tasks"]) == 2
    assert submitted["message"]["input_mode"] == "voice" and not state(client)["tasks"]
    applied = post(client, "proposals/" + submitted["proposal"]["id"] + "/apply")
    assert len(applied["tasks"]) >= 2 and all(t["source"] == "voice" for t in applied["tasks"])
    assert all(t["scheduled_start"] or t["risk_flag"] == "conflict" for t in applied["tasks"])
    prefs = post(client, "onboarding/complete", {"daily_focus_minutes": 180, "preferred_window": "morning",
                 "max_block_minutes": 45, "break_minutes": 10, "elapsed_seconds": 75.5})["preferences"]
    assert prefs["onboarding_completed"] and prefs["onboarding_seconds"] == 75.5
    assert state(client)["preferences"] == prefs
    preview = post(client, "intake/text", {"text": "Write project brief in 2 days 1.5h", "language": "en"})
    assert preview["proposal"]["status"] == "pending" and preview["extracted_tasks"][0]["estimated_minutes"] == 90


def png(description=None):
    buf = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    if description:
        metadata.add_text("Description", description)
    Image.new("RGB", (16, 20)).save(buf, format="PNG", pnginfo=metadata)
    return buf.getvalue()


def test_image_json_multipart_and_fallback(client):
    fresh(client)
    encoded = base64.b64encode(png("Submit project tomorrow 45m")).decode()
    result = post(client, "intake/image", {"filename": "scan.png", "image_base64": "data:image/png;base64," + encoded,
                                          "language": "en"})
    assert "project" in result["extracted_text"] and result["extracted_tasks"][0]["estimated_minutes"] == 45
    assert result["proposal"] and result["message"]["input_mode"] == "image"
    hinted = client.post("/api/intake/image", files={"file": ("paper.png", png(), "image/png")},
                         data={"hint": "Read Chapter 3 tomorrow 30m; review slides 15m", "language": "en"})
    assert hinted.status_code == 200, hinted.text
    assert len(hinted.json()["extracted_tasks"]) == 2 and "Chapter 3" in hinted.json()["extracted_text"]
    offline = post(client, "intake/image", {"filename": "syllabus.jpg", "language": "en"})
    assert len(offline["extracted_tasks"]) >= 2 and all(t["confidence"] < 0.7 for t in offline["extracted_tasks"])
    assert client.post("/api/intake/image", json={"filename": "bad", "image_base64": "%%%"}).status_code == 422
    assert client.post("/api/intake/image", files={"file": ("fake.png", b"invalid", "image/png")}).status_code == 422
    assert client.post("/api/intake/image", content=b"image", headers={"Content-Type": "text/plain"}).status_code == 415


@pytest.mark.parametrize("signal", ["running_late", "low_energy", "urgent_dropin", "finished_early", "push_tomorrow", "push_later"])
def test_quick_preview_apply_exact_undo(client, signal):
    seeded_week(client)
    initial = state(client)
    by_id = {t["id"]: t for t in initial["tasks"]}
    target = by_id["tsk_read"] if signal == "push_tomorrow" else by_id["tsk_lab"]
    result = post(client, "replan/quick", {"signal": signal, "minutes_delta": 30, "task_id": target["id"],
                                          "urgent_title": "Submit revised abstract", "language": "en"})
    proposal = result["proposal"]
    assert result["assistant_message"]["proposal"] == proposal
    assert proposal["status"] == "pending" and proposal["operations"] and proposal["diffs"]
    assert state(client)["tasks"] == initial["tasks"]
    url = "proposals/" + proposal["id"]
    after = post(client, url + "/apply")
    assert after["can_undo"] and after["proposal"]["status"] == "applied"
    new = {t["id"]: t for t in after["tasks"]}
    assert new["tsk_piano"] == by_id["tsk_piano"]
    if signal == "running_late":
        assert stamp(new[target["id"]]["scheduled_start"]) >= stamp(target["scheduled_start"]) + timedelta(minutes=30)
    elif signal == "low_energy":
        assert state(client)["preferences"]["energy_mode"] == "low_energy"
        assert stamp(new["tsk_read"]["scheduled_start"]) < stamp(by_id["tsk_read"]["scheduled_start"])
    elif signal == "urgent_dropin":
        assert any(t["title"] == "Submit revised abstract" and t["priority"] == "P0" for t in new.values())
    elif signal == "finished_early":
        assert stamp(new[target["id"]]["scheduled_start"]) < stamp(target["scheduled_start"])
    elif signal == "push_later":
        assert stamp(new[target["id"]]["scheduled_start"]) > stamp(target["scheduled_start"])
    else:
        expected_day = max(datetime.now().astimezone().date(), stamp(target["scheduled_start"]).date()) + timedelta(days=1)
        assert stamp(new[target["id"]]["scheduled_start"]).date() == expected_day
    assert post(client, url + "/apply") == after
    restored = post(client, "schedule/undo")
    assert restored["undone"] and not restored["can_undo"] and restored["tasks"] == initial["tasks"]
    assert state(client)["preferences"] == initial["preferences"]
    assert client.get("/api/chat/messages").json()["messages"][-1]["proposal"]["status"] == "undone"
    assert not post(client, "schedule/undo")["undone"]
    assert client.post("/api/" + url + "/apply").status_code == 409


def test_undo_preserves_later_energy_setting(client):
    seeded_week(client)
    proposal = post(client, "replan/quick", {"signal": "low_energy"})["proposal"]
    post(client, f"proposals/{proposal['id']}/apply")
    assert client.patch("/api/preferences", json={"energy_mode": "custom"}).is_success
    assert post(client, "schedule/undo")["undone"]
    assert state(client)["preferences"]["energy_mode"] == "custom"


def test_stale_preview_cannot_overwrite_manual_edits(client):
    seeded_week(client)
    prop = post(client, "replan/quick", {"signal": "running_late"})["proposal"]
    post(client, "tasks/tsk_lab/lock")
    url = "/api/proposals/" + prop["id"]
    assert client.post(url + "/apply").status_code == 409
    assert not state(client)["can_undo"]
    assert client.post(url + "/dismiss").json()["proposal"]["status"] == "dismissed"
    assert client.post(url + "/apply").status_code == 409
    assert state(client)["messages"][-1]["proposal"]["status"] == "dismissed"


def test_concurrent_apply_is_atomic_and_retryable(client):
    seeded_week(client)
    initial = state(client)
    proposal = post(client, "replan/quick", {"signal": "urgent_dropin", "urgent_title": "Urgent letter"})["proposal"]
    url = "proposals/" + proposal["id"] + "/apply"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: post(client, url), range(2)))
    assert results[0] == results[1]
    assert sum(t["title"] == "Urgent letter" for t in results[0]["tasks"]) == 1
    undo = post(client, "schedule/undo")
    assert undo["tasks"] == initial["tasks"] and not undo["can_undo"]


def test_pet_interactions_and_energy(client):
    fresh(client)
    initial = client.get("/api/pet/state").json()
    assert initial["name"] == "Mote" and initial["whisper"] and initial["whisper_en"]
    current = initial
    for action, mood in [("pat", "cheering"), ("nudge", "thinking"), ("focus_start", "focused"), ("focus_end", "cheering")]:
        updated = post(client, "pet/interact", {"action": action})
        assert updated["mood"] == mood and updated["affinity"] > current["affinity"]
        assert client.get("/api/pet/state").json() == updated
        current = updated
    fresh(client)
    lower = client.patch("/api/preferences", json={"energy_mode": "low_energy"}).json()["pet"]
    assert lower["mood"] == "cozy_tired" and lower["energy"] < initial["energy"]
    assert client.post("/api/pet/interact", json={"action": "unknown"}).status_code == 422


async def connection_ok(agent, key):
    from backend.app.schemas import ConnectionCheck
    return ConnectionCheck(status="ok")


@pytest.mark.parametrize("mode,first", [("normal", "deep"), ("low_energy", "easy")])
def test_auto_schedule_preserves_other_slots_and_undo(client, monkeypatch, mode, first):
    from backend.app import schemas

    start = (datetime.now().astimezone() + timedelta(days=2)).replace(hour=18, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(schemas, "local_now", lambda: start)
    assert client.patch("/api/preferences", json={"energy_mode": mode}).is_success
    post(client, "tasks", {"title": "existing", "scheduled_start": start.isoformat(), "estimated_minutes": 45})
    post(client, "tasks", {"title": "locked", "locked": True})
    post(client, "tasks", {"title": "due", "deadline": (start + timedelta(minutes=100)).isoformat()})
    post(client, "tasks", {"title": "impossible", "deadline": (start + timedelta(minutes=10)).isoformat()})
    post(client, "tasks", {"title": "easy", "energy_required": "low"})
    post(client, "tasks", {"title": "deep", "energy_required": "high"})
    done = post(client, "tasks", {"title": "done"})
    post(client, f"tasks/{done['id']}/complete")
    before = state(client)
    result = post(client, "schedule/auto")
    assert result["scheduled"] == 3 and result["remaining"] == 1 and result["method"] == "local"
    tasks = {t["title"]: t for t in result["state"]["tasks"]}
    assert tasks["existing"]["scheduled_start"] == start.isoformat() and not tasks["existing"]["locked"]
    assert not any(tasks[key]["scheduled_start"] for key in ("locked", "impossible", "done"))
    assert stamp(tasks["due"]["scheduled_start"]) == start + timedelta(minutes=60)
    assert stamp(tasks[first]["scheduled_start"]) == start + timedelta(minutes=105)
    assert result["state"]["messages"] == before["messages"]
    assert post(client, "schedule/auto")["scheduled"] == 0
    assert post(client, "schedule/undo")["undone"]
    assert state(client)["tasks"] == before["tasks"] and not state(client)["can_undo"]


def test_auto_schedule_uses_only_valid_ai_times_and_rejects_stale_state(client, monkeypatch):
    import json
    from backend.app import schemas
    from backend.app.agent_framework.adapters import AgentError, OpenAICompatibleAdapter

    now = (datetime.now().astimezone() + timedelta(days=2)).replace(hour=18, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(schemas, "local_now", lambda: now)
    monkeypatch.setattr("backend.app.main.check_connection", connection_ok)
    agent = post(client, "agents", {"name": "Planner", "provider": "openai_compatible"})
    post(client, f"agents/{agent['id']}/activate")
    meeting = post(client, "tasks", {"title": "Meeting", "scheduled_start": now.isoformat()})
    todo = post(client, "tasks", {"title": "Read", "notes": "Private", "estimated_minutes": 45})
    suggested = now + timedelta(hours=2)

    async def generate(self, context, request, feedback=None):
        assert request["scope"] == "unscheduled" and all(not t.notes for t in context.tasks)
        return json.dumps({"operations": [
            {"op": "DELETE_TASK", "task_id": meeting["id"]},
            {"op": "RESCHEDULE_TASK", "task_id": todo["id"], "title": "Changed", "estimated_minutes": 5,
             "scheduled_start": suggested.isoformat()},
        ]})

    monkeypatch.setattr(OpenAICompatibleAdapter, "generate", generate)
    result = post(client, "schedule/auto")
    assert result["method"] == "ai" and result["scheduled"] == 1
    by_id = {t["id"]: t for t in result["state"]["tasks"]}
    assert by_id[meeting["id"]] == meeting
    task = by_id[todo["id"]]
    assert task["title"] == "Read" and task["notes"] == "Private"
    assert stamp(task["scheduled_start"]) == suggested and stamp(task["scheduled_end"]) == suggested + timedelta(minutes=45)
    post(client, "schedule/undo")

    async def concurrent_change(*args):
        from backend.app import db
        with client.app.state.database.transaction(write=True) as conn:
            db.put_task(conn, schemas.Task(title="Added during planning"))
        return "{}"

    monkeypatch.setattr(OpenAICompatibleAdapter, "generate", concurrent_change)
    assert client.post("/api/schedule/auto").status_code == 409
    assert not state(client)["can_undo"]

    async def offline(*args):
        raise AgentError("Offline")

    monkeypatch.setattr(OpenAICompatibleAdapter, "generate", offline)
    result = post(client, "schedule/auto")
    assert result["method"] == "fallback" and result["scheduled"] == 2


def test_chat_and_custom_agent_lifecycle(client, monkeypatch):
    monkeypatch.setattr("backend.app.main.check_connection", connection_ok)
    fresh(client)
    chat = post(client, "chat/send", {"content": "Hello!", "language": "en"})
    assert chat["proposal"] is None and chat["assistant_message"]["content"]
    plan = post(client, "chat/send", {"content": "Add read chapter 4 tomorrow 30m", "language": "en"})
    assert plan["proposal"] and len(client.get("/api/chat/messages").json()["messages"]) == 5
    assert client.delete("/api/chat/messages").json() == {"cleared": True}
    spec = client.get("/api/agents/protocol").json()
    assert spec["protocol_version"] == "MACP/1.0" and len(spec["layers"]) == 5
    assert spec["action_schema"] and spec["invariants"]
    agent = post(client, "agents", {"name": "Custom planner", "provider": "webhook_macp", "api_key": "private-value",
                                    "endpoint_url": "http://localhost:9999/plan"})
    assert agent["has_api_key"] and "api_key" not in agent
    url = "/api/agents/" + agent["id"]
    assert client.patch(url, json={"strict_constraints": False, "api_key": None}).json()["has_api_key"] is False
    activated = client.post(url + "/activate").json()
    assert [a["id"] for a in activated["agents"] if a["is_active"]] == [agent["id"]]
    assert client.delete(url).json() == {"deleted": True, "id": agent["id"]}
    assert state(client)["preferences"]["active_agent_id"] == "agent_builtin"
    assert client.post(url + "/activate").status_code == 404


def test_discovery_separates_opening_an_app_from_connecting(client, monkeypatch):
    from backend.app.agent_framework import discovery

    monkeypatch.setattr(discovery, "_find_cli", lambda *args, **kwargs: None)
    monkeypatch.setattr(discovery, "_find_exe", lambda *args: None)
    monkeypatch.setattr(discovery, "_find_msix_aumid", lambda prefix: "desktop-app")
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    tools = client.get("/api/agents/discover").json()["tools"]
    assert any(t["detected"] for t in tools) and not any(t["can_connect"] for t in tools)
    for tool in tools:
        response = client.post("/api/agents/quick-connect", json={"tool_id": tool["tool_id"]})
        assert response.status_code == 409
    assert state(client)["preferences"]["active_agent_id"] == "agent_builtin"
    monkeypatch.setattr(discovery, "_find_msix_aumid", lambda prefix: None)
    assert client.get("/api/agents/discover").json() == {"tools": [], "models": {}}
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    from backend.app.schemas import ConnectionCheck
    async def refused(agent, key):
        return ConnectionCheck(status="auth")
    monkeypatch.setattr("backend.app.main.check_connection", refused)
    before = state(client)
    assert client.post("/api/agents/quick-connect", json={"tool_id": "deepseek"}).status_code == 409
    assert client.post("/api/agents?connect=true", json={"provider":"openai_compatible", "name":"Test"}).status_code == 409
    assert state(client)["agents"] == before["agents"] and state(client)["preferences"] == before["preferences"]
    monkeypatch.setattr("backend.app.main.check_connection", connection_ok)
    connected = post(client, "agents/quick-connect", {"tool_id": "deepseek"})
    assert connected["agent"]["last_check"]["status"] == "ok"
    assert state(client)["preferences"]["pinned_avatars"] == ["ai_deepseek"]
    assert connected["agent"]["is_active"] and connected["agent"]["has_api_key"]


def test_chat_adds_fixed_todos_atomically_and_preserves_occupied_time(client):
    fresh(client)
    first = post(client, "chat/send", {"content": "帮我安排明天上午9点到10点开例会"})
    assert first["proposal"]["status"] == "applied"
    saved = state(client)
    event, = saved["tasks"]
    assert (event["title"], event["status"]) == ("开例会", "todo")
    assert datetime.fromisoformat(event["scheduled_start"]).hour == 9
    assert datetime.fromisoformat(event["scheduled_end"]).hour == 10
    conflict = post(client, "chat/send", {"content": "添加明天上午九点半打电话 15分钟", "input_mode": "voice"})
    assert conflict["proposal"]["status"] == "applied" and "待安排" in conflict["assistant_message"]["content"]
    current = state(client)
    assert event in current["tasks"] and current["can_undo"]
    call, = [t for t in current["tasks"] if t != event]
    assert call["status"] == "todo" and not call["scheduled_start"] and call["source"] == "voice"
    assert post(client, "schedule/undo")["tasks"] == [event]
    assert post(client, "schedule/undo")["tasks"] == []


def test_chat_plan_respects_the_day_and_skips_questions(client):
    from backend.app.schemas import local_now
    fresh(client)
    tomorrow = local_now().date() + timedelta(days=1)
    post(client, "chat/send", {"content": "添加明天看书30分钟；整理笔记20分钟"})
    tasks = state(client)["tasks"]
    assert len(tasks) == 2
    assert all(datetime.fromisoformat(t["scheduled_start"]).date() == tomorrow for t in tasks)
    for content in ("明天有什么安排？", "不要添加任务", "What is on my schedule?", "我有哪些待办？"):
        assert post(client, "chat/send", {"content": content})["proposal"] is None
    assert state(client)["tasks"] == tasks


def test_local_chat_calls_provider_for_plans_and_surfaces_failure(client, monkeypatch, tmp_path):
    from backend.app.agent_framework import adapters, discovery
    fresh(client)
    agy = tmp_path / "agy.exe"
    agy.touch()
    monkeypatch.delenv("MOTE_DISABLE_LOCAL_CLI", raising=False)
    monkeypatch.setattr(discovery, "_find_cli", lambda name, *a, **kw: str(agy) if name == "agy" else None)
    monkeypatch.setattr(discovery, "_discover_agy_models", lambda path: [{"id":"gemini-live"}])
    assert client.get("/api/agents/models").json()["models"]["ai_gemini"] == ["gemini-live"]
    calls = []
    def generate(kind, path, model, prompt):
        assert kind == "agy" and path == str(agy) and model == "gemini-live"
        calls.append(prompt)
        if prompt == "Please reply OK.":
            return "OK"
        if "学习计划" in prompt:
            return ('{"assistant_message":"复习","pet_mood":"calm","pet_whisper":"好","operations":'
                    '[{"op":"CREATE_TASK","title":"听写","estimated_minutes":20,"reason":"练习"}]}')
        raise adapters.AgentError("CLI unavailable")
    monkeypatch.setattr(adapters, "_run_local_cli_sync", generate)
    post(client, "agents/quick-connect", {"tool_id": "gemini"})
    added = post(client, "chat/send", {"content": "请制定一份学习计划"})
    assert added["proposal"]["status"] == "applied"
    before = state(client)
    assert [t["title"] for t in before["tasks"]] == ["听写"]
    assert len(calls) == 2
    def offline(*args):
        raise adapters.AgentError("CLI unavailable")
    monkeypatch.setattr(adapters, "_run_local_cli_sync", offline)
    failed = client.post("/api/chat/send", json={"content":"添加散步15分钟"})
    assert failed.status_code == 502
    changed = client.patch("/api/agents/agent_local_gemini?verify=true", json={"model_name":"retired-model"})
    assert changed.status_code == 409
    after = state(client)
    assert all(after[k] == before[k] for k in ("tasks", "messages", "agents", "preferences"))


def test_codex_lists_visible_cache_models_and_connects_with_selected_sol(client, monkeypatch, tmp_path):
    from backend.app.agent_framework import adapters, discovery
    from types import SimpleNamespace
    from pathlib import Path

    monkeypatch.delenv("MOTE_DISABLE_LOCAL_CLI", raising=False)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    cli = tmp_path / "codex.exe"
    cli.touch()
    (tmp_path / "config.toml").write_text('model = "gpt-6.3-astra"')
    cache = tmp_path / "models_cache.json"
    cache.write_text('{"models":[{"slug":"gpt-6.2-sol","visibility":"list"},'
                     '{"slug":"hidden","visibility":"hide"},{"slug":"gpt-6.3-astra","visibility":"list"}]}')
    monkeypatch.setattr(discovery, "_find_cli", lambda name, *a, **kw: str(cli) if name == "codex" else None)
    def run(args, **kwargs):
        assert args[args.index("--model") + 1] == "gpt-6.2-sol"
        assert "model_reasoning_effort=low" in args
        Path(args[args.index("-o") + 1]).write_text("OK")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(adapters.subprocess, "run", run)
    models = client.get("/api/agents/models").json()["models"]
    assert models["ai_chatgpt"] == ["gpt-6.3-astra", "gpt-6.2-sol"]
    selected = post(client, "agents/quick-connect", {"tool_id": "codex", "model_name": "gpt-6.2-sol"})
    assert selected["agent"]["model_name"] == "gpt-6.2-sol"
    assert selected["agent"]["last_check"]["status"] == "ok"
    cache.write_text("{")
    assert discovery._codex_models() == ["gpt-6.3-astra"]


def test_gemini_model_switch_routes_to_own_cli_and_preserves_working_agent_on_auth_error(client, monkeypatch, tmp_path):
    from backend.app.agent_framework import adapters, discovery
    from types import SimpleNamespace

    monkeypatch.delenv("MOTE_DISABLE_LOCAL_CLI", raising=False)
    paths = {name: tmp_path / (name + ".exe") for name in ("gemini", "agy")}
    for path in paths.values():
        path.touch()
    monkeypatch.setattr(discovery, "_find_cli", lambda name, *a, **kw: str(paths[name]) if name in paths else None)
    def catalog(cmd, **kwargs):
        if cmd[0] == str(paths["agy"]):
            return SimpleNamespace(returncode=0, stdout="gemini-4-neon-low\tNeon Low\ngemini-3.8-flash\tFlash")
        assert "--list-models" in cmd
        return SimpleNamespace(returncode=0, stdout='[{"modelId":"auto"},{"modelId":"gemini-3.8-flash"},'
                                                   '{"id":"gemini-3.1-flash-lite"}]')
    monkeypatch.setattr(discovery.subprocess, "run", catalog)
    calls = []
    def probe(kind, path, model, prompt):
        calls.append((kind, path, model))
        if kind == "gemini" and len(calls) == 2:
            raise adapters.AgentError("Gemini CLI login required.")
        return "OK"
    monkeypatch.setattr(adapters, "_run_local_cli_sync", probe)
    models = client.get("/api/agents/models").json()["models"]["ai_gemini"]
    assert models == ["gemini-4-neon-low", "gemini-3.8-flash", "gemini-3.1-flash-lite"]
    post(client, "agents/quick-connect", {"tool_id":"gemini", "model_name":"gemini-3.8-flash"})
    before = state(client)
    path = "/api/agents/agent_local_gemini?verify=true"
    flash = {"model_name": "gemini-3.1-flash-lite"}
    failed = client.patch(path, json=flash)
    assert failed.status_code == 409 and "Gemini CLI" in failed.json()["detail"]
    assert state(client)["agents"] == before["agents"]
    assert client.patch(path, json=flash).json()["endpoint_url"].startswith("local://gemini?")
    assert client.patch(path, json={"model_name": "gemini-4-neon-low"}).json()["endpoint_url"].startswith("local://agy?")
    assert calls == [("agy", str(paths["agy"]), "gemini-3.8-flash"),
                     ("gemini", str(paths["gemini"]), "gemini-3.1-flash-lite"),
                     ("gemini", str(paths["gemini"]), "gemini-3.1-flash-lite"),
                     ("agy", str(paths["agy"]), "gemini-4-neon-low")]


def test_failed_chat_survives_reload_and_retry_adds_only_once(client, monkeypatch):
    from backend.app import main
    from backend.app.agent_framework.adapters import AgentError

    body = {"message_id": "msg_" + "1" * 32, "content": "添加明天上午10点看牙"}
    baseline = fresh(client)["messages"]

    async def unavailable(agent, key, tasks, prefs, request, **kw):
        assert request["history"] == [{"role": m["role"], "content": m["content"]} for m in baseline]
        with client.app.state.database.transaction() as conn:
            pending = main.db.messages(conn)[-1]
            assert pending.id == body["message_id"] and pending.reply_status == "pending"
        raise AgentError("CLI unavailable")

    with monkeypatch.context() as scoped:
        scoped.setattr(main, "plan", unavailable)
        for _ in range(2):
            assert client.post("/api/chat/send", json=body).status_code == 502
        assert client.post("/api/chat/send", json=dict(body, content="其他内容")).status_code == 409
    failed = state(client)
    assert failed["messages"][:-1] == baseline and not failed["tasks"]
    assert failed["messages"][-1]["reply_status"] == "failed"
    assert failed["messages"][-1]["reply_error"] == "CLI unavailable"
    result = post(client, "chat/send", body)
    assert result["user_message"]["id"] == body["message_id"]
    assert result["user_message"]["reply_status"] == "complete"
    assert client.post("/api/chat/send", json=body).status_code == 409
    after = state(client)
    assert [t["title"] for t in after["tasks"]] == ["看牙"]
    assert after["messages"] == [*baseline, result["user_message"], result["assistant_message"]]


def test_clearing_pending_chat_discards_late_calendar_writes(client, monkeypatch):
    from backend.app import main

    plan = main.plan

    async def delayed(*args, **kwargs):
        with client.app.state.database.transaction(write=True) as conn:
            conn.execute("DELETE FROM messages")
        return await plan(*args, **kwargs)

    monkeypatch.setattr(main, "plan", delayed)
    body = {"message_id": "msg_" + "a" * 32, "content": "添加明天上午10点看牙"}
    assert client.post("/api/chat/send", json=body).status_code == 409
    after = state(client)
    assert not after["messages"] and not after["tasks"] and not after["can_undo"]


def test_image_chat_retry_after_invalid_input(client):
    body = {"filename": "tasks.png", "hint": "Review", "image_base64": "%%%", "from_chat": True,
            "message_id": "msg_" + "2" * 32}
    assert client.post("/api/intake/image", json=body).status_code == 422
    failed = state(client)["messages"][-1]
    assert failed["reply_status"] == "failed" and failed["attachment_preview"] == "tasks.png"
    body["image_base64"] = base64.b64encode(png("Submit project tomorrow 45m")).decode()
    response = post(client, "intake/image", body)
    messages = state(client)["messages"]
    assert [m["id"] for m in messages].count(body["message_id"]) == 1
    assert messages[-2]["reply_status"] == "complete" and messages[-2]["content"] == response["extracted_text"]


def test_chat_keeps_clarification_when_plan_repair_fails(client, monkeypatch):
    from backend.app.agent_framework.adapters import AgentError, OpenAICompatibleAdapter

    async def clarify(self, context, request, feedback=None):
        if feedback:
            raise AgentError("Repair unavailable")
        return "你想先从听力还是阅读开始？"

    monkeypatch.setattr("backend.app.main.check_connection", connection_ok)
    monkeypatch.setattr(OpenAICompatibleAdapter, "generate", clarify)
    agent = post(client, "agents?connect=true", {"provider": "openai_compatible", "name": "Test"})
    result = post(client, "chat/send", {"agent_id": agent["id"], "content": "请制定一份学习计划"})
    assert "你想先从听力还是阅读开始？" in result["assistant_message"]["content"]
    assert "没有写入日历" in result["assistant_message"]["content"]
    assert result["proposal"] is None and not state(client)["tasks"]


def test_recent_chat_context_keeps_chronological_order(client):
    from backend.app import db
    from backend.app.schemas import ChatMessage

    with client.app.state.database.transaction(write=True) as conn:
        for n in range(11):
            db.put_message(conn, ChatMessage(role="user", content=str(n)))
        assert db.messages(conn, limit=8) == db.messages(conn)[-8:]


def test_batch_preview_apply_rollback_retry_and_undo(client, monkeypatch):
    from backend.app import db

    start = (datetime.now().astimezone() + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    original = post(client, "tasks", {"title": "Meeting", "scheduled_start": start.isoformat(), "estimated_minutes": 30})
    before = state(client)
    rhythm = dict(daily_focus_minutes=90, max_block_minutes=45, preferred_window="evening", break_minutes=10)
    body = {"drafts": [{"title": n, "estimated_minutes": 30} for n in ("A", "B", "C")],
            "onboarding": rhythm, "source": "voice", "start": start.isoformat()}
    preview = post(client, "tasks/batch/preview", body)["proposal"]
    assert len(preview["diffs"]) == 3
    assert state(client)["preferences"] == before["preferences"] and state(client)["tasks"] == [original]
    apply_url = "proposals/" + preview["id"] + "/apply"
    write = db.put_task
    def fail_on_second(conn, task):
        if task.title == "B":
            raise ValueError("interrupted")
        write(conn, task)
    with monkeypatch.context() as mp:
        mp.setattr(db, "put_task", fail_on_second)
        assert client.post("/api/" + apply_url).status_code == 422
    rolled_back = state(client)
    assert rolled_back["tasks"] == [original] and rolled_back["preferences"] == before["preferences"]
    assert not rolled_back["can_undo"]
    applied = post(client, apply_url)
    assert applied == post(client, apply_url)
    meeting, a, b, c = applied["tasks"]
    assert meeting == original and all(t["source"] == "voice" for t in (a, b, c))
    assert stamp(a["scheduled_start"]) == start + timedelta(minutes=40)
    assert stamp(b["scheduled_start"]) == stamp(a["scheduled_end"]) + timedelta(minutes=10)
    assert stamp(c["scheduled_start"]).date() == start.date() + timedelta(days=1)
    assert state(client)["preferences"]["daily_focus_minutes"] == 90
    assert post(client, "schedule/undo")["tasks"] == [original]
    assert state(client)["preferences"] == before["preferences"]


def test_batch_conflict_dismiss_and_stale(client):
    before = state(client)
    start = datetime.now().astimezone() + timedelta(days=2)
    body = {"start": start.isoformat(), "drafts": [{"title": "Due earlier",
            "deadline": (start - timedelta(hours=1)).isoformat()}]}
    def preview():
        return post(client, "tasks/batch/preview", body)["proposal"]
    p = preview()
    assert p["diffs"][0]["risk_flag"] == "conflict"
    assert post(client, f"proposals/{p['id']}/dismiss")["proposal"]["status"] == "dismissed"
    assert client.post(f"/api/proposals/{p['id']}/replan").status_code == 409
    assert state(client)["tasks"] == before["tasks"] and not state(client)["can_undo"]
    p = preview()
    post(client, "tasks", {"title": "Intervening edit"})
    assert client.post(f"/api/proposals/{p['id']}/apply").status_code == 409


def test_batch_replan_across_two_windows(client):
    start = (datetime.now().astimezone() + timedelta(days=3)).replace(hour=9, minute=0, second=0, microsecond=0)
    meeting = post(client, "tasks", {"title": "Call", "scheduled_start": start.isoformat()})
    drafts = [{"title": "Study", "estimated_minutes": 45, "priority": "P0", "notes": "Chapter 3",
               "deadline": (start + timedelta(minutes=55)).isoformat()}, {"title": "Study", "estimated_minutes": 20}]
    old = post(client, "tasks/batch/preview", {"start": start.isoformat(), "drafts": drafts, "source": "image"})["proposal"]
    assert old["diffs"][0]["risk_flag"] == "conflict" and "35 分钟" in old["diffs"][0]["after_summary"]
    path = f"proposals/{old['id']}"
    with TestClient(create_app(client.app.state.database.path)) as other:
        other.patch("/api/preferences", json={"week_start": "monday"}).raise_for_status()
        assert not state(client)["messages"][-1]["proposal"]["stale"]
        other.patch("/api/tasks/" + meeting["id"], json={"scheduled_start": None}).raise_for_status()
        intervening = state(other)["tasks"]
        assert state(client)["messages"][-1]["proposal"]["stale"]
        assert client.post("/api/" + path + "/apply").status_code == 409
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(lambda c: post(c, path + "/replan")["proposal"], (client, other))
        assert first == second
    data = state(client)
    assert data["tasks"] == intervening and not data["can_undo"]
    previews = [m["proposal"] for m in data["messages"] if m["proposal"]]
    assert len(previews) == 2 and previews[0]["replaced_by"] == first["id"]
    assert previews[0]["status"] == "dismissed" and previews[1] == first
    assert first["status"] == "pending" and not first["stale"]
    assert first["operations"][:2] == old["operations"][:2] and stamp(first["batch_start"]) == start
    assert stamp(first["operations"][2]["scheduled_start"]) == start
    assert first["diffs"][0]["risk_flag"] == "none"
    assert [d["before_summary"] for d in first["diffs"]] == [d["after_summary"] for d in old["diffs"]]
    assert client.post("/api/" + path + "/apply").status_code == 409
    new_path = f"proposals/{first['id']}"
    applied = post(client, new_path + "/apply")
    assert post(client, new_path + "/apply") == applied
    assert [task["source"] for task in applied["tasks"]] == ["manual", "image", "image"]
    assert client.post("/api/" + new_path + "/replan").status_code == 409
    assert post(client, "schedule/undo")["tasks"] == intervening


def test_fixed_time_intake_uses_exact_slots_and_never_moves_an_existing_event(client):
    reply = post(client, "intake/text", {"text": "明天上午9点到10点开会；明天上午9点半到10点半面试",
                                          "auto_propose": False})
    call, interview = reply["extracted_tasks"]
    assert call["title"] == "开会" and not call["deadline"] and call["estimated_minutes"] == 60
    start = stamp(call["fixed_start"])
    assert (start.hour, start.minute) == (9, 0)
    assert stamp(interview["fixed_start"]) == start + timedelta(minutes=30)
    old = post(client, "tasks/batch/preview", {"drafts": [call, interview, {"title": "Write", "priority": "P0"}],
                                               "start": start.isoformat()})["proposal"]
    assert old["diffs"][1]["risk_flag"] == "conflict"
    assert stamp(old["operations"][3]["scheduled_start"]) == start + timedelta(minutes=75)
    assert stamp(old["diffs"][1]["suggested_start"]) == start + timedelta(hours=2)
    slot = (start + timedelta(hours=2)).isoformat()
    edits = {old["operations"][1]["task_id"]: dict(estimated_minutes=60, priority="P1", deadline=None, fixed_start=slot)}
    new = post(client, f"proposals/{old['id']}/replan", edits)["proposal"]
    assert new["diffs"][1]["before_summary"] and new["diffs"][1]["risk_flag"] == "none"
    assert post(client, f"proposals/{old['id']}/replan", edits)["proposal"] == new
    saved = post(client, f"proposals/{new['id']}/apply")["tasks"]
    assert saved[0]["locked"] and stamp(saved[0]["scheduled_start"]) == start
    assert saved[1]["locked"] and stamp(saved[1]["scheduled_start"]) == stamp(slot)
    assert not saved[2]["locked"]
    collision = post(client, "tasks/batch/preview", {"drafts": [interview]})["proposal"]
    assert collision["diffs"][0]["risk_flag"] == "conflict"
    saved_again = post(client, f"proposals/{collision['id']}/apply")["tasks"]
    assert saved_again[:-1] == saved and not saved_again[-1]["scheduled_start"]
    assert saved_again[-1]["risk_flag"] == "conflict" and not saved_again[-1]["locked"]
    assert post(client, "schedule/undo")["tasks"] == saved
    assert post(client, "schedule/undo")["tasks"] == []


def test_suggested_slot_skips_short_gaps_and_respects_hard_deadlines(client):
    start = (datetime.now().astimezone() + timedelta(days=3)).replace(hour=9, minute=0, second=0, microsecond=0)
    for offset in (0, 75):
        post(client, "tasks", {"title": "Meeting", "scheduled_start": (start + timedelta(minutes=offset)).isoformat(),
                               "estimated_minutes": 30})
    event = dict(title="Review", fixed_start=start.isoformat(), estimated_minutes=60)
    preview = post(client, "tasks/batch/preview", {"drafts": [event]})["proposal"]
    assert stamp(preview["diffs"][0]["suggested_start"]) == start + timedelta(hours=2)
    event["deadline"] = (start + timedelta(hours=2, minutes=59)).isoformat()
    limited = post(client, "tasks/batch/preview", {"drafts": [event]})["proposal"]
    assert limited["diffs"][0]["suggested_start"] is None


def test_reference_agent_preserves_spoken_ranges_outside_focus_hours(client):
    result = post(client, "intake/voice", {"transcript": "明天下午三点到四点半开会"})
    proposal = result["proposal"]
    tasks = post(client, f"proposals/{proposal['id']}/apply")["tasks"]
    assert len(tasks) == 1 and tasks[0]["locked"] and tasks[0]["estimated_minutes"] == 90
    assert stamp(tasks[0]["scheduled_start"]).strftime("%H:%M") == "15:00"
    assert stamp(tasks[0]["scheduled_end"]).strftime("%H:%M") == "16:30"


def test_trial_edits_are_ephemeral_and_promoting_a_draft_resolves_its_conflict(client):
    start = (datetime.now().astimezone() + timedelta(days=3)).replace(hour=9, minute=0, second=0, microsecond=0)
    deadline = (start + timedelta(minutes=45)).isoformat()
    drafts = [{"title": "Review", "estimated_minutes": 60},
              {"title": "Review", "estimated_minutes": 75, "notes": "Chapter 4", "deadline": deadline}]
    old = post(client, "tasks/batch/preview", {"start": start.isoformat(), "drafts": drafts, "source": "voice"})["proposal"]
    assert old["diffs"][1]["risk_flag"] == "conflict"
    key = old["operations"][1]["task_id"]
    path = f"proposals/{old['id']}/replan"
    changes = {key: dict(priority="P0", estimated_minutes=45, deadline=deadline)}
    before = state(client)
    trial = post(client, path, changes, params={"preview_only": True})["proposal"]
    assert trial["diffs"][1]["risk_flag"] == "none"
    assert stamp(trial["operations"][2]["scheduled_start"]) == start
    assert trial["operations"][2]["task_id"] == key
    assert trial["diffs"][0]["before_summary"] and trial["diffs"][1]["before_summary"]
    assert client.post(f"/api/proposals/{trial['id']}/apply").status_code == 404
    assert state(client)["messages"] == before["messages"] and not state(client)["tasks"]
    assert client.post("/api/" + path, json={"unknown": changes[key]}).status_code == 422
    for invalid in ({"priority": "P9"}, {"estimated_minutes": 0}, {"scheduled_start": start.isoformat()}):
        assert client.post("/api/" + path, json={key: {**changes[key], **invalid}}).status_code == 422
    assert state(client)["messages"] == before["messages"]
    new = post(client, path, changes)["proposal"]
    assert new["diffs"] == trial["diffs"] and new["operations"] == trial["operations"]
    assert post(client, path, changes)["proposal"] == new
    other_change = {key: {**changes[key], "estimated_minutes": 30}}
    assert client.post("/api/" + path, json=other_change).status_code == 409
    ready = state(client)
    assert len(ready["messages"]) == len(before["messages"]) + 1 and not ready["tasks"] and not ready["can_undo"]
    applied = post(client, f"proposals/{new['id']}/apply")
    first, second = applied["tasks"]
    assert first["priority"] == "P2" and first["estimated_minutes"] == 60
    assert second["id"] == key and second["priority"] == "P0" and second["estimated_minutes"] == 45
    assert second["notes"] == "Chapter 4" and second["source"] == "voice"
    assert stamp(second["scheduled_end"]) == stamp(deadline) < stamp(first["scheduled_start"])
    assert not post(client, "schedule/undo")["tasks"]


def test_editing_a_split_draft_keeps_its_identity_and_can_remove_deadline(client):
    start = (datetime.now().astimezone() + timedelta(days=3)).replace(hour=9, minute=0, second=0, microsecond=0)
    old = post(client, "tasks/batch/preview", {"start": start.isoformat(), "drafts": [
        {"title": "Long", "estimated_minutes": 120, "deadline": (start + timedelta(minutes=75)).isoformat()}
    ]})["proposal"]
    assert old["operations"][1]["op"] == "SPLIT_TASK" and old["diffs"][0]["risk_flag"] == "conflict"
    path = f"proposals/{old['id']}/replan"
    edit = dict(estimated_minutes=90, priority="P1", deadline=None)
    part = old["operations"][2]["task_id"]
    assert client.post("/api/" + path, json={part: edit}).status_code == 422
    new = post(client, path, {old["operations"][0]["task_id"]: edit})["proposal"]
    assert new["diffs"][0]["change_type"] == "rescheduled" and new["diffs"][0]["risk_flag"] == "none"
    tasks = post(client, f"proposals/{new['id']}/apply")["tasks"]
    assert [task["estimated_minutes"] for task in tasks] == [90]
    assert all(task["deadline"] is None and task["priority"] == "P1" for task in tasks)


def test_onboarding_replan_keeps_reviewed_rhythm_and_rolls_back_on_failure(client, monkeypatch):
    from backend.app import db

    rhythm = dict(daily_focus_minutes=120, max_block_minutes=30, preferred_window="morning", break_minutes=5)
    old = post(client, "tasks/batch/preview", {"drafts": [{"title": "Read", "estimated_minutes": 50}],
                                               "onboarding": rhythm})["proposal"]
    client.patch("/api/preferences", json={"max_block_minutes": 90}).raise_for_status()
    before = state(client)
    assert before["messages"][-1]["proposal"]["stale"]
    path = f"proposals/{old['id']}/replan"

    def fail_write(*args):
        raise ValueError("interrupted")

    with monkeypatch.context() as mp:
        mp.setattr(db, "put_message", fail_write)
        assert client.post("/api/" + path).status_code == 422
    assert state(client)["messages"] == before["messages"]
    new = post(client, path, params={"language": "en"})["proposal"]
    assert new["onboarding"] == old["onboarding"] and new["diffs"][0]["change_type"] == "added"
    assert state(client)["preferences"] == before["preferences"]
    assert len(post(client, f"proposals/{new['id']}/apply")["tasks"]) == 1
    assert state(client)["preferences"]["max_block_minutes"] == 30
    post(client, "schedule/undo")
    assert state(client)["preferences"] == before["preferences"]


def test_legacy_batch_reuses_first_slot_and_agent_plans_cannot_be_replayed(client):
    start = (datetime.now().astimezone() + timedelta(days=2)).replace(second=0, microsecond=0)
    old = post(client, "tasks/batch/preview", {"drafts": [{"title": "Read"}], "start": start.isoformat()})["proposal"]
    with client.app.state.database.transaction(write=True) as conn:
        conn.execute("UPDATE proposals SET data=json_remove(data, '$.batch_start') WHERE id=?", (old["id"],))
    new = post(client, f"proposals/{old['id']}/replan", params={"language": "en"})["proposal"]
    assert "first slot" in new["summary"] and stamp(new["batch_start"]) == start
    assert not new["diffs"][0]["before_summary"]
    agent = post(client, "intake/text", {"text": "Read 30m"})["proposal"]
    assert client.post(f"/api/proposals/{agent['id']}/replan").status_code == 409
    post(client, "tasks", {"title": "Meeting"})
    retry = post(client, f"proposals/{old['id']}/replan")["proposal"]
    assert retry["id"] == new["id"] and retry["stale"]
    client.delete("/api/chat/messages").raise_for_status()
    assert client.post(f"/api/proposals/{new['id']}/replan").status_code == 409
    assert state(client)["messages"] == []


def test_connection_check_stored_for_current_configuration(client, monkeypatch):
    from backend.app import main, schemas
    before = state(client)
    cfg = post(client, "agents", {"provider": "anthropic_compatible", "name": "Test", "model_name": "a"})
    url = "agents/" + cfg["id"]
    async def denied(*args):
        return schemas.ConnectionCheck(status="auth")
    monkeypatch.setattr(main, "check_connection", denied)
    checked = post(client, url + "/check")
    assert checked["last_check"]["status"] == "auth"
    assert next(a for a in state(client)["agents"] if a["id"] == cfg["id"]) == checked
    assert client.patch("/api/" + url, json={"model_name": "b"}).json()["last_check"] is None
    after = state(client)
    assert all(after[k] == before[k] for k in ("tasks", "preferences", "messages", "can_undo"))


def test_noisy_agent_guards_raw_comparison_and_benchmark(client):
    seeded_week(client)
    post(client, "agents/agent_noisy/activate")
    original = state(client)
    proposal = post(client, "replan/quick", {"signal": "running_late"})["proposal"]
    report = proposal["compliance"]
    assert report["agent_id"] == "agent_noisy" and not report["raw_valid_json"] and report["repair_attempts"] >= 1
    assert {"SCHEMA_REPAIR", "LOCKED_TASK_GUARD", "DDL_PRESERVATION"} <= {v["rule_id"] for v in report["violations"]}
    locked = next(t for t in original["tasks"] if t["locked"])
    applied = post(client, "proposals/" + proposal["id"] + "/apply")
    assert next(t for t in applied["tasks"] if t["id"] == locked["id"]) == locked
    post(client, "schedule/undo")
    url = "/api/agents/agent_noisy"
    client.patch(url, json={"strict_constraints": False}).raise_for_status()
    raw = post(client, "replan/quick", {"signal": "running_late"})["proposal"]
    assert any(op["task_id"] == locked["id"] and op["op"] in {"DELETE_TASK", "RESCHEDULE_TASK"} for op in raw["operations"])
    before = state(client)
    result = post(client, "agents/agent_noisy/benchmark")
    assert result["constrained_average_score"] >= 90 and result["parity_delta"] >= 40
    assert result["parity_delta"] == pytest.approx(result["constrained_average_score"] - result["raw_average_score"])
    assert {c["case_id"] for c in result["cases"]} == {"C1_ONBOARDING_PARSE", "C2_URGENT_DROPIN",
        "C3_LOW_ENERGY_PIVOT", "C4_LOCKED_TASK_GUARD", "C5_OVERCAPACITY_CONFLICT"}
    assert all(c["passed"] for c in result["cases"])
    after = state(client)
    assert all(after[k] == before[k] for k in ["tasks", "preferences", "pet", "messages", "can_undo"])
    assert next(a for a in after["agents"] if a["id"] == "agent_noisy")["last_benchmark_score"] == result["constrained_average_score"]


def test_auth_token_trust_boundaries_half_interval_and_custom_avatar(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.main.check_connection", connection_ok)
    with TestClient(create_app(tmp_path / "sec.db", auth_token="secret-tok")) as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/bootstrap").status_code == 401
        assert c.get("/api/bootstrap", headers={"X-Mote-Token": "wrong"}).status_code == 401
        hdr = {"X-Mote-Token": "secret-tok"}
        assert c.get("/api/bootstrap", headers=hdr).status_code == 200
        assert c.post("/api/agents", json={"name": "Bad", "provider": "local_cli", "endpoint_url": "local://agy?path=x"}, headers=hdr).status_code == 422
        assert c.post("/api/agents", json={"name": "Env", "provider": "openai_compatible", "api_key": "env:PATH"}, headers=hdr).status_code == 422
        unverified = c.post("/api/agents", json={"name": "U", "provider": "openai_compatible"}, headers=hdr).json()
        assert c.patch("/api/preferences", json={"active_agent_id": unverified["id"]}, headers=hdr).status_code == 409
        assert c.post("/api/chat/send", json={"content": "hi", "agent_id": unverified["id"]}, headers=hdr).status_code == 409
        with c.app.state.database.transaction(write=True) as conn:
            from backend.app import db as _db
            _db.put_preferences(conn, _db.preferences(conn).model_copy(update={"active_agent_id": unverified["id"]}))
        assert c.post("/api/schedule/auto", headers=hdr).json()["method"] == "local"
        assert c.patch(f"/api/agents/{unverified['id']}", json={"api_key": "env:PATH"}, headers=hdr).status_code == 422

        with c.app.state.database.transaction(write=True) as conn:
            from backend.app import db as _db, schemas as _s
            _db.put_agent(conn, _s.AgentConfig(id="agent_env", name="DS", provider="openai_compatible",
                                               endpoint_url="https://api.deepseek.com", model_name="deepseek-chat",
                                               has_api_key=True), "env:DEEPSEEK_API_KEY")
        assert c.patch("/api/agents/agent_env", json={"endpoint_url": "https://evil.invalid"}, headers=hdr).status_code == 422
        assert c.patch("/api/agents/agent_env", json={"provider": "anthropic_compatible"}, headers=hdr).status_code == 422
        assert c.patch("/api/agents/agent_env", json={"model_name": "deepseek-reasoner"}, headers=hdr).status_code == 200
        assert c.patch("/api/agents/agent_env", json={"endpoint_url": "https://other.invalid", "api_key": "sk-own"}, headers=hdr).status_code == 200

        task = c.post("/api/tasks", json={"title": "M", "scheduled_start": "2026-12-20T10:00:00+08:00", "estimated_minutes": 30}, headers=hdr).json()
        assert c.patch(f"/api/tasks/{task['id']}", json={"scheduled_end": None}, headers=hdr).status_code == 422

        ok_agent = c.post("/api/agents?connect=true", json={"name": "A1", "provider": "openai_compatible"}, headers=hdr).json()
        c.patch("/api/preferences", json={"avatar_id": "custom", "custom_avatar_path": "C:/my.png"}, headers=hdr).raise_for_status()
        c.delete(f"/api/agents/{unverified['id']}", headers=hdr).raise_for_status()
        prefs = c.get("/api/bootstrap", headers=hdr).json()["preferences"]
        assert prefs["active_agent_id"] == ok_agent["id"] and prefs["avatar_id"] == "custom" and prefs["custom_avatar_path"] == "C:/my.png"


def test_chat_reviews_mixed_edits_and_casual_survives_409(client, monkeypatch):
    from backend.app import db, schemas

    rep = schemas.ComplianceReport(agent_id="a", agent_name="a", raw_valid_json=True, repair_attempts=0, fallback_used=False, score=100, latency_ms=1)
    old = post(client, "tasks", {"title": "Old", "scheduled_start": "2026-12-20T18:00:00+08:00", "estimated_minutes": 30})

    async def mixed_plan(*args, **kwargs):
        return ("ok", [
            schemas.AgentOperation(op="CREATE_TASK", title="New", estimated_minutes=30, reason="r"),
            schemas.AgentOperation(op="RESCHEDULE_TASK", task_id=old["id"], scheduled_start="2026-12-21T18:00:00+08:00", reason="r"),
        ], rep)

    with monkeypatch.context() as mp:
        mp.setattr("backend.app.main.plan", mixed_plan)
        resp = post(client, "chat/send", {"content": "添加一个New任务顺便把Old往后挪"})
        assert resp["proposal"]["status"] == "pending" and len(resp["proposal"]["operations"]) == 2
        preview = state(client)
        assert preview["tasks"] == [old] and not preview["can_undo"]
        after = post(client, "proposals/" + resp["proposal"]["id"] + "/apply")
        assert after["undoable_proposal_id"] == resp["proposal"]["id"]
        assert {t["title"] for t in after["tasks"]} == {"Old", "New"}
        assert stamp(next(t for t in state(client)["tasks"] if t["id"] == old["id"])["scheduled_start"]) == stamp("2026-12-21T18:00:00+08:00")
        assert resp["assistant_message"]["model_name"] == "mote-deterministic-v1"
        assert state(client)["messages"][-1]["model_name"] == "mote-deterministic-v1"
        with client.app.state.database.transaction() as conn:
            raw_doc = conn.execute("SELECT data FROM messages WHERE id=?", (resp["assistant_message"]["id"],)).fetchone()[0]
            assert "model_name" not in raw_doc and "agent_name" not in raw_doc
        post(client, "schedule/undo")
        assert state(client)["tasks"] == [old] and not state(client)["can_undo"]

    # Default chat scheduling keeps a 60m task intact (no auto-split), honors '明天' + '下午', and leaves existing unlocked tasks put.
    fresh(client)
    client.patch("/api/preferences", json={"max_block_minutes": 45, "preferred_window": "evening"}).raise_for_status()
    tomorrow = schemas.local_now().date() + timedelta(days=1)
    keep = post(client, "tasks", {"title": "Existing", "scheduled_start": f"{tomorrow}T18:00:00+08:00", "estimated_minutes": 45})
    sat = post(client, "chat/send", {"content": "明天下午上sat课 一小时 加入计划表"})
    assert sat["proposal"]["status"] == "applied"
    by_title = {t["title"]: t for t in state(client)["tasks"]}
    assert by_title["Existing"]["scheduled_start"] == keep["scheduled_start"]
    added = [t for t in by_title.values() if t["id"] != keep["id"]]
    assert len(added) == 1 and added[0]["estimated_minutes"] == 60
    sat_start = datetime.fromisoformat(added[0]["scheduled_start"])
    assert sat_start.date() == tomorrow and 13 <= sat_start.hour < 18
    # Explicit split request still respects max_block_minutes.
    fresh(client)
    client.patch("/api/preferences", json={"max_block_minutes": 45, "preferred_window": "evening"}).raise_for_status()
    post(client, "chat/send", {"content": "明天下午写论文 一小时 帮我拆分"})
    assert [t["estimated_minutes"] for t in state(client)["tasks"]] == [45, 15]

    async def casual_during_edit(*args, **kwargs):
        with client.app.state.database.transaction(write=True) as conn:
            db.put_task(conn, schemas.Task(title="Concurrent"))
        return ("Just chatting!", [], rep)

    monkeypatch.setattr("backend.app.main.plan", casual_during_edit)
    resp = post(client, "chat/send", {"content": "你好"})
    assert resp["assistant_message"]["content"] == "Just chatting!"


@pytest.mark.parametrize("content", [
    "请添加明晚20分钟AI学习，不要超过21点",
    "帮我安排明晚AI学习20分钟，别超过九点",
    "Please add AI study tomorrow 20 min, don't go past 9pm",
    "Add AI study tomorrow 20 min, do not exceed 21:00",
    "Add AI study tomorrow 20 min, no later than 9pm",
])
def test_chat_end_limit_is_add_intent(content):
    from backend.app.agent_framework.adapters import chat_wants_tasks

    assert chat_wants_tasks(content)


@pytest.mark.parametrize("language, content", [
    ("zh", "不要添加任务"),
    ("zh", "别添加AI学习"),
    ("zh", "不用安排AI学习"),
    ("zh", "只是想聊聊AI学习计划"),
    ("zh", "不要超过21点"),
    ("zh", "请添加AI学习，不要超过21点，但不要添加任务"),
    ("zh", "明天有什么安排？"),
    ("en", "Please don't add AI study"),
    ("en", "Please don’t add AI study"),
    ("en", "Do not schedule AI study"),
    ("en", "Do not add AI study after 9pm"),
    ("en", "No need to add AI study"),
    ("en", "Don't go past 9pm"),
    ("en", "Add AI study, don't go past 9pm, but do not add a task"),
    ("en", "What is on my schedule?"),
])
def test_chat_end_limit_does_not_bypass_refusal_or_question(client, language, content):
    from backend.app.agent_framework.adapters import chat_wants_tasks

    fresh(client)
    post(client, "tasks", {"title": "Existing task"})
    before = state(client)["tasks"]
    assert not chat_wants_tasks(content)
    result = post(client, "chat/send", {"content": content, "language": language})
    assert result["proposal"] is None
    assert state(client)["tasks"] == before


@pytest.mark.parametrize("language, content, title", [
    ("zh", "请添加明晚20分钟AI学习，不要超过21点", "AI学习"),
    ("en", "Please add AI study tomorrow 20 min, don't go past 9pm", "AI study"),
])
@pytest.mark.parametrize("blocked", [False, True])
def test_chat_end_limit_is_deadline_and_preserves_calendar(client, monkeypatch, language, content, title, blocked):
    from datetime import timezone

    from backend.app import schemas

    now = datetime(2030, 1, 2, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(schemas, "local_now", lambda: now)
    fresh(client)
    start = now.replace(hour=18) + timedelta(days=1)
    deadline = start.replace(hour=21)
    existing = post(client, "tasks", {"title": "Existing appointment", "locked": blocked,
                                     "estimated_minutes": 180 if blocked else 30,
                                     "scheduled_start": start.isoformat()})
    result = post(client, "chat/send", {"content": content, "language": language})
    assert result["proposal"]["status"] == "applied"
    creates = [op for op in result["proposal"]["operations"] if op["op"] == "CREATE_TASK"]
    op, = creates
    assert op["title"] == title and op["estimated_minutes"] == 20
    assert op["fixed_start"] is None and stamp(op["deadline"]) == deadline
    tasks = state(client)["tasks"]
    assert existing in tasks
    task, = [t for t in tasks if t["id"] != existing["id"]]
    assert task["title"] == title and task["estimated_minutes"] == 20
    assert stamp(task["deadline"]) == deadline and not task["locked"]
    if blocked:
        assert task["scheduled_start"] is None and task["scheduled_end"] is None
        assert task["risk_flag"] == "conflict"
    else:
        assert stamp(existing["scheduled_end"]) <= stamp(task["scheduled_start"])
        assert start <= stamp(task["scheduled_start"]) < stamp(task["scheduled_end"]) <= deadline
        assert stamp(task["scheduled_end"]) - stamp(task["scheduled_start"]) == timedelta(minutes=20)
    assert post(client, "schedule/undo")["tasks"] == [existing]


@pytest.mark.parametrize("language, content", [
    ("zh", "请添加明晚20分钟AI学习，不要超过21点"),
    ("en", "Add AI study tomorrow for 20 minutes, do not go past 9pm"),
])
@pytest.mark.parametrize("repair", [False, True])
def test_chat_end_limit_enforcer_retries_or_rejects_missing_deadline(client, monkeypatch, language, content, repair):
    import json
    from datetime import timezone

    from backend.app import schemas
    from backend.app.agent_framework.adapters import WebhookMACPAdapter

    now = datetime(2030, 1, 2, 12, tzinfo=timezone.utc)
    deadline = now.replace(hour=21) + timedelta(days=1)
    monkeypatch.setattr(schemas, "local_now", lambda: now)
    feedbacks = []

    async def generate(self, context, request, feedback=None):
        feedbacks.append(feedback)
        op = {"op": "CREATE_TASK", "title": "AI study", "estimated_minutes": 20, "reason": "Requested"}
        if feedback:
            op["deadline"] = (deadline if repair else deadline + timedelta(hours=1)).isoformat()
        return json.dumps({"assistant_message": "OK", "pet_mood": "calm",
                           "pet_whisper": "OK", "operations": [op]})

    monkeypatch.setattr(WebhookMACPAdapter, "generate", generate)
    fresh(client)
    monkeypatch.setattr("backend.app.main.check_connection", connection_ok)
    agent = post(client, "agents?connect=true", {"name": "Test planner", "provider": "webhook_macp",
                                    "endpoint_url": "https://planner.test"})
    before = state(client)
    response = client.post("/api/chat/send", json={"content": content, "language": language, "agent_id": agent["id"]})
    assert len(feedbacks) == 2 and feedbacks[0] is None and "end limits" in feedbacks[1]
    if repair:
        assert response.status_code == 200 and response.json()["proposal"]["status"] == "applied"
        task, = state(client)["tasks"]
        assert stamp(task["deadline"]) == deadline and stamp(task["scheduled_end"]) <= deadline
    else:
        # Current chat keeps readable replies and explicitly reports that no
        # calendar change was made when the corrected answer is still invalid.
        assert response.status_code == 200 and response.json()["proposal"] is None
        notice = "No calendar changes" if language == "en" else "没有写入日历"
        assert notice in response.json()["assistant_message"]["content"]
        assert state(client)["tasks"] == before["tasks"]
