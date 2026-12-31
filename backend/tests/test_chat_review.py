"""Regression checks for typed chat previews, target selection and snapshot ownership."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.agent_framework.adapters import BuiltinReferenceAdapter
from backend.app.main import create_app


NAME = "整理作品集"
MOVE = "把整理作品集推到明天"
DELETE = "删除整理作品集"
ADD = "添加整理作品集30分钟"
WRONG = "把英语作业推到明天"
NEG = "不要把整理作品集推到明天"
QUESTION = "可以把整理作品集推到明天吗？"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MOTE_DISABLE_LOCAL_CLI", "1")
    with TestClient(create_app(tmp_path / "isolated.db", auth_token="")) as c:
        yield c


def post(c, path, **body):
    r = c.post("/api/" + path, json=body)
    assert r.status_code == 200, (r.status_code, r.text)
    return r.json()


def send(c, content, **kwargs):
    kwargs.setdefault("message_id", "msg_" + uuid4().hex)
    return post(c, "chat/send", content=content, **kwargs)["proposal"]


def seed(c, title=NAME, *, hour=18, locked=False, **extra):
    tomorrow = (datetime.now().astimezone() + timedelta(days=1)).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )
    return post(
        c,
        "tasks",
        title=title,
        estimated_minutes=30,
        scheduled_start=tomorrow.isoformat(),
        locked=locked,
        **extra,
    )


def boot(c):
    r = c.get("/api/bootstrap")
    r.raise_for_status()
    return r.json()


def tasks(c):
    return sorted(boot(c)["tasks"], key=lambda t: t["id"])


def stack(c):
    with c.app.state.database.transaction() as db:
        return [r[0] for r in db.execute("SELECT proposal_id FROM snapshots ORDER BY id")]


def fixed_reply(mp, *ops):
    """Replace only the candidate generator. Real parsing, policy, SQLite, and HTTP stay on."""

    async def generate(self, context, request, feedback=None):
        return json.dumps(
            dict(
                assistant_message="任务方案",
                pet_mood="calm",
                pet_whisper="一起看一下",
                operations=[dict(reason="测试候选操作", **op) for op in ops],
            )
        )

    mp.setattr(BuiltinReferenceAdapter, "generate", generate)


def update_case(c, mp, mixed=False):
    old = seed(c)
    ops = [dict(op="UPDATE_TASK", task_id=old["id"], title="整理交互作品集")]
    if mixed:
        ops.append(dict(op="CREATE_TASK", title="画线框图", estimated_minutes=30))
    fixed_reply(mp, *ops)
    text = "把整理作品集改名为整理交互作品集" + ("，再添加画线框图" if mixed else "")
    return old, send(c, text)


def pending(c, p, old):
    assert p and p["status"] == "pending", "An existing task must stay in preview"
    assert tasks(c) == [old] and stack(c) == []
    return "proposals/" + p["id"]


def test_pure_add_and_undo(client):
    p = send(client, ADD)
    assert p["status"] == "applied" and len(tasks(client)) == 1
    assert len(p["operations"]) >= 1 and stack(client) == [p["id"]]
    assert post(client, "schedule/undo", expected_proposal_id=p["id"])["tasks"] == []


def test_new_fixed_conflict_keeps_old_slot(client):
    old = seed(client, locked=True, hour=9)
    p = send(client, "添加明天上午九点打电话 15分钟", input_mode="voice")
    assert p["status"] == "applied" and old in tasks(client)
    (new,) = [t for t in tasks(client) if t["id"] != old["id"]]
    assert not new["scheduled_start"] and new["risk_flag"] == "conflict"
    assert post(client, "schedule/undo")["tasks"] == [old]


def test_move_cancel(client):
    old = seed(client)
    key = pending(client, send(client, MOVE), old)
    assert post(client, key + "/dismiss")["proposal"]["status"] == "dismissed"
    assert tasks(client) == [old] and not stack(client)
    assert client.post("/api/" + key + "/apply").status_code == 409


def test_delete_label_apply_restore(client):
    old = seed(client, notes="不可丢失", priority="P1")
    p = send(client, DELETE)
    key = pending(client, p, old)
    assert p["diffs"][0]["change_type"] == "deleted"
    assert post(client, key + "/apply")["tasks"] == [] and stack(client) == [p["id"]]
    assert post(client, "schedule/undo", expected_proposal_id=p["id"])["tasks"] == [old]
    assert boot(client)["messages"][-1]["proposal"]["status"] == "undone"


@pytest.mark.parametrize("mixed", [False, True], ids=["update", "mixed"])
def test_candidate_edit_is_a_single_batch(client, monkeypatch, mixed):
    old, p = update_case(client, monkeypatch, mixed)
    key = pending(client, p, old)
    post(client, key + "/apply")
    by_id = {t["id"]: t["title"] for t in tasks(client)}
    assert by_id[old["id"]] == "整理交互作品集" and len(by_id) == 1 + int(mixed)
    assert len(stack(client)) == 1 and post(client, "schedule/undo")["tasks"] == [old]


@pytest.mark.parametrize(
    "msg",
    [NEG, WRONG, MOVE, "明天有什么安排？", "不要删除整理作品集", QUESTION],
    ids=["negated", "missing", "duplicate", "query", "negative-delete", "question"],
)
def test_no_write_without_intent_and_target(client, msg):
    seed(client)
    if msg == MOVE:
        seed(client, hour=20)
    before = tasks(client)
    p = send(client, msg)
    assert tasks(client) == before and not stack(client)
    assert p is None or (msg == QUESTION and p["status"] == "pending")


@pytest.mark.parametrize("duplicate", [False, True], ids=["locked", "duplicate"])
def test_delete_does_not_guess(client, duplicate):
    seed(client, locked=not duplicate)
    if duplicate:
        seed(client, hour=20)
    before = tasks(client)
    assert send(client, DELETE) is None and tasks(client) == before and not stack(client)
    msg = boot(client)["messages"][-1]["content"]
    assert any(word in msg for word in (("哪", "同名", "选择") if duplicate else ("锁定", "解锁")))


def test_part_title_cannot_authorize_deletion(client, monkeypatch):
    seed(client)
    part = seed(client, title=NAME + " (part 2)", hour=20)
    before = tasks(client)
    fixed_reply(monkeypatch, dict(op="DELETE_TASK", task_id=part["id"]))
    assert send(client, "明天有什么安排？") is None
    assert tasks(client) == before and not stack(client)


def test_double_apply_one_snapshot(client):
    old = seed(client)
    p = send(client, DELETE)
    key = pending(client, p, old)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: post(client, key + "/apply"), range(2)))
    assert all(x["proposal"]["status"] == "applied" for x in responses)
    assert not tasks(client) and stack(client) == [p["id"]]
    assert post(client, "schedule/undo")["tasks"] == [old]
    assert not post(client, "schedule/undo")["undone"]


def test_stale_chat_blocks_apply(client):
    old = seed(client)
    key = pending(client, send(client, MOVE), old)
    client.patch("/api/tasks/" + old["id"], json={"notes": "新版本"}).raise_for_status()
    assert boot(client)["messages"][-1]["proposal"]["stale"]
    assert client.post("/api/" + key + "/apply").status_code == 409
    assert tasks(client)[0]["notes"] == "新版本" and not stack(client)


def test_block_wrong_undo_target_and_replay(client):
    a = send(client, ADD)
    first = tasks(client)
    b = send(client, "添加做线框图30分钟")
    both = tasks(client)
    assert stack(client) == [a["id"], b["id"]]

    def undo(pid):
        return client.post("/api/schedule/undo", json={"expected_proposal_id": pid})

    assert undo(a["id"]).status_code == 409 and tasks(client) == both
    assert undo(b["id"]).json()["undone"] and tasks(client) == first
    assert undo(b["id"]).status_code == 409 and stack(client) == [a["id"]]


def test_manual_edit_invalidates_old_snapshot(client):
    send(client, ADD)
    original = tasks(client)[0]
    client.patch("/api/tasks/" + original["id"], json={"notes": "刚刚改动"}).raise_for_status()
    assert not stack(client) and not post(client, "schedule/undo")["undone"]
    assert tasks(client)[0]["notes"] == "刚刚改动"


def test_empty_update_no_proposal(client, monkeypatch):
    old = seed(client)
    fixed_reply(monkeypatch, dict(op="UPDATE_TASK", task_id=old["id"], title=NAME))
    assert send(client, "把整理作品集的名称设置为整理作品集") is None
    assert tasks(client) == [old] and not stack(client)


def test_deadline_conflict_preserves_existing_slot(client):
    send(client, "添加明天整理作品集30分钟")
    before, saved = tasks(client), stack(client)
    p = send(client, MOVE)
    assert tasks(client) == before and stack(client) == saved
    assert p is None or (p["status"] == "pending" and any(d["risk_flag"] == "conflict" for d in p["diffs"]))


def test_quick_stale_flag(client):
    old = seed(client)
    p = post(client, "replan/quick", signal="push_tomorrow", task_id=old["id"])["proposal"]
    assert p["status"] == "pending"
    client.patch("/api/tasks/" + old["id"], json={"notes": "changed"}).raise_for_status()
    assert boot(client)["messages"][-1]["proposal"]["stale"]
    assert client.post("/api/proposals/" + p["id"] + "/apply").status_code == 409


@pytest.mark.parametrize("quick", [False, True], ids=["typed", "shortcut"])
def test_refresh_keeps_proposal_pending_and_manual_changes(client, quick):
    old = seed(client)
    p = (
        post(client, "replan/quick", signal="push_tomorrow", task_id=old["id"])["proposal"]
        if quick
        else send(client, MOVE)
    )
    key = pending(client, p, old)
    client.patch("/api/tasks/" + old["id"], json={"notes": "latest"}).raise_for_status()
    before = tasks(client)
    assert p["refreshable"] and boot(client)["messages"][-1]["proposal"]["stale"]
    new = post(client, key + "/refresh")["proposal"]
    assert new["id"] != p["id"] and not new["stale"]
    newer = pending(client, new, before[0])
    for endpoint in ("/apply", "/refresh"):
        assert client.post("/api/" + key + endpoint).status_code == 409
    proposals = [m["proposal"] for m in boot(client)["messages"] if m["proposal"]]
    assert len(proposals) == 2 and proposals[0]["replaced_by"] == new["id"]
    after = post(client, newer + "/apply")
    assert after["undoable_proposal_id"] == new["id"]
    assert after["tasks"][0]["notes"] == "latest"
    assert post(client, "schedule/undo", expected_proposal_id=new["id"])["tasks"] == before


def test_refresh_never_retargets_recreated_title_or_cleared_chat(client):
    old = seed(client)
    key = pending(client, send(client, DELETE), old)
    client.delete("/api/tasks/" + old["id"]).raise_for_status()
    replacement = seed(client)
    assert client.post("/api/" + key + "/refresh").status_code == 409
    key = pending(client, send(client, DELETE), replacement)
    client.delete("/api/chat/messages").raise_for_status()
    assert client.post("/api/" + key + "/refresh").status_code == 409
    assert tasks(client) == [replacement] and not stack(client)


def test_duplicate_id_disambiguation_and_text_confirmation(client):
    a = seed(client)
    b = seed(client, hour=20)
    assert send(client, DELETE) is None
    p = send(client, "删除 " + a["id"])
    assert p["status"] == "pending" and [d["task_id"] for d in p["diffs"]] == [a["id"]]
    assert send(client, "写入") is None and len(tasks(client)) == 2 and not stack(client)
    assert post(client, "proposals/" + p["id"] + "/apply")["tasks"] == [b]


@pytest.mark.parametrize(
    "text",
    [
        "把英语作业推到明天",
        "把作业推到明天吗？",
        "不要把作业推到明天",
        "删除英语作业",
        "Don't move 作业 to tomorrow",
        "Move 英语作业 to tomorrow",
    ],
)
def test_no_match_by_substring_or_negation(client, text):
    t = seed(client, title="作业")
    assert send(client, text) is None and tasks(client) == [t] and not stack(client)


def test_builtin_mixed_commit_and_cancel(client):
    old = seed(client)
    text = "把整理作品集改名为整理交互作品集，并添加画线框图"
    key = pending(client, send(client, text), old)
    post(client, key + "/dismiss")
    key = pending(client, send(client, text), old)
    after = post(client, key + "/apply")
    assert {t["title"] for t in after["tasks"]} == {"整理交互作品集", "画线框图"}
    assert len(stack(client)) == 1 and post(client, "schedule/undo")["tasks"] == [old]


def test_unrequested_part_delete_drops_other_changes_too(client, monkeypatch):
    old = seed(client)
    part = seed(client, title=NAME + " (part 2)", hour=20)
    before = tasks(client)
    fixed_reply(
        monkeypatch,
        dict(op="UPDATE_TASK", task_id=old["id"], estimated_minutes=60),
        dict(op="DELETE_TASK", task_id=part["id"]),
    )
    assert send(client, "把整理作品集的优先级改成 P0") is None
    assert tasks(client) == before and not stack(client)


def test_incomplete_mixed_request_does_not_commit_only_the_addition(client, monkeypatch):
    old = seed(client)
    fixed_reply(monkeypatch, dict(op="CREATE_TASK", title="画线框图", estimated_minutes=15))
    assert send(client, "添加画线框图，顺便把整理作品集推到明天") is None
    assert tasks(client) == [old] and not stack(client)
