"""1–3 minute onboarding wizard: Capture (text / voice / photo) → 10-second rhythm → Review & launch."""
from __future__ import annotations

import os

from PySide6.QtCore import QDateTime, QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .chat_widgets import RoundedImage, _image_to_png_bytes
from .pet_widget import MotePetWidget
from .task_widgets import IconChip, _category_label
from .glass import GlassDialog
from .theme import (
    COLORS,
    PRIORITY_STYLES,
    BusyIndicator,
    FlowLayout,
    clear_layout,
    ensure_styled,
    format_datetime,
    icon_pixmap,
    make_badge,
    make_button,
    make_icon,
    make_label,
    normalize_lang,
    parse_iso,
    preset_deadline,
    to_iso,
    set_badge,
    set_prop,
    style_pill,
)

_T: dict[str, tuple[str, str]] = {
    "window": ("快速上手", "Quick start"),
    "title": ("1–3 分钟，搭好你的 DDL 计划", "Build your DDL plan in 1–3 minutes"),
    "subtitle": ("倒出脑子里的事 → 定下节奏 → 确认启动。", "Dump what's on your mind → set your rhythm → review & launch."),
    "step1": ("录入任务", "Capture"),
    "step2": ("10 秒节奏", "Rhythm"),
    "step3": ("核对任务", "Review"),
    # capture
    "m_text": ("文字速记", "Brain dump"),
    "m_text_d": ("随手写下所有待办", "Type everything on your mind"),
    "m_voice": ("语音口述", "Speak it"),
    "m_voice_d": ("说一段话，Mote 来整理", "Talk it through; Mote sorts it"),
    "m_photo": ("拍照识别", "Snap a photo"),
    "m_photo_d": ("课表、作业单、白板", "Syllabus, worksheet, whiteboard"),
    "text_ph": ("粘贴课程通知，或每行写一项任务。例如\n周五前交课程报告 50 分钟\n周六 18:00 前准备小组展示 30 分钟",
                "Paste a notice or type one task per line.\nCourse report due Friday 50 min\nGroup slides due Saturday 6pm 30 min"),
    "templates": ("一键模板", "Starter templates"),
    "tpl_finals": ("期末周", "Finals week"),
    "tpl_sprint": ("项目冲刺", "Project sprint"),
    "tpl_life": ("日常生活", "Everyday mix"),
    "voice_idle": ("点击麦克风开始口述", "Tap the mic and start talking"),
    "voice_on": ("正在聆听… 再点一次结束", "Listening… tap again to finish"),
    "voice_done": ("已转写，可以直接修改", "Transcribed — edit freely below"),
    "voice_sample": ("使用示例语音", "Use a sample transcript"),
    "voice_transcript": ("转写内容（可编辑）", "Transcript (editable)"),
    "voice_ph": ("你说的话会出现在这里…", "What you say will appear here…"),
    "voice_note": ("本地离线识别（SenseVoiceSmall，首次使用自动下载约 239 MB 模型），转写后可直接修改再提交。",
                   "Offline transcription (SenseVoiceSmall; downloads ~239 MB on first use). Edit freely before extracting."),
    "drop_title": ("拖入图片，或点击选择", "Drop an image here, or click to choose"),
    "drop_sub": ("支持 PNG / JPG / WEBP · 也可以直接 Ctrl+V 粘贴截图", "PNG / JPG / WEBP · or paste a screenshot with Ctrl+V"),
    "replace": ("更换图片", "Replace image"),
    "hint": ("补充说明（可选）", "Hint (optional)"),
    "hint_ph": ("例如：第 12 周课表，只看作业那一栏", "e.g. Week 12 syllabus — only the homework column"),
    "pick_title": ("选择图片", "Choose an image"),
    "pick_filter": ("图片 (*.png *.jpg *.jpeg *.webp)", "Images (*.png *.jpg *.jpeg *.webp)"),
    "extracting": ("Mote 正在提取任务…", "Mote is extracting your tasks…"),
    "extract": ("提取任务", "Extract tasks"),
    "skip": ("跳过，稍后手动添加", "Skip for now"),
    # rhythm
    "r_title": ("10 秒定下你的节奏", "Set your rhythm in 10 seconds"),
    "r_sub": ("Mote 会按这个节奏排期，之后随时可以在设置里改。", "Mote schedules around this rhythm — you can change it anytime."),
    "r_focus": ("每天专注时长", "Daily focus time"),
    "r_focus_d": ("一天里真正能用来推进任务的时间", "Time you can realistically spend on tasks each day"),
    "r_window": ("状态最好的时段", "Peak energy window"),
    "r_window_d": ("高精力任务会优先放在这里", "High-energy tasks get placed here first"),
    "r_block": ("单段专注长度", "Focus block length"),
    "r_block_d": ("每次坐下来连续做多久", "How long you work in one sitting"),
    "r_break": ("休息时长", "Break length"),
    "r_break_d": ("两段专注之间的缓冲", "Buffer between focus blocks"),
    "w_morning": ("早上", "Morning"),
    "w_afternoon": ("下午", "Afternoon"),
    "w_evening": ("晚上", "Evening"),
    "w_night": ("深夜", "Late night"),
    "w_flexible": ("灵活", "Flexible"),
    "hours": ("{n} 小时", "{n}h"),
    "mins": ("{n} 分钟", "{n} min"),
    "r_summary": ("每天专注 {focus} · {window}状态最好 · 每段 {block} + 休息 {brk}",
                  "{focus} of focus daily · best in the {window} · {block} blocks + {brk} breaks"),
    "next_review": ("下一步：确认任务", "Next: review tasks"),
    # review
    "v_title": ("核对任务和截止时间", "Check tasks and deadlines"),
    "v_sub": ("取消勾选可跳过任务。预览后点「应用方案」才会写入日历。", "Uncheck tasks to skip them. Only Apply changes your calendar."),
    "selected": ("已选 {a}/{b}", "{a}/{b} selected"),
    "select_all": ("全选", "Select all"),
    "select_none": ("全不选", "Select none"),
    "conf": ("置信 {n}%", "{n}% sure"),
    "conf_tip": ("置信度较低，建议核对一下", "Lower confidence — worth a quick check"),
    "no_deadline": ("无截止", "No deadline"),
    "empty_drafts": ("还没有识别到任务。可以返回第一步再试一次，或者直接启动、稍后手动添加。",
                     "No tasks extracted yet. Go back and try again, or launch now and add tasks later."),
    "launch": ("预览排期", "Preview Schedule"),
    "back": ("上一步", "Back"),
}

