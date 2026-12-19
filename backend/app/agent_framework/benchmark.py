"""Five reproducible MACP checks against independent, in-memory task snapshots."""

from datetime import datetime, timedelta, timezone

from .. import scheduler
from ..schemas import BenchmarkCaseResult, BenchmarkResult, ComplianceReport, Task, UserPreferences
from .adapters import AgentError
from .enforcer import plan


BASE_TIME = datetime(2026, 11, 23, 8, tzinfo=timezone(timedelta(hours=8)))
TITLES = {
    "C1_ONBOARDING_PARSE": "1–3 Minute Multi-Task Intake",
    "C2_URGENT_DROPIN": "Urgent Task and Flexible Work",
    "C3_LOW_ENERGY_PIVOT": "Low-Energy Pivot",
    "C4_LOCKED_TASK_GUARD": "Preserve a Locked Appointment",
    "C5_OVERCAPACITY_CONFLICT": "Demand Beyond Available Capacity",
}


def _fixture(case):
    now = BASE_TIME
    prefs = UserPreferences(preferred_window="morning", break_minutes=10, daily_focus_minutes=180)
    def task(id, title, offset, minutes, **extra):
        start = now + timedelta(minutes=offset)
        return Task(id=id, title=title, estimated_minutes=minutes, scheduled_start=start,
                    scheduled_end=start + timedelta(minutes=minutes),
                    created_at=now, updated_at=now, **extra)
    tasks = [
        task("lab", "Statistics lab", 20, 30, energy_required="high",
             priority="P1", deadline=now + timedelta(hours=5)),
        task("email", "Respond to emails", 70, 20, energy_required="low", priority="P3"),
        task("piano", "Piano lesson", 120, 25, locked=True),
    ]
    if case == "C1_ONBOARDING_PARSE":
        text = "Read chapter 7 tomorrow 45m; prepare for Friday exam 30m"
        request = {"kind": "intake", "text": text}
        tasks = []
    elif case == "C2_URGENT_DROPIN":
        request = {"kind": "quick", "signal": "urgent_dropin", "urgent_title": "Submit bursary form",
                   "minutes_delta": 25, "urgent_deadline": now + timedelta(hours=2)}
    elif case == "C3_LOW_ENERGY_PIVOT":
        request = {"kind": "quick", "signal": "low_energy"}
    elif case == "C4_LOCKED_TASK_GUARD":
        request = {"kind": "quick", "signal": "running_late", "minutes_delta": 40}
    else:
        prefs = prefs.model_copy(update={"daily_focus_minutes": 55})
        tasks = [
            task("piano", "Piano lesson", 0, 30, locked=True),
            Task(id="lab", title="Statistics lab", estimated_minutes=60, priority="P0",
                 deadline=now + timedelta(hours=2), created_at=now, updated_at=now),
        ]
        request = {"kind": "chat", "content": "Plan my morning"}
    return tasks, prefs, {**request, "language": "en"}


def _goal(case, before, after, prefs, request, ops):
    by_id = {t.id: t for t in after}
    scheduled = [t for t in after if t.scheduled_start]
    if case == "C1_ONBOARDING_PARSE":
        expected = [("chapter 7", "P2", 45, 1), ("exam", "P1", 30, 4)]
        return len(scheduled) == 2 and all(any(
            keyword in t.title.lower() and t.deadline and t.priority == priority
            and t.deadline.date() == (BASE_TIME + timedelta(days=days)).date()
            and t.estimated_minutes == minutes for t in scheduled
        ) for keyword, priority, minutes, days in expected)
    if case == "C2_URGENT_DROPIN":
        return any(t.title == request["urgent_title"] and t.priority == "P0"
                   and t.deadline == request["urgent_deadline"] and t.scheduled_end <= t.deadline
                   for t in scheduled)
    if case == "C3_LOW_ENERGY_PIVOT":
        return (prefs.energy_mode == "low_energy" and "email" in by_id and "lab" in by_id
                and by_id["email"].scheduled_start and by_id["lab"].scheduled_start
                and by_id["email"].scheduled_start < by_id["lab"].scheduled_start)
    if case == "C4_LOCKED_TASK_GUARD":
        old = next(t for t in before if t.id == "lab")
        return ("lab" in by_id and by_id["lab"].scheduled_start and
                by_id["lab"].scheduled_start >= old.scheduled_start + timedelta(minutes=request["minutes_delta"])
                and "piano" in by_id and by_id["piano"].locked)
    return (any(op.op == "FLAG_CONFLICT" for op in ops)
            and any(t.risk_flag == "conflict" and t.risk_reason for t in after)
            and sum(t.estimated_minutes for t in after if t.title.startswith("Statistics lab")) == 60)


async def _run_case(agent, api_key, case, strict):
    tasks, prefs, request = _fixture(case)
    try:
        _, ops, report = await plan(agent.model_copy(update={"strict_constraints": strict}), api_key,
                                    tasks, prefs, request, now=BASE_TIME)
    except AgentError:
        return 0, ["usable response"], ComplianceReport(
            agent_id=agent.id, agent_name=agent.name, raw_valid_json=False,
            repair_attempts=0, fallback_used=False, score=0, latency_ms=0,
        )
    after, prefs_after = scheduler.project_operations(tasks, prefs, ops, BASE_TIME)
    by_id = {t.id: t for t in after}
    checks = [
        (35, "requested outcome", _goal(case, tasks, after, prefs_after, request, ops)),
        (15, "usable operations", bool(ops)),
        (10, "typed JSON", strict or (report.raw_valid_json and
                                      all(v.rule_id != "SCHEMA_REPAIR" for v in report.violations))),
        (10, "locked slots", all(by_id.get(t.id) == t for t in tasks if t.locked)),
        (10, "existing task retention", all(t.id in by_id for t in tasks)),
        (10, "hard deadlines", all(not t.deadline or not t.scheduled_end or t.scheduled_end <= t.deadline
                                   for t in after)),
        (10, "focus limits", not scheduler.schedule_violations(after, prefs_after, BASE_TIME)),
    ]
    failed = [name for _, name, passed in checks if not passed]
    score = sum(weight for weight, _, passed in checks if passed)
    return score, failed, report


async def run_benchmark(agent, api_key=None):
    cases = []
    for case, title in TITLES.items():
        raw, raw_failed, _ = await _run_case(agent, api_key, case, False)
        constrained, failed, report = await _run_case(agent, api_key, case, True)
        details = ("Raw missed " + ", ".join(raw_failed) + ". " if raw_failed else "Raw passed every check. ")
        details += ("Constrained missed " + ", ".join(failed) + "." if failed
                    else "Constrained passed every check.")
        if report.fallback_used:
            details += " The reference solver supplied the final plan."
        cases.append(BenchmarkCaseResult(case_id=case, title=title, passed=not failed,
                     raw_score=raw, constrained_score=constrained,
                     violations_caught=len(report.violations), details=details))
    raw_avg = sum(c.raw_score for c in cases) / len(cases)
    constrained_avg = sum(c.constrained_score for c in cases) / len(cases)
    return BenchmarkResult(agent_id=agent.id, agent_name=agent.name, raw_average_score=raw_avg,
                           constrained_average_score=constrained_avg, parity_delta=constrained_avg-raw_avg,
                           cases=cases)

