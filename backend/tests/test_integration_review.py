"""Regression cases crossing the calendar, planner and chat review boundaries."""

from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("MOTE_DISABLE_LOCAL_CLI", "1")
    with TestClient(create_app(tmp_path / "review.db", auth_token="")) as client:
        yield client


def create(api, title, minutes=30, **extra):
    response = api.post("/api/tasks", json={"title": title, "estimated_minutes": minutes, **extra})
    response.raise_for_status()
    return response.json()


def chat(api, text):
    response = api.post("/api/chat/send", json={"message_id": "msg_" + uuid4().hex, "content": text})
    response.raise_for_status()
    return response.json()["proposal"]


def state(api):
    return api.get("/api/bootstrap").json()


def test_targeted_split_preserves_its_own_parts_and_unrelated_tasks(api):
    api.patch("/api/preferences", json={"daily_focus_minutes": 45}).raise_for_status()
    untouched = create(api, "整理作品集")
    target = create(api, "英语作业", 90)
    unchanged = state(api)["tasks"]
    result = api.post("/api/replan/quick", json={"signal": "push_tomorrow", "task_id": target["id"]})
    assert result.status_code == 200, result.text
    preview = result.json()["proposal"]
    assert preview["status"] == "pending" and state(api)["tasks"] == unchanged
    ids = {d["task_id"] for d in preview["diffs"]}
    assert len(ids) == 2 and target["id"] in ids and untouched["id"] not in ids
    applied = api.post("/api/proposals/" + preview["id"] + "/apply").json()
    assert untouched in applied["tasks"]
    parts = [t for t in applied["tasks"] if t["id"] in ids]
    assert sum(t["estimated_minutes"] for t in parts) == 90
    assert all(t["scheduled_start"] for t in parts)
    assert len({t["scheduled_start"][:10] for t in parts}) == 2
    undo = api.post("/api/schedule/undo", json={"expected_proposal_id": preview["id"]})
    assert undo.json()["tasks"] == unchanged


def test_stale_card_stays_stale_after_duplicate_is_removed(api):
    target = create(api, "英语作业")
    old = chat(api, "把英语作业推到明天")
    duplicate = create(api, "英语作业")
    assert state(api)["messages"][-1]["proposal"]["stale"]
    api.delete("/api/tasks/" + duplicate["id"]).raise_for_status()
    assert state(api)["tasks"] == [target]
    assert state(api)["messages"][-1]["proposal"]["stale"]
    path = "/api/proposals/" + old["id"]
    assert api.post(path + "/apply").status_code == 409
    fresh = api.post(path + "/refresh").json()["proposal"]
    assert fresh["id"] != old["id"] and fresh["status"] == "pending"
    assert not state(api)["can_undo"] and state(api)["tasks"] == [target]


def test_new_title_that_contains_an_existing_title_does_not_match_it(api):
    other = create(api, "作业")
    assert chat(api, "推迟英语作业30分钟") is None
    assert chat(api, "把英语作业推到明天") is None
    assert state(api)["tasks"] == [other] and not state(api)["can_undo"]


@pytest.mark.parametrize("text", [
    "把英语作业的优先级改成P0，同时添加画线框图30分钟",
    "删除英语作业，并添加画线框图30分钟",
])
def test_addition_and_change_are_dismissed_together(api, text):
    day = (datetime.now().astimezone() + timedelta(days=1)).replace(hour=20, minute=0, second=0, microsecond=0)
    target = create(api, "英语作业", scheduled_start=day.isoformat())
    preview = chat(api, text)
    assert preview["status"] == "pending" and len(preview["diffs"]) == 2
    assert state(api)["tasks"] == [target] and not state(api)["can_undo"]
    prefix = "/api/proposals/" + preview["id"]
    api.post(prefix + "/dismiss").raise_for_status()
    assert api.post(prefix + "/apply").status_code == 409
    assert state(api)["tasks"] == [target] and not state(api)["can_undo"]


