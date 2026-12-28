"""AI chat widgets: proposal diff cards with MACP compliance shield, chat bubbles,
multimodal composer (text / voice / photo, drag-drop + Ctrl+V image paste) and the chat page.
"""
from __future__ import annotations

import base64
import os
from datetime import timedelta

from PySide6.QtCore import QBuffer, QByteArray, QDateTime, QElapsedTimer, QIODevice, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .animations import install_motion
from .model_picker import ModelPicker
from .pet_widget import MoteOrbAvatar, MotePetWidget, active_ui_mode, detect_agent_persona
from .task_widgets import UrgentDropInDialog
from .vendor_icons import vendor_id_for_message
from .theme import (
    COLORS,
    MOOD_PALETTES,
    ElidedLabel,
    FlowLayout,
    TypingDots,
    apply_shadow,
    clear_layout,
    icon_pixmap,
    make_badge,
    make_button,
    make_icon,
    make_icon_button,
    make_label,
    normalize_lang,
    parse_iso,
    preset_deadline,
    now_local,
    scroll_to_bottom_later,
    set_badge,
    style_pill,
    to_iso,
)

_T: dict[str, tuple[str, str]] = {
    # proposal
    "proposal": ("日程调整方案", "Schedule proposal"),
    "st_pending": ("待确认", "Pending review"),
    "st_stale": ("日历已变化", "Calendar changed"),
    "st_replaced": ("已生成新版", "Replaced"),
    "st_editing": ("调整中", "Editing"),
    "replan": ("重新排期", "Recalculate"),
    "old_time": ("原时段", "Before"),
    "new_time": ("新时段", "After"),
    "edit_draft": ("编辑", "Edit"),
    "fix_conflict": ("处理冲突", "Resolve"),
    "try_slot": ("试排 {slot}", "Try {slot}"),
    "reset_draft": ("还原", "Reset"),
    "priority": ("优先级", "Priority"),
    "duration": ("时长", "Duration"),
    "deadline": ("截止时间", "Deadline"),
    "fixed_start": ("固定开始", "Fixed start"),
    "fixed": ("固定", "Fixed"),
    "edit_hint": ("先保留固定时段，再按 P0 到 P3 试排。同级按录入顺序。", "Fixed slots go first, then P0 to P3. Ties follow entry order."),
    "trial": ("试排中…", "Calculating…"),
    "trial_time": ("试排", "Preview"),
    "trial_ok": ("可排入", "Fits"),
    "was": ("原", "Was"),
    "trial_same": ("时段不变", "Same time"),
    "trial_failed": ("试排失败，可点更新预览重试。", "Preview failed. Use Update preview to retry."),
    "update_preview": ("更新预览", "Update preview"),
    "cancel_edit": ("取消修改", "Cancel edits"),
    "stale_hint": ("任务或专注节奏已变动。重新排期后可对照新旧时段。", "Tasks or focus settings changed. Recalculate to compare time slots."),
    "st_applied": ("已应用", "Applied"),
    "st_dismissed": ("已忽略", "Dismissed"),
    "st_undone": ("已撤销", "Undone"),
    "confirm_delete": ("确认删除", "Confirm deletion"),
    "confirm_mixed": ("确认全部变更（含删除）", "Confirm all, including deletion"),
    "undo_batch": ("撤销本次", "Undo this change"),
    "not_latest": ("只能先撤销最近一批变更。", "Undo the most recent change first."),
    "not_undoable": ("这次变更已无法撤销。", "This change can no longer be undone."),
    "review_again": ("重新预览", "Refresh preview"),
    "review_unavailable": ("请重新发送原指令或选择目标任务。", "Resend the request or select the task again."),
    "ct_deleted": ("将删除", "Will delete"),
    "ct_removed": ("已删除", "Deleted"),
    "ct_restored": ("已恢复", "Restored"),
    "ct_kept": ("已保留", "Kept"),
    "ct_add_undone": ("已撤销新增", "Addition undone"),
    "ct_add_skipped": ("未添加", "Not added"),
    "ct_unchanged": ("未变更", "Unchanged"),
    "changes_applied": ("变更已应用。", "Changes applied."),
    "changes_dismissed": ("已取消这次变更。", "Changes canceled."),
    "changes_undone": ("已撤销这次变更。", "Changes undone."),
    "changes_replaced": ("已生成新预览，旧方案已失效。", "A new preview replaces this one."),
    "apply": ("应用方案", "Apply plan"),
    "applied_btn": ("已应用到日程", "Applied to schedule"),
    "dismiss": ("暂不需要", "Dismiss"),
    "dismissed_btn": ("已忽略", "Dismissed"),
    "undone_btn": ("已撤销", "Undone"),
    "no_changes": ("没有需要调整的任务。", "No task changes needed."),
    "new_slot": ("新安排", "New"),
    "shield": ("MACP 合规护盾", "MACP Compliance Shield"),
    "json_valid": ("JSON 原生合规", "Valid JSON"),
    "json_repaired": ("JSON 已修复 ×{n}", "JSON repaired ×{n}"),
    "fallback": ("已启用安全回退", "Safe fallback used"),
    "latency": ("{n} ms", "{n} ms"),
    "show_v": ("查看已拦截的 {n} 项违规", "Show {n} caught violation(s)"),
    "hide_v": ("收起违规详情", "Hide violation details"),
    "no_v": ("未发现违规，方案直接通过校验。", "No violations — passed validation cleanly."),
    "sev_blocked": ("已拦截", "Blocked"),
    "sev_repaired": ("已修复", "Repaired"),
    "sev_warning": ("提醒", "Warning"),
    "sev_info": ("信息", "Info"),
    "ct_added": ("新增", "Added"),
    "ct_rescheduled": ("改期", "Moved"),
    "ct_updated": ("更新", "Updated"),
    "ct_completed": ("完成", "Done"),
    "ct_split": ("拆分", "Split"),
    "ct_conflict_flagged": ("冲突", "Conflict"),
    "risk_tight": ("时间紧", "Tight"),
    "risk_overdue": ("已逾期", "Overdue"),
    "risk_conflict": ("冲突", "Conflict"),
    # bubbles
    "mode_text": ("文字", "Text"),
    "mode_voice": ("语音", "Voice"),
    "mode_image": ("图片", "Photo"),
    "mode_quick_signal": ("快捷信号", "Quick signal"),
    "you": ("你", "You"),
    "image_attached": ("已附加图片", "Image attached"),
    # composer
    "ph": ("随便聊聊，或者说说你的日程安排…（Enter 发送，Shift+Enter 换行，可粘贴或拖入图片）",
           "Chat freely or tell me what changed… (Enter to send, Shift+Enter for newline, paste or drop an image)"),
    "ph_busy": ("正在回复你，你可以先写下一句…", "Replying — feel free to type your next message…"),
    "ph_image": ("给这张图片加一句说明（可选），例如：这是第 12 周的课表",
                 "Add a hint for this image (optional), e.g. Week 12 syllabus"),
    "p_plan": ("帮我排今天", "Plan my day"),
    "p_plan_text": ("帮我把今天剩下的任务排一下，优先保证最近的截止。", "Please plan the rest of my day, protecting the nearest deadlines first."),
    "p_next": ("下一步做什么？", "What's next?"),
    "p_next_text": ("我现在有 30 分钟，最适合做哪件事？", "I have 30 minutes right now — what's the best thing to do?"),
    "p_split": ("拆分大任务", "Split a big task"),
    "p_split_text": ("帮我把最大的那个任务拆成几个 30 分钟的小块。", "Help me split my biggest task into 30-minute chunks."),
    "voice_sample": ("示例语音", "Voice sample"),
    "voice_sample_tip": ("插入一段示例语音转写，体验语音输入", "Insert a sample voice transcript to try voice input"),
    "q_late": ("晚了 45 分钟", "45m late"),
    "q_low": ("有点累", "Low energy"),
    "q_urgent": ("紧急插入", "Urgent"),
    "q_early": ("提前完成", "Done early"),
    "q_tomorrow": ("推到明天", "Push to tomorrow"),
    "photo": ("上传图片（课表、作业单、截图）", "Attach a photo (syllabus, worksheet, screenshot)"),
    "mic": ("语音输入", "Voice input"),
    "mic_stop": ("结束录音", "Stop recording"),
    "send": ("发送", "Send"),
    "listening": ("正在聆听… 再次点击麦克风结束", "Listening… tap the mic again to stop"),
    "use_sample": ("改用示例语音", "Use sample instead"),
    "remove": ("移除图片", "Remove image"),
    "pick_title": ("选择图片", "Choose an image"),
    "pick_filter": ("图片 (*.png *.jpg *.jpeg *.webp)", "Images (*.png *.jpg *.jpeg *.webp)"),
    # page
    "page_title": ("Mote 助手", "Mote Assistant"),
    "page_sub": ("平时正常聊天就行，需要改日程时直接说。", "Chat normally anytime—just say the word when plans change."),
    "agent_none": ("选择 Agent", "Choose agent"),
    "agents": ("Agent 中心", "Agent hub"),
    "strict": ("日程护盾开", "Schedule Guard"),
    "loose": ("自由聊天", "Relaxed"),
    "clear": ("清空对话", "Clear chat"),
    "thinking": ("正在回复…", "Thinking…"),
    "empty_title": ("随时可以聊点什么", "What's on your mind?"),
    "empty_body": ("平时正常聊天就行；需要记任务、发截图或临时改计划时直接说。",
                   "Chat naturally anytime—or drop tasks, screenshots, and schedule changes whenever needed."),
    "model_tip": ("闪电标记为轻量或低推理选项。选择或输入模型 ID，验证成功后切换。", "The bolt marks lightweight or low-effort models. Changes are tested before saving."),
}

