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
    assert set(data) == {"tasks", "preferences", "pet", "messages", "agents", "can_undo"}
    # Default boot starts clean with zero example tasks.
    assert data["tasks"] == [] and not data["preferences"]["onboarding_completed"]
    assert data["preferences"]["week_start"] == "sunday"
    assert data["preferences"]["calendar_orientation"] == "vertical"
    assert data["preferences"]["timetable_orientation"] == "vertical"
    assert data["preferences"]["avatar_id"] == "ai_deepseek"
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


def test_chat_and_custom_agent_lifecycle(client):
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
