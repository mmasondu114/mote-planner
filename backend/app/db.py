"""SQLite unit of work. JSON columns store the same typed documents as MACP."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from threading import Lock

from .schemas import AgentConfig, ChatMessage, ScheduleProposal, Task, UserPreferences, local_now, new_id


DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "mote_planner.db"

TABLES = """
CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY CHECK (id=1), data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, data TEXT NOT NULL, api_key TEXT);
CREATE TABLE IF NOT EXISTS proposals (
    id TEXT PRIMARY KEY, data TEXT NOT NULL, baseline TEXT NOT NULL, source TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY, data TEXT NOT NULL, proposal_id TEXT REFERENCES proposals(id)
);
CREATE TABLE IF NOT EXISTS preview_requests (
    proposal_id TEXT PRIMARY KEY REFERENCES proposals(id) ON DELETE CASCADE,
    message_id TEXT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    options TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_generation (
    id INTEGER PRIMARY KEY CHECK (id=1), value INTEGER NOT NULL
);
INSERT OR IGNORE INTO chat_generation VALUES (1, 0);
CREATE TABLE IF NOT EXISTS retired_turns (message_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS chat_outbox (
    message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    attempt TEXT NOT NULL, error TEXT
);
CREATE TABLE IF NOT EXISTS message_meta (
    message_id TEXT PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    agent_name TEXT, model_name TEXT
);
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT, proposal_id TEXT NOT NULL REFERENCES proposals(id),
    tasks_json TEXT NOT NULL, preferences_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pet_meta (id INTEGER PRIMARY KEY CHECK (id=1), data TEXT NOT NULL);
"""


class MissingRecord(LookupError):
    pass


class StateChanged(ValueError):
    pass


class Database:
    def __init__(self, path=None):
        self.path = str(path or os.environ.get("MOTE_DB_PATH") or DEFAULT_PATH)
        self.memory = self.path == ":memory:"
        if self.memory:
            self.path = f"file:{new_id('mote')}?mode=memory&cache=shared"
        self._keeper = None
        self._initialized = False
        self._lock = Lock()

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None, uri=self.memory,
                               check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def initialize(self):
        with self._lock:
            if self._initialized:
                return
            if not self.memory:
                Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
            conn = self.connect()
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(TABLES)
                conn.execute("BEGIN IMMEDIATE")
                if not conn.execute("SELECT 1 FROM preferences").fetchone():
                    seed(conn, "fresh_onboarding")
                conn.commit()
                self._initialized = True
            finally:
                if self.memory and self._initialized:
                    self._keeper = conn
                else:
                    conn.close()

    @contextmanager
    def transaction(self, *, write=False):
        self.initialize()
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def close(self):
        with self._lock:
            if self._keeper is not None:
                self._keeper.close()
                self._keeper = None
            self._initialized = False


def tasks(conn):
    return [Task.model_validate_json(row[0]) for row in conn.execute("SELECT data FROM tasks ORDER BY rowid")]


def get_task(conn, task_id, *, expected_updated_at=None):
    row = conn.execute("SELECT data FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise MissingRecord("Task not found")
    task = Task.model_validate_json(row[0])
    if expected_updated_at is not None and task.updated_at != expected_updated_at:
        raise StateChanged("Task changed after it was shown. Refresh and review the latest version.")
    return task


def next_task_version(previous, now):
    # Consecutive writes can share a clock tick, or the local clock can move back.
    return max(now, previous.updated_at + timedelta(microseconds=1))


def put_task(conn, task):
    conn.execute("INSERT INTO tasks VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                 (task.id, task.model_dump_json()))


def preferences(conn):
    return UserPreferences.model_validate_json(conn.execute("SELECT data FROM preferences WHERE id=1").fetchone()[0])


def put_preferences(conn, prefs):
    conn.execute("INSERT OR REPLACE INTO preferences VALUES (1, ?)", (prefs.model_dump_json(),))


def pet_meta(conn):
    return json.loads(conn.execute("SELECT data FROM pet_meta WHERE id=1").fetchone()[0])


def put_pet_meta(conn, values):
    conn.execute("INSERT OR REPLACE INTO pet_meta VALUES (1, ?)", (json.dumps(values),))


def agent_with_key(conn, agent_id=None):
    active = preferences(conn).active_agent_id
    row = conn.execute("SELECT data,api_key FROM agents WHERE id=?", (agent_id or active,)).fetchone()
    if not row:
        raise MissingRecord("Agent not found")
    agent = AgentConfig.model_validate_json(row["data"])
    return agent.model_copy(update={"is_active": agent.id == active, "has_api_key": bool(row["api_key"])}), row["api_key"]


def agents(conn):
    active = preferences(conn).active_agent_id
    configs = []
    for row in conn.execute("SELECT data,api_key FROM agents ORDER BY rowid"):
        agent = AgentConfig.model_validate_json(row["data"])
        configs.append(agent.model_copy(update={"is_active": agent.id == active, "has_api_key": bool(row["api_key"])}))
    return configs


def put_agent(conn, agent, key):
    conn.execute("""INSERT INTO agents VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET
                    data=excluded.data, api_key=excluded.api_key""", (agent.id, agent.model_dump_json(), key))


def planning_signature(task_list, prefs):
    # Agent selection, onboarding timing, and UI layout/avatar prefs do not alter a reviewed schedule.
    rhythm = prefs.model_dump(exclude={
        "active_agent_id", "onboarding_seconds", "onboarding_completed",
        "week_start", "calendar_orientation", "timetable_orientation", "layout_preset",
        "avatar_id", "avatar_style", "custom_avatar_path",
        "click_effect", "click_effect_intensity", "pinned_avatars", "ui_mode",
    })
    payload = [[task.model_dump(mode="json") for task in task_list], rhythm]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def expire_previews(conn):
    # If a later undo restores the same content hash, the old card must still be reviewed again.
    conn.execute("""UPDATE proposals SET baseline=''
                    WHERE baseline<>'' AND json_extract(data, '$.status')='pending'""")


def get_proposal(conn, proposal_id):
    row = conn.execute("SELECT data FROM proposals WHERE id=?", (proposal_id,)).fetchone()
    if not row:
        raise MissingRecord("Proposal not found")
    return ScheduleProposal.model_validate_json(row[0])


def put_proposal(conn, proposal, baseline="", source="text"):
    document = proposal.model_dump(mode="json", exclude={"stale"})
    # Omission means "leave unchanged"; explicit null can clear a proposed slot.
    document["operations"] = [op.model_dump(mode="json", exclude_unset=True) for op in proposal.operations]
    conn.execute("""INSERT INTO proposals VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data""",
                 (proposal.id, json.dumps(document), baseline, source))


def message_json(message):
    # Older desktop builds read this document with extra fields forbidden.
    return message.model_dump_json(exclude={"proposal", "reply_status", "reply_error", "agent_name", "model_name"})


def put_message(conn, message):
    conn.execute("INSERT INTO messages VALUES (?,?,?)", (message.id, message_json(message),
                 message.proposal.id if message.proposal else None))
    if message.agent_name or message.model_name:
        conn.execute("INSERT OR REPLACE INTO message_meta VALUES (?,?,?)",
                     (message.id, message.agent_name, message.model_name))


def chat_generation(conn):
    return conn.execute("SELECT value FROM chat_generation WHERE id=1").fetchone()[0]


def clear_messages(conn):
    # Keep only opaque user turn IDs. A retry after clear (even after reopening)
    # must not recreate a task or resurrect an interrupted send.
    conn.execute("""INSERT OR IGNORE INTO retired_turns SELECT id FROM messages
                    WHERE json_extract(data, '$.role')='user'""")
    conn.execute("UPDATE chat_generation SET value=value+1 WHERE id=1")
    conn.execute("""UPDATE proposals SET data=json_set(data, '$.status', 'dismissed')
                    WHERE id IN (SELECT proposal_id FROM messages WHERE proposal_id IS NOT NULL)
                    AND json_extract(data, '$.status')='pending'""")
    conn.execute("DELETE FROM messages")


@contextmanager
def outgoing_chat(database, message_id, content, mode, attachment=None):
    """Commit the user's bubble before calling the provider, without holding a write lock."""
    if not message_id:
        yield None
        return
    message = ChatMessage(id=message_id, role="user", content=content, input_mode=mode,
                          attachment_preview=attachment)
    attempt = new_id("attempt")
    with database.transaction(write=True) as conn:
        if conn.execute("SELECT 1 FROM retired_turns WHERE message_id=?", (message_id,)).fetchone():
            raise StateChanged("这条消息已被清除，请重新发送新指令。")
        row = conn.execute("""SELECT m.data, o.attempt FROM messages m
                              LEFT JOIN chat_outbox o ON m.id=o.message_id WHERE m.id=?""", (message_id,)).fetchone()
        if row:
            old = ChatMessage.model_validate_json(row["data"])
            if (not row["attempt"] or old.role != "user" or old.content != content
                    or old.input_mode != mode or old.attachment_preview != attachment):
                raise StateChanged("这条消息已经处理或内容已变化，请刷新聊天。")
            # Move a retry to the end of the conversation, next to its eventual answer.
            conn.execute("DELETE FROM messages WHERE id=?", (message_id,))
        put_message(conn, message)
        conn.execute("INSERT INTO chat_outbox (message_id,attempt) VALUES (?,?)", (message_id, attempt))
    try:
        yield message, attempt
    except Exception as exc:
        from .agent_framework.adapters import AgentError

        error = str(exc) if isinstance(exc, (StateChanged, AgentError)) else "回复中断，请重试。"
        with database.transaction(write=True) as conn:
            conn.execute("UPDATE chat_outbox SET error=? WHERE message_id=? AND attempt=?",
                         (error[:300], message_id, attempt))
        raise


def finish_chat(conn, outgoing, user):
    if not outgoing:
        put_message(conn, user)
        return
    pending, attempt = outgoing
    # An earlier attempt or a cleared chat must never commit late calendar writes.
    changed = conn.execute("DELETE FROM chat_outbox WHERE message_id=? AND attempt=?", (pending.id, attempt))
    if not changed.rowcount:
        raise StateChanged("这次发送已取消或已有新回复，请刷新聊天。")
    user.id, user.created_at = pending.id, pending.created_at
    conn.execute("UPDATE messages SET data=? WHERE id=?", (message_json(user), user.id))


def messages(conn, limit=None):
    query = """SELECT m.data, p.data, p.baseline, o.attempt, o.error, mm.agent_name, mm.model_name FROM messages m
               LEFT JOIN proposals p ON p.id=m.proposal_id
               LEFT JOIN chat_outbox o ON m.id=o.message_id
               LEFT JOIN message_meta mm ON mm.message_id=m.id"""
    # Only completed exchanges belong in the model's recent context.
    rows = (conn.execute(query + " ORDER BY m.rowid") if limit is None
            else reversed(conn.execute(query + " WHERE o.attempt IS NULL ORDER BY m.rowid DESC LIMIT ?", (limit,)).fetchall()))
    history = []
    signature = None
    for document, proposal_json, baseline, attempt, error, agent_name, model_name in rows:
        message = ChatMessage.model_validate_json(document)
        message.agent_name = agent_name
        message.model_name = model_name
        if attempt:
            message.reply_status = "failed" if error is not None else "pending"
            message.reply_error = error or ""
        if proposal_json:
            proposal = ScheduleProposal.model_validate_json(proposal_json)
            if proposal.status == "pending":
                if signature is None:
                    signature = planning_signature(tasks(conn), preferences(conn))
                proposal.stale = baseline != signature or proposal.timing_expired()
            message.proposal = proposal
        history.append(message)
    return history


def undo_target(conn):
    row = conn.execute("SELECT proposal_id FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else None


def undo_state(conn):
    latest = undo_target(conn)
    return {"can_undo": latest is not None, "undoable_proposal_id": latest}


def can_undo(conn):
    return undo_target(conn) is not None


def save_preview_request(conn, proposal_id, user, request, agent_id):
    # Reference the original message. Never copy the prompt, history or provider credentials.
    options = {k: v for k, v in request.items() if k not in {"history", "content", "note"}}
    options["agent_id"] = agent_id
    if request["kind"] == "quick" and request.get("note"):
        options["has_note"] = True
    conn.execute("INSERT INTO preview_requests VALUES (?,?,?)",
                 (proposal_id, user.id, json.dumps(options, default=str)))


def preview_request(conn, proposal_id):
    row = conn.execute("""SELECT m.data, r.options FROM preview_requests r
                          JOIN messages m ON m.id=r.message_id WHERE r.proposal_id=?""",
                       (proposal_id,)).fetchone()
    if not row:
        raise StateChanged("Original request unavailable. Send a new request.")
    user = ChatMessage.model_validate_json(row[0])
    options = json.loads(row[1])
    if options["kind"] == "chat":
        options["content"] = user.content
    elif options.pop("has_note", False):
        options["note"] = user.content
    return user, options


def seed(conn, mode):
    clear_messages(conn)
    for table in ("message_meta", "snapshots", "proposals", "tasks", "preferences", "agents", "pet_meta"):
        conn.execute(f"DELETE FROM {table}")
    realistic = mode == "realistic_week"
    prefs = UserPreferences(onboarding_completed=realistic)
    put_preferences(conn, prefs)
    put_agent(conn, AgentConfig(id="agent_builtin", name="Mote Reference Planner", provider="builtin_reference",
                                description="Deterministic deadline and time-block planner.",
                                model_name="mote-deterministic-v1", last_benchmark_score=100), None)
    put_agent(conn, AgentConfig(id="agent_noisy", name="Unconstrained Noisy Agent (Demo)", provider="mock_noisy_agent",
                                description="Demonstrates MACP repairs on an unreliable planner.",
                                model_name="mock-noisy-v1"), None)
    now = local_now()
    meta = {}
    if realistic:
        from .scheduler import evaluate_risk

        start = now.replace(hour=18, minute=0, second=0, microsecond=0)
        if start < now:
            start += timedelta(days=1)
        # Evening slots include breaks, a fixed commitment and lighter work to pivot to.
        items = [
            ("tsk_lab", "Finish Statistics Lab Report", "study", "P0", "high", 15, 45, 1),
            ("tsk_piano", "Piano Practice", "life", "P2", "medium", 75, 30, 3),
            ("tsk_slides", "Draft Design Review Slides", "project", "P1", "high", 120, 45, 2),
            ("tsk_read", "Read Chapter 7", "study", "P3", "low", 180, 25, 4),
        ]
        for tid, title, category, priority, energy, offset, length, days in items:
            slot = start + timedelta(minutes=offset)
            deadline = max(slot + timedelta(hours=1), now + timedelta(days=days))
            task = Task(id=tid, title=title, category=category, priority=priority, energy_required=energy,
                        estimated_minutes=length, locked=tid == "tsk_piano", source="text",
                        scheduled_start=slot, scheduled_end=slot+timedelta(minutes=length),
                        deadline=deadline, created_at=now, updated_at=now)
            put_task(conn, evaluate_risk(task, now))
        meta = {"affinity": 120, "streak_days": 3, "last_activity_date": now.date().isoformat()}
    put_pet_meta(conn, meta)
    welcome = ("欢迎回来！实验报告快到期了。我已经帮你留好了钢琴练习的时间。" if realistic else
               "你好，我是 Mote。把挂心的几件事告诉我，我们一起安排第一天吧。")
    put_message(conn, ChatMessage(role="assistant", content=welcome, created_at=now))
