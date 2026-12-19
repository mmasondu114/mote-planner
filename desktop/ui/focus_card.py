"""Clean daily overview & built-in focus timer card for Standard (non-AI-chan) mode."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .animations import install_motion
from .theme import (
    COLORS,
    MONO_STACK,
    ElidedLabel,
    format_minutes,
    local_tz,
    make_icon,
    normalize_lang,
    now_local,
    parse_iso,
)

_PRESETS = (25, 45, 60)


class _ThinBar(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(8)
        self._ratio = 0.0

    def set_ratio(self, ratio: float) -> None:
        val = max(0.0, min(1.0, float(ratio)))
        if abs(val - self._ratio) > 0.005:
            self._ratio = val
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        p.setBrush(QColor(COLORS["soft"]))
        p.setPen(QPen(QColor(COLORS["line"]), 1.4))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self._ratio > 0:
            inner = r.adjusted(1.0, 1.0, -1.0, -1.0)
            w = max(inner.height(), inner.width() * self._ratio)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(COLORS["brand"]))
            p.drawRoundedRect(QRectF(inner.left(), inner.top(), w, inner.height()), inner.height() / 2, inner.height() / 2)


class FocusOverviewCard(QFrame):
    """Replaces the AI-chan companion card & interactions in Standard mode."""

    focus_started = Signal(str)
    focus_completed = Signal(str)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lang = normalize_lang(lang)
        self._preset_min = 45
        self._remaining = self._preset_min * 60
        self._running = False
        self._finished = False
        self._pinned_task: tuple[str, str] | None = None  # (id, title)
        self._next_task: tuple[str, str] | None = None
        self._daily_budget = 240
        self._tasks: list[dict] = []
        self._pet: dict = {}

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

        self.setObjectName("FocusOverviewCard")
        self.setStyleSheet(
            f"QFrame#FocusOverviewCard {{ background: {COLORS['surface']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 4px solid {COLORS['depth']}; border-radius: 18px; }}"
            "QLabel { border: none; background: transparent; }"
        )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(13, 12, 13, 12)
        lay.setSpacing(9)

        # Header + daily budget
        head = QHBoxLayout()
        head.setSpacing(6)
        self._title = QLabel("", self)
        self._title.setStyleSheet(f"color: {COLORS['ink']}; font-size: 13.5px; font-weight: 900;")
        self._budget_lbl = QLabel("", self)
        self._budget_lbl.setStyleSheet(f"color: {COLORS['muted']}; font-size: 10.5px; font-weight: 700;")
        head.addWidget(self._title, 1)
        head.addWidget(self._budget_lbl)
        lay.addLayout(head)

        self._bar = _ThinBar(self)
        lay.addWidget(self._bar)

        # 3-column metrics strip
        strip = QFrame(self)
        strip.setObjectName("MetricStrip")
        strip.setStyleSheet(
            f"QFrame#MetricStrip {{ background: {COLORS['soft']}; border: 1.5px solid {COLORS['line']}; border-radius: 12px; }}"
            "QLabel { border: none; background: transparent; }"
        )
        sl = QHBoxLayout(strip)
        sl.setContentsMargins(6, 7, 6, 7)
        sl.setSpacing(4)
        self._m_vals: dict[str, QLabel] = {}
        self._m_lbls: dict[str, QLabel] = {}
        for idx, key in enumerate(("open", "due", "done")):
            if idx:
                div = QFrame(strip)
                div.setFixedWidth(1)
                div.setStyleSheet(f"background: {COLORS['depth']}; border: none;")
                sl.addWidget(div)
            col = QVBoxLayout()
            col.setSpacing(1)
            val = QLabel("0", strip)
            val.setAlignment(Qt.AlignmentFlag.AlignCenter)
            val.setStyleSheet(f"color: {COLORS['ink']}; font-family: {MONO_STACK}; font-size: 16px; font-weight: 800;")
            lbl = QLabel("", strip)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(f"color: {COLORS['muted']}; font-size: 10px; font-weight: 700;")
            col.addWidget(val)
            col.addWidget(lbl)
            sl.addLayout(col, 1)
            self._m_vals[key] = val
            self._m_lbls[key] = lbl
        lay.addWidget(strip)

        sep = QFrame(self)
        sep.setFixedHeight(2)
        sep.setStyleSheet(f"background: {COLORS['hairline']}; border: none;")
        lay.addWidget(sep)

        # Focus timer target
        self._target_lbl = ElidedLabel("", "Subtle", self)
        self._target_lbl.setStyleSheet(f"color: {COLORS['ink']}; font-size: 11.5px; font-weight: 800;")
        lay.addWidget(self._target_lbl)

        # Countdown + preset pills
        trow = QHBoxLayout()
        trow.setSpacing(5)
        self._clock = QLabel("45:00", self)
        self._clock.setStyleSheet(f"color: {COLORS['ink']}; font-family: {MONO_STACK}; font-size: 22px; font-weight: 800;")
        trow.addWidget(self._clock)
        trow.addStretch(1)
        self._preset_btns: dict[int, QPushButton] = {}
        for mins in _PRESETS:
            b = QPushButton(f"{mins}m", self)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(25)
            b.clicked.connect(lambda _=False, m=mins: self._pick_preset(m))
            install_motion(b, rest_y=0.8, hover_y=3.0, press_y=0.0)
            self._preset_btns[mins] = b
            trow.addWidget(b)
        lay.addLayout(trow)

        # Start/Pause + Reset
        arow = QHBoxLayout()
        arow.setSpacing(6)
        self._toggle_btn = QPushButton("", self)
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.setFixedHeight(38)
        self._toggle_btn.clicked.connect(self._toggle_timer)
        install_motion(self._toggle_btn, rest_y=1.5, hover_y=4.5, press_y=0.0, shadow_color=COLORS["line"])
        self._reset_btn = QPushButton(self)
        self._reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_btn.setFixedSize(38, 38)
        self._reset_btn.setIcon(make_icon("refresh", COLORS["ink"], 15))
        self._reset_btn.setIconSize(QSize(15, 15))
        self._reset_btn.setStyleSheet(
            f"QPushButton {{ background: {COLORS['soft']}; border: 2px solid {COLORS['line']};"
            f" border-bottom: 3px solid {COLORS['line']}; border-radius: 11px; }}"
            f"QPushButton:hover {{ background: {COLORS['lemon_soft']}; }}"
        )
        self._reset_btn.clicked.connect(self._reset_timer)
        install_motion(self._reset_btn, rest_y=1.2, hover_y=3.8, press_y=0.0)
        arow.addWidget(self._toggle_btn, 1)
        arow.addWidget(self._reset_btn)
        lay.addLayout(arow)

        self._sync_timer_ui()
        self._refresh_copy()

    def set_state(
        self,
        tasks: list[dict],
        pet: dict | None,
        *,
        daily_focus_minutes: int = 240,
        max_block_minutes: int = 45,
        lang: str = "zh",
    ) -> None:
        self._lang = normalize_lang(lang)
        self._tasks = list(tasks or [])
        self._pet = dict(pet or {})
        self._daily_budget = max(30, int(daily_focus_minutes or 240))
        if not self._running and not self._finished and self._remaining == self._preset_min * 60:
            nearest = min(_PRESETS, key=lambda m: abs(m - int(max_block_minutes or 45)))
            self._preset_min = nearest
            self._remaining = nearest * 60
        self._refresh_metrics()
        self._refresh_copy()
        self._sync_timer_ui()

    def start_for_task(self, task: dict) -> None:
        tid = str(task.get("id") or "")
        title = str(task.get("title") or "")
        self._pinned_task = (tid, title) if tid else None
        mins = int(task.get("estimated_minutes") or self._preset_min)
        self._preset_min = max(5, min(120, mins))
        self._remaining = self._preset_min * 60
        self._finished = False
        self._running = True
        self._timer.start()
        self._refresh_copy()
        self._sync_timer_ui()

    def stop_timer(self) -> None:
        self._timer.stop()
        self._running = False
        self._sync_timer_ui()

    def _pick_preset(self, mins: int) -> None:
        if self._running:
            return
        self._preset_min = mins
        self._remaining = mins * 60
        self._finished = False
        self._sync_timer_ui()
        self._refresh_copy()

    def _toggle_timer(self) -> None:
        if self._running:
            self._timer.stop()
            self._running = False
        else:
            if self._remaining <= 0 or self._finished:
                self._remaining = self._preset_min * 60
                self._finished = False
            self._running = True
            self._timer.start()
            tid = (self._pinned_task or self._next_task or ("", ""))[0]
            self.focus_started.emit(tid)
        self._sync_timer_ui()
        self._refresh_copy()

    def _reset_timer(self) -> None:
        self._timer.stop()
        self._running = False
        self._finished = False
        self._remaining = self._preset_min * 60
        self._sync_timer_ui()
        self._refresh_copy()

    def _tick(self) -> None:
        if self._remaining > 1:
            self._remaining -= 1
            self._update_clock()
            return
        self._remaining = 0
        self._running = False
        self._finished = True
        self._timer.stop()
        self._sync_timer_ui()
        self._refresh_copy()
        tid = (self._pinned_task or self._next_task or ("", ""))[0]
        self.focus_completed.emit(tid)

    def _refresh_metrics(self) -> None:
        stats = self._pet.get("stats") or {}
        open_tasks = [t for t in self._tasks if t.get("status") in ("todo", "in_progress")]
        open_n = int(stats.get("total_open")) if "total_open" in stats else len(open_tasks)
        due_n = int(stats.get("due_within_24h") or 0)
        done_n = int(stats.get("completed_today") or 0)

        today = now_local().date()
        tz = local_tz()
        sched_today = 0
        for t in self._tasks:
            s = parse_iso(t.get("scheduled_start"))
            if s is not None and s.astimezone(tz).date() == today:
                sched_today += int(t.get("estimated_minutes") or 0)

        self._m_vals["open"].setText(str(open_n))
        self._m_vals["due"].setText(str(due_n))
        self._m_vals["due"].setStyleSheet(
            f"color: {COLORS['peach_text'] if due_n else COLORS['ink']}; font-family: {MONO_STACK}; font-size: 16px; font-weight: 800;"
        )
        self._m_vals["done"].setText(str(done_n))
        self._m_vals["done"].setStyleSheet(
            f"color: {COLORS['brand_text'] if done_n else COLORS['ink']}; font-family: {MONO_STACK}; font-size: 16px; font-weight: 800;"
        )

        ratio = (done_n / max(1, done_n + open_n)) if done_n else (sched_today / self._daily_budget)
        self._bar.set_ratio(ratio)
        self._budget_lbl.setText(f"{format_minutes(sched_today, self._lang)} / {format_minutes(self._daily_budget, self._lang)}")

        open_sorted = sorted(
            open_tasks,
            key=lambda t: (
                t.get("status") != "in_progress",
                t.get("scheduled_start") is None,
                t.get("scheduled_start") or t.get("deadline") or "9999",
            ),
        )
        self._next_task = (str(open_sorted[0]["id"]), str(open_sorted[0].get("title") or "")) if open_sorted else None
        if self._pinned_task and not any(str(t.get("id")) == self._pinned_task[0] for t in open_tasks):
            self._pinned_task = None

    def _refresh_copy(self) -> None:
        en = self._lang == "en"
        self._title.setText("Today" if en else "今日概览")
        self._m_lbls["open"].setText("Open" if en else "待办")
        self._m_lbls["due"].setText("< 24h" if en else "24h 截止")
        self._m_lbls["done"].setText("Done" if en else "已完成")
        self._reset_btn.setToolTip("Reset timer" if en else "重置计时")
        target = self._pinned_task or self._next_task
        if self._finished:
            self._target_lbl.set_full_text("Focus session complete" if en else "本段专注已完成")
        elif target:
            prefix = "Focus · " if en else "专注 · "
            self._target_lbl.set_full_text(f"{prefix}{target[1]}")
        else:
            self._target_lbl.set_full_text("Open focus session" if en else "自由专注")

    def _update_clock(self) -> None:
        mins, secs = divmod(max(0, self._remaining), 60)
        self._clock.setText(f"{mins:02d}:{secs:02d}")
        color = COLORS["brand_text"] if (self._running or self._finished) else COLORS["ink"]
        self._clock.setStyleSheet(f"color: {color}; font-family: {MONO_STACK}; font-size: 22px; font-weight: 800;")

    def _sync_timer_ui(self) -> None:
        self._update_clock()
        en = self._lang == "en"
        for mins, btn in self._preset_btns.items():
            on = mins == self._preset_min
            btn.setChecked(on)
            btn.setEnabled(not self._running)
            if on:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {COLORS['lemon_soft']}; color: {COLORS['ink']}; border: 1.5px solid {COLORS['line']};"
                    f" border-bottom: 2.5px solid {COLORS['line']}; border-radius: 8px; padding: 0 7px; font-size: 11px; font-weight: 800; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {COLORS['surface']}; color: {COLORS['muted']}; border: 1.4px solid #DCCEC2;"
                    f" border-radius: 8px; padding: 0 7px; font-size: 11px; font-weight: 700; }}"
                    f"QPushButton:hover {{ background: {COLORS['soft']}; color: {COLORS['ink']}; border-color: {COLORS['line']}; }}"
                )
        if self._running:
            self._toggle_btn.setText("Pause" if en else "暂停")
            self._toggle_btn.setIcon(make_icon("pause", COLORS["ink"], 13))
            self._toggle_btn.setStyleSheet(
                f"QPushButton {{ background: {COLORS['lemon_soft']}; color: {COLORS['ink']}; border: 2px solid {COLORS['line']};"
                f" border-bottom: 4px solid {COLORS['line']}; border-radius: 12px; font-size: 13px; font-weight: 900; padding: 0 12px; }}"
                f"QPushButton:hover {{ background: {COLORS['lemon']}; }}"
            )
        else:
            label = ("Resume" if en else "继续专注") if (0 < self._remaining < self._preset_min * 60) else (
                ("Start again" if en else "再来一段") if self._finished else ("Start Focus" if en else "开始专注")
            )
            self._toggle_btn.setText(label)
            self._toggle_btn.setIcon(make_icon("play", "#FFFFFF", 13))
            self._toggle_btn.setStyleSheet(
                f"QPushButton {{ background: {COLORS['brand']}; color: #FFFFFF; border: 2px solid {COLORS['line']};"
                f" border-bottom: 4px solid {COLORS['line']}; border-radius: 12px; font-size: 13px; font-weight: 900; padding: 0 12px; }}"
                f"QPushButton:hover {{ background: {COLORS['brand_hover']}; }}"
            )
        self._toggle_btn.setIconSize(QSize(13, 13))


__all__ = ["FocusOverviewCard"]
