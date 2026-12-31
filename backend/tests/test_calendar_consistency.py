"""Conflicting desktop actions, expired previews and interrupted chat turns."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app import scheduler, schemas
from backend.app.agent_framework.adapters import BuiltinReferenceAdapter
from backend.app.main import create_app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("MOTE_DISABLE_LOCAL_CLI", "1")
    with TestClient(create_app(tmp_path / "calendar.db", auth_token="")) as client:
        yield client


def state(api):
    return api.get("/api/bootstrap", params={"schema_version": 2}).raise_for_status().json()


def post(api, route, **fields):
    return api.post("/api/" + route, json=fields).raise_for_status().json()


def send(api, text):
    return post(api, "chat/send", content=text, message_id="msg_" + uuid4().hex)["proposal"]


@pytest.mark.parametrize("method,suffix", [("PATCH", ""), ("POST", "/lock"), ("POST", "/complete"), ("DELETE", "")])
def test_stale_task_write_preserves_the_other_windows_undo(api, method, suffix):
    task = post(api, "tasks", title="英语作业")
    path = "/api/tasks/" + task["id"]
    version = {"expected_updated_at": task["updated_at"]}
    latest = api.patch(path, json={"title": "英语练习", "locked": True}, params=version).raise_for_status().json()
    batch = send(api, "添加整理作品集30分钟")
    before = state(api)
    assert latest in before["tasks"] and before["undoable_proposal_id"] == batch["id"]
    changes = {"json": {"title": "过时的内容"}} if method == "PATCH" else {}
    assert api.request(method, path + suffix, params=version, **changes).status_code == 409
    after = state(api)
    assert after["tasks"] == before["tasks"] and after["undoable_proposal_id"] == batch["id"]
    assert post(api, "schedule/undo", expected_proposal_id=batch["id"])["tasks"] == [latest]


def test_scheduler_and_manual_writes_cannot_reuse_the_same_clock_tick(api, monkeypatch):
    task = post(api, "tasks", title="英语作业")
    tick = datetime.fromisoformat(task["updated_at"])
    monkeypatch.setattr(schemas, "local_now", lambda: tick)
    monkeypatch.setattr(scheduler, "_now", lambda value: value or tick)
    proposal = send(api, "把英语作业推到明天")
    updated, = post(api, f"proposals/{proposal['id']}/apply")["tasks"]
    assert updated["scheduled_start"] and updated["updated_at"] != task["updated_at"]
    path = "/api/tasks/" + task["id"]
    old = api.patch(path, json={"locked": True}, params={"expected_updated_at": task["updated_at"]})
    assert old.status_code == 409
    good = api.patch(path, json={"locked": True}, params={"expected_updated_at": updated["updated_at"]})
    assert datetime.fromisoformat(good.raise_for_status().json()["updated_at"]) > datetime.fromisoformat(updated["updated_at"])


@pytest.mark.parametrize("kind", ["chat", "batch"])
def test_elapsed_slots_require_a_second_confirmation(api, monkeypatch, kind):
    clock = [datetime(2030, 10, 7, 9).astimezone()]
    monkeypatch.setattr(schemas, "local_now", lambda: clock[0])
    if kind == "chat":
        post(api, "tasks", title="英语作业")
        preview = send(api, "把英语作业推到明天")
        action = "refresh"
    else:
        preview = post(api, "tasks/batch/preview", drafts=[{"title": "英语作业"}],
                       start=(clock[0] + timedelta(hours=2)).isoformat())["proposal"]
        action = "replan"
    before = state(api)
    assert not before["messages"][-1]["proposal"]["stale"]
    clock[0] += timedelta(days=3)
    path = f"proposals/{preview['id']}/"
    assert state(api)["messages"][-1]["proposal"]["stale"]
    assert api.post("/api/" + path + "apply").status_code == 409
    new = post(api, path + action)["proposal"]
    assert new["id"] != preview["id"] and new["status"] == "pending"
    assert state(api)["tasks"] == before["tasks"] and not state(api)["can_undo"]
    applied = post(api, f"proposals/{new['id']}/apply")
    assert datetime.fromisoformat(applied["tasks"][0]["scheduled_start"]) >= clock[0]
    assert post(api, "schedule/undo", expected_proposal_id=new["id"])["tasks"] == before["tasks"]


def test_clear_and_reopen_retains_undo_but_revokes_previews_and_retries(api):
    turn = dict(content="添加英语作业45分钟", input_mode="voice", message_id="msg_" + uuid4().hex)
    first = post(api, "chat/send", **turn)["proposal"]
    card = post(api, "tasks/batch/preview", drafts=[{"title": "整理作品集"}])["proposal"]
    before = state(api)
    api.delete("/api/chat/messages").raise_for_status()
    with TestClient(create_app(api.app.state.database.path, auth_token="")) as other:
        assert other.post(f"/api/proposals/{card['id']}/apply").status_code == 409
        assert other.post("/api/chat/send", json=turn).status_code == 409
        assert state(other)["messages"] == [] and state(other)["tasks"] == before["tasks"]
        assert post(other, "schedule/undo", expected_proposal_id=first["id"])["tasks"] == []


def test_clear_while_model_runs_also_cancels_untracked_sends(api, monkeypatch):
    started, release = Event(), Event()
    original = BuiltinReferenceAdapter.generate

    async def delayed(*args, **kwargs):
        started.set()
        assert await asyncio.to_thread(release.wait, 8)
        return await original(*args, **kwargs)

    monkeypatch.setattr(BuiltinReferenceAdapter, "generate", delayed)
    with ThreadPoolExecutor(max_workers=1) as pool:
        reply = pool.submit(api.post, "/api/chat/send", json={"content": "添加英语作业45分钟"})
        try:
            assert started.wait(6)
            api.delete("/api/chat/messages").raise_for_status()
        finally:
            release.set()
        assert reply.result(timeout=10).status_code == 409
    result = state(api)
    assert not result["messages"] and not result["tasks"] and not result["can_undo"]


@pytest.mark.parametrize("content", [
    "不添加英语作业", "添加英语作业，算了", "添加英语作业，不对，是整理作品集",
    "添加英语作业，先别执行", "Add English homework, scratch that",
])
def test_retracted_voice_request_is_not_a_task(api, content):
    result = post(api, "chat/send", content=content, input_mode="voice")
    assert result["proposal"] is None and not state(api)["tasks"] and not state(api)["can_undo"]


@pytest.mark.parametrize("hint", ["不要添加英语作业", "把英语作业推到明天", "这是什么课？"])
def test_attachment_caption_is_not_an_implicit_creation(api, hint):
    result = post(api, "intake/image", filename="example.png", hint=hint, from_chat=True)
    assert result["proposal"] is None and not state(api)["tasks"] and not state(api)["can_undo"]
