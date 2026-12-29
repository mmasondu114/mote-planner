"""Local, editable next-action suggestions. Starting a step never moves a calendar block."""
from __future__ import annotations

import re
from datetime import timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout,
                               QHBoxLayout, QLineEdit, QSizePolicy, QSpinBox, QVBoxLayout)

from .glass import GlassDialog
from .theme import ElidedLabel, ensure_styled, make_button, make_label, now_local, parse_iso


def ranked_tasks(tasks, now=None):
    """Only recommend actionable work. Fixed future appointments are not study sessions."""
    now = now or now_local()

    def rank(t):
        due = parse_iso(t.get("deadline"))
        start = parse_iso(t.get("scheduled_start"))
        end = parse_iso(t.get("scheduled_end"))
        active = bool(start and end and start <= now < end)
        urgent = bool(due and due <= now + timedelta(hours=24))
        return (not active, not urgent, t.get("status") != "in_progress",
                t.get("priority", "P2"), due is None, due, start is None, start,
                t.get("estimated_minutes", 0), str(t.get("id")))

    return sorted((t for t in tasks if t.get("status") in ("todo", "in_progress")
                   and not (t.get("locked") and parse_iso(t.get("scheduled_start"))
                            and parse_iso(t["scheduled_start"]) > now)), key=rank)