_TEMPLATES = {
    "tpl_finals": (
        "周五前交统计实验报告，大概要 90 分钟；周三晚上 8 点前读完第 7 章；每天练琴 45 分钟，晚上 7 点那段不能动；"
        "周日之前把英语单词第 12 组背完；明天中午前回复社团邮件。",
        "Statistics lab report due Friday, about 90 minutes; read chapter 7 before Wednesday 8pm; "
        "piano practice 45 min daily, the 7pm slot is fixed; finish vocab set 12 by Sunday; "
        "reply to the club email before noon tomorrow.",
    ),
    "tpl_sprint": (
        "周四交小组项目 PPT：先整理数据（1 小时）、再做图表（45 分钟）、最后写讲稿（30 分钟）；"
        "周二下午 4 点和组员开会；明晚之前把我负责的部分发给组长。",
        "Group project slides due Thursday: clean the data first (1h), build the charts (45 min), "
        "then write speaker notes (30 min); team meeting Tuesday 4pm; send my part to the team lead by tomorrow night.",
    ),
    "tpl_life": (
        "明天去取快递；周六上午 10 点理发；这周跑步三次，每次 30 分钟；给妈妈打个电话；周日晚上整理下周的书桌和书包。",
        "Pick up the parcel tomorrow; haircut Saturday 10am; run three times this week, 30 minutes each; "
        "call mom; tidy my desk and backpack on Sunday evening for next week.",
    ),
}
_VOICE_SAMPLE = (
    "嗯……这周我要准备 AP 统计的小测，周四考，大概要复习两个小时；然后周三之前要交英语作文，八百字；"
    "还有每天晚上七点练琴，这个时间不能动。",
    "Um… this week I need to prep for the AP Stats quiz on Thursday, probably two hours of review; "
    "the English essay is due before Wednesday, 800 words; and piano every night at 7 — that slot can't move.",
)

_FOCUS_CHOICES = (120, 180, 240, 300, 360)
_WINDOW_CHOICES = ("morning", "afternoon", "evening", "night", "flexible")
_BLOCK_CHOICES = (25, 30, 45, 60, 90)
_BREAK_CHOICES = (5, 10, 15, 20)
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def _t(key: str, lang: str, **kw) -> str:
    zh, en = _T[key]
    text = en if lang == "en" else zh
    return text.format(**kw) if kw else text


