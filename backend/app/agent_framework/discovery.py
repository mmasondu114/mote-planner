"""Auto-discover locally installed AI CLIs, desktop apps, and env-configured APIs (zero manual typing)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_AGY_MODELS_CACHE: tuple[float, list[dict[str, str]]] = (0.0, [])


def _read_codex_default_model() -> str:
    cfg = Path.home() / ".codex" / "config.toml"
    if not cfg.is_file():
        return "default"
    try:
        text = cfg.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'^\s*model\s*=\s*"([^"]+)"', text, re.M)
        if m and m.group(1).strip():
            return m.group(1).strip()
    except OSError:
        pass
    return "default"


def _discover_agy_models(agy_cli: str | None) -> list[dict[str, str]]:
    """Fetch real available models from the user's local agy subscription (cached 5 min, 8s timeout)."""
    global _AGY_MODELS_CACHE
    if not agy_cli or os.environ.get("MOTE_DISABLE_LOCAL_CLI") == "1":
        return []
    now = time.monotonic()
    if _AGY_MODELS_CACHE[1] and (now - _AGY_MODELS_CACHE[0]) < 300.0:
        return list(_AGY_MODELS_CACHE[1])
    try:
        proc = subprocess.run(
            [agy_cli, "models"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=8.0,
            creationflags=_CREATE_NO_WINDOW,
        )
        if proc.returncode:
            return []
        found: list[dict[str, str]] = []
        for line in (proc.stdout or "").splitlines():
            parts = line.strip().split("\t")
            if len(parts) >= 1 and parts[0] and not parts[0].lower().startswith("fetching"):
                mid = parts[0].strip()
                label = parts[1].strip() if len(parts) > 1 else mid
                if re.match(r"^[a-zA-Z0-9._:-]+$", mid):
                    found.append({"id": mid, "label": label})
        if found:
            _AGY_MODELS_CACHE = (now, found)
        return found
    except (OSError, subprocess.SubprocessError):
        return []


def list_model_catalog(tools=None) -> dict[str, list[str]]:
    return {t["brand_avatar_id"]: t["models"] for t in (discover_local_agents() if tools is None else tools)
            if t.get("models")}


def _find_cli(*names: str, extra_paths: tuple[Path, ...] = ()) -> str | None:
    for name in names:
        hit = shutil.which(name)
        if hit:
            return str(Path(hit).resolve())
    for p in extra_paths:
        if p.is_file():
            return str(p.resolve())
    return None


def _find_msix_aumid(prefix: str) -> str | None:
    """Fast pure-filesystem lookup of an installed Windows Store/MSIX app package family."""
    local_app = os.environ.get("LOCALAPPDATA")
    if not local_app:
        return None
    pkg_root = Path(local_app) / "Packages"
    if not pkg_root.is_dir():
        return None
    low = prefix.lower()
    try:
        for entry in pkg_root.iterdir():
            if entry.name.lower().startswith(low):
                return f"shell:AppsFolder\\{entry.name}!App"
    except OSError:
        return None
    return None


def _find_exe(*candidates: Path) -> str | None:
    for p in candidates:
        if p.is_file():
            return str(p.resolve())
    return None


def discover_local_agents() -> list[dict[str, Any]]:
    """Detect locally installed Claude Code / Claude / Codex / ChatGPT / Gemini / DeepSeek tools."""
    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    roaming = Path(os.environ.get("APPDATA") or (home / "AppData" / "Roaming"))
    npm_dir = roaming / "npm"

    # 1. Claude Code CLI (or Claude Desktop / Antigravity agy)
    claude_cli = _find_cli(
        "claude", "claude.cmd", "claude.exe",
        extra_paths=(
            npm_dir / "claude.cmd",
            home / ".local" / "bin" / "claude.exe",
            home / ".claude" / "local" / "claude.exe",
        ),
    )
    claude_app = (
        _find_exe(
            local_app / "AnthropicClaude" / "claude.exe",
            local_app / "Programs" / "claude" / "Claude.exe",
        )
        or _find_msix_aumid("Claude")
    )
    agy_cli = _find_cli("agy", "agy.exe", extra_paths=(local_app / "agy" / "bin" / "agy.exe",))

    # 2. OpenAI Codex CLI / Codex Desktop App
    codex_cli = _find_cli(
        "codex", "codex.cmd", "codex.exe",
        extra_paths=(npm_dir / "codex.cmd", npm_dir / "codex.ps1"),
    )
    codex_app = _find_msix_aumid("OpenAI.Codex_")

    # 3. ChatGPT Desktop App / OpenAI env key
    chatgpt_app = _find_msix_aumid("OpenAI.ChatGPT-Desktop")

    # 4. Gemini CLI / Antigravity CLI / Gemini env key
    gemini_cli = _find_cli(
        "gemini", "gemini.cmd", "gemini.exe",
        extra_paths=(npm_dir / "gemini.cmd",),
    )

    agy_models = [m["id"] for m in _discover_agy_models(agy_cli)]
    tools = []

    def add(tool_id, name, brand, cli, app, website, key, api, api_model, *, prefer_agy=False):
        subscription = [m for m in agy_models if m.startswith(brand + "-")] if brand in ("gemini", "claude") else []
        via_agy = bool(subscription and (prefer_agy or not cli))
        kind = "codex" if tool_id == "codex" else brand
        if via_agy:
            cli, kind = agy_cli, ("agy" if brand == "gemini" else "agy-claude")
        if cli:
            models = subscription if via_agy else [_read_codex_default_model() if kind == "codex" else "default"]
            provider, endpoint = "local_cli", f"local://{kind}?path={cli}"
            detail, badge, badge_en = Path(cli).name, "本机 CLI", "Local CLI"
            key = None
        elif os.environ.get(key, "").strip():
            provider = "anthropic_compatible" if brand == "claude" else "openai_compatible"
            models, endpoint = [api_model], api
            detail, badge, badge_en = key, "已检测到 API 配置", "API configured"
        elif app:
            models, provider, endpoint, key = [], None, None, None
            detail, badge, badge_en = name, "仅可打开桌面端", "Desktop app only"
        else:
            return
        tools.append(dict(tool_id=tool_id, name=name, name_en=name, brand_avatar_id="ai_" + brand,
                          detected=True, can_connect=bool(provider), provider=provider, endpoint_url=endpoint,
                          models=models, model_name=models[0] if models else "", env_key_var=key,
                          badge_zh=badge, badge_en=badge_en, detail=detail,
                          launch_kind="app" if app else "url", launch_target=app or website))

    add("codex", "ChatGPT / Codex", "chatgpt", codex_cli, codex_app or chatgpt_app,
        "https://chatgpt.com", "OPENAI_API_KEY", "https://api.openai.com/v1", "gpt-4o-mini")
    add("gemini", "Gemini", "gemini", gemini_cli, None, "https://gemini.google.com",
        "GEMINI_API_KEY" if os.environ.get("GEMINI_API_KEY") else "GOOGLE_API_KEY",
        "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash", prefer_agy=True)
    add("claude_code", "Claude", "claude", claude_cli, claude_app, "https://claude.ai",
        "ANTHROPIC_API_KEY", "https://api.anthropic.com", "claude-sonnet-4-5")
    add("deepseek", "DeepSeek", "deepseek", None, None, "https://chat.deepseek.com",
        "DEEPSEEK_API_KEY", "https://api.deepseek.com/v1", "deepseek-chat")
    return tools


def find_discovered_tool(tool_id: str) -> dict[str, Any] | None:
    if tool_id == "chatgpt":
        tool_id = "codex"
    for item in discover_local_agents():
        if item["tool_id"] == tool_id:
            return item
    return None


def launch_local_tool(tool_id: str) -> dict[str, Any]:
    """Open the local desktop app (MSIX/EXE) or jump to the official web interface."""
    tool = find_discovered_tool(tool_id)
    if not tool:
        return {"launched": False, "detail": f"Unknown tool: {tool_id}"}
    target = str(tool.get("launch_target") or "")
    kind = str(tool.get("launch_kind") or "url")
    try:
        if kind == "app" and target.startswith("shell:AppsFolder\\") and sys.platform == "win32":
            subprocess.Popen(["explorer.exe", target])
            return {"launched": True, "target": target, "name": tool["name"]}
        if kind == "app" and target and Path(target).is_file():
            if sys.platform == "win32":
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                subprocess.Popen([target])
            return {"launched": True, "target": target, "name": tool["name"]}
        if target.startswith(("http://", "https://")):
            webbrowser.open(target)
            return {"launched": True, "target": target, "name": tool["name"]}
    except Exception as exc:
        return {"launched": False, "detail": str(exc)}
    return {"launched": False, "detail": "No launch target available"}
