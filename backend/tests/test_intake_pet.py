import asyncio
import base64
from datetime import datetime, timedelta
from io import BytesIO

import pytest
from PIL import Image, PngImagePlugin

from backend.app import db, intake, pet_engine
from backend.app.schemas import AgentConfig, Task


NOW = datetime.fromisoformat("2026-11-28T10:00:00+08:00")


def test_bilingual_intake_preserves_qualifiers_and_weekday():
    drafts = intake.parse_tasks(
        "明天晚上十点前交实验报告，1.5小时；下周二复习期末考试四十五分钟；"
        "Urgent project slides by Friday at 3 pm, for 2h and buy groceries in 2 days 30min", now=NOW)
    assert [d.title for d in drafts] == ["交实验报告", "复习期末考试", "project slides", "buy groceries"]
    assert [d.category for d in drafts] == ["study", "exam", "project", "life"]
    assert [d.estimated_minutes for d in drafts] == [90, 45, 120, 30]
    assert [d.deadline.strftime("%m-%d %H:%M") for d in drafts] == [
        "11-29 22:00", "12-01 23:59", "12-04 15:00", "11-30 23:59"]
    assert drafts[1].priority == "P1" and drafts[2].priority == "P0"
    assert drafts[1].energy_required == "high" and drafts[-1].energy_required == "low"


def test_compound_durations_stay_with_the_task():
    drafts = intake.parse_tasks(
        "周三下午三点前交汇报，预计用时一个半小时，P1；读书半个小时；准备课件两个半小时；"
        "复习一小时半；明晚八点半前看论文一个小时三十分钟；Study 1h30m", now=NOW)
    assert [(d.title, d.estimated_minutes) for d in drafts] == [
        ("交汇报", 90), ("读书", 30), ("准备课件", 150), ("复习", 90), ("看论文", 90), ("Study", 90)]
    assert drafts[0].priority == "P1" and drafts[0].deadline.hour == 15
    assert drafts[4].deadline.strftime("%H:%M") == "20:30"


def test_explicit_ranges_keep_dates_and_do_not_turn_into_deadlines():
    drafts = intake.parse_tasks("明天下午三点到四点半开会；周五 23:00-01:00 维护；Call tomorrow from 9 am to 10 am", now=NOW)
    assert [d.title for d in drafts] == ["开会", "维护", "Call"]
    assert [d.fixed_start.strftime("%m-%d %H:%M") for d in drafts] == ["11-29 15:00", "12-04 23:00", "11-29 09:00"]
    assert [d.estimated_minutes for d in drafts] == [90, 120, 60]
    assert all(d.deadline is None for d in drafts)
    dated = intake.parse_tasks("2029-04-03下午三点到四点项目例会", now=NOW)[0]
    assert dated.title == "项目例会" and dated.fixed_start.strftime("%Y-%m-%d %H:%M") == "2029-04-03 15:00"


def test_time_priority_and_missing_deadline():
    drafts = intake.parse_tasks("P3 read tonight 10pm 45m, 周日打扫房间30分钟和后天买菜，复习考试", now=NOW)
    assert [(d.priority, d.deadline and d.deadline.day) for d in drafts] == [
        ("P3", 28), ("P2", 29), ("P2", 30), ("P1", None)]
    assert drafts[0].deadline.hour == 22
    assert drafts[0].confidence > drafts[-1].confidence


def image_bytes(fmt="PNG", **kwargs):
    with BytesIO() as output:
        Image.new("RGB", (16, 11), "white").save(output, fmt, **kwargs)
        return output.getvalue()


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_image_embedded_task_text(fmt):
    text = "Review lecture tomorrow 45m; Buy notebooks today 15m"
    if fmt == "PNG":
        info = PngImagePlugin.PngInfo()
        info.add_text("Description", text)
        data = image_bytes(pnginfo=info)
    else:
        exif = Image.Exif()
        exif[270] = text
        data = image_bytes(fmt, exif=exif)
    extracted, tasks = asyncio.run(intake.extract_tasks_from_image("IMG_0024", data, now=NOW))
    assert extracted == text
    assert [task.estimated_minutes for task in tasks] == [45, 15]
    assert [task.title for task in tasks] == ["Review lecture", "Buy notebooks"]


