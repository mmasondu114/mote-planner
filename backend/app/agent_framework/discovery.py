"""Auto-discover locally installed AI CLIs, desktop apps, and env-configured APIs (zero manual typing)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_CLI_CATALOGS: dict[tuple[str, ...], tuple[float, str]] = {}
_CATALOG_GUARD = threading.Lock()
_CATALOG_LOCKS: dict[tuple[str, ...], threading.Lock] = {}


def _codex_models() -> list[str]:
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    default = "default"
    try:
        config = (home / "config.toml").read_text(encoding="utf-8", errors="replace")
        match = re.search(r'^\s*model\s*=\s*"([^"]+)"', config, re.M)
        if match and match[1].strip():
            default = match[1].strip()
    except OSError:
        pass
    try:
        cache = json.loads((home / "models_cache.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return [default]
    items = cache.get("models") if isinstance(cache, dict) else None
    if not isinstance(items, list):
        return [default]
    visible = [m["slug"] for m in items if isinstance(m, dict) and m.get("visibility") == "list"
               and isinstance(m.get("slug"), str) and re.fullmatch(r"[\w.:-]+", m["slug"])]
    return list(dict.fromkeys([default, *visible]))


def _cli_catalog(cli: str | None, *args: str) -> str:
    if not cli or os.environ.get("MOTE_DISABLE_LOCAL_CLI") == "1":
        return ""
    command = (cli, *args)
    with _CATALOG_GUARD:
        lock = _CATALOG_LOCKS.setdefault(command, threading.Lock())
    with lock:
        now = time.monotonic()
        fetched, output = _CLI_CATALOGS.get(command, (0, ""))
        if output and now - fetched < 300:
            return output
        try:
            proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  stdin=subprocess.DEVNULL, timeout=8, creationflags=_CREATE_NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return ""
        if proc.returncode or not proc.stdout:
            return ""
        _CLI_CATALOGS[command] = (time.monotonic(), proc.stdout)
        return proc.stdout


def _discover_agy_models(agy_cli: str | None) -> list[dict[str, str]]:
    found = []
    for line in _cli_catalog(agy_cli, "models").splitlines():
        mid, _, label = line.strip().partition("\t")
        if re.fullmatch(r"(?:gemini|claude)-[\w.:-]+", mid):
            found.append({"id": mid, "label": label or mid})
    return found


def _native_gemini_models(cli: str | None) -> list[str]:
    output = _cli_catalog(cli, "--list-models", "--output-format", "json")
    try:
        items = json.loads(output)
    except ValueError:
        return []
    if not isinstance(items, list):
        return []
    ids = [m.get("modelId") or m.get("id") for m in items if isinstance(m, dict)]
    return [mid for mid in ids if isinstance(mid, str) and re.fullmatch(r"gemini-[\w.:-]+", mid)]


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

    if agy_cli and gemini_cli:
        with ThreadPoolExecutor(max_workers=2) as pool:
            agy_fut = pool.submit(_discover_agy_models, agy_cli)
            gem_fut = pool.submit(_native_gemini_models, gemini_cli)
            agy_models = [m["id"] for m in agy_fut.result()]
            native_gemini = gem_fut.result()
    else:
        agy_models = [m["id"] for m in _discover_agy_models(agy_cli)]
        native_gemini = _native_gemini_models(gemini_cli) if gemini_cli else []
    tools = []

    def add(tool_id, name, brand, cli, app, website, key, api, api_model, *, prefer_agy=False):
        subscription = [m for m in agy_models if m.startswith(brand + "-")] if brand in ("gemini", "claude") else []
        via_agy = bool(subscription and (prefer_agy or not cli))
        kind = "codex" if tool_id == "codex" else brand
        if via_agy:
            cli, kind = agy_cli, ("agy" if brand == "gemini" else "agy-claude")
        endpoints = {}
        if cli:
            models = subscription if via_agy else (_codex_models() if kind == "codex" else ["default"])
            provider, endpoint = "local_cli", f"local://{kind}?path={quote(cli, safe='')}"
            detail, badge, badge_en = Path(cli).name, "本机 CLI", "Local CLI"
            if brand == "gemini":
                endpoints = dict.fromkeys(models, endpoint)
                for mid in native_gemini:
                    endpoints.setdefault(mid, f"local://gemini?path={quote(gemini_cli, safe='')}")
                models = list(endpoints)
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
                          model_endpoints=endpoints,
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