class _StepIndicator(QWidget):
    """Three numbered nodes joined by a progress line."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(54)
        self._labels = ["", "", ""]
        self._step = 0

    def set_labels(self, labels: list[str]) -> None:
        self._labels = labels
        self.update()

    def set_step(self, step: int) -> None:
        self._step = step
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        n = len(self._labels)
        w = self.width()
        margin = 70
        xs = [margin + (w - 2 * margin) * i / (n - 1) for i in range(n)]
        cy = 16
        for i in range(n - 1):
            p.setPen(QPen(QColor(COLORS["brand"] if i < self._step else COLORS["border"]), 2))
            p.drawLine(QPointF(xs[i] + 16, cy), QPointF(xs[i + 1] - 16, cy))
        font = QFont(self.font())
        for i, x in enumerate(xs):
            done, current = i < self._step, i == self._step
            p.setPen(Qt.PenStyle.NoPen)
            if current:
                halo = QColor(COLORS["brand"])
                halo.setAlpha(40)
                p.setBrush(halo)
                p.drawEllipse(QPointF(x, cy), 16, 16)
            p.setBrush(QColor(COLORS["brand"] if (done or current) else "#FFFFFF"))
            if not (done or current):
                p.setPen(QPen(QColor(COLORS["border_strong"]), 1.5))
            p.drawEllipse(QPointF(x, cy), 12, 12)
            if done:
                p.drawPixmap(int(x - 7), int(cy - 7), icon_pixmap("check", "#FFFFFF", 14))
            else:
                font.setPixelSize(12)
                font.setBold(True)
                p.setFont(font)
                p.setPen(QColor("#FFFFFF" if current else COLORS["subtle"]))
                p.drawText(QRectF(x - 12, cy - 12, 24, 24), Qt.AlignmentFlag.AlignCenter, str(i + 1))
            font.setPixelSize(12)
            font.setBold(current)
            p.setFont(font)
            p.setPen(QColor(COLORS["ink"] if (current or done) else COLORS["subtle"]))
            p.drawText(QRectF(x - 70, cy + 16, 140, 20), Qt.AlignmentFlag.AlignCenter, self._labels[i])


class _ModeCard(QFrame):
    clicked = Signal()

    def __init__(self, icon: str, color: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("ModeCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)
        ic = QLabel(self)
        ic.setFixedSize(38, 38)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setPixmap(icon_pixmap(icon, color, 20))
        soft = QColor(color)
        soft.setAlpha(28)
        ic.setStyleSheet(f"background: rgba({soft.red()},{soft.green()},{soft.blue()},0.12); border-radius: 12px; border: none;")
        col = QVBoxLayout()
        col.setSpacing(1)
        self.title = make_label("", "H3")
        self.desc = make_label("", "Subtle")
        self.title.setStyleSheet("border: none;")
        self.desc.setStyleSheet("border: none;")
        col.addWidget(self.title)
        col.addWidget(self.desc)
        lay.addWidget(ic)
        lay.addLayout(col, 1)

    def set_checked(self, checked: bool) -> None:
        set_prop(self, "checked", "true" if checked else "false")

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled() and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class _BigMic(QPushButton):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(96, 96)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self._on = False
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)

    def set_active(self, on: bool) -> None:
        self._on = on
        if on:
            self._clock.restart()
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        c = QPointF(48, 48)
        base = QColor(COLORS["danger"] if self._on else COLORS["brand"])
        if self._on:
            t = self._clock.elapsed() / 1000.0
            for k in range(3):
                u = (t / 1.4 + k / 3) % 1.0
                ring = QColor(base)
                ring.setAlphaF(0.30 * (1 - u))
                p.setBrush(ring)
                p.drawEllipse(c, 30 + 17 * u, 30 + 17 * u)
        else:
            halo = QColor(base)
            halo.setAlpha(36)
            p.setBrush(halo)
            p.drawEllipse(c, 40, 40)
        p.setBrush(base)
        p.drawEllipse(c, 30, 30)
        p.drawPixmap(int(c.x() - 14), int(c.y() - 14), icon_pixmap("mic", "#FFFFFF", 28))


class _DropZone(QFrame):
    file_received = Signal(str, bytes)
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(170)

    @staticmethod
    def _files(md) -> list[str]:
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(_IMAGE_EXT)] if md.hasUrls() else []

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasImage() or self._files(event.mimeData()):
            set_prop(self, "hover", "true")
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        set_prop(self, "hover", "false")
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        set_prop(self, "hover", "false")
        md = event.mimeData()
        files = self._files(md)
        if files:
            try:
                with open(files[0], "rb") as fh:
                    self.file_received.emit(os.path.basename(files[0]), fh.read())
            except OSError:
                return
        elif md.hasImage():
            img = md.imageData()
            if isinstance(img, QPixmap):
                img = img.toImage()
            self.file_received.emit("dropped_image.png", _image_to_png_bytes(img))
        event.acceptProposedAction()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class _ChoiceGroup(QFrame):
    """Card with caption, description and exclusive pill choices."""

    changed = Signal()

    def __init__(self, values: tuple, default, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._values = values
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(4)
        self.title = make_label("", "H3")
        self.desc = make_label("", "Subtle", wrap=True)
        lay.addWidget(self.title)
        lay.addWidget(self.desc)
        lay.addSpacing(6)
        host = QWidget(self)
        host.setObjectName("Transparent")
        flow = FlowLayout(host, 6, 6)
        self._group = QButtonGroup(self)
        self._btns: dict = {}
        for v in values:
            b = make_button("", "ChipButton")
            b.setCheckable(True)
            b.setChecked(v == default)
            b.clicked.connect(self.changed)
            self._group.addButton(b)
            self._btns[v] = b
            flow.addWidget(b)
        lay.addWidget(host)

    def set_texts(self, title: str, desc: str, labels: dict) -> None:
        self.title.setText(title)
        self.desc.setText(desc)
        for v, b in self._btns.items():
            b.setText(labels.get(v, str(v)))

    def value(self):
        return next((v for v, b in self._btns.items() if b.isChecked()), self._values[0])


class _DraftRow(QFrame):
    toggled = Signal()

    def __init__(self, draft: dict, lang: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._draft = dict(draft)
        self._lang = lang
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)
        self.include = QCheckBox(self)
        self.include.setChecked(bool(self._draft.get("_include", True)))
        self.include.toggled.connect(self._sync)
        self.include.toggled.connect(self.toggled)
        lay.addWidget(self.include)

        col = QVBoxLayout()
        col.setSpacing(6)
        self.title = QLineEdit(str(self._draft.get("title") or ""), self)
        self.title.setStyleSheet(
            "QLineEdit { border: 1px solid transparent; background: transparent; font-size: 14px; font-weight: 600; padding: 4px 6px; }"
            f"QLineEdit:hover {{ border: 1px solid {COLORS['border']}; background: #FFFFFF; }}"
            f"QLineEdit:focus {{ border: 1px solid {COLORS['brand']}; background: #FFFFFF; }}"
        )
        col.addWidget(self.title)
        times = QHBoxLayout()
        times.setSpacing(6)
        self.has_due = QCheckBox()
        self.due = QDateTimeEdit()
        self.due.setCalendarPopup(True)
        self.due.setDisplayFormat("yyyy-MM-dd HH:mm")
        date = parse_iso(self._draft.get("deadline"))
        self.has_due.setChecked(bool(date))
        self.due.setDateTime(QDateTime((date or preset_deadline("tomorrow")).replace(tzinfo=None)))
        self.confirm = QCheckBox()
        # Date-only entries and colloquial parts of day use fallback clocks.
        # Never silently accept those estimates as precise submission times.
        self._needs_check = self._draft.get("_estimated_clock", bool(date and (date.hour, date.minute) in (
            (23, 59), (22, 0), (9, 0))))
        self.confirm.setChecked(bool(self._draft.get("_checked", False)))
        self.has_due.toggled.connect(self._sync)
        self.has_due.toggled.connect(self.toggled)
        self.confirm.toggled.connect(self.toggled)
        self.confirm.toggled.connect(self._sync)
        self.title.textChanged.connect(lambda _: self.toggled.emit())
        self.due.dateTimeChanged.connect(lambda _: self.confirm.setChecked(True))
        times.addWidget(self.has_due)
        times.addWidget(self.due)
        times.addWidget(self.confirm)
        times.addStretch(1)
        col.addLayout(times)
        self.notes = QLineEdit(str(self._draft.get("notes") or ""))
        col.addWidget(self.notes)
        meta_host = QWidget(self)
        meta_host.setObjectName("Transparent")
        self._meta = FlowLayout(meta_host, 6, 6)
        self._meta.setContentsMargins(6, 0, 0, 0)
        col.addWidget(meta_host)
        lay.addLayout(col, 1)

        self.priority = QComboBox(self)
        for key in ("P0", "P1", "P2", "P3"):
            self.priority.addItem(key, key)
        prio = self._draft.get("priority") if self._draft.get("priority") in PRIORITY_STYLES else "P2"
        self.priority.setCurrentIndex(self.priority.findData(prio))
        self.priority.setFixedWidth(100)
        self.priority.currentIndexChanged.connect(self._style_priority)
        self.minutes = QSpinBox(self)
        minutes = int(self._draft.get("estimated_minutes") or 30)
        self.minutes.setRange(1, max(720, minutes))
        self.minutes.setSingleStep(5)
        self.minutes.setValue(minutes)
        self.minutes.setFixedWidth(124)
        self.conf = QLabel(self)
        self.conf.setMinimumWidth(70)
        self.conf.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.conf.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.priority)
        lay.addWidget(self.minutes)
        lay.addWidget(self.conf, 0, Qt.AlignmentFlag.AlignVCenter)
        self.set_language(lang)
        self._style_priority()
        self._sync()

    def _style_priority(self) -> None:
        ps = PRIORITY_STYLES.get(self.priority.currentData() or "P2", PRIORITY_STYLES["P2"])
        self.priority.setStyleSheet(f"QComboBox {{ color: {ps['fg']}; font-weight: 700; }}")

    def _sync(self) -> None:
        on = self.include.isChecked()
        self.due.setEnabled(on and self.has_due.isChecked())
        self.confirm.setVisible(self._needs_check and self.has_due.isChecked())
        for w in (self.title, self.priority, self.minutes, self.has_due, self.confirm, self.notes):
            w.setEnabled(on)
        self.setStyleSheet("" if on else "QFrame#Card { background: #FAFCFB; }")
        pending = self._needs_check and self.has_due.isChecked() and not self.confirm.isChecked()
        self.conf.setText("核对时间" if self._lang == "zh" else "Check time")
        self.conf.setVisible(on and pending)
        style_pill(self.conf, "#A54804", COLORS["warning_soft"])

    def set_language(self, lang: str) -> None:
        self.minutes.setSuffix(" 分钟" if lang == "zh" else " min")
        clear_layout(self._meta)
        host = self._meta.parentWidget()
        self.has_due.setText("截止" if lang == "zh" else "Due")
        self.due.setAccessibleName("截止时间" if lang == "zh" else "Deadline")
        self.confirm.setText("已核对时间" if lang == "zh" else "Verified")
        self.notes.setPlaceholderText("提交要求、当前进度（可选）" if lang == "zh" else "Requirements or progress (optional)")
        self.notes.setAccessibleName(self.notes.placeholderText())
        self.priority.setAccessibleName("优先级" if lang == "zh" else "Priority")
        self.minutes.setAccessibleName("剩余用时" if lang == "zh" else "Time left")
        self.title.setAccessibleName("任务名称" if lang == "zh" else "Task name")
        start = self._draft.get("fixed_start")
        if start:
            when = ("固定开始 " if lang == "zh" else "Fixed start ") + format_datetime(start, lang)
            self._meta.addWidget(IconChip("clock", when, "plain", host))
        energy = self._draft.get("energy_required")
        if energy in ("low", "medium", "high"):
            labels = {"low": ("低精力", "Low energy"), "medium": ("中精力", "Medium energy"), "high": ("高精力", "High energy")}
            zh, en = labels[energy]
            self._meta.addWidget(IconChip("bolt" if energy == "high" else "leaf" if energy == "low" else "battery",
                                          en if lang == "en" else zh, "plain", host))
        if self._draft.get("category"):
            self._meta.addWidget(IconChip("", _category_label(str(self._draft["category"]), lang), "plain", host))


    def is_ready(self):
        return bool(self.title.text().strip()) and (
            not self._needs_check or not self.has_due.isChecked() or self.confirm.isChecked())

    def result(self) -> dict:
        out = {k: v for k, v in self._draft.items() if not k.startswith("_")}
        out["title"] = self.title.text().strip() or out.get("title", "")
        out["notes"] = self.notes.text().strip()
        original = parse_iso(out.get("deadline"))
        value = self.due.dateTime().toPython()
        if not self.has_due.isChecked():
            out["deadline"] = None
        elif not original or original.replace(tzinfo=None, microsecond=0) != value.replace(microsecond=0):
            out["deadline"] = to_iso(value)
        out["priority"] = self.priority.currentData() or "P2"
        out["estimated_minutes"] = int(self.minutes.value())
        return out

    def snapshot(self) -> dict:
        data = self.result()
        data["_include"] = self.include.isChecked()
        data["_checked"] = self.confirm.isChecked()
        return data


class OnboardingDialog(GlassDialog):
    intake_text_requested = Signal(str)
    intake_voice_requested = Signal(str)
    intake_image_requested = Signal(str, bytes, str)
    onboarding_finished = Signal(dict)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None, *, rhythm=None, quick=False):
        super().__init__(parent)
        self.quick = quick
        self.batch_start = None
        self._initial_rhythm = rhythm or {}
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._step = 0
        self._mode = "text"
        self._busy = False
        self._drafts: list[dict] = []
        self._rows: list[_DraftRow] = []
        self._note = ""
        self._image: tuple[str, bytes] | None = None
        self._listening = False
        self._voice_state = "voice_idle"
        self._voice_worker = None
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        area = self.screen().availableGeometry()
        self.setMinimumSize(760, 460)
        self.resize(min(878, area.width()-32), min(714, area.height()-40))

        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._voice_clock = QElapsedTimer()

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(14)
        self.pet = MotePetWidget("compact", self)
        head.addWidget(self.pet, 0, Qt.AlignmentFlag.AlignVCenter)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        self._title = make_label("", "H1")
        self._subtitle = make_label("", "Muted", wrap=True)
        titles.addStretch(1)
        titles.addWidget(self._title)
        titles.addWidget(self._subtitle)
        titles.addStretch(1)
        head.addLayout(titles, 1)
        self._timer_pill = QLabel("00:00", self)
        self._timer_pill.setObjectName("TimerPill")
        head.addWidget(self._timer_pill, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        self._steps = _StepIndicator(self)
        root.addWidget(self._steps)

        self._stack = QStackedWidget(self)
        self._stack.addWidget(self._build_capture())
        self._stack.addWidget(self._build_rhythm())
        self._stack.addWidget(self._build_review())
        if area.height() < 700:
            body = QScrollArea(self)
            body.setFrameShape(QFrame.Shape.NoFrame)
            body.setWidgetResizable(True)
            body.setWidget(self._stack)
            root.addWidget(body, 1)
        else:
            root.addWidget(self._stack, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self._back_btn = make_button("", "GhostButton", icon="chevron_left", icon_size=14)
        self._back_btn.clicked.connect(lambda: self._go(0 if self.quick else self._step - 1))
        self._skip_btn = make_button("", "GhostButton")
        self._skip_btn.clicked.connect(self.reject if quick else lambda: self._go(1))
        self._next_btn = make_button("", "PrimaryButton")
        self._next_btn.setIconSize(QSize(16, 16))
        self._next_btn.clicked.connect(self._on_primary)
        foot.addWidget(self._back_btn)
        foot.addStretch(1)
        foot.addWidget(self._skip_btn)
        foot.addWidget(self._next_btn)
        root.addLayout(foot)

        paste = QShortcut(QKeySequence(QKeySequence.StandardKey.Paste), self)
        paste.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        paste.activated.connect(self._paste_image)

        self._select_mode("text")
        self.set_language(self._lang)
        self._go(0)

    # ================================================================ builders
    def _build_capture(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Transparent")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)
        modes = QHBoxLayout()
        modes.setSpacing(10)
        self._mode_cards = {
            "text": _ModeCard("text", COLORS["brand"]),
            "voice": _ModeCard("mic", COLORS["info"]),
            "photo": _ModeCard("image", COLORS["violet"]),
        }
        for key, card in self._mode_cards.items():
            card.clicked.connect(lambda k=key: self._select_mode(k))
            modes.addWidget(card)
        lay.addLayout(modes)

        self._mode_stack = QStackedWidget(page)
        # text
        tp = QWidget()
        tp.setObjectName("Transparent")
        tl = QVBoxLayout(tp)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(8)
        self._text_edit = QPlainTextEdit(tp)
        self._text_edit.textChanged.connect(self._sync_primary)
        tl.addWidget(self._text_edit, 1)
        trow = QHBoxLayout()
        trow.setSpacing(6)
        self._tpl_caption = make_label("", "Caption")
        trow.addWidget(self._tpl_caption)
        self._tpl_btns: dict[str, QPushButton] = {}
        for key in _TEMPLATES:
            b = make_button("", "ChipButton", icon="sparkle", icon_color=COLORS["brand"], icon_size=12)
            b.clicked.connect(lambda _=False, k=key: self._apply_template(k))
            self._tpl_btns[key] = b
            trow.addWidget(b)
        trow.addStretch(1)
        tl.addLayout(trow)
        self._mode_stack.addWidget(tp)

        # voice
        vp = QWidget()
        vp.setObjectName("Transparent")
        vl = QHBoxLayout(vp)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(16)
        mic_card = QFrame(vp)
        mic_card.setObjectName("Card")
        mic_card.setFixedWidth(230)
        ml = QVBoxLayout(mic_card)
        ml.setContentsMargins(16, 18, 16, 16)
        ml.setSpacing(8)
        self._big_mic = _BigMic(mic_card)
        self._big_mic.clicked.connect(self._toggle_listen)
        ml.addWidget(self._big_mic, 0, Qt.AlignmentFlag.AlignHCenter)
        self._voice_state_lbl = make_label("", "H3")
        self._voice_state_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._voice_state_lbl.setWordWrap(True)
        self._voice_time = make_label("00:00", "Mono")
        self._voice_time.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._voice_sample_btn = make_button("", "SecondaryButton", icon="wave", icon_color=COLORS["info"], icon_size=14)
        self._voice_sample_btn.clicked.connect(self._use_voice_sample)
        ml.addWidget(self._voice_state_lbl)
        ml.addWidget(self._voice_time)
        ml.addStretch(1)
        ml.addWidget(self._voice_sample_btn)
        vl.addWidget(mic_card)
        vcol = QVBoxLayout()
        vcol.setSpacing(6)
        self._voice_caption = make_label("", "Caption")
        self._voice_edit = QPlainTextEdit(vp)
        self._voice_edit.textChanged.connect(self._sync_primary)
        self._voice_note = make_label("", "Subtle", wrap=True)
        vcol.addWidget(self._voice_caption)
        vcol.addWidget(self._voice_edit, 1)
        vcol.addWidget(self._voice_note)
        vl.addLayout(vcol, 1)
        self._mode_stack.addWidget(vp)

        # photo
        pp = QWidget()
        pp.setObjectName("Transparent")
        pl = QVBoxLayout(pp)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(10)
        self._drop = _DropZone(pp)
        self._drop.clicked.connect(self._pick_image)
        self._drop.file_received.connect(self._set_image)
        dl = QVBoxLayout(self._drop)
        dl.setContentsMargins(18, 16, 18, 16)
        dl.setSpacing(6)
        self._drop_empty = QWidget(self._drop)
        self._drop_empty.setObjectName("Transparent")
        de = QVBoxLayout(self._drop_empty)
        de.setSpacing(6)
        up = QLabel(self._drop_empty)
        up.setPixmap(icon_pixmap("upload", COLORS["brand"], 30))
        up.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drop_title = make_label("", "H3")
        self._drop_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drop_sub = make_label("", "Subtle")
        self._drop_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        de.addStretch(1)
        de.addWidget(up)
        de.addWidget(self._drop_title)
        de.addWidget(self._drop_sub)
        de.addStretch(1)
        self._drop_preview = QWidget(self._drop)
        self._drop_preview.setObjectName("Transparent")
        self._drop_preview_lay = QHBoxLayout(self._drop_preview)
        self._drop_preview_lay.setSpacing(16)
        dl.addWidget(self._drop_empty)
        dl.addWidget(self._drop_preview)
        self._drop_preview.hide()
        pl.addWidget(self._drop, 1)
        self._hint_caption = make_label("", "Caption")
        self._hint_edit = QLineEdit(pp)
        pl.addWidget(self._hint_caption)
        pl.addWidget(self._hint_edit)
        self._mode_stack.addWidget(pp)
        lay.addWidget(self._mode_stack, 1)

        busy_row = QHBoxLayout()
        busy_row.setSpacing(10)
        self._busy_bar = BusyIndicator(page, height=4)
        self._busy_lbl = make_label("", "Muted")
        busy_row.addWidget(self._busy_lbl)
        busy_row.addWidget(self._busy_bar, 1)
        self._busy_host = QWidget(page)
        self._busy_host.setObjectName("Transparent")
        self._busy_host.setLayout(busy_row)
        self._busy_host.hide()
        lay.addWidget(self._busy_host)
        return page

    def _build_rhythm(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Transparent")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)
        self._r_title = make_label("", "H2")
        self._r_sub = make_label("", "Muted", wrap=True)
        lay.addWidget(self._r_title)
        lay.addWidget(self._r_sub)
        grid = QGridLayout()
        grid.setSpacing(12)
        self._g_focus = _ChoiceGroup(_FOCUS_CHOICES, self._initial_rhythm.get("daily_focus_minutes", 240))
        self._g_window = _ChoiceGroup(_WINDOW_CHOICES, self._initial_rhythm.get("preferred_window", "evening"))
        self._g_block = _ChoiceGroup(_BLOCK_CHOICES, self._initial_rhythm.get("max_block_minutes", 60))
        self._g_break = _ChoiceGroup(_BREAK_CHOICES, self._initial_rhythm.get("break_minutes", 15))
        for g in (self._g_focus, self._g_window, self._g_block, self._g_break):
            g.changed.connect(self._update_summary)
        grid.addWidget(self._g_focus, 0, 0)
        grid.addWidget(self._g_window, 0, 1)
        grid.addWidget(self._g_block, 1, 0)
        grid.addWidget(self._g_break, 1, 1)
        lay.addLayout(grid)
        summary = QFrame(page)
        summary.setObjectName("SoftCard")
        sl = QHBoxLayout(summary)
        sl.setContentsMargins(14, 10, 14, 10)
        sl.setSpacing(10)
        ic = QLabel(summary)
        ic.setPixmap(icon_pixmap("clock", COLORS["brand"], 18))
        self._summary = make_label("", "Body", wrap=True)
        sl.addWidget(ic)
        sl.addWidget(self._summary, 1)
        lay.addWidget(summary)
        lay.addStretch(1)
        return page

    def _build_review(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Transparent")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        top = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        self._v_title = make_label("", "H2")
        self._v_sub = make_label("", "Muted", wrap=True)
        tcol.addWidget(self._v_title)
        tcol.addWidget(self._v_sub)
        top.addLayout(tcol, 1)
        self._sel_badge = make_badge("", "brand")
        self._sel_all = make_button("", "LinkButton")
        self._sel_all.clicked.connect(self._toggle_all)
        top.addWidget(self._sel_badge, 0, Qt.AlignmentFlag.AlignBottom)
        top.addWidget(self._sel_all, 0, Qt.AlignmentFlag.AlignBottom)
        lay.addLayout(top)

        self._note_card = QFrame(page)
        self._note_card.setObjectName("SoftCard")
        nl = QHBoxLayout(self._note_card)
        nl.setContentsMargins(12, 8, 12, 8)
        nl.setSpacing(8)
        nic = QLabel(self._note_card)
        nic.setPixmap(icon_pixmap("sparkle", COLORS["brand"], 16))
        self._note_lbl = QPlainTextEdit()
        self._note_lbl.setReadOnly(True)
        self._note_lbl.setFixedHeight(56)
        self._note_lbl.setStyleSheet("background: transparent; border: none; padding: 0;")
        nl.addWidget(nic, 0, Qt.AlignmentFlag.AlignTop)
        nl.addWidget(self._note_lbl, 1)
        self._note_card.hide()
        lay.addWidget(self._note_card)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        self._rows_lay = QVBoxLayout(content)
        self._rows_lay.setContentsMargins(0, 0, 8, 0)
        self._rows_lay.setSpacing(8)
        scroll.setWidget(content)
        lay.addWidget(scroll, 1)
        return page

    # ================================================================ public
    def review_extraction(self, result):
        drafts = result.get("extracted_tasks") or []
        if "verify_deadlines" in result:
            checks = set(result["verify_deadlines"])
            drafts = [dict(draft, _estimated_clock=i in checks) for i, draft in enumerate(drafts)]
        self.set_extracted_drafts(drafts, str(result.get("extracted_text") or ""))

    def set_extracted_drafts(self, drafts: list[dict], extracted_note: str = "") -> None:
        self._drafts = [dict(d, _include=True) for d in (drafts or [])]
        self._note = extracted_note or (self._voice_edit.toPlainText() if self._mode == "voice"
                                        else self._text_edit.toPlainText() if self._mode == "text" else "")
        self.set_busy(False)
        self._rebuild_rows()
        if self._step == 0:
            self._go(2 if self.quick else 1)

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        if busy:
            self._subtitle.setStyleSheet("")
            self._subtitle.setText(("预览完成前不会更改日历。" if self._lang == "zh" else "Your calendar stays unchanged.")
                                   if self.quick else _t("subtitle", self._lang))
        self._busy_host.setVisible(self._busy)
        self._busy_bar.set_running(self._busy)
        for card in self._mode_cards.values():
            card.setEnabled(not self._busy)
        self._mode_stack.setEnabled(not self._busy)
        self._skip_btn.setEnabled(not self._busy)
        self._back_btn.setEnabled(not self._busy)
        self._stack.widget(2).setEnabled(not self._busy)
        self.pet.set_mood("thinking" if self._busy else ("cheering" if self._step == 2 and self._drafts else "calm"))
        self._sync_primary()

    def set_language(self, lang: str) -> None:
        if self._rows:
            self._drafts = [r.snapshot() for r in self._rows]
        lang = self._lang = normalize_lang(lang)
        self.setWindowTitle(_t("window", lang))
        self._title.setText(_t("title", lang))
        self._subtitle.setText(_t("subtitle", lang))
        if self.quick:
            self.setWindowTitle("快速录入" if lang == "zh" else "Quick capture")
            self._title.setText(self.windowTitle())
            self._subtitle.setText("每行一项，按现有专注设置预览。确认前不会改变日历。" if lang == "zh" else
                                   "One task per line. Preview with your current focus settings before applying.")
            self._steps.set_labels([_t("step1", lang), _t("step3", lang), _t("launch", lang)])
            self._timer_pill.hide()
        else:
            self._steps.set_labels([_t("step1", lang), _t("step2", lang), _t("step3", lang)])
        for key, card in self._mode_cards.items():
            card.title.setText(_t(f"m_{key}", lang))
            card.desc.setText(_t(f"m_{key}_d", lang))
        self._text_edit.setPlaceholderText(_t("text_ph", lang))
        self._tpl_caption.setText(_t("templates", lang))
        for key, b in self._tpl_btns.items():
            b.setText(_t(key, lang))
        self._voice_state_lbl.setText(_t(self._voice_state, lang))
        self._voice_sample_btn.setText(_t("voice_sample", lang))
        self._voice_caption.setText(_t("voice_transcript", lang))
        self._voice_edit.setPlaceholderText(_t("voice_ph", lang))
        self._voice_note.setText(_t("voice_note", lang))
        self._drop_title.setText(_t("drop_title", lang))
        self._drop_sub.setText(_t("drop_sub", lang))
        self._hint_caption.setText(_t("hint", lang))
        self._hint_edit.setPlaceholderText(_t("hint_ph", lang))
        self._busy_lbl.setText(_t("extracting", lang))
        self._r_title.setText(_t("r_title", lang))
        self._r_sub.setText(_t("r_sub", lang))
        hours = {v: _t("hours", lang, n=f"{v / 60:g}") for v in _FOCUS_CHOICES}
        self._g_focus.set_texts(_t("r_focus", lang), _t("r_focus_d", lang), hours)
        self._g_window.set_texts(_t("r_window", lang), _t("r_window_d", lang), {w: _t(f"w_{w}", lang) for w in _WINDOW_CHOICES})
        self._g_block.set_texts(_t("r_block", lang), _t("r_block_d", lang), {v: _t("mins", lang, n=v) for v in _BLOCK_CHOICES})
        self._g_break.set_texts(_t("r_break", lang), _t("r_break_d", lang), {v: _t("mins", lang, n=v) for v in _BREAK_CHOICES})
        self._update_summary()
        self._v_title.setText(_t("v_title", lang))
        self._v_sub.setText(_t("v_sub", lang))
        self._back_btn.setText(_t("back", lang))
        self._skip_btn.setText(("取消" if lang == "zh" else "Cancel") if self.quick else _t("skip", lang))
        if self._image:
            self._set_image(*self._image)
        self._rebuild_rows()
        self._update_nav()

    # ================================================================ internals
    def _tick(self) -> None:
        secs = int(self._elapsed.elapsed() / 1000)
        self._timer_pill.setText(f"{secs // 60:02d}:{secs % 60:02d}")
        set_prop(self._timer_pill, "tone", "warn" if secs >= 180 else "")
        if self._listening:
            v = int(self._voice_clock.elapsed() / 1000)
            self._voice_time.setText(f"{v // 60:02d}:{v % 60:02d}")

    def elapsed_seconds(self) -> int:
        return int(self._elapsed.elapsed() / 1000)

    def _select_mode(self, mode: str) -> None:
        self._mode = mode
        for key, card in self._mode_cards.items():
            card.set_checked(key == mode)
        self._mode_stack.setCurrentIndex({"text": 0, "voice": 1, "photo": 2}[mode])
        self._sync_primary()

    def _apply_template(self, key: str) -> None:
        zh, en = _TEMPLATES[key]
        self._text_edit.setPlainText(en if self._lang == "en" else zh)
        self._text_edit.setFocus()

    def _stop_voice_worker(self) -> None:
        w = self._voice_worker
        self._voice_worker = None
        if w is not None and w.isRunning():
            w.stop_listening()
            w.wait(500)

    def show_error(self, message):
        self.set_busy(False)
        self._subtitle.setText(message[:180])
        self._subtitle.setStyleSheet(f"color:{COLORS['coral_text']};")

    def done(self, result: int) -> None:
        self._timer.stop()
        self._stop_voice_worker()
        super().done(result)

    def _toggle_listen(self) -> None:
        from desktop.voice_helper import VoiceDictationWorker, open_microphone_settings, request_microphone_permission

        if self._listening:
            w = self._voice_worker
            if w and w.isRunning():
                if w.stage == "downloading":
                    w.stop_listening()
                    self._listening = False
                    self._big_mic.set_active(False)
                    self._voice_state = "voice_idle"
                    self.pet.set_mood("calm")
                    self._voice_state_lbl.setText(_t(self._voice_state, self._lang))
                elif w.stage in ("init", "recording"):
                    w.stop_and_transcribe()
                    self._voice_state_lbl.setText("Transcribing…" if self._lang == "en" else "正在识别…")
            return

        def _start() -> None:
            self._listening = True
            self._big_mic.set_active(True)
            self._voice_clock.restart()
            self._voice_time.setText("00:00")
            self._voice_state = "voice_on"
            self.pet.set_mood("focused")
            w = VoiceDictationWorker(lang=self._lang, parent=self)
            self._voice_worker = w

            def _finish_ui(state: str, msg: str | None = None) -> None:
                self._listening = False
                self._big_mic.set_active(False)
                self._voice_state = state
                self.pet.set_mood("calm")
                self._voice_state_lbl.setText(msg if msg is not None else _t(state, self._lang))

            def _on_text(transcript: str, _elapsed: float) -> None:
                if self._voice_worker is not w:
                    return
                cur = self._voice_edit.toPlainText().strip()
                self._voice_edit.setPlainText(f"{cur} {transcript}" if cur else transcript)
                _finish_ui("voice_done")

            def _on_failed(reason: str) -> None:
                if self._voice_worker is w:
                    _finish_ui("voice_idle", reason)

            w.status_changed.connect(lambda s: self._voice_state_lbl.setText(s) if self._voice_worker is w else None)
            w.transcribed.connect(_on_text)
            w.failed.connect(_on_failed)
            w.finished.connect(lambda wk=w: setattr(self, "_voice_worker", None) if self._voice_worker is wk else None)
            w.finished.connect(w.deleteLater)
            w.start()

        def _denied(reason: str) -> None:
            if reason == "no_device":
                self._voice_state_lbl.setText("No microphone detected." if self._lang == "en" else "未检测到麦克风设备。")
                return
            self._voice_state_lbl.setText("Microphone access denied." if self._lang == "en" else "未获得麦克风权限。")
            open_microphone_settings()

        request_microphone_permission(_start, _denied)

    def _use_voice_sample(self) -> None:
        zh, en = _VOICE_SAMPLE
        self._voice_edit.setPlainText(en if self._lang == "en" else zh)
        if self._listening:
            self._stop_voice_worker()
            self._listening = False
            self._big_mic.set_active(False)
            self.pet.set_mood("calm")
        self._voice_state = "voice_done"
        self._voice_state_lbl.setText(_t(self._voice_state, self._lang))

    def _pick_image(self) -> None:
        if self._busy:
            return
        path, _ = QFileDialog.getOpenFileName(self, _t("pick_title", self._lang), "", _t("pick_filter", self._lang))
        if not path:
            return
        try:
            with open(path, "rb") as fh:
                self._set_image(os.path.basename(path), fh.read())
        except OSError:
            return

    def _paste_image(self) -> None:
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QPlainTextEdit)) and not QApplication.clipboard().mimeData().hasImage():
            focus.paste()
            return
        md = QApplication.clipboard().mimeData()
        if md.hasImage():
            img = md.imageData()
            if isinstance(img, QPixmap):
                img = img.toImage()
            self._select_mode("photo")
            self._set_image("pasted_image.png", _image_to_png_bytes(img))
        elif isinstance(focus, (QLineEdit, QPlainTextEdit)):
            focus.paste()

    def _set_image(self, filename: str, raw: bytes) -> None:
        if not raw:
            return
        self._image = (filename, bytes(raw))
        clear_layout(self._drop_preview_lay)
        pm = QPixmap()
        if pm.loadFromData(bytes(raw)):
            self._drop_preview_lay.addWidget(RoundedImage(pm, 260, 150))
        info = QVBoxLayout()
        info.setSpacing(4)
        info.addStretch(1)
        info.addWidget(make_label(filename, "H3"))
        kb = len(raw) / 1024
        info.addWidget(make_label(f"{kb / 1024:.1f} MB" if kb > 1024 else f"{kb:.0f} KB", "Subtle"))
        replace = make_button(_t("replace", self._lang), "SecondaryButton", icon="upload", icon_size=14)
        replace.clicked.connect(self._pick_image)
        info.addWidget(replace, 0, Qt.AlignmentFlag.AlignLeft)
        info.addStretch(1)
        self._drop_preview_lay.addLayout(info, 1)
        self._drop_empty.hide()
        self._drop_preview.show()
        self._sync_primary()

    def _can_extract(self) -> bool:
        if self._mode == "text":
            return bool(self._text_edit.toPlainText().strip())
        if self._mode == "voice":
            return bool(self._voice_edit.toPlainText().strip())
        return self._image is not None

    def _sync_primary(self) -> None:
        if not hasattr(self, "_next_btn"):
            return
        if self._step == 0:
            self._next_btn.setEnabled(self._can_extract() and not self._busy)
        elif self._step == 2:
            chosen = [r for r in self._rows if r.include.isChecked()]
            ready = all(r.is_ready() for r in chosen) and (bool(chosen) or not self.quick)
            self._next_btn.setEnabled(ready and not self._busy)
            if not ready:
                self._v_sub.setText("请勾选任务，填写标题，并核对预估的截止时间。可修改时间或取消「截止」。"
                                    if self._lang == "zh" else "Select a task, check its title and verify or clear estimated deadlines.")
            else:
                self._v_sub.setText(_t("v_sub", self._lang))
        else:
            self._next_btn.setEnabled(not self._busy)

    def _on_primary(self) -> None:
        if self._step == 0:
            if not self._can_extract() or self._busy:
                return
            self.set_busy(True)
            if self._mode == "text":
                self.intake_text_requested.emit(self._text_edit.toPlainText().strip())
            elif self._mode == "voice":
                self.intake_voice_requested.emit(self._voice_edit.toPlainText().strip())
            elif self._image:
                self.intake_image_requested.emit(self._image[0], self._image[1], self._hint_edit.text().strip())
        elif self._step == 1:
            self._go(2)
        else:
            self._finish()

    def _go(self, step: int) -> None:
        step = max(0, min(2, step))
        self._step = step
        self._stack.setCurrentIndex(step)
        self._steps.set_step(1 if self.quick and step == 2 else step)
        if step == 2:
            self.pet.set_mood("cheering" if self._drafts else "calm")
        elif not self._busy:
            self.pet.set_mood("calm")
        self._update_nav()

    def _update_nav(self) -> None:
        lang = self._lang
        self._back_btn.setVisible(self._step > 0)
        self._skip_btn.setVisible(self._step == 0)
        if self._step == 0:
            self._next_btn.setText(_t("extract", lang))
            self._next_btn.setIcon(make_icon("sparkle", "#FFFFFF", 16))
        elif self._step == 1:
            self._next_btn.setText(_t("next_review", lang))
            self._next_btn.setIcon(make_icon("arrow_right", "#FFFFFF", 16))
        else:
            self._next_btn.setText(_t("launch", lang))
            self._next_btn.setIcon(make_icon("play", "#FFFFFF", 16))
        self._sync_primary()

    def _update_summary(self) -> None:
        lang = self._lang
        focus = self._g_focus.value()
        window = _t(f"w_{self._g_window.value()}", lang)
        self._summary.setText(_t(
            "r_summary", lang,
            focus=_t("hours", lang, n=f"{focus / 60:g}"),
            window=window if lang == "zh" else window.lower(),
            block=_t("mins", lang, n=self._g_block.value()),
            brk=_t("mins", lang, n=self._g_break.value()),
        ))

    def _rebuild_rows(self) -> None:
        clear_layout(self._rows_lay)
        self._rows = []
        lang = self._lang
        self._note_lbl.setPlainText(self._note)
        self._note_card.setVisible(bool(self._note))
        if not self._drafts:
            empty = make_label(_t("empty_drafts", lang), "Muted", wrap=True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(40, 40, 40, 40)
            self._rows_lay.addWidget(empty)
        for d in self._drafts:
            row = _DraftRow(d, lang)
            row.toggled.connect(self._update_selection)
            self._rows.append(row)
            self._rows_lay.addWidget(row)
        self._rows_lay.addStretch(1)
        self._update_selection()

    def _update_selection(self) -> None:
        total = len(self._rows)
        chosen = sum(1 for r in self._rows if r.include.isChecked())
        set_badge(self._sel_badge, _t("selected", self._lang, a=chosen, b=total))
        self._sel_badge.setVisible(total > 0)
        self._sel_all.setVisible(total > 0)
        self._sel_all.setText(_t("select_none" if chosen == total and total else "select_all", self._lang))
        self._sync_primary()

    def _toggle_all(self) -> None:
        target = not all(r.include.isChecked() for r in self._rows)
        for r in self._rows:
            r.include.setChecked(target)

    def _finish(self) -> None:
        if self._busy or (self._step == 2 and not self._next_btn.isEnabled()):
            return
        payload = {
            "daily_focus_minutes": int(self._g_focus.value()),
            "preferred_window": str(self._g_window.value()),
            "max_block_minutes": int(self._g_block.value()),
            "break_minutes": int(self._g_break.value()),
            "elapsed_seconds": self.elapsed_seconds(),
            "confirmed_drafts": [r.result() for r in self._rows if r.include.isChecked()],
            "source": "image" if self._mode == "photo" else self._mode,
        }
        self.onboarding_finished.emit(payload)

    def preferences(self) -> dict:
        """Current rhythm choices (handy for the controller before finishing)."""
        return {
            "daily_focus_minutes": int(self._g_focus.value()),
            "preferred_window": str(self._g_window.value()),
            "max_block_minutes": int(self._g_block.value()),
            "break_minutes": int(self._g_break.value()),
        }


__all__ = ["OnboardingDialog"]