def test_image_validation_and_editable_suggestions():
    image = image_bytes()
    encoded = "data:image/png;base64," + base64.b64encode(image).decode()
    assert intake.decode_image_base64(encoded) == image
    with pytest.raises(ValueError):
        intake.decode_image_base64("invalid?")
    with pytest.raises(ValueError):
        asyncio.run(intake.extract_tasks_from_image("broken.png", b"bad data"))
    text, drafts = asyncio.run(intake.extract_tasks_from_image("syllabus.png", image, language="en"))
    assert "PNG 16×11" in text and "Suggested checklist" in text
    assert len(drafts) == 3 and all(d.confidence < .5 and d.deadline is None for d in drafts)
    text, drafts = asyncio.run(intake.extract_tasks_from_image("read_chapter_4_tomorrow.png", now=NOW))
    assert drafts[0].deadline.day == 29 and drafts[0].title == "read chapter 4"


def test_external_vision_and_offline_fallback(monkeypatch):
    from backend.app.agent_framework import adapters

    data = image_bytes()
    config = AgentConfig(id="vision", name="Vision", provider="openai_compatible", endpoint_url="https://vision.test")
    async def vision(agent, key, image, mime, hint, language):
        assert agent.id == config.id and key == "key" and image == data and mime == "image/png"
        return "Read Chapter 9 by Friday 45m"

    monkeypatch.setattr(adapters, "extract_vision_text", vision)
    text, drafts = asyncio.run(intake.extract_tasks_from_image("scan.png", data, agent=config, api_key="key", now=NOW))
    assert "Chapter 9" in text and drafts[0].title == "Read Chapter 9"

    async def offline(*args):
        raise adapters.AgentError("Offline")

    monkeypatch.setattr(adapters, "extract_vision_text", offline)
    _, drafts = asyncio.run(intake.extract_tasks_from_image("scan.png", data, "明天复习 45分钟", agent=config, now=NOW))
    assert drafts[0].title == "复习" and drafts[0].deadline.day == 29


def test_pet_events_stats_and_streak_are_persistent():
    database = db.Database(":memory:")
    try:
        with database.transaction(write=True) as conn:
            db.seed(conn, "fresh_onboarding")
            assert pet_engine.get_pet_state(conn, NOW).mood == "thinking"
            db.put_task(conn, Task(id="work", title="Report", deadline=NOW+timedelta(hours=3)))
            db.put_task(conn, Task(id="old", title="Essay", deadline=NOW-timedelta(days=1)))
            db.put_task(conn, Task(id="finished", title="Laundry", status="done", updated_at=NOW))
            state = pet_engine.get_pet_state(conn, NOW)
            assert state.mood == "alert" and state.stats.model_dump() == {
                "total_open": 2, "due_within_24h": 1, "overdue": 1, "completed_today": 1}
            assert pet_engine.interact(conn, "pat", NOW).mood == "cheering"
            assert pet_engine.interact(conn, "nudge", NOW).mood == "thinking"
            focused = pet_engine.interact(conn, "focus_start", NOW)
            assert focused.mood == "focused" and focused.suggested_action.action_type == "focus_end"
            assert pet_engine.interact(conn, "focus_start", NOW).affinity == focused.affinity
        with database.transaction(write=True) as conn:
            ended = pet_engine.interact(conn, "focus_end", NOW + timedelta(days=1))
            assert ended.mood == "cheering" and ended.streak_days == 2
            assert pet_engine.interact(conn, "focus_end", NOW + timedelta(days=1)).affinity == ended.affinity
            assert pet_engine.get_pet_state(conn, NOW + timedelta(days=3)).streak_days == 0
            db.put_preferences(conn, db.preferences(conn).model_copy(update={"energy_mode": "low_energy"}))
            assert pet_engine.get_pet_state(conn, NOW + timedelta(days=3)).mood == "cozy_tired"
    finally:
        database.close()


def test_completed_today_uses_completion_time_after_edit():
    database = db.Database(":memory:")
    try:
        with database.transaction(write=True) as conn:
            db.seed(conn, "fresh_onboarding")
            tomorrow = NOW + timedelta(days=1)
            item = Task(title="Submit report", status="done", updated_at=NOW)
            db.put_task(conn, item)
            pet_engine.record_completion(conn, NOW, task_id=item.id)
            db.put_task(conn, item.model_copy(update={"notes": "Reviewed", "updated_at": tomorrow}))
            assert pet_engine.get_pet_state(conn, tomorrow).stats.completed_today == 0
    finally:
        database.close()


