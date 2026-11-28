"""Auto-discover locally installed AI CLIs, desktop apps, and env-configured APIs (zero manual typing)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any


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
    has_anthropic_key = bool(os.environ.get("ANTHROPIC_API_KEY"))

    # 2. OpenAI Codex CLI / Codex Desktop App
    codex_cli = _find_cli(
        "codex", "codex.cmd", "codex.exe",
        extra_paths=(npm_dir / "codex.cmd", npm_dir / "codex.ps1"),
    )
    codex_app = _find_msix_aumid("OpenAI.Codex_")

    # 3. ChatGPT Desktop App / OpenAI env key
    chatgpt_app = _find_msix_aumid("OpenAI.ChatGPT-Desktop")
    has_openai_key = bool(os.environ.get("OPENAI_API_KEY"))

    # 4. Gemini CLI / Antigravity CLI / Gemini env key
    gemini_cli = _find_cli(
        "gemini", "gemini.cmd", "gemini.exe",
        extra_paths=(npm_dir / "gemini.cmd",),
    )
    has_gemini_key = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))

    # 5. DeepSeek env key
    has_deepseek_key = bool(os.environ.get("DEEPSEEK_API_KEY"))

    tools: list[dict[str, Any]] = []

    # Claude Code / Claude
    if claude_cli:
        tools.append({
            "tool_id": "claude_code",
            "name": "Claude Code (本地 CLI)",
            "name_en": "Claude Code (Local CLI)",
            "brand_avatar_id": "ai_claude",
            "detected": True,
            "badge_zh": "已检测到本地 CLI",
            "badge_en": "Local CLI detected",
            "detail": Path(claude_cli).name,
            "provider": "local_cli",
            "endpoint_url": f"local://claude?path={claude_cli}",
            "model_name": "claude-code-cli",
            "env_key_var": None,
            "launch_kind": "app" if claude_app else "url",
            "launch_target": claude_app or "https://claude.ai",
        })
    elif claude_app or agy_cli or has_anthropic_key:
        via_txt = (
            "已检测到 Claude 桌面端" if claude_app
            else ("已检测到本地环境变量 Key" if has_anthropic_key else "已检测到本地 agy CLI")
        )
        via_en = (
            "Claude Desktop detected" if claude_app
            else ("ANTHROPIC_API_KEY detected" if has_anthropic_key else "Local agy CLI detected")
        )
        tools.append({
            "tool_id": "claude_code",
            "name": "Claude Code / Claude",
            "name_en": "Claude Code / Claude",
            "brand_avatar_id": "ai_claude",
            "detected": True,
            "badge_zh": via_txt,
            "badge_en": via_en,
            "detail": "ANTHROPIC_API_KEY" if has_anthropic_key else (Path(agy_cli).name if agy_cli else "Claude Desktop"),
            "provider": "anthropic_compatible" if has_anthropic_key else "local_cli",
            "endpoint_url": "https://api.anthropic.com/v1" if has_anthropic_key else f"local://agy-claude?path={agy_cli or ''}",
            "model_name": "claude-sonnet-4-5" if has_anthropic_key else "claude-local",
            "env_key_var": "ANTHROPIC_API_KEY" if has_anthropic_key else None,
            "launch_kind": "app" if claude_app else "url",
            "launch_target": claude_app or "https://claude.ai",
        })
    else:
        tools.append({
            "tool_id": "claude_code",
            "name": "Claude Code / Claude",
            "name_en": "Claude Code / Claude",
            "brand_avatar_id": "ai_claude",
            "detected": False,
            "badge_zh": "一键跳转 Claude",
            "badge_en": "Open Claude",
            "detail": "claude.ai / Claude Code",
            "provider": "local_cli",
            "endpoint_url": "local://claude",
            "model_name": "claude-local",
            "env_key_var": None,
            "launch_kind": "url",
            "launch_target": "https://claude.ai",
        })

    # OpenAI Codex
    if codex_cli or codex_app:
        tools.append({
            "tool_id": "codex",
            "name": "Codex (本地已安装)",
            "name_en": "Codex (Installed)",
            "brand_avatar_id": "ai_chatgpt",
            "detected": True,
            "badge_zh": "已检测到本地 Codex CLI" if codex_cli else "已检测到 Codex 应用",
            "badge_en": "Local Codex CLI detected" if codex_cli else "Codex App detected",
            "detail": Path(codex_cli).name if codex_cli else "OpenAI Codex",
            "provider": "local_cli",
            "endpoint_url": f"local://codex?path={codex_cli or ''}",
            "model_name": "codex-local",
            "env_key_var": None,
            "launch_kind": "app" if codex_app else "url",
            "launch_target": codex_app or "https://chatgpt.com/codex",
        })
    else:
        tools.append({
            "tool_id": "codex",
            "name": "OpenAI Codex",
            "name_en": "OpenAI Codex",
            "brand_avatar_id": "ai_chatgpt",
            "detected": False,
            "badge_zh": "一键跳转 Codex",
            "badge_en": "Open Codex",
            "detail": "codex CLI",
            "provider": "local_cli",
            "endpoint_url": "local://codex",
            "model_name": "codex-local",
            "env_key_var": None,
            "launch_kind": "url",
            "launch_target": "https://chatgpt.com/codex",
        })

    # ChatGPT Desktop / OpenAI
    if chatgpt_app or has_openai_key:
        tools.append({
            "tool_id": "chatgpt",
            "name": "ChatGPT 桌面端" if chatgpt_app else "ChatGPT (环境变量 Key)",
            "name_en": "ChatGPT Desktop" if chatgpt_app else "ChatGPT (Env Key)",
            "brand_avatar_id": "ai_chatgpt",
            "detected": True,
            "badge_zh": "已检测到 ChatGPT 桌面端" if chatgpt_app else "已检测到 OPENAI_API_KEY",
            "badge_en": "ChatGPT Desktop detected" if chatgpt_app else "OPENAI_API_KEY detected",
            "detail": "OpenAI.ChatGPT-Desktop" if chatgpt_app else "OPENAI_API_KEY",
            "provider": "openai_compatible" if has_openai_key else "local_cli",
            "endpoint_url": "https://api.openai.com/v1" if has_openai_key else f"local://chatgpt?path={codex_cli or ''}",
            "model_name": "gpt-4o-mini" if has_openai_key else "chatgpt-local",
            "env_key_var": "OPENAI_API_KEY" if has_openai_key else None,
            "launch_kind": "app" if chatgpt_app else "url",
            "launch_target": chatgpt_app or "https://chatgpt.com",
        })
    else:
        tools.append({
            "tool_id": "chatgpt",
            "name": "ChatGPT",
            "name_en": "ChatGPT",
            "brand_avatar_id": "ai_chatgpt",
            "detected": False,
            "badge_zh": "一键跳转 ChatGPT",
            "badge_en": "Open ChatGPT",
            "detail": "chatgpt.com",
            "provider": "local_cli",
            "endpoint_url": "local://chatgpt",
            "model_name": "chatgpt-local",
            "env_key_var": None,
            "launch_kind": "url",
            "launch_target": "https://chatgpt.com",
        })

    # Gemini CLI / Antigravity / Gemini
    if gemini_cli or agy_cli or has_gemini_key:
        tools.append({
            "tool_id": "gemini",
            "name": "Gemini (本地已就绪)",
            "name_en": "Gemini (Local Ready)",
            "brand_avatar_id": "ai_gemini",
            "detected": True,
            "badge_zh": "已检测到 Gemini CLI" if gemini_cli else ("已检测到本地 agy CLI" if agy_cli else "已检测到 GEMINI_API_KEY"),
            "badge_en": "Gemini CLI detected" if gemini_cli else ("Local agy CLI detected" if agy_cli else "GEMINI_API_KEY detected"),
            "detail": Path(gemini_cli).name if gemini_cli else (Path(agy_cli).name if agy_cli else "GEMINI_API_KEY"),
            "provider": "openai_compatible" if has_gemini_key else "local_cli",
            "endpoint_url": "https://generativelanguage.googleapis.com/v1beta/openai" if has_gemini_key else f"local://gemini?path={gemini_cli or agy_cli or ''}",
            "model_name": "gemini-2.5-flash",
            "env_key_var": "GEMINI_API_KEY" if os.environ.get("GEMINI_API_KEY") else ("GOOGLE_API_KEY" if has_gemini_key else None),
            "launch_kind": "url",
            "launch_target": "https://gemini.google.com",
        })
    else:
        tools.append({
            "tool_id": "gemini",
            "name": "Gemini",
            "name_en": "Gemini",
            "brand_avatar_id": "ai_gemini",
            "detected": False,
            "badge_zh": "一键跳转 Gemini",
            "badge_en": "Open Gemini",
            "detail": "gemini.google.com",
            "provider": "local_cli",
            "endpoint_url": "local://gemini",
            "model_name": "gemini-local",
            "env_key_var": None,
            "launch_kind": "url",
            "launch_target": "https://gemini.google.com",
        })

    # DeepSeek (auto-detected env key or instant jump)
    tools.append({
        "tool_id": "deepseek",
        "name": "DeepSeek (本地 Key 免填)" if has_deepseek_key else "DeepSeek",
        "name_en": "DeepSeek (Local Env Key)" if has_deepseek_key else "DeepSeek",
        "brand_avatar_id": "ai_deepseek",
        "detected": has_deepseek_key,
        "badge_zh": "已自动识别 DEEPSEEK_API_KEY" if has_deepseek_key else "一键跳转 DeepSeek",
        "badge_en": "DEEPSEEK_API_KEY detected" if has_deepseek_key else "Open DeepSeek",
        "detail": "DEEPSEEK_API_KEY" if has_deepseek_key else "chat.deepseek.com",
        "provider": "openai_compatible" if has_deepseek_key else "local_cli",
        "endpoint_url": "https://api.deepseek.com/v1" if has_deepseek_key else "local://deepseek",
        "model_name": "deepseek-chat",
        "env_key_var": "DEEPSEEK_API_KEY" if has_deepseek_key else None,
        "launch_kind": "url",
        "launch_target": "https://chat.deepseek.com",
    })

    # Detected tools first!
    tools.sort(key=lambda item: (not item["detected"],))
    return tools


def find_discovered_tool(tool_id: str) -> dict[str, Any] | None:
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
