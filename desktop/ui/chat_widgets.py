"""AI chat widgets: proposal diff cards with MACP compliance shield, chat bubbles,
multimodal composer (text / voice / photo, drag-drop + Ctrl+V image paste) and the chat page.
"""
from __future__ import annotations

import base64
import math
import os
from datetime import timedelta

from PySide6.QtCore import QBuffer, QDateTime, QElapsedTimer, QIODevice, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QTextBlockFormat, QTextCursor, QTextOption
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
    QSizePolicy,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .glass import GlassMenu, OverlayScrollArea
from .voice_ui import DictationButton, MessageField
from .today_panel import TodayPanel
from .model_picker import ModelPicker
from .pet_widget import MoteOrbAvatar, active_ui_mode, detect_agent_persona
from .task_widgets import UrgentDropInDialog
from .vendor_icons import vendor_id_for_message, vendor_pixmap
from .theme import (
    COLORS,
    MONO_STACK,
    ElidedLabel,
    FlowLayout,
    TypingDots,
    clear_layout,
    icon_pixmap,
    make_badge,
    make_button,
    make_icon,
    make_icon_button,
    make_label,
    normalize_lang,
    pick,
    parse_iso,
    preset_deadline,
    now_local,
    set_badge,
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
    "stale_hint": ("任务、专注节奏或可用时段已变化。请重新预览并核对时间。", "Tasks, focus settings or available times changed. Refresh and review the new times."),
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
    "ph": ("发消息，或点麦克风说话", "Message or click the mic to talk"),
    "ph_tip": ("Enter 发送，Shift+Enter 换行，可拖入图片或 WAV 录音。",
               "Enter to send, Shift+Enter for a new line. Drop an image or a WAV recording."),
    "ph_image": ("给这张图片加一句说明（可选），例如：这是第 12 周的课表",
                 "Add a hint for this image (optional), e.g. Week 12 syllabus"),
    "p_chat": ("聊聊天", "Just chat"),
    "p_chat_text": ("你好，想和你聊一会儿。", "Hi, I’d like to chat for a bit."),
    "p_plan": ("帮我排今天", "Plan my day"),
    "p_plan_text": ("帮我把今天剩下的任务排一下，优先保证最近的截止。", "Please plan the rest of my day, protecting the nearest deadlines first."),
    "p_next": ("下一步做什么？", "What's next?"),
    "p_next_text": ("我现在有 30 分钟，下一步做什么？", "I have 30 minutes. What should I do next?"),
    "p_split": ("拆分大任务", "Split a big task"),
    "p_split_text": ("帮我把最大的那个任务拆成几个 30 分钟的小块。", "Help me split my biggest task into 30-minute chunks."),
    "q_late": ("晚了 45 分钟", "45m late"),
    "q_low": ("有点累", "Low energy"),
    "q_urgent": ("紧急插入", "Urgent"),
    "q_early": ("提前完成", "Done early"),
    "q_tomorrow": ("推到明天", "Push to tomorrow"),
    "photo": ("添加图片或录音…", "Add a photo or recording…"),
    "send": ("发送", "Send"),
    "remove": ("移除图片", "Remove image"),
    "pick_title": ("添加图片或录音", "Add a photo or recording"),
    "pick_filter": ("图片或 WAV 录音 (*.png *.jpg *.jpeg *.webp *.wav)", "Image or WAV recording (*.png *.jpg *.jpeg *.webp *.wav)"),
    # page
    "agent_none": ("本地助手", "Local assistant"),
    "agents": ("连接或切换 AI 助手", "Connect or switch assistants"),
    "clear": ("清空对话", "Clear chat"),
    "thinking": ("正在回复…", "Thinking…"),
    "empty_title": ("今天想聊点什么？", "What’s on your mind?"),
    "model_tip": ("闪电标记为轻量或低推理选项。选择或输入模型 ID，验证成功后切换。", "The bolt marks lightweight or low-effort models. Changes are tested before saving."),
}