@pytest.mark.parametrize("schema", ["1", "2"])
def test_explicit_bootstrap_version_and_undo_binding(tmp_path, monkeypatch, schema):
    monkeypatch.setenv("MOTE_DISABLE_LOCAL_CLI", "1")
    monkeypatch.setenv("MOTE_BOOTSTRAP_SCHEMA", schema)
    fields = {"tasks", "preferences", "pet", "messages", "agents", "can_undo"}
    with TestClient(create_app(tmp_path / "compat.db", auth_token="")) as api:
        assert set(state(api)) == (fields if schema == "1" else fields | {"undoable_proposal_id"})
        first = chat(api, "添加整理作品集30分钟")
        second = chat(api, "添加英语作业30分钟")
        v1 = api.get("/api/bootstrap?schema_version=1").json()
        v2 = api.get("/api/bootstrap?schema_version=2").json()
        assert set(v1) == fields and v1["can_undo"]
        assert v1["tasks"] == v2["tasks"] and v2["undoable_proposal_id"] == second["id"]
        assert api.get("/api/bootstrap?schema_version=3").status_code == 422
        assert api.post("/api/schedule/undo", json={"expected_proposal_id": first["id"]}).status_code == 409
        assert state(api)["tasks"] == v1["tasks"]
        assert api.post("/api/schedule/undo", json={"expected_proposal_id": second["id"]}).is_success
        assert api.get("/api/bootstrap?schema_version=2").json()["undoable_proposal_id"] == first["id"]
        reset = api.post("/api/demo/reset?schema_version=1", json={"mode": "fresh_onboarding"}).json()
        assert set(reset) == fields and not reset["tasks"]
        reset = api.post("/api/demo/reset?schema_version=2", json={"mode": "fresh_onboarding"}).json()
        assert reset["undoable_proposal_id"] is None


def test_manual_delete_only_accepts_the_confirmed_version(api):
    old = create(api, "英语作业")
    path = "/api/tasks/" + old["id"]
    new = api.patch(path, json={"title": "英语作业已交", "locked": True}).json()
    assert api.delete(path, params={"expected_updated_at": old["updated_at"]}).status_code == 409
    assert state(api)["tasks"] == [new]
    latest = api.patch(path, json={"locked": False}).json()
    assert api.delete(path, params={"expected_updated_at": latest["updated_at"]}).is_success
    assert not state(api)["tasks"]


@pytest.mark.parametrize("text", [
    "不要把英语作业添加到日历", "先不要在日历里新增英语作业", "请勿添加英语作业",
    "Please don't actually add English homework",
])
def test_negated_capture_does_not_schedule(api, text):
    other = create(api, "整理作品集")
    assert chat(api, text) is None
    assert "日历未改动" in state(api)["messages"][-1]["content"]
    assert state(api)["tasks"] == [other] and not state(api)["can_undo"]


def test_proposed_move_cannot_carry_an_unrequested_rename(api, monkeypatch):
    from backend.app.agent_framework.adapters import BuiltinReferenceAdapter
    from backend.app.schemas import AgentOperation

    other = create(api, "整理作品集")
    old = create(api, "英语作业")

    async def generate(self, context, request, feedback=None):
        from backend.app.agent_framework.protocol import AgentActionPlan

        op = AgentOperation(op="RESCHEDULE_TASK", task_id=old["id"], title="错误名称",
                            scheduled_start=context.now_iso + timedelta(days=1), reason="测试候选")
        return AgentActionPlan(assistant_message="核对", pet_mood="calm", pet_whisper="核对",
                               operations=[op]).model_dump_json(exclude_unset=True)

    monkeypatch.setattr(BuiltinReferenceAdapter, "generate", generate)
    assert chat(api, "把英语作业推到明天") is None
    assert state(api)["tasks"] == [other, old] and not state(api)["can_undo"]


def test_unchanged_part_of_mixed_preview_preserves_original_version(api):
    target = create(api, "英语作业")
    preview = chat(api, "把英语作业改名为英语作业，再添加整理作品集30分钟")
    assert preview["status"] == "pending" and [d["title"] for d in preview["diffs"]] == ["整理作品集"]
    saved = api.post("/api/proposals/" + preview["id"] + "/apply").json()
    assert target in saved["tasks"] and len(saved["tasks"]) == 2
    assert api.post("/api/schedule/undo", json={"expected_proposal_id": preview["id"]}).json()["tasks"] == [target]
