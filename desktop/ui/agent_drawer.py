"""Agent Hub: connected agents + parity benchmark, custom agent registration, MACP v1.0 protocol spec."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .animations import ClickSparkleOverlay, install_motion
from .pet_widget import DEFAULT_MODEL_CATALOG, MoteOrbAvatar, detect_agent_persona
from .theme import (
    COLORS,
    BusyIndicator,
    ElidedLabel,
    FlowLayout,
    ToggleSwitch,
    clear_layout,
    ensure_styled,
    format_datetime,
    icon_pixmap,
    make_badge,
    make_button,
    make_icon,
    make_icon_button,
    make_label,
    normalize_lang,
    set_prop,
    style_pill,
)

_T: dict[str, tuple[str, str]] = {
    "window": ("Agent 中心", "Agent Hub"),
    "title": ("Agent 中心", "Agent Hub"),
    "subtitle": ("接入任意 AI，统一经过 MACP 约束，输出一样可靠、可撤销。",
                 "Plug in any AI — MACP constraints make every agent equally reliable and undoable."),
    "tab_agents": ("已连接 Agent 与基准", "Agents && parity benchmark"),
    "tab_connect": ("自动发现与接入", "Auto-Discover && Connect"),
    "tab_spec": ("MACP v1.0 协议", "MACP v1.0 spec"),
    "close": ("关闭", "Close"),
    # agent card
    "prov_builtin_reference": ("内置参考", "Built-in reference"),
    "prov_mock_noisy_agent": ("噪声演示", "Noisy demo"),
    "prov_local_cli": ("本机订阅套餐", "Local Plan"),
    "prov_openai_compatible": ("OpenAI 兼容", "OpenAI-compatible"),
    "prov_anthropic_compatible": ("Anthropic 兼容", "Anthropic-compatible"),
    "prov_webhook_macp": ("Webhook · MACP", "Webhook · MACP"),
    "active": ("当前使用", "Active"),
    "last_score": ("上次 {n} 分", "Last {n}/100"),
    "never": ("未测试", "Not benchmarked"),
    "strict": ("严格 MACP 约束", "Strict MACP constraints"),
    "strict_tip": ("开启后，所有输出都必须通过护栏校验，违规会被修复或拦截。",
                   "When on, every output must pass the guardrails; violations are repaired or blocked."),
    "activate": ("设为当前", "Activate"),
    "in_use": ("使用中", "In use"),
    "bench": ("运行 5 项基准", "Run 5-case benchmark"),
    "delete": ("删除 Agent", "Delete agent"),
    "key_set": ("已保存密钥", "API key saved"),
    "confirm_delete": ("确定删除「{n}」吗？", "Delete “{n}”?"),
    "cancel": ("取消", "Cancel"),
    "agents_empty": ("还没有连接任何 Agent。", "No agents connected yet."),
    "list_caption": ("已连接", "Connected"),
    # benchmark
    "b_title": ("MACP 等效性基准", "MACP parity benchmark"),
    "b_empty": ("选一个 Agent 运行 5 项标准场景，对比原始输出与 MACP 约束后的得分。",
                "Run the 5 standard scenarios on any agent to compare raw output with MACP-constrained output."),
    "b_running": ("正在运行 5 项测试…", "Running 5 test cases…"),
    "b_raw": ("原始输出", "Raw agent"),
    "b_macp": ("MACP 约束后", "MACP-constrained"),
    "b_gain": ("等效性提升", "parity gain"),
    "b_cases": ("测试用例", "Test cases"),
    "b_caught": ("拦截 {n}", "{n} caught"),
    "b_ran": ("运行于 {t}", "Ran {t}"),
    "b_pass": ("通过", "Passed"),
    "b_fail": ("未通过", "Failed"),
    # connect form
    "c_title": ("本机 AI 一键识别与接入", "Auto-Detected Local AI Tools"),
    "c_sub": ("自动识别本机已装的 Claude Code / Codex / ChatGPT / Gemini / DeepSeek，免填地址与密钥，一键接入或直接打开。",
              "Auto-detects local Claude Code, Codex, ChatGPT, Gemini & DeepSeek — connect or jump in 1 click."),
    "auto_connect": ("一键接入", "1-Click Connect"),
    "auto_open": ("打开 / 跳转", "Open App"),
    "auto_manual_show": ("高级：手动填写 API / Webhook ▾", "Advanced: Manual API / Webhook ▾"),
    "auto_manual_hide": ("收起手动填写 ▴", "Hide manual form ▴"),
    "auto_scanning": ("正在扫描本机 AI 工具…", "Scanning local AI tools…"),
    "c_provider": ("接入方式", "Provider"),
    "p_openai_compatible_d": ("任何兼容 /chat/completions 的服务", "Any /chat/completions-compatible service"),
    "p_anthropic_compatible_d": ("兼容 Messages API 的服务", "Messages API-compatible service"),
    "p_webhook_macp_d": ("你自己的服务，直接返回 MACP 动作", "Your own server returning MACP actions"),
    "c_name": ("名称", "Name"),
    "c_name_ph": ("例如：我的 GPT 规划助手", "e.g. My GPT planner"),
    "c_endpoint": ("Endpoint URL", "Endpoint URL"),
    "c_model": ("模型名称", "Model name"),
    "c_model_ph_webhook": ("可选", "Optional"),
    "c_key": ("API Key", "API key"),
    "c_key_ph": ("只保存在本机，不会显示明文", "Stored locally only; never shown in plain text"),
    "c_desc": ("描述", "Description"),
    "c_desc_ph": ("这个 Agent 擅长什么？（可选）", "What is this agent good at? (optional)"),
    "c_strict": ("严格约束模式", "Strict constraints"),
    "c_strict_d": ("推荐开启：违规输出会被修复或拦截，绝不会直接改动你的日程。",
                   "Recommended: violating output is repaired or blocked and never touches your schedule directly."),
    "c_reset": ("清空", "Reset"),
    "c_submit": ("连接 Agent", "Connect agent"),
    "c_err_name": ("请填写名称", "Please enter a name"),
    "c_err_url": ("请填写以 http:// 或 https:// 开头的 Endpoint", "Enter an endpoint starting with http:// or https://"),
    "show_key": ("显示 / 隐藏", "Show / hide"),
    # spec
    "s_title": ("MACP v1.0 · 五层约束", "MACP v1.0 · five constraint layers"),
    "s_sub": ("每个 Agent——无论内置还是外部——在动到你的日程之前，都必须依次通过这五层。",
              "Every agent — built-in or external — must pass these five layers before it can touch your schedule."),
    "s_invariants": ("不变量", "Invariants"),
    "s_ops": ("允许的动作类型", "Allowed action types"),
}

_PROVIDER_TONES = {
    "builtin_reference": ("#1B6654", "#E9F7F3"),
    "mock_noisy_agent": ("#B45F06", "#FEF4E4"),
    "local_cli": ("#16795A", "#E6FBF3"),
    "openai_compatible": ("#2464A3", "#EAF3FC"),
    "anthropic_compatible": ("#5F4BB0", "#F0EDFC"),
    "webhook_macp": ("#4F5D70", "#F1F5F9"),
}
_CUSTOM_PROVIDERS = ("openai_compatible", "anthropic_compatible", "webhook_macp")
_DELETABLE_PROVIDERS = ("local_cli", "openai_compatible", "anthropic_compatible", "webhook_macp")
_PLACEHOLDERS = {
    "openai_compatible": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "anthropic_compatible": ("https://api.anthropic.com", "claude-sonnet-4"),
    "webhook_macp": ("https://your-server.example.com/macp", ""),
}
_DEFAULT_OPS = ["CREATE_TASK", "UPDATE_TASK", "RESCHEDULE_TASK", "SPLIT_TASK", "COMPLETE_TASK",
                "DELETE_TASK", "SET_ENERGY_MODE", "FLAG_CONFLICT"]
_DEFAULT_LAYERS = [
    {
        "icon": "info",
        "title": ("上下文信封", "Context Envelope"),
        "desc": ("每次调用都附带结构化快照：任务、锁定时段、偏好、当前时间与能量模式，Agent 不需要也不能自己猜。",
                 "Every call carries a structured snapshot — tasks, locked slots, preferences, current time and energy mode — so agents never have to guess."),
        "points": ["tasks[]", "locked_slots", "preferences", "now + tz", "energy_mode"],
    },
    {
        "icon": "text",
        "title": ("类型化动作 DSL", "Typed Action DSL"),
        "desc": ("Agent 只能输出 8 种类型化操作，每个字段都有明确类型，不能直接改写数据库。",
                 "Agents may only emit 8 typed operations with strictly typed fields — never raw writes to your data."),
        "points": _DEFAULT_OPS,
    },
    {
        "icon": "shield",
        "title": ("护栏校验与修复循环", "Guardrail Validator & Repair Loop"),
        "desc": ("校验 JSON 结构、锁定时段、截止时间与时间冲突；可修复的自动修复，不可修复的直接拦截或安全回退。",
                 "Validates JSON shape, locked slots, deadlines and overlaps; fixable issues are repaired, the rest are blocked or safely fall back."),
        "points": ["JSON_SCHEMA", "LOCKED_TASK_GUARD", "DEADLINE_GUARD", "OVERLAP_GUARD", "repair ≤ 2"],
    },
    {
        "icon": "calendar",
        "title": ("事务化 Diff + 撤销", "Transactional Diff + Undo"),
        "desc": ("所有改动先以可审阅的 diff 方案呈现，确认后原子化应用，并可一键撤销。",
                 "Changes arrive as a reviewable diff, apply atomically once you confirm, and can be undone in one tap."),
        "points": ["pending → applied", "atomic apply", "one-tap undo"],
    },
    {
        "icon": "sparkle",
        "title": ("等效性基准", "Parity Benchmark"),
        "desc": ("5 项标准场景对比原始输出与约束后得分，量化每个 Agent 被 MACP 拉齐后的可靠性。",
                 "Five standard scenarios compare raw vs constrained scores, quantifying how MACP brings every agent to parity."),
        "points": ["C1–C5", "raw vs MACP", "+Δ parity"],
    },
]


def _t(key: str, lang: str, **kw) -> str:
    zh, en = _T[key]
    text = en if lang == "en" else zh
    return text.format(**kw) if kw else text


def _provider_label(provider: str, lang: str) -> str:
    key = f"prov_{provider}"
    return _t(key, lang) if key in _T else provider


class _ScoreBar(QWidget):
    """Animated rounded score bar (0–100)."""

    def __init__(self, start: str, end: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(12)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._start, self._end = QColor(start), QColor(end)
        self._value = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(800)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_value)

    def _on_value(self, v) -> None:
        self._value = float(v)
        self.update()

    def set_value(self, value: float, animate: bool = True) -> None:
        value = max(0.0, min(100.0, float(value or 0)))
        self._anim.stop()
        if animate:
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(value)
            self._anim.start()
        else:
            self._value = value
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        r = QRectF(self.rect())
        h = r.height()
        p.setBrush(QColor(COLORS["soft"]))
        p.drawRoundedRect(r, h / 2, h / 2)
        w = r.width() * self._value / 100.0
        if w > 0.5:
            g = QLinearGradient(0, 0, r.width(), 0)
            g.setColorAt(0.0, self._start)
            g.setColorAt(1.0, self._end)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(0, 0, max(w, h), h), h / 2, h / 2)


class _AgentCard(QFrame):
    activate = Signal(str)
    strict_toggled = Signal(str, bool)
    model_changed = Signal(str, str)
    bench = Signal(str)
    check = Signal(str)
    update_key = Signal(str, str)
    delete = Signal(str)

    def __init__(self, agent: dict, lang: str, model_choices: list[str] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._agent = dict(agent)
        aid = str(agent.get("id") or "")
        active = bool(agent.get("is_active"))
        provider = str(agent.get("provider") or "")
        if active:
            self.setStyleSheet(f"QFrame#Card {{ border: 1.5px solid {COLORS['brand']}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(7)

        top = QHBoxLayout()
        top.setSpacing(6)
        prov = QLabel(_provider_label(provider, lang))
        fg, bg = _PROVIDER_TONES.get(provider, ("#4F5D70", "#F1F5F9"))
        style_pill(prov, fg, bg)
        top.addWidget(prov)
        if active:
            top.addWidget(make_badge(_t("active", lang), "solid"))
        top.addStretch(1)
        score = agent.get("last_benchmark_score")
        top.addWidget(make_badge(_t("last_score", lang, n=int(score)) if score is not None else _t("never", lang),
                                 "brand" if (score or 0) >= 90 else ("warning" if score is not None else "neutral")))
        lay.addLayout(top)

        lay.addWidget(make_label(str(agent.get("name") or aid), "H2", wrap=True))
        meta = QHBoxLayout()
        meta.setSpacing(8)
        self.model_combo: QComboBox | None = None
        if provider in _DELETABLE_PROVIDERS:
            cur_m = str(agent.get("model_name") or "").strip()
            combo = QComboBox(self)
            combo.setEditable(True)
            combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            combo.setMinimumWidth(165)
            combo.setMaximumWidth(220)
            choices = list(model_choices or [])
            if cur_m and cur_m not in choices:
                choices.insert(0, cur_m)
            for m in choices:
                combo.addItem(m)
            if cur_m:
                combo.setCurrentText(cur_m)
            combo.setToolTip("选择或输入模型 ID，回车生效" if lang != "en" else "Pick or type model ID (Enter to apply)")

            def _emit_model(*_a, _aid=aid, _cb=combo) -> None:
                val = _cb.currentText().strip()
                if val and val != str(self._agent.get("model_name") or "").strip():
                    self._agent["model_name"] = val
                    self.model_changed.emit(_aid, val)

            combo.activated.connect(_emit_model)
            if combo.lineEdit() is not None:
                combo.lineEdit().returnPressed.connect(_emit_model)
            self.model_combo = combo
            meta.addWidget(combo)
        else:
            meta.addWidget(make_label(str(agent.get("model_name") or "—"), "Mono"))
        if agent.get("endpoint_url"):
            meta.addWidget(ElidedLabel(str(agent["endpoint_url"]), "Subtle"), 1)
        else:
            meta.addStretch(1)
        if agent.get("has_api_key"):
            key = QLabel()
            key.setPixmap(icon_pixmap("lock", COLORS["subtle"], 12))
            key.setToolTip(_t("key_set", lang))
            meta.addWidget(key)
        lay.addLayout(meta)
        desc = str(agent.get("description") or "").strip()
        if desc:
            lay.addWidget(make_label(desc, "Muted", wrap=True))

        srow = QHBoxLayout()
        srow.setSpacing(8)
        self.toggle = ToggleSwitch(bool(agent.get("strict_constraints", True)), self)
        self.toggle.setToolTip(_t("strict_tip", lang))
        self.toggle.toggled.connect(lambda on: self.strict_toggled.emit(aid, bool(on)))
        sic = QLabel()
        sic.setPixmap(icon_pixmap("shield", COLORS["brand"], 14))
        slabel = make_label(_t("strict", lang), "Body")
        slabel.setToolTip(_t("strict_tip", lang))
        srow.addWidget(sic)
        srow.addWidget(slabel)
        srow.addStretch(1)
        srow.addWidget(self.toggle)
        lay.addLayout(srow)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.activate_btn = make_button(_t("in_use" if active else "activate", lang), "SecondaryButton",
                                        icon="check" if active else None, icon_color=COLORS["brand"], icon_size=14)
        self.activate_btn.setEnabled(not active)
        self.activate_btn.clicked.connect(lambda: self.activate.emit(aid))
        install_motion(self.activate_btn, rest_y=1.5, hover_y=4.0, press_y=0.0)
        self.bench_btn = make_button(_t("bench", lang), "SecondaryButton", icon="play", icon_color=COLORS["brand"], icon_size=14)
        self.bench_btn.clicked.connect(lambda: self.bench.emit(aid))
        install_motion(self.bench_btn, rest_y=1.5, hover_y=4.0, press_y=0.0)
        actions.addWidget(self.activate_btn)
        actions.addWidget(self.bench_btn)
        actions.addStretch(1)
        if provider in _DELETABLE_PROVIDERS:
            self.check_btn = make_button("Test connection" if lang == "en" else "测试连接", "SecondaryButton")
            self.check_btn.clicked.connect(lambda: self.check.emit(aid))
            actions.addWidget(self.check_btn)
            check = agent.get("last_check")
            if check:
                labels = {
                    "ok": ("已收到回复", "Reply received"),
                    "auth": ("身份验证失败，请检查登录、密钥或权限", "Check login, API key or permissions"),
                    "model": ("模型不可用，请在上方更换模型", "Model unavailable. Change the model above"),
                    "unavailable": ("找不到可用的本地 CLI，请重新检测", "Local CLI unavailable. Run discovery again"),
                    "failed": ("测试失败，请检查接口地址、网络和响应格式", "Check the endpoint, network and response format"),
                }
                stamp = format_datetime(check["checked_at"], lang)
                zh, en = labels[check["status"]]
                lay.addWidget(make_label(f"{stamp} · {en if lang == 'en' else zh}", "Body", wrap=True))
                if check["status"] == "auth" and provider != "local_cli":
                    key_btn = make_button("Update API key" if lang == "en" else "更新密钥", "SecondaryButton")
                    def change_key():
                        key, ok = QInputDialog.getText(self, str(agent["name"]), "API Key", QLineEdit.EchoMode.Password)
                        if ok and key.strip():
                            self.update_key.emit(aid, key.strip())
                    key_btn.clicked.connect(change_key)
                    actions.addWidget(key_btn)
            self.delete_btn = make_icon_button("trash", _t("delete", lang), size=16)
            self.delete_btn.setProperty("tone", "danger")
            self.delete_btn.clicked.connect(lambda: self.delete.emit(aid))
            actions.addWidget(self.delete_btn)
        lay.addLayout(actions)

    def set_busy(self, busy: bool) -> None:
        self.bench_btn.setEnabled(not busy)
        if hasattr(self, "check_btn"):
            self.check_btn.setEnabled(not busy)
        self.activate_btn.setEnabled(not busy and not self._agent.get("is_active"))


class AgentHubDialog(QDialog):
    agent_check_requested = Signal(str)
    agent_key_changed = Signal(str, str)
    agent_activate_requested = Signal(str)
    agent_toggle_strict_requested = Signal(str, bool)
    agent_model_changed = Signal(str, str)
    agent_benchmark_requested = Signal(str)
    agent_create_requested = Signal(dict)
    agent_delete_requested = Signal(str)
    agent_quick_connect_requested = Signal(str)
    agent_launch_requested = Signal(str)

    def __init__(self, lang: str = "zh", parent: QWidget | None = None):
        super().__init__(parent)
        ensure_styled(self)
        self._lang = normalize_lang(lang)
        self._agents: list[dict] = []
        self._discovered: list[dict] = []
        self._model_catalog: dict[str, list[str]] = {k: list(v) for k, v in DEFAULT_MODEL_CATALOG.items()}
        self._cards: list[_AgentCard] = []
        self._result: dict | None = None
        self._spec: dict = {}
        self._busy = False
        self._bench_pending = False
        self._provider = "openai_compatible"
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setMinimumSize(900, 620)
        self.resize(980, 700)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(12)
        ic = QLabel(self)
        ic.setFixedSize(42, 42)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setPixmap(icon_pixmap("nodes", COLORS["brand"], 22))
        ic.setStyleSheet(f"background: {COLORS['brand_soft']}; border-radius: 13px;")
        head.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        trow = QHBoxLayout()
        trow.setSpacing(8)
        self._title = make_label("", "H1")
        self._proto_badge = make_badge("MACP/1.0", "dark")
        trow.addWidget(self._title)
        trow.addWidget(self._proto_badge)
        trow.addStretch(1)
        titles.addLayout(trow)
        self._subtitle = make_label("", "Muted", wrap=True)
        titles.addWidget(self._subtitle)
        head.addLayout(titles, 1)
        self._close_btn = make_icon_button("close", size=16)
        self._close_btn.clicked.connect(self.accept)
        head.addWidget(self._close_btn, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        self._busy_bar = BusyIndicator(self)
        root.addWidget(self._busy_bar)

        self._tabs = QTabWidget(self)
        self._tabs.setDocumentMode(True)
        self._tabs.addTab(self._build_agents_tab(), "")
        self._tabs.addTab(self._build_connect_tab(), "")
        self._tabs.addTab(self._build_spec_tab(), "")
        root.addWidget(self._tabs, 1)

        self.set_language(self._lang)
        self._sparkle_overlay = ClickSparkleOverlay(self)

    # ============================================================== builders
    def _build_agents_tab(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Transparent")
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(8)
        self._list_caption = make_label("", "Caption")
        left.addWidget(self._list_caption)
        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        self._cards_lay = QVBoxLayout(content)
        self._cards_lay.setContentsMargins(0, 0, 8, 8)
        self._cards_lay.setSpacing(10)
        scroll.setWidget(content)
        left.addWidget(scroll, 1)
        left_host = QWidget(page)
        left_host.setObjectName("Transparent")
        left_host.setLayout(left)
        left_host.setMinimumWidth(360)
        left_host.setMaximumWidth(440)
        lay.addWidget(left_host, 5)

        self._bench_card = QFrame(page)
        self._bench_card.setObjectName("Card")
        self._bench_lay = QVBoxLayout(self._bench_card)
        self._bench_lay.setContentsMargins(18, 16, 18, 16)
        self._bench_lay.setSpacing(10)
        lay.addWidget(self._bench_card, 6)
        return page

    def _build_connect_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(2, 0, 10, 8)
        lay.setSpacing(12)
        self._c_title = make_label("", "H2")
        self._c_sub = make_label("", "Muted", wrap=True)
        lay.addWidget(self._c_title)
        lay.addWidget(self._c_sub)

        # Auto-discovered local AI tools (1-click connect OR direct launch — zero manual typing!)
        self._discover_host = QWidget()
        self._discover_host.setObjectName("Transparent")
        self._discover_grid = QGridLayout(self._discover_host)
        self._discover_grid.setContentsMargins(0, 2, 0, 4)
        self._discover_grid.setHorizontalSpacing(10)
        self._discover_grid.setVerticalSpacing(10)
        lay.addWidget(self._discover_host)

        # Collapsible manual API form (hidden by default so user never sees tedious empty boxes!)
        self._manual_toggle = make_button("", "GhostButton")
        self._manual_toggle.setCheckable(True)
        self._manual_toggle.setChecked(False)
        self._manual_toggle.clicked.connect(self._toggle_manual_form)
        install_motion(self._manual_toggle, rest_y=0.5, hover_y=3.0, press_y=0.0)
        lay.addWidget(self._manual_toggle, 0, Qt.AlignmentFlag.AlignLeft)

        self._manual_box = QFrame()
        self._manual_box.setObjectName("Card")
        self._manual_box.setVisible(False)
        mlay = QVBoxLayout(self._manual_box)
        mlay.setContentsMargins(14, 12, 14, 12)
        mlay.setSpacing(10)

        self._c_provider_cap = make_label("", "Caption")
        mlay.addWidget(self._c_provider_cap)
        # Quick 1-click presets for all 10 ZipZipPipe AI-chan brands
        presets = [
            ("DeepSeek", "DeepSeek Agent", "openai_compatible", "https://api.deepseek.com/v1", "deepseek-chat"),
            ("Claude", "Claude Agent", "anthropic_compatible", "https://api.anthropic.com", "claude-opus-4-5"),
            ("ChatGPT", "ChatGPT Agent", "openai_compatible", "https://api.openai.com/v1", "gpt-5.2"),
            ("Gemini", "Gemini Agent", "openai_compatible", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-pro"),
            ("Grok", "Grok Agent", "openai_compatible", "https://api.x.ai/v1", "grok-3"),
            ("Kimi", "Kimi Agent", "openai_compatible", "https://api.moonshot.cn/v1", "kimi-k2"),
            ("GLM", "GLM Agent", "openai_compatible", "https://open.bigmodel.cn/api/paas/v4", "glm-4.5"),
            ("千问", "千问 Qwen Agent", "openai_compatible", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-max"),
            ("豆包", "豆包 Doubao Agent", "openai_compatible", "https://ark.cn-beijing.volces.com/api/v3", "doubao-1.5-pro"),
            ("MiniMax", "MiniMax Agent", "openai_compatible", "https://api.minimax.chat/v1", "MiniMax-M1"),
        ]
        preset_wrap = QWidget()
        preset_wrap.setObjectName("Transparent")
        pflow = FlowLayout(preset_wrap, h_spacing=6, v_spacing=6)
        pflow.setContentsMargins(0, 0, 0, 0)
        for label, pname, pprov, purl, pmodel in presets:
            pb = make_button(f"✦ {label}", "ChipButton")
            install_motion(pb, rest_y=1.5, hover_y=4.0, press_y=0.0)
            pb.clicked.connect(
                lambda _=False, n=pname, pr=pprov, u=purl, m=pmodel: self._apply_brand_preset(n, pr, u, m)
            )
            pflow.addWidget(pb)
        mlay.addWidget(preset_wrap)

        prow = QHBoxLayout()
        prow.setSpacing(10)
        self._prov_group = QButtonGroup(self)
        self._prov_btns: dict[str, QPushButton] = {}
        for prov in _CUSTOM_PROVIDERS:
            btn = QPushButton()
            btn.setObjectName("SecondaryButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setChecked(prov == self._provider)
            btn.setMinimumHeight(58)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setStyleSheet("QPushButton { text-align: left; padding: 8px 14px; }")
            btn.clicked.connect(lambda _=False, p=prov: self._select_provider(p))
            self._prov_group.addButton(btn)
            self._prov_btns[prov] = btn
            prow.addWidget(btn)
        mlay.addLayout(prow)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        self._c_name_cap = make_label("", "Caption")
        self._c_name = QLineEdit()
        self._c_model_cap = make_label("", "Caption")
        self._c_model = QLineEdit()
        self._c_url_cap = make_label("", "Caption")
        self._c_url = QLineEdit()
        self._c_key_cap = make_label("", "Caption")
        self._c_key = QLineEdit()
        self._c_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_action = self._c_key.addAction(make_icon("eye", COLORS["subtle"], 16), QLineEdit.ActionPosition.TrailingPosition)
        self._key_action.triggered.connect(self._toggle_key_visibility)
        grid.addWidget(self._c_name_cap, 0, 0)
        grid.addWidget(self._c_model_cap, 0, 1)
        grid.addWidget(self._c_name, 1, 0)
        grid.addWidget(self._c_model, 1, 1)
        grid.addWidget(self._c_url_cap, 2, 0, 1, 2)
        grid.addWidget(self._c_url, 3, 0, 1, 2)
        grid.addWidget(self._c_key_cap, 4, 0, 1, 2)
        grid.addWidget(self._c_key, 5, 0, 1, 2)
        for r in (2, 4):
            grid.setRowMinimumHeight(r, 24)
        mlay.addLayout(grid)

        self._c_desc_cap = make_label("", "Caption")
        self._c_desc = QPlainTextEdit()
        self._c_desc.setFixedHeight(64)
        mlay.addWidget(self._c_desc_cap)
        mlay.addWidget(self._c_desc)

        strict = QFrame()
        strict.setObjectName("SoftCard")
        sl = QHBoxLayout(strict)
        sl.setContentsMargins(14, 10, 14, 10)
        sl.setSpacing(12)
        sic = QLabel()
        sic.setPixmap(icon_pixmap("shield", COLORS["brand"], 18))
        scol = QVBoxLayout()
        scol.setSpacing(1)
        self._c_strict_title = make_label("", "H3")
        self._c_strict_desc = make_label("", "Subtle", wrap=True)
        scol.addWidget(self._c_strict_title)
        scol.addWidget(self._c_strict_desc)
        self._c_strict = ToggleSwitch(True)
        sl.addWidget(sic, 0, Qt.AlignmentFlag.AlignVCenter)
        sl.addLayout(scol, 1)
        sl.addWidget(self._c_strict, 0, Qt.AlignmentFlag.AlignVCenter)
        mlay.addWidget(strict)

        foot = QHBoxLayout()
        self._c_error = make_label("", "ErrorText")
        foot.addWidget(self._c_error, 1)
        self._c_reset = make_button("", "GhostButton")
        self._c_reset.clicked.connect(self._reset_form)
        self._c_submit = make_button("", "PrimaryButton", icon="plus")
        self._c_submit.clicked.connect(self._submit)
        foot.addWidget(self._c_reset)
        foot.addWidget(self._c_submit)
        mlay.addLayout(foot)

        lay.addWidget(self._manual_box)
        lay.addStretch(1)
        scroll.setWidget(content)
        return scroll

    def _build_spec_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        self._spec_lay = QVBoxLayout(content)
        self._spec_lay.setContentsMargins(2, 0, 10, 8)
        self._spec_lay.setSpacing(10)
        scroll.setWidget(content)
        return scroll

    # ============================================================== public
    def set_agents(self, agents: list[dict]) -> None:
        self._agents = [dict(a) for a in (agents or [])]
        self._render_cards()

    def set_discovered_tools(self, tools: list[dict]) -> None:
        self._discovered = [dict(t) for t in (tools or [])]
        self._render_discovered()

    def set_model_catalog(self, catalog: dict[str, list[str]]) -> None:
        self._model_catalog = {str(k): list(v) for k, v in (catalog or {}).items()}
        self._render_cards()

    def _toggle_manual_form(self, checked: bool) -> None:
        self._manual_box.setVisible(bool(checked))
        self._manual_toggle.setText(_t("auto_manual_hide" if checked else "auto_manual_show", self._lang))

    def _render_discovered(self) -> None:
        lang = self._lang
        clear_layout(self._discover_grid)
        if not self._discovered:
            self._discover_grid.addWidget(make_label(_t("auto_scanning", lang), "Muted"), 0, 0)
            return
        for idx, tool in enumerate(self._discovered):
            card = QFrame(self._discover_host)
            detected = bool(tool.get("detected"))
            bg = "#F2FDF9" if detected else COLORS["surface"]
            border = COLORS["line"] if detected else "#DCCEC2"
            depth = COLORS["brand"] if detected else "#E5D6C8"
            card.setStyleSheet(
                f"QFrame {{ background: {bg}; border: {'2px' if detected else '1.4px'} solid {border};"
                f" border-bottom: {'3.5px' if detected else '2px'} solid {depth}; border-radius: 14px; }}"
                "QLabel { border: none; background: transparent; }"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(6)

            top = QHBoxLayout()
            top.setSpacing(8)
            orb = MoteOrbAvatar(36, "cheering" if detected else "calm", avatar_id=tool.get("brand_avatar_id"), parent=card)
            tcol = QVBoxLayout()
            tcol.setSpacing(1)
            nm = str(tool.get("name_en") if lang == "en" else tool.get("name"))
            tcol.addWidget(make_label(nm, "H3"))
            badge_txt = str(tool.get("badge_en") if lang == "en" else tool.get("badge_zh"))
            tcol.addWidget(make_badge(badge_txt, "brand" if detected else "neutral"))
            top.addWidget(orb)
            top.addLayout(tcol, 1)
            cl.addLayout(top)

            det = str(tool.get("detail") or "")
            if det:
                cl.addWidget(make_label(det, "Subtle"))

            brow = QHBoxLayout()
            brow.setSpacing(6)
            tid = str(tool.get("tool_id") or "")
            c_btn = make_button(_t("auto_connect", lang), "PrimaryButton" if detected else "SecondaryButton", icon="bolt", icon_size=13)
            c_btn.clicked.connect(lambda _=False, t=tid: self._on_quick_connect(t))
            if not tool.get("can_connect"):
                c_btn.setEnabled(False)
                c_btn.setToolTip("Set up a CLI or API key to connect." if lang == "en" else "接入需要先配置 CLI 或 API Key。")
            install_motion(c_btn, rest_y=1.2, hover_y=4.2, press_y=0.0)
            o_btn = make_button(_t("auto_open", lang), "ChipButton", icon="play", icon_size=12)
            o_btn.clicked.connect(lambda _=False, t=tid: self.agent_launch_requested.emit(t))
            install_motion(o_btn, rest_y=1.0, hover_y=3.5, press_y=0.0)
            brow.addWidget(c_btn, 1)
            brow.addWidget(o_btn)
            cl.addLayout(brow)

            self._discover_grid.addWidget(card, idx // 2, idx % 2)

    def _on_quick_connect(self, tool_id: str) -> None:
        self.agent_quick_connect_requested.emit(tool_id)
        self._tabs.setCurrentIndex(0)

    def set_benchmark_result(self, result: dict) -> None:
        self._result = dict(result or {}) or None
        self._bench_pending = False
        self._render_bench(animate=True)

    def set_protocol_spec(self, spec: dict) -> None:
        self._spec = dict(spec or {})
        version = self._spec.get("protocol_version")
        if version:
            self._proto_badge.setText(str(version))
        self._render_spec()

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self._busy_bar.set_running(self._busy)
        for card in self._cards:
            card.set_busy(self._busy)
        self._c_submit.setEnabled(not self._busy)
        if not self._busy and self._bench_pending:
            self._bench_pending = False
        self._render_bench(animate=False)

    def set_language(self, lang: str) -> None:
        lang = self._lang = normalize_lang(lang)
        self.setWindowTitle(_t("window", lang))
        self._title.setText(_t("title", lang))
        self._subtitle.setText(_t("subtitle", lang))
        self._close_btn.setToolTip(_t("close", lang))
        self._tabs.setTabText(0, _t("tab_agents", lang))
        self._tabs.setTabText(1, _t("tab_connect", lang))
        self._tabs.setTabText(2, _t("tab_spec", lang))
        self._list_caption.setText(_t("list_caption", lang))
        # connect form
        self._c_title.setText(_t("c_title", lang))
        self._c_sub.setText(_t("c_sub", lang))
        self._manual_toggle.setText(_t("auto_manual_hide" if self._manual_toggle.isChecked() else "auto_manual_show", lang))
        self._c_provider_cap.setText(_t("c_provider", lang))
        for prov, btn in self._prov_btns.items():
            btn.setText(f"{_provider_label(prov, lang)}\n{_t(f'p_{prov}_d', lang)}")
        self._c_name_cap.setText(_t("c_name", lang))
        self._c_name.setPlaceholderText(_t("c_name_ph", lang))
        self._c_model_cap.setText(_t("c_model", lang))
        self._c_url_cap.setText(_t("c_endpoint", lang))
        self._c_key_cap.setText(_t("c_key", lang))
        self._c_key.setPlaceholderText(_t("c_key_ph", lang))
        self._key_action.setToolTip(_t("show_key", lang))
        self._c_desc_cap.setText(_t("c_desc", lang))
        self._c_desc.setPlaceholderText(_t("c_desc_ph", lang))
        self._c_strict_title.setText(_t("c_strict", lang))
        self._c_strict_desc.setText(_t("c_strict_d", lang))
        self._c_reset.setText(_t("c_reset", lang))
        self._c_submit.setText(_t("c_submit", lang))
        self._c_error.setText("")
        self._select_provider(self._provider)
        self._render_cards()
        self._render_discovered()
        self._render_bench(animate=False)
        self._render_spec()

    # ============================================================== agents
    def _render_cards(self) -> None:
        clear_layout(self._cards_lay)
        self._cards = []
        if not self._agents:
            self._cards_lay.addWidget(make_label(_t("agents_empty", self._lang), "Muted"))
        for agent in self._agents:
            brand_aid, _, _ = detect_agent_persona(agent, fallback_avatar_id=None)
            choices = list(self._model_catalog.get(brand_aid or "", []))
            card = _AgentCard(agent, self._lang, model_choices=choices)
            card.activate.connect(self.agent_activate_requested)
            card.strict_toggled.connect(self.agent_toggle_strict_requested)
            card.model_changed.connect(self.agent_model_changed)
            card.bench.connect(self._on_bench)
            card.check.connect(self.agent_check_requested)
            card.update_key.connect(self.agent_key_changed)
            card.delete.connect(self._on_delete)
            card.set_busy(self._busy)
            self._cards.append(card)
            self._cards_lay.addWidget(card)
        self._cards_lay.addStretch(1)

    def _on_bench(self, agent_id: str) -> None:
        self._bench_pending = True
        self._render_bench(animate=False)
        self.agent_benchmark_requested.emit(agent_id)

    def _on_delete(self, agent_id: str) -> None:
        name = next((str(a.get("name") or agent_id) for a in self._agents if str(a.get("id")) == agent_id), agent_id)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(_t("delete", self._lang))
        box.setText(_t("confirm_delete", self._lang, n=name))
        ok = box.addButton(_t("delete", self._lang), QMessageBox.ButtonRole.DestructiveRole)
        ok.setObjectName("DangerButton")
        cancel = box.addButton(_t("cancel", self._lang), QMessageBox.ButtonRole.RejectRole)
        cancel.setObjectName("GhostButton")
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is ok:
            self.agent_delete_requested.emit(agent_id)

    # ============================================================== benchmark
    def _render_bench(self, animate: bool) -> None:
        lay, lang = self._bench_lay, self._lang
        clear_layout(lay)
        head = QHBoxLayout()
        head.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icon_pixmap("sparkle", COLORS["brand"], 18))
        head.addWidget(ic)
        head.addWidget(make_label(_t("b_title", lang), "H2"))
        head.addStretch(1)
        lay.addLayout(head)

        if self._bench_pending and self._busy or (self._bench_pending and not self._result):
            lay.addStretch(1)
            orb = MoteOrbAvatar(54, "thinking")
            lay.addWidget(orb, 0, Qt.AlignmentFlag.AlignHCenter)
            msg = make_label(_t("b_running", lang), "Muted")
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(msg)
            bar = BusyIndicator(height=4)
            bar.set_running(True)
            lay.addWidget(bar)
            lay.addStretch(2)
            return
        res = self._result
        if not res:
            lay.addStretch(1)
            lay.addWidget(MoteOrbAvatar(54, "calm"), 0, Qt.AlignmentFlag.AlignHCenter)
            msg = make_label(_t("b_empty", lang), "Muted", wrap=True)
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            msg.setContentsMargins(30, 0, 30, 0)
            lay.addWidget(msg)
            lay.addStretch(2)
            return

        sub = QHBoxLayout()
        sub.setSpacing(8)
        sub.addWidget(make_label(str(res.get("agent_name") or res.get("agent_id") or ""), "H3"))
        sub.addWidget(make_badge(str(res.get("protocol_version") or "MACP/1.0"), "dark"))
        sub.addStretch(1)
        if res.get("ran_at"):
            sub.addWidget(make_label(_t("b_ran", lang, t=format_datetime(res.get("ran_at"), lang)), "Subtle"))
        lay.addLayout(sub)

        raw = float(res.get("raw_average_score") or 0)
        macp = float(res.get("constrained_average_score") or 0)
        delta = res.get("parity_delta")
        delta = float(delta) if delta is not None else macp - raw

        scores = QHBoxLayout()
        scores.setSpacing(16)
        bars = QVBoxLayout()
        bars.setSpacing(10)
        for label, value, colors in ((_t("b_raw", lang), raw, ("#F2846B", "#DE5645")),
                                     (_t("b_macp", lang), macp, ("#4EC5A8", "#2B997F"))):
            row = QVBoxLayout()
            row.setSpacing(4)
            top = QHBoxLayout()
            top.addWidget(make_label(label, "Muted"))
            top.addStretch(1)
            val = make_label(f"{value:g}", "H2")
            val.setStyleSheet(f"color: {colors[1]};")
            top.addWidget(val)
            row.addLayout(top)
            bar = _ScoreBar(*colors)
            bar.set_value(value, animate)
            row.addWidget(bar)
            bars.addLayout(row)
        scores.addLayout(bars, 1)
        gain = QFrame()
        gain.setStyleSheet(f"QFrame {{ background: {COLORS['brand']}; border-radius: 16px; }} QLabel {{ color: #FFFFFF; background: transparent; }}")
        gain.setFixedWidth(120)
        gl = QVBoxLayout(gain)
        gl.setContentsMargins(10, 10, 10, 10)
        gl.setSpacing(0)
        big = QLabel(f"{'+' if delta >= 0 else ''}{delta:g}")
        big.setAlignment(Qt.AlignmentFlag.AlignCenter)
        big.setStyleSheet("font-size: 30px; font-weight: 800;")
        cap = QLabel(_t("b_gain", lang))
        cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cap.setStyleSheet("font-size: 11px; font-weight: 600;")
        gl.addWidget(big)
        gl.addWidget(cap)
        scores.addWidget(gain)
        lay.addLayout(scores)

        lay.addWidget(make_label(_t("b_cases", lang), "Caption"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ScrollContent")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 6, 0)
        cl.setSpacing(6)
        for case in res.get("cases") or []:
            cl.addWidget(self._case_row(case))
        cl.addStretch(1)
        scroll.setWidget(content)
        lay.addWidget(scroll, 1)

    def _case_row(self, case: dict) -> QWidget:
        lang = self._lang
        row = QFrame()
        row.setObjectName("SoftCard")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(10)
        passed = bool(case.get("passed"))
        dot = QLabel()
        dot.setFixedSize(22, 22)
        dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dot.setPixmap(icon_pixmap("check" if passed else "close", "#FFFFFF", 12))
        dot.setStyleSheet(f"background: {COLORS['brand'] if passed else COLORS['danger']}; border-radius: 11px;")
        dot.setToolTip(_t("b_pass" if passed else "b_fail", lang))
        lay.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        title_lbl = make_label(str(case.get("title") or ""), "H3", wrap=True)
        col.addWidget(title_lbl)
        cid = str(case.get("case_id") or "")
        if cid:
            col.addWidget(make_label(cid, "Mono"))
        details = str(case.get("details") or "")
        if details:
            col.addWidget(make_label(details, "Subtle", wrap=True))
        lay.addLayout(col, 1)
        right = QVBoxLayout()
        right.setSpacing(4)
        raw, con = case.get("raw_score"), case.get("constrained_score")
        raw_s = f"{float(raw):g}" if raw is not None else "–"
        con_s = f"{float(con):g}" if con is not None else "–"
        sc = QLabel(f"<span style='color:{COLORS['danger']}'>{raw_s}</span>"
                    f" <span style='color:{COLORS['subtle']}'>→</span> "
                    f"<span style='color:{COLORS['brand']}; font-weight:700'>{con_s}</span>")
        sc.setTextFormat(Qt.TextFormat.RichText)
        sc.setMinimumWidth(84)
        sc.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(sc)
        caught = int(case.get("violations_caught") or 0)
        badge = make_badge(_t("b_caught", lang, n=caught), "danger" if caught else "neutral")
        right.addWidget(badge, 0, Qt.AlignmentFlag.AlignRight)
        lay.addLayout(right)
        return row

    # ============================================================== connect form
    def _apply_brand_preset(self, name: str, provider: str, url: str, model: str) -> None:
        self._select_provider(provider)
        self._c_name.setText(name)
        self._c_url.setText(url)
        self._c_model.setText(model)
        self._c_desc.setPlainText(f"Auto-synced with {name} 2D AI-chan companion under MACP/1.0.")
        self._c_key.setFocus()

    def _select_provider(self, provider: str) -> None:
        self._provider = provider
        self._prov_btns[provider].setChecked(True)
        url_ph, model_ph = _PLACEHOLDERS[provider]
        self._c_url.setPlaceholderText(url_ph)
        self._c_model.setPlaceholderText(model_ph or _t("c_model_ph_webhook", self._lang))

    def _toggle_key_visibility(self) -> None:
        hidden = self._c_key.echoMode() == QLineEdit.EchoMode.Password
        self._c_key.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)
        self._key_action.setIcon(make_icon("eye_off" if hidden else "eye", COLORS["subtle"], 16))

    def _reset_form(self) -> None:
        for w in (self._c_name, self._c_url, self._c_model, self._c_key):
            w.clear()
            set_prop(w, "error", False)
        self._c_desc.clear()
        self._c_strict.set_checked_silent(True)
        self._c_error.setText("")

    def _submit(self) -> None:
        name = self._c_name.text().strip()
        url = self._c_url.text().strip()
        set_prop(self._c_name, "error", not name)
        url_ok = url.lower().startswith(("http://", "https://"))
        set_prop(self._c_url, "error", not url_ok)
        if not name:
            self._c_error.setText(_t("c_err_name", self._lang))
            self._c_name.setFocus()
            return
        if not url_ok:
            self._c_error.setText(_t("c_err_url", self._lang))
            self._c_url.setFocus()
            return
        payload = {
            "name": name,
            "provider": self._provider,
            "description": self._c_desc.toPlainText().strip(),
            "endpoint_url": url,
            "model_name": self._c_model.text().strip() or None,
            "api_key": self._c_key.text().strip() or None,
            "strict_constraints": bool(self._c_strict.isChecked()),
        }
        self.agent_create_requested.emit(payload)
        self._reset_form()
        self._tabs.setCurrentIndex(0)

    # ============================================================== spec
    def _render_spec(self) -> None:
        lay, lang, spec = self._spec_lay, self._lang, self._spec
        clear_layout(lay)
        lay.addWidget(make_label(_t("s_title", lang), "H2"))
        lay.addWidget(make_label(_t("s_sub", lang), "Muted", wrap=True))
        remote = spec.get("layers") if isinstance(spec.get("layers"), list) else []
        for i, base in enumerate(_DEFAULT_LAYERS):
            title = base["title"][1 if lang == "en" else 0]
            desc = base["desc"][1 if lang == "en" else 0]
            points = list(base["points"])
            if i < len(remote):
                r = remote[i]
                if isinstance(r, dict):
                    if lang == "en":
                        title = str(r.get("name") or r.get("title") or title)
                        desc = str(r.get("description") or r.get("summary") or r.get("purpose") or desc)
                    else:
                        title = str(r.get("name_zh") or r.get("title_zh") or title)
                        desc = str(r.get("description_zh") or r.get("summary_zh") or desc)
                    extra = r.get("rules") or r.get("checks") or r.get("fields") or r.get("guarantees")
                    if isinstance(extra, list) and extra:
                        points = [str(x.get("id") or x.get("name") or x) if isinstance(x, dict) else str(x) for x in extra][:8]
                elif isinstance(r, str) and lang == "en":
                    title = r
            lay.addWidget(self._layer_card(i + 1, base["icon"], title, desc, points))

        ops = self._ops_from_spec(spec.get("action_schema"))
        lay.addWidget(self._chip_section(_t("s_ops", lang), ops, mono=True))
        invariants = spec.get("invariants") or []
        if invariants:
            items = [str(x.get("description") or x.get("rule") or x.get("id") or x) if isinstance(x, dict) else str(x)
                     for x in invariants]
            box = QFrame()
            box.setObjectName("Card")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(16, 12, 16, 12)
            bl.setSpacing(6)
            bl.addWidget(make_label(_t("s_invariants", lang), "H3"))
            for item in items:
                row = QHBoxLayout()
                row.setSpacing(8)
                ic = QLabel()
                ic.setPixmap(icon_pixmap("check", COLORS["brand"], 14))
                row.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
                row.addWidget(make_label(item, "Body", wrap=True), 1)
                bl.addLayout(row)
            lay.addWidget(box)
        lay.addStretch(1)

    @staticmethod
    def _ops_from_spec(schema) -> list[str]:
        if isinstance(schema, dict):
            for key in ("ops", "op", "operations", "enum"):
                val = schema.get(key)
                if isinstance(val, list) and val:
                    return [str(v) for v in val]
                if isinstance(val, dict):
                    if isinstance(val.get("enum"), list):
                        return [str(v) for v in val["enum"]]
                    return [str(k) for k in val.keys()]
            props = schema.get("properties")
            if isinstance(props, dict) and isinstance(props.get("op"), dict) and isinstance(props["op"].get("enum"), list):
                return [str(v) for v in props["op"]["enum"]]
        if isinstance(schema, list) and schema:
            return [str(v) for v in schema]
        return list(_DEFAULT_OPS)

    def _layer_card(self, n: int, icon: str, title: str, desc: str, points: list[str]) -> QWidget:
        card = QFrame()
        card.setObjectName("Card")
        lay = QHBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(14)
        num = QLabel(str(n))
        num.setFixedSize(34, 34)
        num.setAlignment(Qt.AlignmentFlag.AlignCenter)
        num.setStyleSheet(f"background: {COLORS['brand']}; color: #FFFFFF; border-radius: 17px; font-size: 15px; font-weight: 700;")
        lay.addWidget(num, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icon_pixmap(icon, COLORS["brand"], 16))
        top.addWidget(ic)
        top.addWidget(make_label(title, "H3"))
        top.addStretch(1)
        col.addLayout(top)
        col.addWidget(make_label(desc, "Muted", wrap=True))
        host = QWidget()
        host.setObjectName("Transparent")
        flow = FlowLayout(host, 6, 6)
        for pt in points:
            chip = QLabel(pt)
            chip.setObjectName("MetaChip")
            flow.addWidget(chip)
        col.addWidget(host)
        lay.addLayout(col, 1)
        return card

    def _chip_section(self, title: str, items: list[str], mono: bool = False) -> QWidget:
        box = QFrame()
        box.setObjectName("SoftCard")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)
        lay.addWidget(make_label(title, "H3"))
        host = QWidget()
        host.setObjectName("Transparent")
        flow = FlowLayout(host, 6, 6)
        for it in items:
            chip = QLabel(it)
            chip.setStyleSheet(
                f"color: {COLORS['brand_pressed']}; background: #FFFFFF; border: 1px solid #CDEBE2; border-radius: 9px;"
                f" padding: 3px 9px; font-size: 11px; {'font-family: Consolas, monospace;' if mono else ''}"
            )
            flow.addWidget(chip)
        lay.addWidget(host)
        return box


__all__ = ["AgentHubDialog"]