_CHANGE_TONES = {
    "added": "brand", "rescheduled": "info", "updated": "slate", "completed": "brand",
    "split": "violet", "conflict_flagged": "danger",
}
_SEVERITY_TONES = {"blocked": "danger", "repaired": "brand", "warning": "warning", "info": "slate"}
_MODE_ICONS = {"text": "text", "voice": "mic", "image": "image", "quick_signal": "bolt"}
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")


def _t(key: str, lang: str, **kw) -> str:
    zh, en = _T[key]
    text = en if lang == "en" else zh
    return text.format(**kw) if kw else text


def _image_to_png_bytes(image: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    data = bytes(buf.data())
    buf.close()
    return data


def _pixmap_from_preview(preview) -> QPixmap | None:
    """Accepts data-URL / raw base64 / file path / dict(base64|data|path|thumbnail)."""
    if not preview:
        return None
    if isinstance(preview, (bytes, bytearray)):
        pm = QPixmap()
        return pm if pm.loadFromData(bytes(preview)) else None
    if isinstance(preview, dict):
        for key in ("thumbnail", "data_url", "image_base64", "base64", "data", "path", "url"):
            if preview.get(key):
                return _pixmap_from_preview(preview[key])
        return None
    text = str(preview).strip()
    if text.startswith("data:") and "," in text:
        text = text.split(",", 1)[1]
    elif len(text) < 400 and os.path.isfile(text):
        pm = QPixmap(text)
        return None if pm.isNull() else pm
    try:
        raw = base64.b64decode(text, validate=False)
    except (ValueError, TypeError):
        return None
    pm = QPixmap()
    return pm if pm.loadFromData(raw) else None


def _preview_name(preview) -> str:
    if isinstance(preview, dict):
        return str(preview.get("filename") or preview.get("name") or "")
    if isinstance(preview, str) and len(preview) < 400 and not preview.startswith("data:"):
        return os.path.basename(preview)
    return ""


class RoundedImage(QWidget):
    """Pixmap thumbnail with rounded corners and a hairline border."""

    def __init__(self, pixmap: QPixmap, max_w: int = 240, max_h: int = 170, radius: float = 12,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._radius = radius
        self._pm = pixmap
        size = pixmap.size().scaled(QSize(max_w, max_h), Qt.AspectRatioMode.KeepAspectRatio)
        self.setFixedSize(max(24, size.width()), max(24, size.height()))

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        p.setClipPath(path)
        scaled = self._pm.scaled(self.size() * self.devicePixelRatioF(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                 Qt.TransformationMode.SmoothTransformation)
        scaled.setDevicePixelRatio(self.devicePixelRatioF())
        p.drawPixmap(0, 0, scaled)
        p.setClipping(False)
        p.setPen(QPen(QColor(COLORS["border"]), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


# ---------------------------------------------------------------------------
# Proposal diff card
# ---------------------------------------------------------------------------
class ProposalDiffCard(QFrame):
    calendar_requested = Signal(str)
    apply_clicked = Signal(str)
    undo_clicked = Signal(str)
    refresh_clicked = Signal(str)
    dismiss_clicked = Signal(str)
    replan_clicked = Signal(str, dict, bool)
    reveal_requested = Signal(QWidget)
    editing_changed = Signal(bool)

    def __init__(self, proposal: dict, lang: str = "zh", parent: QWidget | None = None, *, edits=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._proposal = dict(proposal or {})
        self._lang = normalize_lang(lang)
        self._undo_target = None
        self._violations_open: bool | None = None
        self._editing: dict[str, dict] = edits or {}
        self._active_draft = None
        self._trial_timer = QTimer(self)
        self._trial_timer.setSingleShot(True)
        self._trial_timer.timeout.connect(lambda: self.replan_clicked.emit(self.proposal_id, self.edits(), True))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 14, 16, 14)
        self._root.setSpacing(10)
        self._render()

    @property
    def proposal_id(self) -> str:
        return str(self._proposal.get("id") or "")

    def set_undo_target(self, proposal_id: str | None) -> None:
        self._undo_target = proposal_id
        if self._undo_button is not None:
            eligible = self.proposal_id == proposal_id
            self._undo_button.setVisible(eligible)
            self._undo_hint.setVisible(not eligible)
            self._undo_hint.setText(_t("not_latest" if proposal_id else "not_undoable", self._lang))

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self._proposal.get("status") == "pending":
            if self._editing:
                self._cancel_edits()
            elif not event.isAutoRepeat():
                self.dismiss_clicked.emit(self.proposal_id)
            event.accept()
            return
        super().keyPressEvent(event)

    def set_status(self, status: str) -> None:
        self._proposal["status"] = status
        self._render()

    def set_proposal(self, proposal: dict) -> None:
        self._proposal = dict(proposal or {})
        self._render()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self._render()

    def _render(self) -> None:  # noqa: C901 - straightforward UI assembly
        self._trial_timer.stop()
        self._trial_labels = {}
        self._trial_tags = {}
        clear_layout(self._root)
        self._undo_button = None
        lang, prop = self._lang, self._proposal
        self._deletions = {op["task_id"] for op in prop.get("operations", []) if op.get("op") == "DELETE_TASK"}
        self._deletions.update(d["task_id"] for d in prop.get("diffs", []) if d.get("change_type") == "deleted")
        status = prop.get("status") or "pending"
        stale = status == "pending" and prop.get("stale")
        if prop.get("replaced_by"):
            status = "replaced"
        if status != "pending":
            self._editing.clear()
        self.editing_changed.emit(bool(self._editing))

        head = QHBoxLayout()
        head.setSpacing(10)
        icon = QLabel()
        icon.setFixedSize(30, 30)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setPixmap(icon_pixmap("sparkle", COLORS["brand"], 16))
        icon.setStyleSheet(f"background: {COLORS['brand_soft']}; border-radius: 10px;")
        head.addWidget(icon)
        head.addWidget(make_label(_t("proposal", lang), "H3"))
        head.addStretch(1)
        tone = {"pending": "warning", "applied": "brand", "dismissed": "slate", "undone": "slate"}.get(status, "slate")
        badge = "st_editing" if self._editing else "st_stale" if stale else f"st_{status}"
        head.addWidget(make_badge(_t(badge, lang), tone))
        self._root.addLayout(head)

        if stale and not self._editing:
            key = "stale_hint" if prop.get("compliance") is None or prop.get("refreshable") else "review_unavailable"
            self._root.addWidget(make_label(_t(key, lang), "Body", wrap=True))


        diffs = prop.get("diffs") or []
        if diffs:
            box = QFrame()
            box.setObjectName("SoftCard")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 8, 12, 8)
            bl.setSpacing(0)
            drafts = {op["task_id"]: op for op in prop.get("operations", [])
                      if op["op"] == "CREATE_TASK" and prop.get("compliance") is None}
            self._original = {key: {k: draft.get(k) for k in ("priority", "estimated_minutes", "deadline", "fixed_start")}
                              for key, draft in drafts.items()}
            if self._editing:
                self._root.addWidget(make_label(_t("edit_hint", lang), "Muted", wrap=True))
            for i, diff in enumerate(diffs):
                if i:
                    sep = QFrame()
                    sep.setObjectName("Divider")
                    sep.setFixedHeight(1)
                    bl.addWidget(sep)
                row = self._diff_row(diff, drafts.get(diff.get("task_id")))
                bl.addWidget(row)
                if diff.get("task_id") == self._active_draft:
                    self._active_row = row
            self._root.addWidget(box)
        elif not prop.get("onboarding"):
            self._root.addWidget(make_label(_t("no_changes", lang), "Subtle"))

        compliance = prop.get("compliance")
        # MACP compliance shield stays enabled by default in the backend and hidden from the UI.

        if status == "replaced":
            return
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addStretch(1)
        if status in ("applied", "undone"):
            first = (next((op["task_id"] for op in prop.get("operations", []) if op.get("scheduled_start")), None)
                     if status == "applied" else next((d["task_id"] for d in diffs
                                                     if d.get("task_id") in self._deletions), None))
            if first:
                go = make_button("View on calendar" if lang == "en" else "查看日历", "SecondaryButton", icon="calendar")
                go.clicked.connect(lambda: self.calendar_requested.emit(first))
                actions.addWidget(go)
            if status == "applied":
                self._undo_button = make_button(_t("undo_batch", lang), "PrimaryButton", icon="chevron_left")
                self._undo_button.clicked.connect(lambda: self.undo_clicked.emit(self.proposal_id))
                self._undo_hint = make_label("", "Muted", wrap=True)
                actions.addWidget(self._undo_hint)
                actions.addWidget(self._undo_button)
                self.set_undo_target(self._undo_target)
            self._root.addLayout(actions)
            return
        if self._editing:
            cancel = make_button(_t("cancel_edit", lang), "GhostButton")
            cancel.clicked.connect(self._cancel_edits)
            actions.addWidget(cancel)
            self._update_preview = make_button(_t("update_preview", lang), "PrimaryButton")
            self._update_preview.clicked.connect(lambda: self.replan_clicked.emit(self.proposal_id, self.edits(), False))
            actions.addWidget(self._update_preview)
            self._root.addLayout(actions)
            self._queue_trial()
            return
        pending = status == "pending"
        dismiss = make_button(_t("dismissed_btn" if status == "dismissed" else "dismiss", lang), "GhostButton")
        dismiss.setEnabled(pending)
        dismiss.clicked.connect(lambda: self.dismiss_clicked.emit(self.proposal_id))
        actions.addWidget(dismiss)
        if pending and compliance is None:
            replan = make_button(_t("replan", lang), "PrimaryButton" if stale else "SecondaryButton")
            replan.clicked.connect(lambda: self.replan_clicked.emit(self.proposal_id, {}, False))
            actions.addWidget(replan)
        if stale and prop.get("refreshable"):
            refresh = make_button(_t("review_again", lang), "PrimaryButton")
            refresh.clicked.connect(lambda: self.refresh_clicked.emit(self.proposal_id))
            actions.addWidget(refresh)
        if not stale and pending and (diffs or prop.get("onboarding")):
            key = "apply"
            if self._deletions:
                key = "confirm_delete" if len(self._deletions) == len(diffs) else "confirm_mixed"
            apply = make_button(_t(key, lang), "PrimaryButton", icon=None if self._deletions else "check",
                                icon_size=14)
            if self._deletions:
                apply.setStyleSheet(f"background: {COLORS['peach_soft']}; color: {COLORS['ink']};")
                apply.setAccessibleName(apply.text() + " · " + ", ".join(
                    d["title"] for d in diffs if d.get("task_id") in self._deletions))
            apply.setEnabled(pending)
            apply.clicked.connect(lambda: self.apply_clicked.emit(self.proposal_id))
            actions.addWidget(apply)
        self._root.addLayout(actions)

    def edits(self) -> dict:
        return {key: values for key, values in self._editing.items() if values != self._original[key]}

    def _toggle_draft(self, key: str, suggested_start: str | None = None) -> None:
        if key in self._editing:
            self._editing.pop(key)
        elif suggested_start:
            self._editing[key] = {**self._original[key], "fixed_start": suggested_start}
        else:
            self._editing[key] = self._original[key]
        self._active_draft = key if key in self._editing else None
        self._render()
        if self._active_draft:
            self.reveal_requested.emit(self._active_row)

    def _cancel_edits(self) -> None:
        self._active_draft = None
        self._editing.clear()
        self._render()

    def _queue_trial(self) -> None:
        self._trial_timer.stop()
        self._update_preview.setEnabled(False)
        edits = self.edits()
        for diff in self._proposal["diffs"]:
            key = diff["task_id"]
            if key not in self._trial_labels:
                continue
            label = self._trial_labels[key]
            label.setVisible(key in edits)
            label.setText(_t("trial", self._lang))
            label.setStyleSheet("")
            kind = diff["change_type"]
            set_badge(self._trial_tags[key], _t(f"ct_{kind}", self._lang), _CHANGE_TONES[kind])
        if edits:
            self._trial_timer.start(250)

    def show_trial(self, edits: dict, proposal: dict | None) -> None:
        if not edits or edits != self.edits():
            return
        self._update_preview.setEnabled(True)
        if not proposal:
            for key in edits:
                self._trial_labels[key].setText(_t("trial_failed", self._lang))
            return
        for diff in proposal["diffs"]:
            key = diff["task_id"]
            label = self._trial_labels[key]
            changed = bool(diff["before_summary"])
            label.setVisible(changed or key in edits)
            text = diff["after_summary"] if changed else _t("trial_same", self._lang)
            conflict = diff["risk_flag"] in ("conflict", "overdue")
            if changed or key in edits:
                set_badge(self._trial_tags[key], _t("ct_conflict_flagged" if conflict else "trial_ok", self._lang),
                          "danger" if conflict else "brand")
            color = COLORS["coral_text"] if conflict else COLORS["brand_text"]
            label.setStyleSheet(f"color: {color}; font-weight: 600;")
            label.setText(f"{_t('trial_time', self._lang)} · {text}")
        if self._active_draft in edits:
            last = proposal["diffs"][-1]["task_id"] == self._active_draft
            self.reveal_requested.emit(self._update_preview if last else self._trial_labels[self._active_draft])

    def _timing_editor(self, key: str) -> QGridLayout:
        timing = self._editing[key]
        lang = self._lang
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        priority = QComboBox()
        priority.addItems(["P0", "P1", "P2", "P3"])
        priority.setCurrentText(timing["priority"])
        minutes = QSpinBox()
        minutes.setMinimumWidth(120)
        minutes.setRange(1, max(1440, self._original[key]["estimated_minutes"]))
        minutes.setSingleStep(5)
        minutes.setSuffix(" 分钟" if lang == "zh" else " min")
        minutes.setValue(timing["estimated_minutes"])
        for i, (name, field) in enumerate((("priority", priority), ("duration", minutes))):
            field.setAccessibleName(_t(name, lang))
            grid.addWidget(make_label(_t(name, lang), "Muted"), 0, i * 2)
            grid.addWidget(field, 0, i * 2 + 1)
        start = next((parse_iso(op["scheduled_start"]) for op in self._proposal["operations"]
                      if op["task_id"] == key and op.get("scheduled_start")), None)
        start = start or parse_iso(self._proposal.get("batch_start"))
        defaults = {"deadline": start.replace(hour=23, minute=59) if start else preset_deadline("tomorrow"),
                    "fixed_start": start or now_local().replace(minute=0) + timedelta(hours=1)}
        dates = {}
        for i, (name, default) in enumerate(defaults.items(), 1):
            enabled = QCheckBox(_t(name, lang))
            enabled.setChecked(bool(timing[name]))
            field = QDateTimeEdit()
            field.setAccessibleName(_t(name, lang))
            field.setCalendarPopup(True)
            field.setDisplayFormat("yyyy-MM-dd HH:mm")
            date = parse_iso(timing[name]) or default
            field.setDateTime(QDateTime(date.replace(tzinfo=None)))
            field.setEnabled(enabled.isChecked())
            enabled.toggled.connect(field.setEnabled)
            grid.addWidget(enabled, i, 0, 1, 2)
            grid.addWidget(field, i, 2, 1, 2)
            dates[name] = enabled, field

        def changed():
            self._active_draft = key
            values = dict(priority=priority.currentText(), estimated_minutes=minutes.value())
            for name, (toggle, edit) in dates.items():
                values[name] = None
                if toggle.isChecked():
                    chosen = edit.dateTime().toPython().replace(second=0, microsecond=0)
                    original = self._original[key][name]
                    dt = parse_iso(original)
                    same = dt and chosen == dt.replace(tzinfo=None, second=0, microsecond=0)
                    values[name] = original if same else to_iso(chosen)
            self._editing[key] = values
            self._queue_trial()

        for toggle, edit in dates.values():
            toggle.toggled.connect(changed)
            edit.dateTimeChanged.connect(changed)
        priority.currentTextChanged.connect(changed)
        minutes.valueChanged.connect(changed)
        return grid

    def _diff_row(self, diff: dict, draft: dict | None) -> QWidget:
        lang = self._lang
        row = QWidget()
        row.setObjectName("Transparent")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(10)
        ctype = diff.get("change_type") or "updated"
        key = f"ct_{ctype}"
        tone = _CHANGE_TONES.get(ctype, "slate")
        # Older versions stored deletes as "updated" with a "No task" after-summary.
        deleted = diff.get("task_id") in self._deletions
        status = self._proposal.get("status")
        closed = status in {"undone", "dismissed"} and not draft
        if deleted:
            key = {"applied": "ct_removed", "undone": "ct_restored",
                   "dismissed": "ct_kept"}.get(status, "ct_deleted")
            tone = "brand" if status == "undone" else "slate" if status == "dismissed" else "danger"
        elif closed:
            if ctype == "added":
                key = "ct_add_undone" if status == "undone" else "ct_add_skipped"
            else:
                key = "ct_restored" if status == "undone" else "ct_unchanged"
            tone = "brand" if status == "undone" else "slate"
        tag = make_badge(_t(key, lang) if key in _T else ctype, tone)
        tag.setMinimumWidth(44)
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tag, 0, Qt.AlignmentFlag.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(3)
        displayed_title = diff.get("title") or diff.get("task_id") or ""
        if closed and diff.get("before_title"):
            displayed_title = diff["before_title"]
        title = ElidedLabel(str(displayed_title), "H3")
        if draft:
            task_id = draft["task_id"]
            heading = QHBoxLayout()
            heading.addWidget(title, 1)
            unit = "分钟" if lang == "zh" else "min"
            prefix = _t("was", lang) + " " if task_id in self._editing else ""
            if draft.get("fixed_start"):
                prefix += _t("fixed", lang) + " · "
            heading.addWidget(make_label(f"{prefix}{draft['priority']} · {draft['estimated_minutes']} {unit}", "Muted"))
            if self._proposal["status"] == "pending":
                conflict = diff.get("risk_flag") in ("conflict", "overdue")
                action = "fix_conflict" if conflict and not self._editing else "edit_draft"
                edit = make_button(_t("reset_draft" if task_id in self._editing else action, lang), "ChipButton")
                edit.setAccessibleName(f"{edit.text()} {draft['title']}")
                edit.clicked.connect(lambda: self._toggle_draft(task_id))
                heading.addWidget(edit)
            col.addLayout(heading)
            due = parse_iso(draft.get("deadline"))
            if task_id in self._editing:
                col.addLayout(self._timing_editor(task_id))
            elif due:
                col.addWidget(make_label(f"{_t('deadline', lang)} · {due:%Y-%m-%d %H:%M}", "Muted"))
        else:
            col.addWidget(title)
        before = str(diff.get("before_summary") or "").strip()
        after = str(diff.get("after_summary") or "").strip()
        if lang == "zh":
            before = before.removeprefix("title = ").replace(" · todo · ", " · 待办 · ").replace(" min · ", " 分钟 · ")
            after = after.removeprefix("title = ").replace(" · todo · ", " · 待办 · ").replace(" min · ", " 分钟 · ")
        if deleted or closed:
            if before and before != "No task":
                col.addWidget(make_label(before, "Body", wrap=True))
        elif draft and self._editing:
            self._trial_tags[task_id] = tag
            col.addWidget(make_label(f"{_t('old_time', lang)} · {after}", "Muted", wrap=True))
            self._trial_labels[task_id] = make_label("", "Body", wrap=True)
            col.addWidget(self._trial_labels[task_id])
        elif draft and before:
            slots = QGridLayout()
            slots.setHorizontalSpacing(10)
            slots.setColumnStretch(1, 1)
            for i, (key, text, style) in enumerate((("old_time", before, "Muted"), ("new_time", after, "Body"))):
                slots.addWidget(make_label(_t(key, lang), style), i, 0, Qt.AlignmentFlag.AlignTop)
                slots.addWidget(make_label(text, style, wrap=True), i, 1)
            col.addLayout(slots)
        elif before and len(before) + len(after) > 48:
            b = QLabel(before)
            b.setWordWrap(True)
            b.setStyleSheet(f"color: {COLORS['subtle']}; font-size: 12px; text-decoration: line-through;")
            col.addWidget(b)
            after_row = QHBoxLayout()
            after_row.setSpacing(6)
            arrow = QLabel()
            arrow.setPixmap(icon_pixmap("arrow_right", COLORS["brand"], 12))
            after_row.addWidget(arrow, 0, Qt.AlignmentFlag.AlignTop)
            a = QLabel(after or "—")
            a.setWordWrap(True)
            a.setStyleSheet(f"color: {COLORS['ink']}; font-size: 12px; font-weight: 600;")
            after_row.addWidget(a, 1)
            col.addLayout(after_row)
        else:
            line = QHBoxLayout()
            line.setSpacing(6)
            if before:
                b = QLabel(before)
                b.setStyleSheet(f"color: {COLORS['subtle']}; font-size: 12px; text-decoration: line-through;")
                line.addWidget(b)
                arrow = QLabel()
                arrow.setPixmap(icon_pixmap("arrow_right", COLORS["subtle"], 12))
                line.addWidget(arrow)
            elif ctype == "added" and not draft:
                line.addWidget(make_badge(_t("new_slot", lang), "neutral"))
            a = QLabel(after or "—")
            a.setWordWrap(True)
            a.setStyleSheet(f"color: {COLORS['ink']}; font-size: 12px; font-weight: 600;")
            line.addWidget(a, 1)
            col.addLayout(line)
        suggested = parse_iso(diff.get("suggested_start"))
        if (draft and suggested and not self._editing and not self._proposal.get("stale")
                and self._proposal["status"] == "pending"):
            end = suggested + timedelta(minutes=draft["estimated_minutes"])
            slot = f"{suggested:%H:%M} – {end:%H:%M}"
            offer = make_button(_t("try_slot", lang, slot=slot), "ChipButton")
            offer.clicked.connect(lambda: self._toggle_draft(task_id, diff["suggested_start"]))
            col.addWidget(offer, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addLayout(col, 1)

        risk = diff.get("risk_flag") or "none"
        if not closed and not self._editing and risk != "none" and f"risk_{risk}" in _T and not (risk == "conflict" and ctype == "conflict_flagged"):
            lay.addWidget(make_badge(_t(f"risk_{risk}", lang), "warning" if risk == "tight" else "danger"),
                          0, Qt.AlignmentFlag.AlignTop)
        return row

    def _shield(self, comp: dict) -> QWidget:
        lang = self._lang
        box = QFrame()
        box.setObjectName("ShieldCard")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icon_pixmap("shield", COLORS["brand"], 18))
        head.addWidget(ic)
        head.addWidget(make_label(_t("shield", lang), "H3"))
        head.addStretch(1)
        try:
            score = int(round(float(comp.get("score") or 0)))
        except (TypeError, ValueError):
            score = 0
        if score >= 90:
            fg, bg = COLORS["brand_pressed"], COLORS["brand_soft"]
        elif score >= 70:
            fg, bg = "#B45F06", COLORS["warning_soft"]
        else:
            fg, bg = "#C23B33", COLORS["danger_soft"]
        score_lbl = QLabel(f"{score}/100")
        score_lbl.setStyleSheet(
            f"color: {fg}; background: {bg}; border-radius: 10px; padding: 3px 10px; font-size: 13px; font-weight: 700;"
        )
        head.addWidget(score_lbl)
        lay.addLayout(head)

        meta_host = QWidget()
        meta_host.setObjectName("Transparent")
        meta = FlowLayout(meta_host, 6, 6)
        agent = QLabel(str(comp.get("agent_name") or comp.get("agent_id") or "Agent"))
        agent.setObjectName("Muted")
        agent.setStyleSheet("font-weight: 600;")
        meta.addWidget(agent)
        meta.addWidget(make_badge(str(comp.get("protocol_version") or "MACP/1.0"), "dark"))
        if comp.get("fallback_used"):
            meta.addWidget(make_badge(_t("fallback", lang), "warning"))
        elif comp.get("raw_valid_json", True) and not comp.get("repair_attempts"):
            meta.addWidget(make_badge(_t("json_valid", lang), "brand"))
        else:
            meta.addWidget(make_badge(_t("json_repaired", lang, n=max(1, int(comp.get("repair_attempts") or 1))), "info"))
        if comp.get("latency_ms") is not None:
            meta.addWidget(make_badge(_t("latency", lang, n=comp.get("latency_ms")), "neutral"))
        lay.addWidget(meta_host)

        violations = comp.get("violations") or []
        if not violations:
            lay.addWidget(make_label(_t("no_v", lang), "Subtle", wrap=True))
            return box
        if self._violations_open is None:
            self._violations_open = len(violations) <= 3
        toggle = make_button("", "LinkButton")
        toggle.setIconSize(QSize(12, 12))
        list_host = QWidget()
        list_host.setObjectName("Transparent")
        vl = QVBoxLayout(list_host)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(8)
        for v in violations:
            vl.addWidget(self._violation_row(v))

        def sync() -> None:
            open_ = bool(self._violations_open)
            list_host.setVisible(open_)
            toggle.setText(_t("hide_v", lang) if open_ else _t("show_v", lang, n=len(violations)))
            toggle.setIcon(make_icon("chevron_up" if open_ else "chevron_down", COLORS["brand"], 12))

        def flip() -> None:
            self._violations_open = not self._violations_open
            sync()

        toggle.clicked.connect(flip)
        sync()
        trow = QHBoxLayout()
        trow.addWidget(toggle)
        trow.addStretch(1)
        lay.addLayout(trow)
        lay.addWidget(list_host)
        return box

    def _violation_row(self, v: dict) -> QWidget:
        lang = self._lang
        row = QFrame()
        row.setStyleSheet(f"QFrame {{ background: #FFFFFF; border: 1px solid {COLORS['border']}; border-radius: 10px; }}"
                          " QLabel { border: none; background: transparent; }")
        lay = QVBoxLayout(row)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        sev = str(v.get("severity") or "info")
        key = f"sev_{sev}"
        top.addWidget(make_badge(_t(key, lang) if key in _T else sev, _SEVERITY_TONES.get(sev, "slate")))
        rule = make_label(str(v.get("rule_id") or ""), "Mono")
        top.addWidget(rule)
        top.addStretch(1)
        lay.addLayout(top)
        lay.addWidget(make_label(str(v.get("message") or ""), "Body", wrap=True))
        resolution = str(v.get("resolution") or "")
        if resolution:
            res = QLabel(f"→ {resolution}")
            res.setWordWrap(True)
            res.setStyleSheet(f"color: {COLORS['brand_pressed']}; font-size: 12px;")
            lay.addWidget(res)
        return row


# ---------------------------------------------------------------------------
# Chat bubble
# ---------------------------------------------------------------------------
class ChatBubbleWidget(QFrame):
    retry_requested = Signal(str)
    calendar_requested = Signal(str)
    proposal_apply_clicked = Signal(str)
    proposal_undo_clicked = Signal(str)
    proposal_refresh_clicked = Signal(str)
    proposal_dismiss_clicked = Signal(str)
    proposal_replan_clicked = Signal(str, dict, bool)
    reveal_requested = Signal(QWidget)

    _MAX_TEXT = 600
    _MAX_CARD = 760

    def __init__(self, message: dict, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self._message = dict(message or {})
        self._lang = normalize_lang(lang)
        self._content: QLabel | None = None
        self._bubble: QFrame | None = None
        self._card: ProposalDiffCard | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._root = QHBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(10)
        self._render()

    def message(self) -> dict:
        return dict(self._message)

    def update_message(self, message: dict) -> None:
        self._message = dict(message or {})
        self._render()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self._render()

    def proposal_card(self) -> ProposalDiffCard | None:
        return self._card

    def _render(self) -> None:
        proposal = self._message.get("proposal")
        edits = self._card.edits() if self._card and proposal and proposal["id"] == self._card.proposal_id else {}
        clear_layout(self._root)
        self._content = self._bubble = self._card = None
        self.retry_btn = None
        msg, lang = self._message, self._lang
        role = msg.get("role") or "assistant"
        content = str(msg.get("content") or "")

        if role == "system":
            pill = QLabel(content)
            pill.setWordWrap(True)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pill.setStyleSheet(f"color: {COLORS['muted']}; background: {COLORS['soft']}; border-radius: 11px;"
                               " padding: 4px 12px; font-size: 12px;")
            pill.setMaximumWidth(520)
            self._root.addStretch(1)
            self._root.addWidget(pill)
            self._root.addStretch(1)
            return

        user = role == "user"
        col = QVBoxLayout()
        col.setSpacing(5)

        meta = QHBoxLayout()
        meta.setSpacing(6)
        agent_name = str(msg.get("agent_name") or "").strip()
        model_name = str(msg.get("model_name") or "").strip()
        sender = _t("you", lang) if user else (agent_name or "Mote")
        name = make_label(sender, "Caption")
        mode = msg.get("input_mode") or "text"
        mode_pill = QFrame()
        ml = QHBoxLayout(mode_pill)
        ml.setContentsMargins(6, 1, 8, 1)
        ml.setSpacing(3)
        mi = QLabel()
        mi.setPixmap(icon_pixmap(_MODE_ICONS.get(mode, "text"), COLORS["subtle"], 10))
        mt = QLabel(_t(f"mode_{mode}", lang) if f"mode_{mode}" in _T else mode)
        mt.setStyleSheet(f"color: {COLORS['subtle']}; font-size: 10px;")
        ml.addWidget(mi)
        ml.addWidget(mt)
        mode_pill.setStyleSheet(f"QFrame {{ background: {COLORS['canvas']}; border: 1px solid {COLORS['border']};"
                                " border-radius: 8px; } QLabel { border: none; background: transparent; }")
        dt = parse_iso(msg.get("created_at"))
        stamp = make_label(dt.strftime("%H:%M") if dt else "", "Subtle")
        stamp.setStyleSheet("font-size: 11px;")
        if user:
            meta.addStretch(1)
            for w in (stamp, mode_pill, name):
                meta.addWidget(w)
        else:
            meta.addWidget(name)
            if model_name:
                mp = QLabel(model_name)
                mp.setStyleSheet(f"color: {COLORS['muted']}; background: {COLORS['soft']};"
                                 f" border: 1px solid {COLORS['border']}; border-radius: 8px;"
                                 " padding: 1px 7px; font-size: 10px; font-weight: 700;")
                meta.addWidget(mp)
            for w in (mode_pill, stamp):
                meta.addWidget(w)
            meta.addStretch(1)
        col.addLayout(meta)

        bubble = QFrame()
        bubble.setObjectName("UserBubble" if user else "AssistantBubble")
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(14, 10, 14, 12)
        bl.setSpacing(10)
        if proposal and (proposal.get("refreshable") and proposal.get("status") != "pending"
                         or proposal.get("status") == "undone"):
            state = "replaced" if proposal.get("replaced_by") else proposal["status"]
            content = _t(f"changes_{state}", lang)
        if content:
            label = QLabel(content)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            label.setStyleSheet(f"font-size: 14px; color: {COLORS['ink']}; line-height: 140%;")
            bl.addWidget(label)
            self._content = label
        preview = msg.get("attachment_preview")
        pm = _pixmap_from_preview(preview)
        if pm is not None and not pm.isNull():
            bl.addWidget(RoundedImage(pm), 0, Qt.AlignmentFlag.AlignRight if user else Qt.AlignmentFlag.AlignLeft)
        elif mode == "image":
            chip = QLabel(f"  {_preview_name(preview) or _t('image_attached', lang)}")
            chip.setStyleSheet(f"color: {COLORS['muted']}; background: rgba(255,255,255,0.7); border: 1px solid {COLORS['border']};"
                               " border-radius: 9px; padding: 4px 10px; font-size: 12px;")
            chip.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            row = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(icon_pixmap("image", COLORS["brand"], 16))
            row.addWidget(ic)
            row.addWidget(chip)
            row.addStretch(1)
            bl.addLayout(row)
        if isinstance(proposal, dict) and proposal:
            card = ProposalDiffCard(proposal, lang, edits=edits)
            card.calendar_requested.connect(self.calendar_requested)
            card.apply_clicked.connect(self.proposal_apply_clicked)
            card.undo_clicked.connect(self.proposal_undo_clicked)
            card.refresh_clicked.connect(self.proposal_refresh_clicked)
            card.dismiss_clicked.connect(self.proposal_dismiss_clicked)
            card.replan_clicked.connect(self.proposal_replan_clicked)
            card.reveal_requested.connect(self.reveal_requested)
            if self._content:
                card.editing_changed.connect(self._content.setHidden)
                self._content.setHidden(bool(card.edits()))
            bl.addWidget(card)
            self._card = card
        self._bubble = bubble
        col.addWidget(bubble, 0, Qt.AlignmentFlag.AlignRight if user else Qt.AlignmentFlag.AlignLeft)

        if user:
            if msg.get("reply_status") in {"failed", "pending"}:
                row = QHBoxLayout()
                row.addStretch(1)
                detail = msg.get("reply_error") or ("Reply interrupted" if lang == "en" else "上次回复中断")
                error = QLabel()
                error.setTextFormat(Qt.TextFormat.PlainText)
                error.setText(detail)
                error.setWordWrap(True)
                error.setStyleSheet(f"color: {COLORS['danger']}; font-size: 12px;")
                error.ensurePolished()
                error.setFixedWidth(min(310, error.fontMetrics().horizontalAdvance(detail) + 4))
                error.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                row.addWidget(error)
                self.retry_btn = make_button("Retry" if lang == "en" else "重试", "ChipButton")
                self.retry_btn.clicked.connect(lambda: self.retry_requested.emit(msg["id"]))
                row.addWidget(self.retry_btn)
                col.addLayout(row)
            self._root.addStretch(1)
            self._root.addLayout(col)
        else:
            vid = vendor_id_for_message(agent_name, model_name) if active_ui_mode() == "standard" else None
            avatar = MoteOrbAvatar(30, msg.get("pet_mood") or "calm", avatar_id=vid)
            self._root.addWidget(avatar, 0, Qt.AlignmentFlag.AlignTop)
            self._root.addLayout(col)
            self._root.addStretch(1)
        self._fit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        """Size the bubble to its natural text width, capped to ~74% of the row."""
        if self._bubble is None:
            return
        row_w = self.width() if self.width() > 50 else 900
        cap = max(220, int(row_w * 0.74) - (40 if self._message.get("role") != "user" else 0))
        pad = 28
        if self._card is not None:
            self._bubble.setFixedWidth(min(self._MAX_CARD, max(cap, 320)))
            return
        natural = 0
        if self._content is not None:
            fm = self._content.fontMetrics()
            natural = max((fm.horizontalAdvance(line) for line in self._content.text().splitlines() or [""]), default=0) + 6
        width = min(self._MAX_TEXT, cap, max(natural, 40) + pad)
        for child in self._bubble.findChildren(RoundedImage):
            width = max(width, min(cap, child.width() + pad))
        self._bubble.setFixedWidth(int(width))


# ---------------------------------------------------------------------------
# Composer
# ---------------------------------------------------------------------------
class _ComposerEdit(QPlainTextEdit):
    submit = Signal()
    image_received = Signal(str, bytes)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Composer")
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.document().setDocumentMargin(2)
        self._saved_placeholder = ""
        self._ime_composing = False
        self.document().contentsChanged.connect(self._autosize)
        self.textChanged.connect(self._sync_placeholder)
        self._autosize()

    def setPlaceholderText(self, placeholderText: str) -> None:  # noqa: N802
        self._saved_placeholder = str(placeholderText or "")
        self._sync_placeholder()

    def _sync_placeholder(self) -> None:
        want = "" if (self._ime_composing or bool(self.toPlainText())) else self._saved_placeholder
        if self.placeholderText() != want:
            super().setPlaceholderText(want)

    def inputMethodEvent(self, event) -> None:  # noqa: N802
        # Hide placeholder text immediately when Chinese/CJK IME starts composing pinyin pre-edit text!
        self._ime_composing = bool(event.preeditString())
        super().inputMethodEvent(event)
        self._sync_placeholder()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self._ime_composing:
            super().keyPressEvent(event)
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                event.accept()
                self.submit.emit()
                return
        super().keyPressEvent(event)

    @staticmethod
    def _image_urls(source) -> list[str]:
        if not source.hasUrls():
            return []
        return [u.toLocalFile() for u in source.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(_IMAGE_EXT)]

    def canInsertFromMimeData(self, source) -> bool:  # noqa: N802
        return source.hasImage() or bool(self._image_urls(source)) or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        files = self._image_urls(source)
        if files:
            path = files[0]
            try:
                with open(path, "rb") as fh:
                    self.image_received.emit(os.path.basename(path), fh.read())
            except OSError:
                pass
            return
        if source.hasImage():
            image = source.imageData()
            if isinstance(image, QPixmap):
                image = image.toImage()
            if isinstance(image, QImage) and not image.isNull():
                self.image_received.emit("pasted_image.png", _image_to_png_bytes(image))
                return
        if source.hasText():
            self.insertPlainText(source.text())

    def _autosize(self) -> None:
        lines = max(1, int(self.document().size().height()))
        line_h = self.fontMetrics().lineSpacing()
        height = min(132, max(40, lines * line_h + 26))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if height >= 132 else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        if self.height() != height:
            self.setFixedHeight(height)


class _MicButton(QPushButton):
    """Round mic button; pulses with expanding rings while recording."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(38, 38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self._recording = False
        self._hover = False
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)

    def set_recording(self, recording: bool) -> None:
        self._recording = bool(recording)
        if self._recording:
            self._clock.restart()
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        p.setPen(Qt.PenStyle.NoPen)
        if self._recording:
            t = self._clock.elapsed() / 1000.0
            for k in range(2):
                u = (t / 1.1 + k * 0.5) % 1.0
                col = QColor(COLORS["danger"])
                col.setAlphaF(0.32 * (1 - u))
                p.setBrush(col)
                rad = 13 + 6 * u
                p.drawEllipse(c, rad, rad)
            p.setBrush(QColor(COLORS["danger"]))
            p.drawEllipse(c, 15, 15)
            p.drawPixmap(int(c.x() - 9), int(c.y() - 9), icon_pixmap("mic", "#FFFFFF", 18))
        else:
            p.setBrush(QColor("#E2EEEA" if self._hover else COLORS["soft"]))
            p.drawEllipse(c, 17, 17)
            p.drawPixmap(int(c.x() - 9), int(c.y() - 9),
                         icon_pixmap("mic", COLORS["brand"] if self._hover else COLORS["muted"], 18))
        if not self.isEnabled():
            p.setBrush(QColor(255, 255, 255, 120))
            p.drawEllipse(c, 18, 18)


class MultimodalInputBar(QFrame):
    send_text = Signal(str)
    voice_record_toggled = Signal(bool)
    voice_sample_requested = Signal()
    image_attached = Signal(str, bytes, str)
    quick_signal_clicked = Signal(str, dict)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._lang = normalize_lang(lang)
        self._busy = False
        self._recording = False
        self._status_text = ""
        self._attachment: tuple[str, bytes] | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 12, 10)
        root.setSpacing(8)

        # quick strip
        strip_host = QWidget(self)
        strip_host.setObjectName("Transparent")
        strip = FlowLayout(strip_host, 6, 6)
        self._prompt_btns: dict[str, QPushButton] = {}
        for key in ("p_plan", "p_next", "p_split"):
            btn = make_button("", "ChipButton", icon="sparkle", icon_color=COLORS["brand"], icon_size=12)
            btn.clicked.connect(lambda _=False, k=key: self.prefill_text(_t(f"{k}_text", self._lang)))
            install_motion(btn, rest_y=1.0, hover_y=3.8, press_y=0.0)
            self._prompt_btns[key] = btn
            strip.addWidget(btn)
        self._sample_btn = make_button("", "ChipButton", icon="wave", icon_color=COLORS["info"], icon_size=12)
        self._sample_btn.clicked.connect(self.voice_sample_requested)
        install_motion(self._sample_btn, rest_y=1.0, hover_y=3.8, press_y=0.0)
        strip.addWidget(self._sample_btn)
        sig_specs = [
            ("running_late", "q_late", "clock", COLORS["warning"]),
            ("low_energy", "q_low", "battery", COLORS["violet"]),
            ("urgent_dropin", "q_urgent", "bolt", COLORS["danger"]),
            ("finished_early", "q_early", "check", COLORS["brand"]),
            ("push_tomorrow", "q_tomorrow", "moon", COLORS["info"]),
        ]
        self._signal_btns: dict[str, tuple[QPushButton, str]] = {}
        for signal, key, icon, color in sig_specs:
            btn = make_button("", "ChipButton", icon=icon, icon_color=color, icon_size=12)
            btn.clicked.connect(lambda _=False, s=signal: self._on_signal(s))
            install_motion(btn, rest_y=1.0, hover_y=3.8, press_y=0.0)
            self._signal_btns[signal] = (btn, key)
            strip.addWidget(btn)
        root.addWidget(strip_host)

        # recording status
        self._rec_row = QFrame(self)
        self._rec_row.setStyleSheet(f"QFrame {{ background: {COLORS['danger_soft']}; border-radius: 10px; }}"
                                    " QLabel { background: transparent; }")
        rl = QHBoxLayout(self._rec_row)
        rl.setContentsMargins(10, 5, 6, 5)
        rl.setSpacing(8)
        dot = QLabel(self._rec_row)
        dot.setFixedSize(8, 8)
        dot.setStyleSheet(f"background: {COLORS['danger']}; border-radius: 4px;")
        self._rec_label = QLabel(self._rec_row)
        self._rec_label.setStyleSheet(f"color: #C23B33; font-size: 12px; font-weight: 600;")
        self._rec_sample = make_button("", "LinkButton")
        self._rec_sample.clicked.connect(self.voice_sample_requested)
        rl.addWidget(dot)
        rl.addWidget(self._rec_label, 1)
        rl.addWidget(self._rec_sample)
        self._rec_row.hide()
        root.addWidget(self._rec_row)

        # attachment chip
        self._attach_row = QFrame(self)
        self._attach_row.setObjectName("SoftCard")
        al = QHBoxLayout(self._attach_row)
        al.setContentsMargins(6, 6, 6, 6)
        al.setSpacing(10)
        self._attach_thumb = QLabel(self._attach_row)
        self._attach_thumb.setFixedSize(40, 40)
        self._attach_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._attach_thumb.setStyleSheet("background: #FFFFFF; border-radius: 8px;")
        names = QVBoxLayout()
        names.setSpacing(0)
        self._attach_name = ElidedLabel("", "H3", self._attach_row)
        self._attach_meta = make_label("", "Subtle")
        names.addWidget(self._attach_name)
        names.addWidget(self._attach_meta)
        self._attach_remove = make_icon_button("close", size=14)
        self._attach_remove.clicked.connect(self.clear_attachment)
        al.addWidget(self._attach_thumb)
        al.addLayout(names, 1)
        al.addWidget(self._attach_remove)
        self._attach_row.hide()
        root.addWidget(self._attach_row)

        # composer row
        row = QHBoxLayout()
        row.setSpacing(6)
        self._photo_btn = make_icon_button("image", size=18)
        self._photo_btn.setFixedSize(38, 38)
        self._photo_btn.clicked.connect(self._pick_photo)
        self._mic_btn = _MicButton(self)
        self._mic_btn.clicked.connect(self._on_mic)
        self._edit = _ComposerEdit(self)
        self._edit.submit.connect(self._on_send)
        self._edit.image_received.connect(self._set_attachment)
        self._edit.textChanged.connect(self._sync_send)
        self._send_btn = QPushButton(self)
        self._send_btn.setObjectName("SendButton")
        self._send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._send_btn.setIcon(make_icon("send", "#FFFFFF", 18))
        self._send_btn.setIconSize(QSize(18, 18))
        self._send_btn.clicked.connect(self._on_send)
        install_motion(self._send_btn, rest_y=1.5, hover_y=4.5, press_y=0.0, shadow_color=COLORS["line"])
        row.addWidget(self._photo_btn, 0, Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self._mic_btn, 0, Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self._edit, 1, Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self._send_btn, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(row)

        self.setAcceptDrops(True)
        self.set_language(self._lang)

    # -------------------------------------------------------------- public
    def set_language(self, lang: str) -> None:
        lang = self._lang = normalize_lang(lang)
        for key, btn in self._prompt_btns.items():
            btn.setText(_t(key, lang))
            btn.setToolTip(_t(f"{key}_text", lang))
        self._sample_btn.setText(_t("voice_sample", lang))
        self._sample_btn.setToolTip(_t("voice_sample_tip", lang))
        for _signal, (btn, key) in self._signal_btns.items():
            btn.setText(_t(key, lang))
        self._photo_btn.setToolTip(_t("photo", lang))
        self._send_btn.setToolTip(_t("send", lang))
        self._attach_remove.setToolTip(_t("remove", lang))
        self._rec_sample.setText(_t("use_sample", lang))
        self._refresh_state()

    def set_recording(self, recording: bool, status_text: str = "") -> None:
        self._recording = bool(recording)
        self._status_text = status_text or ""
        self._refresh_state()

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self._refresh_state()

    def prefill_text(self, text: str) -> None:
        self._edit.setPlainText(text or "")
        cursor = self._edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self._edit.setTextCursor(cursor)
        self._edit.setFocus()

    def text(self) -> str:
        return self._edit.toPlainText()

    def attachment(self) -> tuple[str, bytes] | None:
        return self._attachment

    def attach_image(self, filename: str, raw: bytes) -> None:
        """Programmatic attach (same as paste/drop/pick)."""
        self._set_attachment(filename, raw)

    def clear_attachment(self) -> None:
        self._attachment = None
        self._attach_row.hide()
        self._refresh_state()

    # ------------------------------------------------------------- private
    def _refresh_state(self) -> None:
        lang = self._lang
        self._mic_btn.set_recording(self._recording)
        self._mic_btn.setToolTip(_t("mic_stop" if self._recording else "mic", lang))
        self._rec_row.setVisible(self._recording)
        self._rec_label.setText(self._status_text or _t("listening", lang))
        if self._busy:
            self._edit.setPlaceholderText(_t("ph_busy", lang))
        elif self._attachment:
            self._edit.setPlaceholderText(_t("ph_image", lang))
        else:
            self._edit.setPlaceholderText(_t("ph", lang))
        for btn, _key in self._signal_btns.values():
            btn.setEnabled(not self._busy)
        for btn in (self._mic_btn, self._sample_btn, self._rec_sample, self._photo_btn):
            btn.setEnabled(not self._busy)
        self._sync_send()

    def _sync_send(self) -> None:
        has_content = bool(self._edit.toPlainText().strip()) or self._attachment is not None
        self._send_btn.setEnabled(has_content and not self._busy)

    def _on_send(self) -> None:
        if self._busy:
            return
        text = self._edit.toPlainText().strip()
        if self._attachment is not None:
            name, raw = self._attachment
            self._edit.clear()
            self.clear_attachment()
            self.image_attached.emit(name, raw, text)
            return
        if text:
            self._edit.clear()
            self.send_text.emit(text)

    def _on_mic(self) -> None:
        new_state = not self._recording
        self.set_recording(new_state)
        self.voice_record_toggled.emit(new_state)

    def _on_signal(self, signal: str) -> None:
        if signal == "urgent_dropin":
            dlg = UrgentDropInDialog(self._lang, self.window())
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.quick_signal_clicked.emit(signal, dlg.get_payload())
            return
        payload = {"minutes_delta": 45} if signal == "running_late" else {}
        self.quick_signal_clicked.emit(signal, payload)

    def _pick_photo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, _t("pick_title", self._lang), "", _t("pick_filter", self._lang))
        if not path:
            return
        try:
            with open(path, "rb") as fh:
                self._set_attachment(os.path.basename(path), fh.read())
        except OSError:
            return

    def _set_attachment(self, filename: str, raw: bytes) -> None:
        if not raw:
            return
        self._attachment = (filename or "image.png", bytes(raw))
        pm = QPixmap()
        if pm.loadFromData(bytes(raw)):
            dpr = self.devicePixelRatioF()
            thumb = pm.scaled(QSize(40, 40) * dpr, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                              Qt.TransformationMode.SmoothTransformation)
            thumb = thumb.copy(int((thumb.width() - 40 * dpr) / 2), int((thumb.height() - 40 * dpr) / 2),
                               int(40 * dpr), int(40 * dpr))
            thumb.setDevicePixelRatio(dpr)
            rounded = QPixmap(thumb.size())
            rounded.setDevicePixelRatio(dpr)
            rounded.fill(Qt.GlobalColor.transparent)
            painter = QPainter(rounded)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0, 0, 40, 40), 8, 8)
            painter.setClipPath(clip)
            painter.drawPixmap(0, 0, thumb)
            painter.end()
            self._attach_thumb.setPixmap(rounded)
            dims = f" · {pm.width()}×{pm.height()}"
        else:
            self._attach_thumb.setPixmap(icon_pixmap("image", COLORS["brand"], 20))
            dims = ""
        kb = len(raw) / 1024
        size_txt = f"{kb / 1024:.1f} MB" if kb > 1024 else f"{kb:.0f} KB"
        self._attach_name.set_full_text(self._attachment[0])
        self._attach_meta.setText(size_txt + dims)
        self._attach_row.show()
        self._refresh_state()
        self._edit.setFocus()

    # drag & drop onto the whole bar
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        md = event.mimeData()
        if md.hasImage() or _ComposerEdit._image_urls(md):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        md = event.mimeData()
        if md.hasImage() or _ComposerEdit._image_urls(md):
            self._edit.insertFromMimeData(md)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


# ---------------------------------------------------------------------------
# Chat page
# ---------------------------------------------------------------------------
class AIChatPage(QWidget):
    retry_requested = Signal(str)
    calendar_requested = Signal(str)
    send_text = Signal(str)
    voice_record_toggled = Signal(bool)
    voice_sample_requested = Signal()
    image_attached = Signal(str, bytes, str)
    quick_signal_clicked = Signal(str, dict)
    proposal_apply_clicked = Signal(str)
    proposal_undo_clicked = Signal(str)
    proposal_refresh_clicked = Signal(str)
    proposal_dismiss_clicked = Signal(str)
    proposal_replan_clicked = Signal(str, dict, bool)
    open_agents_requested = Signal()
    model_changed = Signal(str, str)  # agent_id, model_name
    clear_chat_requested = Signal()

    def __init__(self, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Canvas")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._lang = normalize_lang(lang)
        self._messages: list[dict] = []
        self._signatures: list[tuple] = []
        self._bubbles: list[ChatBubbleWidget] = []
        self._undo_target = None
        self._pet: dict = {}
        self._agent: dict | None = None
        self._model_catalog: dict[str, list[str]] = {}
        self._model_endpoints: dict[str, str] = {}
        self._persona_zh = "Mote"
        self._persona_en = "Mote"
        self._ui_mode = active_ui_mode()
        self._busy = False

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 18, 28, 18)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(12)
        self.pet = MotePetWidget("compact", self)
        header.addWidget(self.pet, 0, Qt.AlignmentFlag.AlignVCenter)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title = make_label("", "H1")
        self._whisper = ElidedLabel("", "Muted", self)
        titles.addStretch(1)
        titles.addWidget(self._title)
        titles.addWidget(self._whisper)
        titles.addStretch(1)
        header.addLayout(titles, 1)
        self._agent_btn = make_button("", "SecondaryButton", icon="nodes", icon_color=COLORS["brand"])
        self._agent_btn.clicked.connect(self.open_agents_requested)
        install_motion(self._agent_btn, rest_y=1.2, hover_y=4.2, press_y=0.0)
        self._model_combo = ModelPicker(self)
        self._model_combo.setEditable(True)
        self._model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._model_combo.setFixedWidth(260)
        self._model_combo.setFixedHeight(34)
        self._model_combo.activated.connect(self._on_model_picked)
        if self._model_combo.lineEdit() is not None:
            self._model_combo.lineEdit().returnPressed.connect(self._on_model_picked)
        self._model_combo.hide()
        self._strict_badge = make_badge("", "brand")
        self._strict_badge.setParent(self)
        self._strict_badge.hide()
        self._clear_btn = make_icon_button("broom", size=18)
        self._clear_btn.setFixedSize(38, 38)
        self._clear_btn.clicked.connect(self.clear_chat_requested)
        install_motion(self._clear_btn, rest_y=1.0, hover_y=3.5, press_y=0.0)
        header.addWidget(self._strict_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._model_combo, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._agent_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._clear_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        self._list = QVBoxLayout(content)
        self._list.setContentsMargins(2, 6, 10, 10)
        self._list.setSpacing(16)
        self._scroll.setWidget(content)
        root.addWidget(self._scroll, 1)

        # empty state
        self._empty = QWidget(content)
        self._empty.setObjectName("Transparent")
        el = QVBoxLayout(self._empty)
        el.setContentsMargins(60, 40, 60, 20)
        el.setSpacing(10)
        self.hero_pet = MotePetWidget("hero", self._empty)
        el.addWidget(self.hero_pet, 0, Qt.AlignmentFlag.AlignHCenter)
        self._empty_title = make_label("", "Display")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_body = make_label("", "Muted", wrap=True)
        self._empty_body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        el.addWidget(self._empty_title)
        el.addWidget(self._empty_body)
        sug = QHBoxLayout()
        sug.setSpacing(8)
        sug.addStretch(1)
        self._empty_chips: dict[str, QPushButton] = {}
        for key in ("p_plan", "p_next", "p_split"):
            chip = make_button("", "ChipButton", icon="sparkle", icon_color=COLORS["brand"], icon_size=12)
            chip.clicked.connect(lambda _=False, k=key: self.input_bar.prefill_text(_t(f"{k}_text", self._lang)))
            install_motion(chip, rest_y=1.2, hover_y=4.2, press_y=0.0)
            self._empty_chips[key] = chip
            sug.addWidget(chip)
        sug.addStretch(1)
        el.addSpacing(6)
        el.addLayout(sug)

        # typing indicator
        self._typing = QWidget(content)
        self._typing.setObjectName("Transparent")
        tl = QHBoxLayout(self._typing)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(10)
        self._typing_orb = MoteOrbAvatar(30, "thinking", self._typing)
        tbubble = QFrame(self._typing)
        tbubble.setObjectName("AssistantBubble")
        tbl = QHBoxLayout(tbubble)
        tbl.setContentsMargins(14, 10, 16, 10)
        tbl.setSpacing(8)
        tbl.addWidget(TypingDots(COLORS["brand"], tbubble))
        self._typing_label = make_label("", "Subtle")
        tbl.addWidget(self._typing_label)
        tl.addWidget(self._typing_orb, 0, Qt.AlignmentFlag.AlignTop)
        tl.addWidget(tbubble)
        tl.addStretch(1)
        self._typing.hide()

        self.input_bar = MultimodalInputBar(self._lang, self)
        self.input_bar.send_text.connect(self.send_text)
        self.input_bar.voice_record_toggled.connect(self.voice_record_toggled)
        self.input_bar.voice_sample_requested.connect(self.voice_sample_requested)
        self.input_bar.image_attached.connect(self.image_attached)
        self.input_bar.quick_signal_clicked.connect(self.quick_signal_clicked)
        root.addWidget(self.input_bar)

        self._retranslate()
        self._rebuild()

    # ------------------------------------------------------------ public
    def show_trial(self, proposal_id: str, edits: dict, proposal: dict | None) -> None:
        for bubble in self._bubbles:
            card = bubble.proposal_card()
            if card and card.proposal_id == proposal_id:
                card.show_trial(edits, proposal)
                return

    def update_proposal(self, proposal: dict) -> None:
        for index, bubble in enumerate(self._bubbles):
            card = bubble.proposal_card()
            if card and card.proposal_id == proposal["id"]:
                self._messages[index]["proposal"] = proposal
                self._signatures[index] = self._signature(self._messages[index])
                card.set_proposal(proposal)
                return

    def set_undo_target(self, proposal_id: str | None) -> None:
        self._undo_target = proposal_id
        for bubble in self._bubbles:
            card = bubble.proposal_card()
            if card:
                card.set_undo_target(proposal_id)

    def set_messages(self, messages: list[dict]) -> None:
        new = [dict(m) for m in (messages or [])]
        sigs = [self._signature(m) for m in new]
        old = self._signatures
        if old and len(sigs) >= len(old) and all(a[0] == b[0] for a, b in zip(old, sigs)):
            for i, previous in enumerate(old):
                if sigs[i] != previous:
                    self._bubbles[i].update_message(new[i])
            self._messages = new
            self._signatures = sigs
            self._detach_tail()
            for m in new[len(old):]:
                self._list.addWidget(self._make_bubble(m))
            self._attach_tail()
        else:
            self._messages, self._signatures = new, sigs
            self._rebuild()
        self.set_undo_target(self._undo_target)
        if self._busy:
            for bubble in self._bubbles:
                if bubble.retry_btn:
                    bubble.retry_btn.setEnabled(False)
                if bubble.proposal_card():
                    bubble.proposal_card().setEnabled(False)
        scroll_to_bottom_later(self._scroll)

    def set_pet(self, pet: dict) -> None:
        self._pet = dict(pet or {})
        mood = self._pet.get("mood") or "calm"
        if not self._busy:
            self.pet.set_mood(mood)
        self.hero_pet.set_mood(mood)
        self._update_whisper()

    def set_active_agent(self, agent: dict | None) -> None:
        self._agent = dict(agent) if agent else None
        self._update_agent()
        self._update_whisper()

    def set_model_catalog(self, catalog: dict[str, list[str]], endpoints: dict[str, str] | None = None) -> None:
        self._model_endpoints = endpoints or {}
        self._model_catalog = {str(k): list(v) for k, v in (catalog or {}).items()}
        self._update_agent()
        self._update_whisper()

    def set_persona_name(self, call_zh: str, call_en: str) -> None:
        self._persona_zh = str(call_zh or "Mote")
        self._persona_en = str(call_en or self._persona_zh)
        self._retranslate()

    def set_ui_mode(self, mode: str) -> None:
        um = "companion" if mode == "companion" else "standard"
        if um == self._ui_mode:
            return
        self._ui_mode = um
        self._retranslate()
        self._rebuild()

    def scroll_to_bottom(self) -> None:
        """Scroll message list cleanly to the very bottom (handles deferred layout heights on page switch)."""
        scroll_to_bottom_later(self._scroll)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.scroll_to_bottom()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self.input_bar.set_language(self._lang)
        self._retranslate()
        for b in self._bubbles:
            b.set_language(self._lang)
        self.set_undo_target(self._undo_target)

    def set_recording(self, recording: bool, status_text: str = "") -> None:
        self.input_bar.set_recording(recording, status_text)

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        for bubble in self._bubbles:
            if bubble.retry_btn:
                bubble.retry_btn.setEnabled(not self._busy)
            card = bubble.proposal_card()
            if card:
                card.setEnabled(not self._busy)
        self.input_bar.set_busy(self._busy)
        self._agent_btn.setEnabled(not self._busy)
        self._model_combo.setEnabled(not self._busy)
        self._clear_btn.setEnabled(not self._busy)
        self.pet.set_mood("thinking" if self._busy else (self._pet.get("mood") or "calm"))
        if self._busy:
            scroll_to_bottom_later(self._scroll)

    def set_replying(self, replying: bool) -> None:
        self._typing.setVisible(replying)
        if replying:
            scroll_to_bottom_later(self._scroll)

    def prefill_text(self, text: str) -> None:
        self.input_bar.prefill_text(text)

    # ----------------------------------------------------------- private
    @staticmethod
    def _signature(m: dict) -> tuple:
        prop = m.get("proposal") or {}
        return (m.get("id"), m.get("content"), m.get("reply_status"), m.get("reply_error"),
                m.get("agent_name"), m.get("model_name"),
                prop.get("status"), prop.get("stale"),
                prop.get("replaced_by"))

    def _make_bubble(self, m: dict) -> ChatBubbleWidget:
        b = ChatBubbleWidget(m, self._lang)
        b.retry_requested.connect(self.retry_requested)
        b.calendar_requested.connect(self.calendar_requested)
        b.proposal_apply_clicked.connect(self.proposal_apply_clicked)
        b.proposal_undo_clicked.connect(self.proposal_undo_clicked)
        b.proposal_refresh_clicked.connect(self.proposal_refresh_clicked)
        b.proposal_dismiss_clicked.connect(self.proposal_dismiss_clicked)
        b.proposal_replan_clicked.connect(self.proposal_replan_clicked)
        b.reveal_requested.connect(
            lambda widget: QTimer.singleShot(50, widget, lambda: self._scroll.ensureWidgetVisible(widget, 0, 10))
        )
        self._bubbles.append(b)
        return b

    def _detach_tail(self) -> None:
        """Remove trailing typing row + stretch (kept alive) before appending bubbles."""
        for _ in range(2):
            idx = self._list.count() - 1
            if idx < 0:
                break
            item = self._list.itemAt(idx)
            if item.widget() is self._typing or item.spacerItem() is not None:
                self._list.takeAt(idx)

    def _attach_tail(self) -> None:
        self._list.addWidget(self._typing)
        self._list.addStretch(1)

    def _rebuild(self) -> None:
        # keep persistent widgets (empty state + typing row) alive while clearing bubbles
        for w in (self._empty, self._typing):
            idx = self._list.indexOf(w)
            if idx >= 0:
                self._list.takeAt(idx)
        clear_layout(self._list)
        self._bubbles = []
        self._empty.setVisible(not self._messages)
        if not self._messages:
            self._list.addWidget(self._empty)
        for m in self._messages:
            self._list.addWidget(self._make_bubble(m))
        self._attach_tail()

    def _retranslate(self) -> None:
        lang = self._lang
        name = self._persona_en if lang == "en" else self._persona_zh
        base_title = f"{name} Assistant" if lang == "en" else f"{name} 助手"
        self._title.setText(base_title)
        self._clear_btn.setToolTip(_t("clear", lang))
        self._typing_label.setText(_t("thinking", lang))
        self._empty_title.setText(_t("empty_title", lang))
        self._empty_body.setText(_t("empty_body", lang))
        self._model_combo.setToolTip(_t("model_tip", lang))
        for key, chip in self._empty_chips.items():
            chip.setText(_t(key, lang))
        self.pet.setToolTip(name)
        self._update_whisper()
        self._update_agent()
        self._update_whisper()

    def _update_whisper(self) -> None:
        lang = self._lang
        if self._ui_mode == "standard":
            if self._agent:
                model = str(self._agent.get("model_name") or "").strip()
                name = str(self._agent.get("name") or "").strip()
                self._whisper.set_full_text(f"{name} · {model}" if (name and model) else (model or name or _t("page_sub", lang)))
            else:
                self._whisper.set_full_text(_t("page_sub", lang))
            return
        pet = self._pet
        whisper = pet.get("whisper_en") if lang == "en" else pet.get("whisper")
        self._whisper.set_full_text(str(whisper or pet.get("whisper") or _t("page_sub", lang)))

    def _on_model_picked(self, *_args) -> None:
        if not self._agent or not self._model_combo.isEnabled():
            return
        aid = str(self._agent.get("id") or "")
        model = self._model_combo.model_id()
        if aid and model and model != str(self._agent.get("model_name") or "").strip():
            self.model_changed.emit(aid, model)

    def _update_agent(self) -> None:
        lang, agent = self._lang, self._agent
        if not agent:
            self._agent_btn.setText(_t("agent_none", lang))
            self._agent_btn.setToolTip(_t("agents", lang))
            self._strict_badge.hide()
            self._model_combo.hide()
            return
        name = str(agent.get("name") or agent.get("id") or "Agent")
        self._agent_btn.setText(name if len(name) <= 22 else name[:20] + "…")
        tip = f"{name}\n{agent.get('provider', '')} · {agent.get('model_name') or ''}"
        self._agent_btn.setToolTip(tip.strip())
        self._strict_badge.hide()

        is_custom = agent.get("id") not in ("agent_builtin", "agent_noisy")
        if is_custom:
            brand_aid, _, _ = detect_agent_persona(agent, fallback_avatar_id=None)
            cur_model = str(agent.get("model_name") or "").strip()
            choices = list(self._model_catalog.get(brand_aid or "", [])) if agent.get("provider") == "local_cli" else []
            self._model_combo.set_models(choices, cur_model, self._model_endpoints if choices else {})
            self._model_combo.show()
        else:
            self._model_combo.hide()


__all__ = ["ProposalDiffCard", "ChatBubbleWidget", "MultimodalInputBar", "AIChatPage", "RoundedImage"]