def test_community_personas_and_v4_preferences_preserve_planning_signature():
    database = db.Database(":memory:")
    try:
        with database.transaction(write=True) as conn:
            db.seed(conn, "fresh_onboarding")
            p0 = db.preferences(conn)
            assert p0.ui_mode == "standard"
            sig0 = db.planning_signature([], p0)
            p1 = p0.model_copy(
                update={
                    "ui_mode": "companion",
                    "avatar_id": "ai_grok",
                    "avatar_style": "chibi",
                    "click_effect": "petals",
                    "pinned_avatars": ["ai_deepseek", "ai_claude", "ai_grok"],
                }
            )
            db.put_preferences(conn, p1)
            assert db.planning_signature([], db.preferences(conn)) == sig0
            state_grok = pet_engine.get_pet_state(conn, NOW)
            assert state_grok.whisper != pet_engine.persona_whisper("ai_deepseek", "thinking")[0]
            pat_grok = pet_engine.interact(conn, "pat", NOW)
            assert pat_grok.whisper != pet_engine.persona_whisper("ai_deepseek", "pat")[0]
            assert "娘" not in pat_grok.whisper
            # All 10 ZipZipPipe AI-chans have distinct non-empty persona whispers
            for aid in (
                "ai_deepseek", "ai_claude", "ai_chatgpt", "ai_gemini", "ai_grok",
                "ai_kimi", "ai_glm", "ai_qwen", "ai_doubao", "ai_minimax",
            ):
                zh, en = pet_engine.persona_whisper(aid, "calm")
                assert zh and en
    finally:
        database.close()


def test_local_agent_discovery_quick_connect_and_v5_prefs(monkeypatch):
    from backend.app.schemas import ConnectionCheck
    from backend.app.agent_framework import discovery

    async def connected(agent, key):
        assert agent.id == "agent_local_codex"
        return ConnectionCheck(status="ok")

    monkeypatch.setattr(discovery, "_find_cli", lambda name, *args, **kwargs: "codex.cmd" if name == "codex" else None)
    monkeypatch.setattr("backend.app.main.check_connection", connected)
    from fastapi.testclient import TestClient
    from backend.app.main import create_app

    client = TestClient(create_app(":memory:"))
    try:
        disc = client.get("/api/agents/discover")
        assert disc.status_code == 200
        tools = disc.json()["tools"]
        tool_ids = {t["tool_id"] for t in tools}
        assert "codex" in tool_ids and "chatgpt" not in tool_ids
        assert all(t["detected"] for t in tools)

        qc = client.post("/api/agents/quick-connect", json={"tool_id": "chatgpt"})
        assert qc.status_code == 200
        data = qc.json()
        assert data["active_agent_id"] == "agent_local_codex"
        assert any(a["id"] == "agent_local_codex" and a["is_active"] for a in data["agents"])

        # v5 click intensity & layout preset preferences persist cleanly
        patch = client.patch(
            "/api/preferences",
            json={"click_effect_intensity": "high", "layout_preset": "companion_left", "ui_mode": "companion"},
        )
        assert patch.status_code == 200
        prefs = patch.json()["preferences"]
        assert prefs["click_effect_intensity"] == "high"
        assert prefs["layout_preset"] == "companion_left"
        assert prefs["ui_mode"] == "companion"
    finally:
        client.close()


def test_intake_zh_date_and_quantifier_edge_cases():
    dec = datetime.fromisoformat("2026-12-19T09:47:00+08:00")
    assert intake.parse_tasks("1月5号交论文", "zh", dec)[0].deadline.strftime("%Y-%m-%d") == "2027-01-05"
    assert intake.parse_tasks("明早9点开会", "zh", dec)[0].deadline.strftime("%Y-%m-%d %H:%M") == "2026-12-20 09:00"
    assert intake.parse_tasks("后晚8点跑步", "zh", dec)[0].deadline.strftime("%Y-%m-%d %H:%M") == "2026-12-21 20:00"
    late = intake.parse_tasks("明天晚上10点到12点复习", "zh", dec)[0]
    assert late.fixed_start.strftime("%Y-%m-%d %H:%M") == "2026-12-20 22:00" and late.estimated_minutes == 120
    for text in ("买一点点奶茶", "做一点作业", "第一点复盘", "一点点奶茶", "一点作业", "做一点"):
        assert intake.parse_tasks(text, "zh", dec)[0].deadline is None
    assert intake.parse_tasks("下午一点开会", "zh", dec)[0].deadline.hour == 13
    assert intake.parse_tasks("一点半开会", "zh", dec)[0].deadline.strftime("%H:%M") == "01:30"