_CHANGE_TONES = {
    "added": "brand", "rescheduled": "info", "updated": "slate", "completed": "brand",
    "split": "violet", "conflict_flagged": "danger",
}
_SEVERITY_TONES = {"blocked": "danger", "repaired": "brand", "warning": "warning", "info": "slate"}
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

    def __init__(
        self,
        pixmap: QPixmap,
        max_w: int = 240,
        max_h: int = 170,
        radius: float = 12,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._radius = radius
        self._pm = pixmap
        self._max_w, self._max_h = max_w, max_h
        self.fit_width(max_w)

    def fit_width(self, width):
        size = self._pm.size().scaled(
            QSize(min(self._max_w, width), self._max_h), Qt.AspectRatioMode.KeepAspectRatio
        )
        self.setFixedSize(max(24, size.width()), max(24, size.height()))

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        p.setClipPath(path)
        scaled = self._pm.scaled(
            self.size() * self.devicePixelRatioF(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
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

    def __init__(
        self, proposal: dict, lang: str = "zh", parent: QWidget | None = None, *, edits=None, compact=False
    ):
        super().__init__(parent)
        self.setObjectName("Card")
        self._compact = compact
        self._proposal = dict(proposal or {})
        self._lang = normalize_lang(lang)
        self._undo_target = None
        self._violations_open: bool | None = None
        self._editing: dict[str, dict] = edits or {}
        self._active_draft = None
        self._trial_timer = QTimer(self)
        self._trial_timer.setSingleShot(True)
        self._trial_timer.timeout.connect(
            lambda: self.replan_clicked.emit(self.proposal_id, self.edits(), True)
        )
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._root = QVBoxLayout(self)
        self._render()

    def set_compact(self, compact: bool) -> None:
        if self._compact != compact:
            self._compact = compact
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
        pad = 10 if self._compact else 16
        self._root.setContentsMargins(pad, pad, pad, pad)
        self._root.setSpacing(8)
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

        tone = {"pending": "warning", "applied": "brand", "dismissed": "slate", "undone": "slate"}.get(
            status, "slate"
        )
        badge = "st_editing" if self._editing else "st_stale" if stale else f"st_{status}"
        if self._compact:
            heading = pick(lang, "方案", "Plan") + "  ·  " + _t(badge, lang)
            self._root.addWidget(make_label(heading, "H3", wrap=True))
        else:
            head = QHBoxLayout()
            head.setSpacing(10)
            icon = QLabel()
            icon.setFixedSize(30, 30)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setPixmap(icon_pixmap("calendar", COLORS["brand"], 16))
            icon.setStyleSheet(f"background: {COLORS['brand_soft']}; border-radius: 10px;")
            head.addWidget(icon)
            head.addWidget(make_label(_t("proposal", lang), "H3"))
            head.addStretch(1)
            head.addWidget(make_badge(_t(badge, lang), tone))
            self._root.addLayout(head)

        if stale and not self._editing:
            key = "stale_hint" if prop.get("compliance") is None or prop.get("refreshable") else "review_unavailable"
            self._root.addWidget(make_label(_t(key, lang), "Body", wrap=True))

        diffs = prop.get("diffs") or []
        if diffs:
            box = QFrame()
            box.setObjectName("Transparent" if self._compact else "SoftCard")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(*((0, 0, 0, 0) if self._compact else (12, 8, 12, 8)))
            bl.setSpacing(0)
            drafts = {
                op["task_id"]: op
                for op in prop.get("operations", [])
                if op["op"] == "CREATE_TASK" and prop.get("compliance") is None
            }
            self._original = {
                key: {k: draft.get(k) for k in ("priority", "estimated_minutes", "deadline", "fixed_start")}
                for key, draft in drafts.items()
            }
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
            self._root.addWidget(make_label(_t("no_changes", lang), "Subtle", wrap=True))

        compliance = prop.get("compliance")
        # MACP compliance shield stays enabled by default in the backend and hidden from the UI.

        if status == "replaced":
            return
        if status in ("applied", "undone"):
            actions = QVBoxLayout() if self._compact else QHBoxLayout()
            actions.setSpacing(4 if self._compact else 8)
            if not self._compact:
                actions.addStretch(1)
            first = next((d["task_id"] for d in diffs
                          if d["task_id"] != "preferences"
                          and ((status == "applied" and d["task_id"] not in self._deletions)
                               or (status == "undone" and d["task_id"] in self._deletions))), None)
            if first:
                go = make_button(
                    "View on calendar" if lang == "en" else "查看日历",
                    "LinkButton",
                    icon="calendar",
                    icon_color=COLORS["brand_text"],
                )
                go.clicked.connect(lambda: self.calendar_requested.emit(first))
                actions.addWidget(go)
            if status == "applied":
                self._undo_button = make_button(_t("undo_batch", lang), "PrimaryButton", icon="chevron_left")
                self._undo_button.clicked.connect(lambda: self.undo_clicked.emit(self.proposal_id))
                self._undo_hint = make_label("", "Muted", wrap=True)
                actions.addWidget(self._undo_hint)
                actions.addWidget(self._undo_button)
            # Attach the controls before toggling visibility. Unparented labels
            # otherwise appear as top-level windows and steal keyboard focus.
            self._root.addLayout(actions)
            self.set_undo_target(self._undo_target)
            return
        actions = QVBoxLayout() if self._compact else QHBoxLayout()
        actions.setSpacing(4 if self._compact else 8)
        if self._compact:
            secondary = QHBoxLayout()
            secondary.setSpacing(2)
            actions.addLayout(secondary)
        else:
            actions.addStretch(1)
            secondary = actions
        if self._editing:
            cancel = make_button(_t("cancel_edit", lang), "GhostButton")
            cancel.clicked.connect(self._cancel_edits)
            actions.addWidget(cancel)
            self._update_preview = make_button(_t("update_preview", lang), "PrimaryButton")
            self._update_preview.clicked.connect(
                lambda: self.replan_clicked.emit(self.proposal_id, self.edits(), False)
            )
            actions.addWidget(self._update_preview)
            self._root.addLayout(actions)
            self._queue_trial()
            return
        pending = status == "pending"
        dismiss = make_button(
            _t("dismissed_btn" if status == "dismissed" else "dismiss", lang), "GhostButton"
        )
        dismiss.setEnabled(pending)
        dismiss.clicked.connect(lambda: self.dismiss_clicked.emit(self.proposal_id))
        if self._compact:
            dismiss.setStyleSheet("padding:4px; font-size:12px;")
        secondary.addWidget(dismiss)
        if pending and compliance is None:
            replan = make_button(_t("replan", lang), "PrimaryButton" if stale else "SecondaryButton")
            replan.clicked.connect(lambda: self.replan_clicked.emit(self.proposal_id, {}, False))
            if self._compact:
                replan.setStyleSheet("padding:4px; font-size:12px;")
            secondary.addWidget(replan)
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
                set_badge(
                    self._trial_tags[key],
                    _t("ct_conflict_flagged" if conflict else "trial_ok", self._lang),
                    "danger" if conflict else "brand",
                )
            color = COLORS["coral_text"] if conflict else COLORS["brand_text"]
            label.setStyleSheet(f"color: {color}; font-weight: 600;")
            label.setText(f"{_t('trial_time', self._lang)} · {text}")
        if self._active_draft in edits:
            last = proposal["diffs"][-1]["task_id"] == self._active_draft
            self.reveal_requested.emit(
                self._update_preview if last else self._trial_labels[self._active_draft]
            )

    def _timing_editor(self, key: str) -> QGridLayout:
        timing = self._editing[key]
        lang = self._lang
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        if not self._compact:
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
            if self._compact:
                grid.addWidget(make_label(_t(name, lang), "Muted"), 2 * i, 0)
                grid.addWidget(field, 2 * i + 1, 0)
            else:
                grid.addWidget(make_label(_t(name, lang), "Muted"), 0, i * 2)
                grid.addWidget(field, 0, i * 2 + 1)
        start = next(
            (
                parse_iso(op["scheduled_start"])
                for op in self._proposal["operations"]
                if op["task_id"] == key and op.get("scheduled_start")
            ),
            None,
        )
        start = start or parse_iso(self._proposal.get("batch_start"))
        defaults = {
            "deadline": start.replace(hour=23, minute=59) if start else preset_deadline("tomorrow"),
            "fixed_start": start or now_local().replace(minute=0) + timedelta(hours=1),
        }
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
            if self._compact:
                field.setStyleSheet(
                    "QDateTimeEdit {font-size:12px; padding:4px 16px 4px 3px;} QDateTimeEdit::drop-down {width:17px;}"
                )
                field.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                grid.addWidget(enabled, 2 * i + 2, 0)
                grid.addWidget(field, 2 * i + 3, 0)
            else:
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
        lay = QVBoxLayout(row) if self._compact else QHBoxLayout(row)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(4 if self._compact else 10)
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
        lay.addWidget(tag, 0, Qt.AlignmentFlag.AlignLeft if self._compact else Qt.AlignmentFlag.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(3)
        displayed_title = diff.get("title") or diff.get("task_id") or ""
        if closed and diff.get("before_title"):
            displayed_title = diff["before_title"]
        title = make_label(str(displayed_title), "H3", wrap=True) if self._compact else ElidedLabel(str(displayed_title), "H3")
        title.setTextFormat(Qt.TextFormat.PlainText)
        if draft:
            task_id = draft["task_id"]
            heading = QHBoxLayout()
            if self._compact:
                col.addWidget(title)
            else:
                heading.addWidget(title, 1)
            unit = "分钟" if lang == "zh" else "min"
            prefix = _t("was", lang) + " " if task_id in self._editing else ""
            if draft.get("fixed_start"):
                prefix += _t("fixed", lang) + " · "
            heading.addWidget(
                make_label(
                    f"{prefix}{draft['priority']} · {draft['estimated_minutes']} {unit}",
                    "Muted",
                    wrap=self._compact,
                )
            )
            if self._compact:
                heading.addStretch()
            if self._proposal["status"] == "pending":
                conflict = diff.get("risk_flag") in ("conflict", "overdue")
                action = "fix_conflict" if conflict and not self._editing else "edit_draft"
                edit = make_button(
                    _t("reset_draft" if task_id in self._editing else action, lang), "ChipButton"
                )
                edit.setAccessibleName(f"{edit.text()} {draft['title']}")
                edit.clicked.connect(lambda: self._toggle_draft(task_id))
                heading.addWidget(edit)
            col.addLayout(heading)
            due = parse_iso(draft.get("deadline"))
            if task_id in self._editing:
                col.addLayout(self._timing_editor(task_id))
            elif due:
                col.addWidget(
                    make_label(f"{_t('deadline', lang)} · {due:%Y-%m-%d %H:%M}", "Muted", wrap=self._compact)
                )
        else:
            col.addWidget(title)
        before = str(diff.get("before_summary") or "").strip()
        after = str(diff.get("after_summary") or "").strip()
        # Collapse only unchanged metadata. Keep any simultaneous edit and conflict reason visible.
        show_slots = False
        if before and after and not draft and ctype in ("rescheduled", "conflict_flagged"):
            prefix, separator, old_slot = before.partition(" min · ")
            new_prefix, _, new_slot = after.partition(" min · ")
            if separator and prefix == new_prefix and old_slot and new_slot:
                before, after, show_slots = old_slot, new_slot, True
        if lang == "zh":
            fields = {"title": "名称", "notes": "备注", "category": "分类", "deadline": "截止时间",
                      "priority": "优先级", "estimated_minutes": "时长（分钟）", "energy_required": "所需精力",
                      "status": "状态", "locked": "时段锁定"}

            def translate(summary):
                lines = []
                for line in summary.splitlines():
                    name, sep, value = line.partition(" = ")
                    if sep and name in fields:
                        if name == "locked":
                            value = {"True": "是", "False": "否"}.get(value, value)
                        if name == "deadline" and value == "None":
                            value = "无"
                        lines.append(fields[name] + " · " + (value or "空"))
                    else:
                        lines.append(line.replace(" · todo · ", " · 待办 · ").replace(" min · ", " 分钟 · ")
                                     .replace("Unscheduled", "待定时间"))
                return "\n".join(lines)

            before, after = translate(before), translate(after)
        if deleted or closed:
            if before and before != "No task":
                col.addWidget(make_label(before, "Body", wrap=True))
        elif draft and self._editing:
            self._trial_tags[task_id] = tag
            col.addWidget(make_label(f"{_t('old_time', lang)} · {after}", "Muted", wrap=True))
            self._trial_labels[task_id] = make_label("", "Body", wrap=True)
            col.addWidget(self._trial_labels[task_id])
        elif self._compact and not show_slots:
            if before:
                old = make_label(before, "Muted", wrap=True)
                old.setStyleSheet("font-size:12px; text-decoration:line-through;")
                col.addWidget(old)
            if after:
                col.addWidget(make_label(after, "Body", wrap=True))
        elif before and (draft or show_slots):
            slots = QGridLayout()
            slots.setHorizontalSpacing(10)
            slots.setColumnStretch(1, 1)
            for i, (key, text, style) in enumerate(
                (("old_time", before, "Muted"), ("new_time", after, "Body"))
            ):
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
        if (
            draft
            and suggested
            and not self._editing
            and not self._proposal.get("stale")
            and self._proposal["status"] == "pending"
        ):
            end = suggested + timedelta(minutes=draft["estimated_minutes"])
            slot = f"{suggested:%H:%M} – {end:%H:%M}"
            offer = make_button(_t("try_slot", lang, slot=slot), "ChipButton")
            offer.clicked.connect(lambda: self._toggle_draft(task_id, diff["suggested_start"]))
            col.addWidget(offer, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addLayout(col, 1)
        for label in row.findChildren(QLabel):
            if label.text():
                label.setTextFormat(Qt.TextFormat.PlainText)

        risk = diff.get("risk_flag") or "none"
        if (
            not closed
            and not self._editing
            and risk != "none"
            and f"risk_{risk}" in _T
            and not (risk == "conflict" and ctype == "conflict_flagged")
        ):
            lay.addWidget(
                make_badge(_t(f"risk_{risk}", lang), "warning" if risk == "tight" else "danger"),
                0,
                Qt.AlignmentFlag.AlignTop,
            )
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
            meta.addWidget(
                make_badge(_t("json_repaired", lang, n=max(1, int(comp.get("repair_attempts") or 1))), "info")
            )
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
        row.setStyleSheet(
            f"QFrame {{ background: #FFFFFF; border: 1px solid {COLORS['border']}; border-radius: 10px; }}"
            " QLabel { border: none; background: transparent; }"
        )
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
class _MessageText(QTextEdit):
    """Read-only selectable text that also wraps long filenames, codes and URLs."""

    def __init__(self, text: str):
        super().__init__()
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(
            f"QTextEdit {{background:transparent; border:0; padding:0; font-size:14px; color:{COLORS['ink']};}}"
        )
        self.viewport().setAutoFillBackground(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDocumentMargin(0)
        self.setPlainText(text)
        fmt = QTextBlockFormat()
        fmt.setLineHeight(118, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(fmt)
        self.document().documentLayout().documentSizeChanged.connect(self._sync_height)
        self.ensurePolished()
        fm = self.fontMetrics()
        self.natural_width = max((fm.horizontalAdvance(line) for line in text.splitlines()), default=0) + 6

    def _sync_height(self, size):
        height = max(self.fontMetrics().height(), math.ceil(size.height()))
        if height != self.height():
            self.setFixedHeight(height)

    def fit_width(self, width):
        if self.document().textWidth() != width:
            self.document().setTextWidth(width)
        self._sync_height(self.document().size())

    def wheelEvent(self, event):
        event.ignore()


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

    def __init__(self, message: dict, lang: str = "zh", parent: QWidget | None = None, *, compact=False):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self._compact = compact
        self._message = dict(message or {})
        self._lang = normalize_lang(lang)
        self._content: _MessageText | None = None
        self._bubble: QFrame | None = None
        self._card: ProposalDiffCard | None = None
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Maximum)
        self._root = QHBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(8)
        self._render()

    def message(self) -> dict:
        return dict(self._message)

    def update_message(self, message: dict) -> None:
        self._message = dict(message or {})
        self._render()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self._render()

    def set_compact(self, compact: bool):
        self._compact = compact
        if self._card:
            self._card.set_compact(compact)
        self._fit()

    def proposal_card(self) -> ProposalDiffCard | None:
        return self._card

    def _render(self) -> None:
        proposal = self._message.get("proposal")
        edits = (
            self._card.edits() if self._card and proposal and proposal["id"] == self._card.proposal_id else {}
        )
        clear_layout(self._root)
        self._content = self._bubble = self._card = None
        self.retry_btn = self._avatar = self._error = self._model = self._sender = self._chip = None
        msg, lang = self._message, self._lang
        role = msg.get("role") or "assistant"
        content = str(msg.get("content") or "")

        if role == "system":
            pill = QLabel(content)
            pill.setWordWrap(True)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pill.setStyleSheet(
                f"color: {COLORS['muted']}; background: {COLORS['soft']}; border-radius: 11px;"
                " padding: 4px 12px; font-size: 12px;"
            )
            pill.setMaximumWidth(520)
            self._root.addStretch(1)
            self._root.addWidget(pill)
            self._root.addStretch(1)
            return

        user = role == "user"
        col = QVBoxLayout()
        col.setSpacing(6)

        meta = QHBoxLayout()
        meta.setSpacing(8)
        agent_name = str(msg.get("agent_name") or "").strip()
        model_name = str(msg.get("model_name") or "").strip()
        local = agent_name == "Mote Reference Planner" and model_name == "mote-deterministic-v1"
        sender = _t("you", lang) if user else (_t("agent_none", lang) if local else agent_name or "Mote")
        name = self._sender = make_label(sender, "Caption")
        if user:
            name.hide()
        else:
            name.setStyleSheet("font-size:13px; font-weight:600;")
        self._full_sender = sender
        mode = msg.get("input_mode") or "text"
        # Text is the default. Reserve the extra label for photos, voice and signals.
        mode_label = make_label(_t(f"mode_{mode}", lang) if f"mode_{mode}" in _T else mode, "Subtle")
        if mode == "text" or (not user and mode == "voice"):
            mode_label.hide()
        dt = parse_iso(msg.get("created_at"))
        stamp = make_label(dt.strftime("%H:%M") if dt else "", "Subtle")
        stamp.setStyleSheet(f"font-size:11px;font-family:{MONO_STACK};")
        if user:
            meta.addStretch(1)
            for w in (stamp, mode_label, name):
                meta.addWidget(w)
        else:
            meta.addWidget(name)
            if local:
                name.setToolTip(f"{agent_name} · {model_name}")
            elif model_name:
                mp = self._model = make_label("", "Subtle")
                mp.setTextFormat(Qt.TextFormat.PlainText)
                mp.setText(model_name if len(model_name) <= 36 else model_name[:35] + "…")
                mp.setToolTip(model_name)
                meta.addWidget(mp)
            for w in (mode_label, stamp):
                meta.addWidget(w)
            meta.addStretch(1)
        col.addLayout(meta)

        bubble = QFrame()
        bubble.setObjectName("UserBubble" if user else "AssistantBubble")
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(*((12, 10, 12, 10) if user else (0, 0, 0, 2)))
        bl.setSpacing(8)
        if proposal and (proposal.get("refreshable") and proposal.get("status") != "pending"
                         or proposal.get("status") == "undone"):
            state = "replaced" if proposal.get("replaced_by") else proposal["status"]
            content = _t(f"changes_{state}", lang)
        if content:
            self._content = _MessageText(content)
            bl.addWidget(self._content)
        preview = msg.get("attachment_preview")
        pm = _pixmap_from_preview(preview)
        if pm is not None and not pm.isNull():
            bl.addWidget(
                RoundedImage(pm), 0, Qt.AlignmentFlag.AlignRight if user else Qt.AlignmentFlag.AlignLeft
            )
        elif mode == "image":
            chip = self._chip = ElidedLabel(_preview_name(preview) or _t("image_attached", lang))
            chip.setStyleSheet(
                f"color: {COLORS['muted']}; background: rgba(255,255,255,0.7); border: 1px solid {COLORS['border']};"
                " border-radius: 9px; padding: 4px 10px; font-size: 12px;"
            )
            row = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(icon_pixmap("image", COLORS["brand"], 16))
            row.addWidget(ic)
            row.addWidget(chip, 1)
            bl.addLayout(row)
        if isinstance(proposal, dict) and proposal:
            card = ProposalDiffCard(proposal, lang, edits=edits, compact=self._compact)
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
                error = self._error = QLabel()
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
            if active_ui_mode() == "standard":
                avatar = self._avatar = QLabel()
                avatar.setFixedSize(16, 16)
                avatar.setPixmap(
                    vendor_pixmap(vendor_id_for_message(agent_name, model_name), 16, 2.0, framed=False)
                )
            else:
                avatar = self._avatar = MoteOrbAvatar(22, msg.get("pet_mood") or "calm")
            meta.insertWidget(0, avatar)
            self._root.addLayout(col)
            self._root.addStretch(1)
        self._fit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        """Leave room for the sender while reflowing with the actual chat column."""
        if self._bubble is None:
            return
        row_w = self.width() if self.width() > 50 else 900
        compact = row_w < 500
        if self._avatar:
            self._avatar.setVisible(row_w >= 172)
        if self._error:
            self._error.setFixedWidth(
                min(
                    310,
                    max(70, row_w - 92),
                    self._error.fontMetrics().horizontalAdvance(self._error.text()) + 4,
                )
            )
        if self._model:
            self._model.setVisible(not compact)
        if self._sender:
            sender = self._sender.fontMetrics().elidedText(
                self._full_sender, Qt.TextElideMode.ElideRight, max(70, row_w - 115)
            )
            self._sender.setText(sender)
        outgoing = self._message.get("role") == "user"
        if compact:
            cap = max(90, row_w - (16 if outgoing else 4))
        else:
            cap = int(row_w * (0.74 if outgoing else 0.86))
        margins = self._bubble.layout().contentsMargins()
        pad = margins.left() + margins.right()
        if self._card is not None:
            width = min(self._MAX_CARD, max(110, row_w - (2 if self._compact else 12)))
        else:
            natural = self._content.natural_width if self._content else 0
            if self._chip:
                natural = max(
                    natural, self._chip.fontMetrics().horizontalAdvance(self._chip.full_text()) + 50
                )
            width = min(self._MAX_TEXT, cap, max(natural, 40) + pad)
            for child in self._bubble.findChildren(RoundedImage):
                child.fit_width(cap - pad)
                width = max(width, min(cap, child.width() + pad))
        self._bubble.setFixedWidth(width)
        if self._content:
            self._content.fit_width(width - pad)


# ---------------------------------------------------------------------------
# Composer
# ---------------------------------------------------------------------------
class _ComposerEdit(QPlainTextEdit):
    submit = Signal()
    image_received = Signal(str, bytes)
    voice_file = Signal(str)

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
        self._wrap_timer = QTimer(self)
        self._wrap_timer.setSingleShot(True)
        self._wrap_timer.timeout.connect(self._autosize)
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
    def _voice_path(source):
        if source.hasUrls():
            for url in source.urls():
                if url.isLocalFile() and url.toLocalFile().lower().endswith(".wav"):
                    return url.toLocalFile()
        return ""

    @staticmethod
    def _image_urls(source) -> list[str]:
        if not source.hasUrls():
            return []
        return [
            u.toLocalFile()
            for u in source.urls()
            if u.isLocalFile() and u.toLocalFile().lower().endswith(_IMAGE_EXT)
        ]

    def canInsertFromMimeData(self, source) -> bool:  # noqa: N802
        return (
            source.hasImage()
            or bool(self._image_urls(source) or self._voice_path(source))
            or super().canInsertFromMimeData(source)
        )

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        note = self._voice_path(source)
        if note:
            self.voice_file.emit(note)
            return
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

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            # QPlainTextDocumentLayout counts wrapped lines after the viewport has resized.
            self._wrap_timer.start(0)

    def _autosize(self) -> None:
        lines = max(1, int(self.document().size().height()))
        line_h = self.fontMetrics().lineSpacing()
        height = min(132, max(40, lines * line_h + 26))
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded if height >= 132 else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        if self.height() != height:
            self.setFixedHeight(height)


class _QuickSignalAction(QAction):
    """The previous toolbar and today's menu share a single activation path."""

    def click(self) -> None:
        if self.isEnabled():
            self.trigger()


class MultimodalInputBar(QFrame):
    send_text = Signal(str)
    send_voice = Signal(str)
    cancel_voice = Signal()
    voice_state_changed = Signal(str)
    voice_file = Signal(str)
    voice_record_toggled = Signal(bool)
    image_attached = Signal(str, bytes, str)
    quick_signal_clicked = Signal(str, dict)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Transparent")
        self._lang = normalize_lang(lang)
        self._busy = False
        self._recording = False
        self._voice_stage = "idle"
        self._waiting_turns = 0
        self._has_dictation = False
        self._status_text = ""
        self._elapsed = QElapsedTimer()
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(200)
        self._elapsed_timer.timeout.connect(self._update_elapsed)
        self._attachment: tuple[str, bytes] | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 0, 22, 22)
        root.setSpacing(10)

        # Keep less frequent actions under + so the microphone stays in the field.
        self._add = make_icon_button("plus", size=21)
        self._add.setFixedSize(40, 40)
        self._add.setStyleSheet("""
            QPushButton {background:transparent;border:1px solid transparent;border-radius:8px;}
            QPushButton:focus {border-color:#A34837;}
            QPushButton:hover {background:rgba(255,255,255,185);}
            QPushButton:pressed {background:#F1E4D7;}
            QPushButton:focus {border:1px solid #AB5428;}
        """)
        menu = self._menu = GlassMenu(self._add)
        self._add.clicked.connect(self._show_add_menu)
        self._attachment_action = menu.addAction(
            make_icon("image", COLORS["ink"], 17), "", self._pick_attachment
        )
        menu.addSeparator()
        self._prompts = {}
        for key, icon in (
            ("p_chat", "chat"),
            ("p_next", "arrow_right"),
            ("p_plan", "calendar"),
            ("p_split", "steps"),
        ):
            action = menu.addAction(make_icon(icon, COLORS["ink"], 16), "")
            action.triggered.connect(lambda _=False, k=key: self.prefill_text(_t(f"{k}_text", self._lang)))
            self._prompts[key] = action
        menu.addSeparator()
        self._signal_btns: dict[str, tuple[QAction, str]] = {}
        for signal, key, icon in (
            ("running_late", "q_late", "clock"),
            ("low_energy", "q_low", "battery"),
            ("urgent_dropin", "q_urgent", "bolt"),
            ("finished_early", "q_early", "check"),
            ("push_tomorrow", "q_tomorrow", "moon"),
        ):
            action = _QuickSignalAction(make_icon(icon, COLORS["ink"], 16), "", menu)
            menu.addAction(action)
            action.triggered.connect(lambda _=False, s=signal: self._on_signal(s))
            self._signal_btns[signal] = (action, key)
        self._cancel = make_icon_button("close", size=18, color="#944824")
        self._cancel.setFixedSize(40, 40)
        self._cancel.clicked.connect(self.cancel_voice)
        self._rec_time = QLabel()
        self._rec_time.setStyleSheet(
            f"color:{COLORS['brand_text']};font-family:{MONO_STACK};font-weight:600;background:transparent;font-size:13px;"
        )
        self._rec_time.setMinimumWidth(40)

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
        self._attach_meta = ElidedLabel("", "Subtle")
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
        composer = self._field = MessageField(self)
        self._embedded = False
        QGridLayout(composer)
        self._mic_btn = DictationButton(composer)
        self._mic_btn.clicked.connect(self._on_mic)
        self._edit = _ComposerEdit(self)
        self._field.setFocusProxy(self._edit)
        self._edit.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._edit.submit.connect(self._on_send)
        self._edit.image_received.connect(self._set_attachment)
        self._edit.voice_file.connect(self.voice_file)
        self._edit.textChanged.connect(self._sync_send)
        self._send_btn = QPushButton(self)
        self._send_btn.setObjectName("SendButton")
        self._send_btn.setFixedSize(36, 36)
        self._send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._send_btn.setIcon(make_icon("send", "#FFFFFF", 18))
        self._send_btn.setIconSize(QSize(18, 18))
        self._send_btn.setStyleSheet("""
            QPushButton#SendButton {background:#A34837; border:1px solid transparent; border-radius:9px;}
            QPushButton#SendButton:hover {background:#8F3E30;}
            QPushButton#SendButton:focus {border-color:#54231B;}
            QPushButton#SendButton:disabled {background:#E7DBD0;}
        """)
        self._send_btn.clicked.connect(self._on_send)
        self.set_embedded(False)
        root.addWidget(composer)

        self.setAcceptDrops(True)
        self.set_language(self._lang)

    # -------------------------------------------------------------- public
    def set_language(self, lang: str) -> None:
        lang = self._lang = normalize_lang(lang)
        for key, action in self._prompts.items():
            action.setText(_t(key, lang))
            action.setToolTip(_t(f"{key}_text", lang))
        self._rec_time.setAccessibleName(pick(lang, "录音时长", "Recording duration"))
        self._edit.setAccessibleName(_t("ph", lang))
        self._edit.setToolTip(_t("ph_tip", lang))
        for btn, key in self._signal_btns.values():
            btn.setText(_t(key, lang))
        self._add.setToolTip(pick(lang, "添加附件和快捷操作", "Attachments and quick actions"))
        self._attachment_action.setText(_t("photo", lang))
        self._send_btn.setToolTip(_t("send", lang))
        self._attach_remove.setToolTip(_t("remove", lang))
        self._cancel.setToolTip(pick(lang, "取消录音  Esc", "Discard recording  Esc"))
        for button in (self._add, self._send_btn, self._attach_remove, self._cancel):
            button.setAccessibleName(button.toolTip())
        self._refresh_state()

    def _show_add_menu(self):
        for action in self._prompts.values():
            action.setEnabled(not self.text().strip() and not self._attachment)
        point = self._add.mapToGlobal(self._add.rect().topLeft())
        point.setY(point.y() - self._menu.sizeHint().height() - 8)
        if point.y() < self.screen().availableGeometry().top() + 6:
            point = self._add.mapToGlobal(self._add.rect().bottomLeft())
            point.setY(point.y() + 6)
        self._menu.popup(point)

    def set_stage(self, stage, status=""):
        previous = self._voice_stage
        self._voice_stage = stage
        self._recording = stage not in ("idle", "review")
        self._status_text = status
        if stage != "conversation":
            self._waiting_turns = 0
        if stage in ("recording", "conversation") and previous != stage:
            self._elapsed.start()
            self._elapsed_timer.start()
            self._update_elapsed()
        elif stage not in ("recording", "conversation"):
            self._elapsed_timer.stop()
        self._refresh_state()
        self.voice_state_changed.emit(stage)

    def set_waiting_turns(self, count: int):
        if self._voice_stage == "conversation" and self._waiting_turns != count:
            self._waiting_turns = count
            self._refresh_state()

    def _update_elapsed(self):
        seconds = max(0, self._elapsed.elapsed() // 1000)
        self._rec_time.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")

    def accept_transcript(self, text):
        # A dictation is one undoable edit. It must not replace a typed
        # draft, a pending attachment, or text entered while decoding.
        text = text.strip()
        if not text:
            self.set_stage("idle")
            return
        cursor = self._edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText((" " if self.text() and not self.text()[-1].isspace() else "") + text)
        self._edit.setTextCursor(cursor)
        self._has_dictation = True
        self.set_stage("review")
        self._edit.setFocus()

    def set_recording(self, recording, status_text=""):
        self.set_stage("recording" if recording else "idle", status_text)

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self._refresh_state()

    def prefill_text(self, text: str) -> None:
        self._has_dictation = False
        if self._voice_stage == "review":
            self.set_stage("idle")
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
    def set_embedded(self, embedded: bool):
        """A separate line for controls keeps the whole narrow column available for typing."""
        self._embedded = embedded
        grid = self._field.layout()
        for _ in range(grid.count()):
            grid.takeAt(0)
        for i in range(6):
            grid.setColumnStretch(i, 0)
        if embedded:
            grid.setContentsMargins(8, 5, 8, 7)
            grid.setHorizontalSpacing(2)
            grid.setVerticalSpacing(1)
            grid.addWidget(self._edit, 0, 0, 1, 5)
            grid.addWidget(self._add, 1, 0)
            grid.addWidget(self._cancel, 1, 0)
            grid.setColumnStretch(1, 1)
            grid.addWidget(self._rec_time, 1, 2)
            grid.addWidget(self._mic_btn, 1, 3)
            grid.addWidget(self._send_btn, 1, 4)
        else:
            grid.setContentsMargins(10, 8, 10, 8)
            grid.setSpacing(4)
            grid.setColumnStretch(2, 1)
            for i, widget in enumerate(
                (self._add, self._cancel, self._edit, self._rec_time, self._mic_btn, self._send_btn)
            ):
                grid.addWidget(widget, 0, i)
        self._refresh_state()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rec_time.setVisible(
            self._voice_stage == "conversation"
            or (self._voice_stage == "recording" and (self.width() > 223 or not self._embedded))
        )

    def _refresh_state(self) -> None:
        lang = self._lang
        active = self._recording
        live = self._voice_stage == "recording"
        talking = self._voice_stage == "conversation"
        self._field.set_active(active)
        self._mic_btn.set_stage(self._voice_stage, lang)
        color = COLORS["brand_text"] if active else COLORS["subtle"]
        if self._edit.property("hintColor") != color:
            self._edit.setProperty("hintColor", color)
            self._edit.setStyleSheet("QPlainTextEdit#Composer {placeholder-text-color:" + color + ";}")
        self._mic_btn.setEnabled(active or not self._busy)
        self._add.setEnabled(not self._busy and not active)
        for action, _ in self._signal_btns.values():
            action.setEnabled(self._add.isEnabled())
        self._add.setVisible(not live and not talking)
        self._cancel.setVisible(live)
        self._rec_time.setVisible(talking or (live and (self.width() > 223 or not self._embedded)))
        if talking:
            count = self._waiting_turns
            if count:
                placeholder = pick(lang, f"正在听 · {count} 句待发送", f"Listening · {count} queued")
            else:
                placeholder = pick(lang, "正在听，停顿后自动发送", "Listening · Auto-send")
        elif live:
            placeholder = pick(lang, "正在听写…", "Dictating…")
        elif active:
            placeholder = self._status_text or pick(lang, "正在转写…", "Transcribing…")
        elif self._attachment:
            placeholder = _t("ph_image", lang)
        else:
            placeholder = (
                pick(lang, "给助手发消息…", "Message your assistant…") if self._embedded else _t("ph", lang)
            )
        self._edit.setPlaceholderText(placeholder)
        self._edit.setAccessibleDescription(placeholder)
        self._sync_send()

    def _sync_send(self) -> None:
        has_content = bool(self._edit.toPlainText().strip()) or self._attachment is not None
        if has_content and self._voice_stage == "conversation":
            self.cancel_voice.emit()
        if not self.text().strip() and self._has_dictation:
            self._has_dictation = False
            if self._voice_stage == "review":
                self.set_stage("idle")
        self._mic_btn.set_primary(not has_content)
        self._send_btn.setVisible(has_content and not self._recording)
        self._send_btn.setEnabled(has_content and not self._busy and not self._recording)

    def _on_send(self) -> None:
        if self._busy or self._recording:
            return
        text = self._edit.toPlainText().strip()
        if self._attachment is not None:
            name, raw = self._attachment
            self._edit.clear()
            self.clear_attachment()
            self.image_attached.emit(name, raw, text)
            return
        if text:
            voice = self._has_dictation
            self._edit.clear()
            if voice:
                self.send_voice.emit(text)
            else:
                self.send_text.emit(text)

    def _on_mic(self) -> None:
        if self._busy and not self._recording:
            return
        self.voice_record_toggled.emit(not self._recording)

    def _on_signal(self, signal: str) -> None:
        if signal == "urgent_dropin":
            dlg = UrgentDropInDialog(self._lang, self.window())
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.quick_signal_clicked.emit(signal, dlg.get_payload())
            return
        payload = {"minutes_delta": 45} if signal == "running_late" else {}
        self.quick_signal_clicked.emit(signal, payload)

    def _pick_attachment(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, _t("pick_title", self._lang), "", _t("pick_filter", self._lang)
        )
        if not path:
            return
        if path.lower().endswith(".wav"):
            self.voice_file.emit(path)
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
            thumb = pm.scaled(
                QSize(40, 40) * dpr,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            thumb = thumb.copy(
                int((thumb.width() - 40 * dpr) / 2),
                int((thumb.height() - 40 * dpr) / 2),
                int(40 * dpr),
                int(40 * dpr),
            )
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
        self._attach_meta.set_full_text(size_txt + dims)
        self._attach_row.show()
        self._refresh_state()
        self._edit.setFocus()

    # drag & drop onto the whole bar
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        md = event.mimeData()
        if md.hasImage() or _ComposerEdit._image_urls(md) or _ComposerEdit._voice_path(md):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        md = event.mimeData()
        if md.hasImage() or _ComposerEdit._image_urls(md) or _ComposerEdit._voice_path(md):
            self._edit.insertFromMimeData(md)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


# ---------------------------------------------------------------------------
# Chat page
# ---------------------------------------------------------------------------
class _MessageScrollArea(OverlayScrollArea):
    """Keep the newest proposal in view while resizing at the end of a thread."""

    def __init__(self, parent):
        super().__init__(parent)
        bar = self.verticalScrollBar()
        self._last_maximum = bar.maximum()
        bar.rangeChanged.connect(self._range_changed)

    def _range_changed(self, minimum, maximum):
        # Wrapping text and laying out proposal rows may finish several
        # layout passes after resize. Follow each pass only at the tail.
        bar = self.verticalScrollBar()
        at_end = bar.value() >= self._last_maximum - 3
        self._last_maximum = maximum
        if at_end:
            bar.setValue(maximum)


class AIChatPage(QWidget):
    send_voice = Signal(str)
    cancel_voice = Signal()
    plan_visibility_changed = Signal()
    retry_requested = Signal(str)
    calendar_requested = Signal(str)
    send_text = Signal(str)
    voice_record_toggled = Signal(bool)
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
        self._embedded = False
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

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 56, 0, 0)
        outer.setSpacing(0)
        self._pane = QWidget(self)
        self._pane.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        outer.addWidget(self._pane, 1)
        self._plan_preference: bool | None = None
        self._aside = QVBoxLayout()
        outer.addLayout(self._aside)

        page = self._page_layout = QVBoxLayout(self._pane)
        page.setContentsMargins(2, 0, 2, 0)
        page.setSpacing(10)
        root = self._conversation = QVBoxLayout()
        root.setContentsMargins(22, 0, 22, 0)
        root.setSpacing(0)
        page.addLayout(root, 1)

        self.toolbar = QWidget(self)
        header = QHBoxLayout(self.toolbar)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        header.addStretch()
        self._agent_btn = make_button(
            "", "GhostButton", icon="chevron_down", icon_color=COLORS["muted"], icon_size=15
        )
        self._agent_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._agent_btn.setStyleSheet("""
            QPushButton {border:1px solid transparent; background:transparent;
                         border-radius:7px; padding:0 6px; font-size:13px; font-weight:600;}
            QPushButton:hover {background:#F2F0ED;}
            QPushButton:pressed {background:#E9E6E2;}
            QPushButton:focus {border-color:#A34837;}
        """)
        self._agent_btn.setFixedHeight(32)
        self._agent_btn.clicked.connect(self.open_agents_requested)
        self._model_combo = ModelPicker(self)
        self._model_combo.setEditable(True)
        self._model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._model_combo.setFixedWidth(260)
        self._model_combo.setFixedHeight(32)
        self._model_combo.setStyleSheet("""
            QComboBox {background:#F3F1EE; border:1px solid transparent; border-radius:7px; padding:3px 24px 3px 8px; font-size:12px;}
            QComboBox:focus {border-color:#A34837;}
        """)
        self._model_combo.activated.connect(self._on_model_picked)
        if self._model_combo.lineEdit() is not None:
            self._model_combo.lineEdit().returnPressed.connect(self._on_model_picked)
        self._model_combo.hide()
        self._strict_badge = make_badge("", "brand")
        self._strict_badge.setParent(self.toolbar)
        self._strict_badge.hide()
        self._clear_btn = make_icon_button("broom", size=18)
        self._clear_btn.setFixedSize(32, 32)
        self._clear_btn.clicked.connect(self.clear_chat_requested)
        header.addWidget(self._agent_btn)
        header.addWidget(self._model_combo)
        header.addStretch()
        header.addWidget(self._clear_btn)

        self._scroll = _MessageScrollArea(self)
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

        page.addStretch(1)
        self._intro = make_label("", "H1", parent=self._pane)
        self._intro.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._intro.setStyleSheet("font-size:26px;font-weight:600;color:#2B2927;padding-bottom:16px;")
        page.addWidget(self._intro)

        self._empty_hint = make_label("", "Muted", wrap=True, parent=content)
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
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
        self.input_bar.send_voice.connect(self.send_voice)
        self.input_bar.cancel_voice.connect(self.cancel_voice)
        self.input_bar.voice_state_changed.connect(self._sync_voice)
        self.input_bar.voice_record_toggled.connect(self.voice_record_toggled)
        self.input_bar.image_attached.connect(self.image_attached)
        self.input_bar.quick_signal_clicked.connect(self.quick_signal_clicked)
        page.addWidget(self.input_bar)
        page.addStretch(1)
        self.plan = TodayPanel(self)
        self._aside.addWidget(self.plan)
        self.plan.set_language(self._lang)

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

    def undo_target(self) -> str | None:
        return self._undo_target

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
            if len(new) > len(old):
                self._detach_tail()
                for m in new[len(old) :]:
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
        self._sync_home()
        if len(new) > len(old):
            self.scroll_to_bottom()

    def set_pet(self, pet: dict) -> None:
        self._pet = dict(pet or {})
        self._update_whisper()

    def set_active_agent(self, agent: dict | None) -> None:
        self._agent = dict(agent) if agent else None
        self._update_agent()
        self._update_whisper()

    def set_model_catalog(
        self, catalog: dict[str, list[str]], endpoints: dict[str, str] | None = None
    ) -> None:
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
        bar = self._scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_margins()

    def set_embedded(self, embedded: bool):
        self._embedded = embedded
        self.setObjectName("ChatPane" if embedded else "Canvas")
        self.setStyleSheet(
            f"QWidget#ChatPane {{background:{COLORS['conversation']};border-left:1px solid {COLORS['hairline']};}}"
            if embedded
            else ""
        )
        self.layout().setContentsMargins(0, 104 if embedded else 56, 0, 0)
        self._conversation.setContentsMargins(*((10, 0, 4, 0) if embedded else (24, 0, 24, 0)))
        self._list.setContentsMargins(*((4, 8, 10, 12) if embedded else (2, 8, 10, 12)))
        self.input_bar.set_embedded(embedded)
        for bubble in self._bubbles:
            bubble.set_compact(embedded)
        self.input_bar.layout().setContentsMargins(*((10, 4, 10, 12) if embedded else (24, 0, 24, 24)))
        self._update_margins()

    def plan_visible(self):
        return not self.plan.isHidden()

    def toggle_plan(self):
        self._plan_preference = not self.plan_visible()
        self._update_margins()

    def _update_margins(self):
        show = self.width() >= 1080 if self._plan_preference is None else self._plan_preference
        show = show and not self._embedded
        changed = self.plan_visible() != show
        self.plan.setFixedWidth(256 if self.width() < 1060 else 293)
        self.plan.setVisible(show)
        self._aside.setContentsMargins(0, 2, 14 if show else 0, 14)
        self._sync_home()
        if changed:
            self.plan_visibility_changed.emit()

    def align_toolbar(self):
        # Center the assistant picker over the conversation. At narrow
        # widths the flexible gaps disappear before any controls clip.
        if self._embedded:
            self.toolbar.setGeometry(10, 64, max(0, self.width() - 22), 32)
        actions = 0 if self._clear_btn.isHidden() else self._clear_btn.width() + 8
        budget = self.toolbar.width() - actions
        custom = self._agent and self._agent.get("id") not in ("agent_builtin", "agent_noisy")
        paired = bool(custom and (not self._embedded or budget >= 212))
        self._model_combo.setVisible(paired)
        name_limit = max(92, min(225, (budget - 8) // 2)) if paired else min(225, max(92, budget))
        self._agent_btn.setMaximumWidth(name_limit)
        self._update_agent_name()
        group = min(self._agent_btn.sizeHint().width(), name_limit)
        if paired:
            self._model_combo.setFixedWidth(max(96, min(235, budget - group - 8)))
            group += self._model_combo.width() + 8
        if self._embedded:
            self.toolbar.layout().setStretch(0, 0)
            self.toolbar.layout().setStretch(3, 1)
            return
        free = budget - group
        available = self.width() - (self.plan.width() + 14 if self.plan_visible() else 0)
        center = available // 2 - self.toolbar.x()
        left = max(1, min(free - 1, center - group // 2))
        self.toolbar.layout().setStretch(0, left)
        self.toolbar.layout().setStretch(3, max(1, free - left))

    def focus_composer(self):
        self.input_bar._edit.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _sync_voice(self, stage):
        for control in (self._agent_btn, self._model_combo, self._clear_btn):
            control.setEnabled(not self.input_bar._recording and not self._busy)

    def set_level(self, value):
        self.input_bar._mic_btn.push_level(value)

    def _sync_home(self):
        # The database seeds a single greeting on first use. Retain it in
        # history and show it with the first exchange.
        home = not self._messages or (
            len(self._messages) == 1
            and self._messages[0].get("role") == "assistant"
            and not self._messages[0].get("proposal")
            and (self._messages[0].get("content") or "").startswith(
                ("你好，我是 Mote。把挂心", "欢迎回来！实验报告快到期了。")
            )
        )
        home = home and not self._embedded
        self._scroll.setVisible(not home)
        self._empty_hint.setVisible(self._embedded and not self._messages and self._typing.isHidden())
        self._intro.setVisible(home)
        # Empty conversations center the same field used below the transcript.
        self._page_layout.setStretch(1, 9 if home else 0)
        self._page_layout.setStretch(4, 11 if home else 0)
        available = self.width() - (self.plan.width() + 14 if self.plan_visible() else 0)
        side = max(2, (available - (706 if home else 908)) // 2)
        self._page_layout.setContentsMargins(side, 0, side, 0)
        self._clear_btn.setVisible(not home and bool(self._messages))
        self.align_toolbar()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.scroll_to_bottom()

    def set_language(self, lang: str) -> None:
        self._lang = normalize_lang(lang)
        self.input_bar.set_language(self._lang)
        self.plan.set_language(self._lang)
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
        self.plan.set_busy(self._busy)
        self._sync_voice(self.input_bar._voice_stage)

    def set_replying(self, replying: bool) -> None:
        self._typing.setVisible(replying)
        self._empty_hint.setVisible(self._embedded and not self._messages and not replying)
        if replying:
            self.scroll_to_bottom()

    def prefill_text(self, text: str) -> None:
        self.input_bar.prefill_text(text)

    # ----------------------------------------------------------- private
    @staticmethod
    def _signature(m: dict) -> tuple:
        prop = m.get("proposal") or {}
        return (
            m.get("id"),
            m.get("content"),
            m.get("reply_status"),
            m.get("reply_error"),
            m.get("agent_name"),
            m.get("model_name"),
            prop.get("status"),
            prop.get("stale"),
            prop.get("replaced_by"),
        )

    def _make_bubble(self, m: dict) -> ChatBubbleWidget:
        b = ChatBubbleWidget(m, self._lang, compact=self._embedded)
        b.retry_requested.connect(self.retry_requested)
        b.calendar_requested.connect(self.calendar_requested)
        b.proposal_apply_clicked.connect(self.proposal_apply_clicked)
        b.proposal_undo_clicked.connect(self.proposal_undo_clicked)
        b.proposal_refresh_clicked.connect(self.proposal_refresh_clicked)
        b.proposal_dismiss_clicked.connect(self.proposal_dismiss_clicked)
        b.proposal_replan_clicked.connect(self.proposal_replan_clicked)
        b.reveal_requested.connect(
            lambda widget: QTimer.singleShot(
                50, widget, lambda: self._scroll.ensureWidgetVisible(widget, 0, 10)
            )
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
        if self._messages:
            self._list.addStretch(1)

    def _rebuild(self) -> None:
        self._list.removeWidget(self._typing)
        self._list.removeWidget(self._empty_hint)
        clear_layout(self._list)
        self._list.addWidget(self._empty_hint)
        self._bubbles = []
        for m in self._messages:
            self._list.addWidget(self._make_bubble(m))
        self._attach_tail()
        self._sync_home()

    def _retranslate(self) -> None:
        lang = self._lang
        self._sync_voice(self.input_bar._voice_stage)
        self._sync_home()
        self._intro.setText(_t("empty_title", lang))
        self._empty_hint.setText(_t("empty_title", lang))
        self._clear_btn.setToolTip(_t("clear", lang))
        self._typing_label.setText(_t("thinking", lang))
        self._model_combo.setToolTip(_t("model_tip", lang))
        self._clear_btn.setAccessibleName(self._clear_btn.toolTip())
        self._model_combo.lineEdit().setPlaceholderText("Model ID" if lang == "en" else "选择或输入模型 ID")
        self._update_agent()
        self._update_whisper()

    def _update_whisper(self) -> None:
        name = self._persona_en if self._lang == "en" else self._persona_zh
        whisper = self._pet.get("whisper_en" if self._lang == "en" else "whisper")
        self._intro.setToolTip(f"{name} · {whisper}" if self._ui_mode == "companion" and whisper else "")

    def _on_model_picked(self, *_args) -> None:
        if not self._agent or not self._model_combo.isEnabled():
            return
        aid = str(self._agent.get("id") or "")
        model = self._model_combo.model_id()
        if aid and model and model != str(self._agent.get("model_name") or "").strip():
            self.model_changed.emit(aid, model)

    def _update_agent_name(self):
        agent = self._agent or {}
        name = str(agent.get("name") or agent.get("id") or _t("agent_none", self._lang))
        space = min(225, self._agent_btn.maximumWidth()) - 36
        self._agent_btn.setText(
            self._agent_btn.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, space)
        )
        self._agent_btn.setAccessibleName(name + " · " + _t("agents", self._lang))

    def _update_agent(self) -> None:
        lang, agent = self._lang, self._agent
        self._update_agent_name()
        if not agent:
            self._agent_btn.setToolTip(_t("agents", lang))
            self._model_combo.hide()
            self.align_toolbar()
            return
        name = str(agent.get("name") or agent.get("id") or "Agent")
        tip = f"{name}\n{agent.get('provider', '')} · {agent.get('model_name') or ''}"
        self._agent_btn.setToolTip(tip.strip() + "\n" + _t("agents", lang))

        is_custom = agent.get("id") not in ("agent_builtin", "agent_noisy")
        if is_custom:
            brand_aid, _, _ = detect_agent_persona(agent, fallback_avatar_id=None)
            cur_model = str(agent.get("model_name") or "").strip()
            choices = (
                list(self._model_catalog.get(brand_aid or "", []))
                if agent.get("provider") == "local_cli"
                else []
            )
            self._model_combo.set_models(choices, cur_model, self._model_endpoints if choices else {})
            self._model_combo.show()
            if not self._model_combo.hasFocus():
                self._model_combo.lineEdit().setCursorPosition(0)
        else:
            self._model_combo.hide()
        self.align_toolbar()


__all__ = ["ProposalDiffCard", "ChatBubbleWidget", "MultimodalInputBar", "AIChatPage", "RoundedImage"]
