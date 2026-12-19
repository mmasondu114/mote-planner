from datetime import datetime, timedelta

import pytest

from backend.app import db, scheduler
from backend.app.schemas import AgentOperation, ComplianceReport, ScheduleProposal, Task, UserPreferences


NOW = datetime.fromisoformat("2026-11-28T08:00:00+08:00")
MINUTE = timedelta(minutes=1)


def task(task_id, minutes=30, offset=None, **fields):
    start = NOW + offset * MINUTE if offset is not None else None
    return Task(id=task_id, title=task_id, estimated_minutes=minutes, scheduled_start=start,
                scheduled_end=start + minutes * MINUTE if start else None,
                created_at=NOW, updated_at=NOW, **fields)


def test_blocks_preserve_minutes_and_compete_by_priority_around_fixed_time():
    prefs = UserPreferences(preferred_window="morning", daily_focus_minutes=100,
                            max_block_minutes=40, break_minutes=10)
    fixed = task("fixed", 20, 40, locked=True)
    later = task("later", 35, priority="P1", deadline=NOW + timedelta(days=3))
    urgent = task("urgent", 125, priority="P0", deadline=NOW + timedelta(days=2))
    tasks = [later, fixed, urgent]
    ops = scheduler.schedule_tasks(tasks, prefs, NOW, split_blocks=True)
    assert ops == scheduler.schedule_tasks(tasks, prefs, NOW, split_blocks=True)
    result, _ = scheduler.project_operations(tasks, prefs, ops, NOW)
    assert next(t for t in result if t.id == fixed.id) == fixed
    assert next(t for t in result if t.id == urgent.id).scheduled_start == NOW
    pieces = [t for t in result if t.title.startswith("urgent")]
    assert sum(t.estimated_minutes for t in pieces) == 125
    assert max(t.estimated_minutes for t in pieces) <= 40
    assert all(t.scheduled_end <= t.deadline for t in result if t.deadline)
    assert all(t.scheduled_start.date() == NOW.date() for t in pieces[:1])
    assert scheduler.schedule_violations(result, prefs, NOW, enforce_max_block=True) == {}
    # Tightening block length may split an original that already has a stored remainder.
    shorter = prefs.model_copy(update={"max_block_minutes": 20})
    new_ops = scheduler.schedule_tasks(result, shorter, NOW, split_blocks=True)
    shortened, _ = scheduler.project_operations(result, shorter, new_ops, NOW)
    assert sum(t.estimated_minutes for t in shortened) == sum(t.estimated_minutes for t in tasks)
    assert not scheduler.schedule_violations(shortened, shorter, NOW, enforce_max_block=True)
    # By default (split_blocks=False), a 60m task stays intact even when max_block_minutes=45.
    intact_ops = scheduler.schedule_tasks([task("sat", 60)], prefs, NOW)
    intact, _ = scheduler.project_operations([task("sat", 60)], prefs, intact_ops, NOW)
    assert len(intact) == 1 and intact[0].estimated_minutes == 60


def test_infeasible_deadline_leaves_the_unplaced_remainder_visible():
    prefs = UserPreferences(preferred_window="08:00-09:00", daily_focus_minutes=60,
                            max_block_minutes=60, break_minutes=0)
    original = task("report", 100, deadline=NOW + timedelta(minutes=50))
    ops = scheduler.schedule_tasks([original], prefs, NOW)
    projected, _ = scheduler.project_operations([original], prefs, ops, NOW)
    assert len(projected) == 2
    booked, remainder = projected
    assert booked.scheduled_end == booked.deadline
    assert booked.estimated_minutes + remainder.estimated_minutes == 100
    assert remainder.scheduled_start is None
    assert remainder.risk_flag == "conflict" and "deadline" in remainder.risk_reason
    diffs = scheduler.compute_proposal_diffs([original], prefs, ops, NOW)
    assert {d.change_type for d in diffs} == {"split", "conflict_flagged"}


def test_explicit_null_clears_a_deadline_and_slot_but_omission_preserves_them():
    prefs = UserPreferences()
    original = task("paper", offset=60, deadline=NOW + timedelta(days=1))
    keep = AgentOperation(op="UPDATE_TASK", task_id="paper", notes="Use blue ink")
    changed, _ = scheduler.project_operations([original], prefs, [keep], NOW)
    assert changed[0].deadline == original.deadline and changed[0].scheduled_end == original.scheduled_end
    clear = AgentOperation(op="UPDATE_TASK", task_id="paper", scheduled_start=None, deadline=None)
    cleared, _ = scheduler.project_operations(changed, prefs, [clear], NOW)
    assert cleared[0].deadline is None and cleared[0].scheduled_start is None and cleared[0].scheduled_end is None