def suggested_steps(task, lang):
    if task.get("steps"):
        return [dict(s) for s in task["steps"]]
    title = task["title"]
    total = int(task.get("estimated_minutes") or 30)
    if total < 15:
        return [dict(title=title, minutes=total, done=False)]
    if re.search(r"报告|论文|作文|essay|report|paper", title, re.I):
        labels = (("列出 3 个主要观点", "为每个观点补一条证据", "检查引用并保存提交稿"),
                  ("Outline three claims", "Support each claim with evidence", "Check citations and save the draft"))
    elif re.search(r"展示|演讲|汇报|幻灯|ppt|slides|presentation", title, re.I):
        labels = (("写下展示的核心结论", "按讲述顺序排好每页要点", "计时试讲一遍并修订"),
                  ("Write the takeaway", "Outline the slides in order", "Time a rehearsal and revise"))
    elif re.search(r"练习|复习|测验|作业|备考|考试|review|quiz|exam|homework", title, re.I):
        labels = (("圈出 3 个薄弱点", "每个薄弱点独立做一道题", "订正错题，记下错因"),
                  ("Identify three weak spots", "Solve one problem per topic", "Correct errors and note why"))
    else:
        labels = (("写下完成条件，备齐材料", f"完成「{title}」的主要部分", "按要求检查并收尾"),
                  ("List what is needed", f"Finish the main part of {title}", "Check the result and wrap up"))
    a, b, c = labels[lang == "en"]
    if total < 30:
        pairs = [(b, total - 5), (c, 5)]
    else:
        first, last = min(15, total // 3), min(10, total // 4)
        pairs = [(a, first), (b, total - first - last), (c, last)]
    return [dict(title=name, minutes=mins, done=False) for name, mins in pairs]


def next_action(task, lang):
    return next((s for s in suggested_steps(task, lang) if not s.get("done")), None)


class NextStepsDialog(GlassDialog):
    """Edit one task's checklist. Never silently drop changes by switching tasks."""

    save_requested = Signal(str, dict, bool)

    def __init__(self, tasks, lang, parent=None, *, can_time=True):
        super().__init__(parent)
        ensure_styled(self)
        self.en = lang == "en"
        self.lang = lang
        self._tasks = tasks
        self._busy = self._loading = False
        self._can_time = can_time
        tr = self._tr
        self.setWindowTitle(tr("拆解与排序", "Plan next steps"))
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.resize(745, 475)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(make_label(tr("今天先做什么？", "What should I work on?"), "H1"), 1)
        header.addWidget(make_label(tr("现在可用", "Time available"), "Muted"))
        self.budget = QSpinBox()
        self.budget.setRange(1, 1440)
        self.budget.setMinimumWidth(116)
        self.budget.setSingleStep(5)
        self.budget.setSuffix(tr(" 分钟", " min"))
        self.budget.setValue(60)
        self.budget.setAccessibleName(tr("现在可用时间", "Time available"))
        self.budget.valueChanged.connect(self._refresh)
        header.addWidget(self.budget)
        layout.addLayout(header)
        self.selector = QComboBox()
        self.selector.setAccessibleName(tr("按建议顺序选择任务", "Choose a task in suggested order"))
        self.selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.selector.setMinimumHeight(38)
        for i, task in enumerate(tasks, 1):
            due = parse_iso(task.get("deadline"))
            when = (f"{due:%m/%d %H:%M} " + tr("截止", "due")) if due else tr("无截止时间", "No deadline")
            self.selector.addItem(f"{i:02}    {task['priority']}    {when}     {task['title']}")
            self.selector.setItemData(i-1, task["title"], Qt.ItemDataRole.ToolTipRole)
        layout.addWidget(self.selector)
        self.why = make_label("", "Muted", wrap=True)
        layout.addWidget(self.why)
        self.notes = ElidedLabel("", "Body")
        layout.addWidget(self.notes)
        panel = QFrame()
        panel.setObjectName("Card")
        grid = QGridLayout(panel)
        grid.setContentsMargins(14, 12, 14, 14)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        for i, title in enumerate((tr("完成", "Done"), tr("下一步和完成标准", "Step and result"),
                                   tr("预计用时", "Duration"), tr("顺序", "Order"))):
            grid.addWidget(make_label(title, "Muted"), 0, i, 1, 2 if i == 3 else 1)
        self.rows = []
        for i in range(3):
            done = QCheckBox()
            name = QLineEdit()
            minutes = QSpinBox()
            minutes.setRange(1, 1440)
            minutes.setSingleStep(5)
            minutes.setSuffix(tr(" 分钟", " min"))
            minutes.setMinimumWidth(112)
            up = make_button("", "ChipButton", icon="chevron_up")
            down = make_button("", "ChipButton", icon="chevron_down")
            up.clicked.connect(lambda _, index=i: self._move(index, -1))
            down.clicked.connect(lambda _, index=i: self._move(index, 1))
            name.textChanged.connect(self._refresh)
            minutes.valueChanged.connect(self._refresh)
            done.toggled.connect(self._refresh)
            row = (done, name, minutes, up, down)
            self.rows.append(row)
            for j, widget in enumerate(row):
                label = self._tr(("完成", "内容", "用时", "上移", "下移")[j],
                                 ("Done", "Step", "Minutes", "Up", "Down")[j])
                widget.setAccessibleName(f"{label} {i+1}")
                if j > 2:
                    widget.setToolTip(label)
                    widget.setFixedWidth(35)
                grid.addWidget(widget, i+1, j)
        layout.addWidget(panel)
        self.summary = make_label("", "H3", wrap=True)
        layout.addWidget(self.summary)
        self.hint = make_label("", "Muted", wrap=True)
        layout.addWidget(self.hint)
        layout.addStretch(1)
        footer = QHBoxLayout()
        self.cancel = make_button(tr("取消", "Cancel"), "GhostButton")
        self.cancel.clicked.connect(self.reject)
        footer.addWidget(self.cancel)
        footer.addStretch(1)
        self.save = make_button(tr("保存步骤", "Save steps"), "SecondaryButton")
        self.start = make_button("", "PrimaryButton", icon="play")
        self.save.clicked.connect(lambda: self._send(False))
        self.start.clicked.connect(lambda: self._send(True))
        footer.addWidget(self.save)
        footer.addWidget(self.start)
        layout.addLayout(footer)
        self.selector.currentIndexChanged.connect(self._load)
        self._load(0)

    def _tr(self, zh, en):
        return en if self.en else zh

    def _load(self, index):
        task = self._tasks[index]
        self.task = task
        self.selector.setToolTip(task["title"])
        self.initial = suggested_steps(task, self.lang)
        self._fill(self.initial)
        self.notes.set_full_text(task.get("notes", ""))
        self.notes.setVisible(bool(task.get("notes")))
        start, end = parse_iso(task.get("scheduled_start")), parse_iso(task.get("scheduled_end"))
        due, now = parse_iso(task.get("deadline")), now_local()
        if start and end and start <= now < end:
            reason = self._tr("现在正是这项任务的预定时段。", "This task is scheduled for now.")
        elif due and due <= now:
            reason = self._tr("这项任务已经逾期，建议先确认能否补交。", "This is overdue. Check if late submissions are accepted.")
        elif due and due <= now + timedelta(hours=24):
            reason = self._tr("这项任务将在 24 小时内截止。", "This is due within 24 hours.")
        elif task.get("status") == "in_progress":
            reason = self._tr("这项任务已经开始，可以接着上次的进度做。", "You can resume this task where you left off.")
        else:
            reason = self._tr("优先级相同时，截止时间更早的任务排在前面。", "Earlier deadlines break ties at the same priority.")
        self.why.setText(reason + self._tr(" 可在上方按建议顺序改选其他任务。", " Choose another ranked task above."))

    def _fill(self, steps):
        self._loading = True
        self.count = len(steps)
        for i, row in enumerate(self.rows):
            for w in row:
                w.setVisible(i < self.count)
            if i < self.count:
                check, name, mins, up, down = row
                step = steps[i]
                check.setChecked(step["done"])
                name.setText(step["title"])
                name.setCursorPosition(0)
                mins.setMaximum(max(1440, step["minutes"]))
                mins.setValue(step["minutes"])
                up.setEnabled(i > 0)
                down.setEnabled(i < self.count - 1)
        self._loading = False
        self._refresh()

    def values(self):
        return [dict(title=name.text().strip(), minutes=mins.value(), done=check.isChecked())
                for check, name, mins, _, _ in self.rows[:self.count]]

    def _move(self, index, delta):
        rows = self.values()
        rows[index], rows[index+delta] = rows[index+delta], rows[index]
        self._fill(rows)

    def _refresh(self):
        if self._loading:
            return
        tr = self._tr
        steps = self.values()
        remaining = [s for s in steps if not s["done"]]
        count = len(steps) - len(remaining)
        valid = all(s["title"] for s in steps)
        self.selector.setEnabled(steps == self.initial and not self._busy)
        available = self.budget.value()
        reserve = min(10, available // 6)
        used = fits = 0
        for step in remaining:
            if used + step["minutes"] > available - reserve:
                break
            used += step["minutes"]
            fits += 1
        total = sum(s["minutes"] for s in remaining)
        self.summary.setText(tr(
            f"已完成 {count}/{len(steps)} 步　剩余 {total} 分钟　这次可做 {fits} 步，留 {available-used} 分钟",
            f"{count}/{len(steps)} done. {total} min left. {fits} steps fit with {available-used} min to spare."))
        hint = tr("本地建议可编辑。保存步骤不改变日历时段。", "Edit the local suggestions. Saving steps keeps the calendar times.")
        if not valid:
            hint = tr("请给每一步填写具体内容。", "Give every step a name.")
        elif not remaining:
            hint = tr("全部步骤已勾选。点击「完成任务」可同时在日历上勾选这项任务。", "Choose Finish task to mark it done on the calendar.")
        elif not fits:
            hint = tr(f"预留 {reserve} 分钟后，下一步放不下。请缩短用时、调整顺序或增加可用时间。",
                      f"The next step won't fit with a {reserve} min break. Shorten it, reorder steps or increase the time.")
        elif total > self.task["estimated_minutes"]:
            hint = tr("剩余用时超过原估时。保存后可在日历调整时段。", "Work exceeds the estimate. Adjust the calendar separately.")
        elif steps != self.initial:
            hint = tr("修改后请先保存，再切换任务。", "Save your edits before switching tasks.")
        self.hint.setText(hint)
        self.save.setEnabled(valid and not self._busy)
        self.start.setEnabled(valid and (not remaining or fits > 0) and not self._busy)
        if remaining:
            mins = remaining[0]["minutes"]
            self.start.setText(tr(f"开始下一步 · {mins} 分钟", f"Start step · {mins} min") if self._can_time
                               else tr("开始这项任务", "Start task"))
        else:
            self.start.setText(tr("完成任务", "Finish task"))

    def _send(self, start):
        steps = self.values()
        payload = {"steps": steps}
        if start:
            payload["status"] = "in_progress" if any(not s["done"] for s in steps) else "done"
        self._busy = True
        self.setEnabled(False)
        self.save_requested.emit(self.task["id"], payload, start)

    def show_error(self, message):
        self._busy = False
        self.setEnabled(True)
        self._refresh()
        self.hint.setText(message)

    def reject(self):
        if not self._busy:
            super().reject()