@pytest.mark.parametrize(("hours", "end", "flag"), [
    (-1, None, "overdue"), (24, None, "tight"), (48, None, "tight"),
    (49, None, "none"), (2, 150, "conflict"),
])
def test_risk_boundary(hours, end, flag):
    sample = task("work", offset=None if end is None else end - 30,
                  deadline=NOW + timedelta(hours=hours))
    computed = scheduler.evaluate_risk(sample, NOW)
    assert computed.risk_flag == flag
    assert bool(computed.risk_reason) == (flag != "none")


def test_quick_signals_use_available_time_and_explicit_targets():
    prefs = UserPreferences(preferred_window="morning", break_minutes=10)
    heavy = task("heavy", 30, 30, energy_required="high")
    fixed = task("fixed", 30, 90, locked=True)
    light = task("light", 20, 160, energy_required="low")
    tasks = [heavy, fixed, light]

    def simulate(signal, **args):
        ops = scheduler.quick_operations(tasks, prefs, {"signal": signal, **args}, NOW)
        projected, proposed_prefs = scheduler.project_operations(tasks, prefs, ops, NOW)
        assert next(t for t in projected if t.id == "fixed") == fixed
        assert not scheduler.schedule_violations(projected, proposed_prefs, NOW)
        return {t.id: t for t in projected}, proposed_prefs

    late, _ = simulate("running_late", minutes_delta=10)
    assert late["heavy"].scheduled_start == heavy.scheduled_start + 10 * MINUTE
    assert late["light"].scheduled_start == light.scheduled_start + 10 * MINUTE
    early, _ = simulate("finished_early", minutes_delta=15)
    assert early["heavy"].scheduled_start == heavy.scheduled_start - 15 * MINUTE
    pivot, plan_prefs = simulate("low_energy")
    assert pivot["light"].scheduled_start < pivot["heavy"].scheduled_start
    assert plan_prefs.energy_mode == "low_energy"
    next_day, _ = simulate("push_tomorrow", task_id="light")
    assert next_day["light"].scheduled_start == NOW + timedelta(days=1)
    urgent, _ = simulate("urgent_dropin", urgent_title="Review", minutes_delta=45)
    inserted = next(t for t in urgent.values() if t.title == "Review")
    assert inserted.priority == "P0" and inserted.scheduled_start == NOW
    assert urgent["heavy"].scheduled_start > heavy.scheduled_start


def test_stack_restores_exact_tasks_without_reverting_unrelated_preferences(tmp_path):
    database = db.Database(tmp_path / "snapshot.db")
    try:
        with database.transaction(write=True) as conn:
            db.seed(conn, "fresh_onboarding")
            db.put_task(conn, task("existing"))
            original = db.tasks(conn)
            compliance = ComplianceReport(agent_id="agent_builtin", agent_name="Mote",
                raw_valid_json=True, repair_attempts=0, fallback_used=False, score=100, latency_ms=1)

            def apply(ops):
                proposal = ScheduleProposal(summary="test", operations=ops, diffs=[], compliance=compliance)
                db.put_proposal(conn, proposal)
                return scheduler.apply_operations_with_snapshot(conn, db.get_proposal(conn, proposal.id), NOW)

            created = apply([AgentOperation(op="CREATE_TASK", task_id="new", title="Read")])
            intermediate = db.tasks(conn)
            changed = apply([AgentOperation(op="COMPLETE_TASK", task_id="existing"),
                             AgentOperation(op="SET_ENERGY_MODE", energy_mode="low_energy")])
            db.put_preferences(conn, db.preferences(conn).model_copy(update={"onboarding_completed": True}))
            assert scheduler.undo_last_snapshot(conn)
            assert db.tasks(conn) == intermediate
            assert db.preferences(conn).energy_mode == "normal" and db.preferences(conn).onboarding_completed
            assert db.get_proposal(conn, changed.id).status == "undone"
            assert scheduler.undo_last_snapshot(conn)
            assert db.tasks(conn) == original and db.get_proposal(conn, created.id).status == "undone"
            assert not scheduler.undo_last_snapshot(conn)
    finally:
        database.close()
