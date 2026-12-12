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

BRAND_MODELS: dict[str, list[str]] = {
    "ai_chatgpt": ["gpt-6.2-astra", "gpt-5.3-codex", "gpt-5.2-codex", "o3", "gpt-4o", "gpt-4o-mini"],
    "ai_gemini": ["gemini-4-neon-high", "gemini-4-neon-medium", "gemini-3.8-flash-high", "gemini-2.5-pro", "gemini-2.5-flash"],
    "ai_claude": ["claude-opus-5-5-high", "claude-sonnet-5-5-high", "claude-sonnet-4-5", "claude-opus-4-5", "claude-haiku-4-5"],
    "ai_deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "ai_grok": ["grok-3", "grok-3-mini"],
    "ai_kimi": ["kimi-k2", "moonshot-v1-32k"],
    "ai_glm": ["glm-4.5", "glm-4-plus"],
    "ai_qwen": ["qwen-max", "qwen-plus"],
    "ai_doubao": ["doubao-1.5-pro", "doubao-pro-32k"],
    "ai_minimax": ["MiniMax-M1", "MiniMax-Text-01"],
}


def _read_codex_default_model() -> str:
    cfg = Path.home() / ".codex" / "config.toml"
    if not cfg.is_file():
        return "gpt-6.2-astra"
    try:
        text = cfg.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'^\s*model\s*=\s*"([^"]+)"', text, re.M)
        if m and m.group(1).strip():
            return m.group(1).strip()
    except OSError:
        pass
    return "gpt-6.2-astra"


def _discover_agy_models(agy_cli: str | None) -> list[dict[str, str]]:
    """Fetch real available models from the user's local agy subscription (cached 5 min, 3s timeout)."""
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
    except Exception:
        return list(_AGY_MODELS_CACHE[1])


def list_model_catalog() -> dict[str, list[str]]:
    """Return selectable models per avatar/brand, enriched with live local Codex & agy subscription models."""
    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    agy_cli = _find_cli("agy", "agy.exe", extra_paths=(local_app / "agy" / "bin" / "agy.exe",))
    agy_models = [m["id"] for m in _discover_agy_models(agy_cli)]
    codex_default = _read_codex_default_model()

    catalog = {k: list(v) for k, v in BRAND_MODELS.items()}
    if codex_default and codex_default not in catalog["ai_chatgpt"]:
        catalog["ai_chatgpt"].insert(0, codex_default)
    elif codex_default in catalog["ai_chatgpt"]:
        catalog["ai_chatgpt"].remove(codex_default)
        catalog["ai_chatgpt"].insert(0, codex_default)

    if agy_models:
        gem = [m for m in agy_models if m.startswith("gemini-")]
        cla = [m for m in agy_models if m.startswith("claude-")]
        if gem:
            catalog["ai_gemini"] = gem + [m for m in catalog["ai_gemini"] if m not in gem]
        if cla:
            catalog["ai_claude"] = cla + [m for m in catalog["ai_claude"] if m not in cla]
    return catalog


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

    codex_model = _read_codex_default_model()
    agy_models = [m["id"] for m in _discover_agy_models(agy_cli)]
    agy_claude_model = next((m for m in agy_models if m.startswith("claude-sonnet")), None) or next(
        (m for m in agy_models if m.startswith("claude-")), "claude-sonnet-4-5"
    )
    agy_gemini_model = next((m for m in agy_models if m.startswith("gemini-4-neon-high")), None) or next(
        (m for m in agy_models if m.startswith("gemini-")), "gemini-2.5-pro"
    )

    tools: list[dict[str, Any]] = []

    # Claude Code / Claude
    if claude_cli:
        tools.append({
            "tool_id": "claude_code",
            "name": "Claude Code (本地订阅)",
            "name_en": "Claude Code (Local Plan)",
            "brand_avatar_id": "ai_claude",
            "detected": True,
            "badge_zh": "本机订阅套餐 · Claude CLI",
            "badge_en": "Local Plan · Claude CLI",
            "detail": Path(claude_cli).name,
            "provider": "local_cli",
            "endpoint_url": f"local://claude?path={claude_cli}",
            "model_name": "claude-sonnet-4-5",
            "env_key_var": None,
            "launch_kind": "app" if claude_app else "url",
            "launch_target": claude_app or "https://claude.ai",
        })
    elif claude_app or agy_cli or has_anthropic_key:
        via_txt = (
            "本机订阅套餐 · agy CLI" if agy_cli
            else ("已检测到 ANTHROPIC_API_KEY" if has_anthropic_key else "已检测到 Claude 桌面端")
        )
        via_en = (
            "Local Plan · agy CLI" if agy_cli
            else ("ANTHROPIC_API_KEY detected" if has_anthropic_key else "Claude Desktop detected")
        )
        tools.append({
            "tool_id": "claude_code",
            "name": "Claude (本地订阅)" if agy_cli else "Claude",
            "name_en": "Claude (Local Plan)" if agy_cli else "Claude",
            "brand_avatar_id": "ai_claude",
            "detected": True,
            "badge_zh": via_txt,
            "badge_en": via_en,
            "detail": Path(agy_cli).name if agy_cli else ("ANTHROPIC_API_KEY" if has_anthropic_key else "Claude Desktop"),
            "provider": "local_cli" if agy_cli else ("anthropic_compatible" if has_anthropic_key else "local_cli"),
            "endpoint_url": f"local://agy?path={agy_cli}" if agy_cli else ("https://api.anthropic.com/v1" if has_anthropic_key else "local://claude"),
            "model_name": agy_claude_model if agy_cli else "claude-sonnet-4-5",
            "env_key_var": None if agy_cli else ("ANTHROPIC_API_KEY" if has_anthropic_key else None),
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
            "model_name": "claude-sonnet-4-5",
            "env_key_var": None,
            "launch_kind": "url",
            "launch_target": "https://claude.ai",
        })

    # OpenAI Codex
    if codex_cli or codex_app:
        tools.append({
            "tool_id": "codex",
            "name": "Codex (本地订阅)",
            "name_en": "Codex (Local Plan)",
            "brand_avatar_id": "ai_chatgpt",
            "detected": True,
            "badge_zh": "本机订阅套餐 · Codex CLI" if codex_cli else "已检测到 Codex 应用",
            "badge_en": "Local Plan · Codex CLI" if codex_cli else "Codex App detected",
            "detail": f"{codex_model} · {Path(codex_cli).name}" if codex_cli else "OpenAI Codex",
            "provider": "local_cli",
            "endpoint_url": f"local://codex?path={codex_cli or ''}",
            "model_name": codex_model,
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
            "model_name": codex_model,
            "env_key_var": None,
            "launch_kind": "url",
            "launch_target": "https://chatgpt.com/codex",
        })

    # ChatGPT Desktop / OpenAI
    if chatgpt_app or has_openai_key:
        tools.append({
            "tool_id": "chatgpt",
            "name": "ChatGPT (本地订阅)" if (chatgpt_app and codex_cli and not has_openai_key) else ("ChatGPT 桌面端" if chatgpt_app else "ChatGPT (环境变量 Key)"),
            "name_en": "ChatGPT (Local Plan)" if (chatgpt_app and codex_cli and not has_openai_key) else ("ChatGPT Desktop" if chatgpt_app else "ChatGPT (Env Key)"),
            "brand_avatar_id": "ai_chatgpt",
            "detected": True,
            "badge_zh": "本机订阅套餐 · Codex 桥接" if (codex_cli and not has_openai_key) else ("已检测到 OPENAI_API_KEY" if has_openai_key else "已检测到 ChatGPT 桌面端"),
            "badge_en": "Local Plan · via Codex" if (codex_cli and not has_openai_key) else ("OPENAI_API_KEY detected" if has_openai_key else "ChatGPT Desktop detected"),
            "detail": f"{codex_model} · ChatGPT" if (codex_cli and not has_openai_key) else ("OPENAI_API_KEY" if has_openai_key else "OpenAI.ChatGPT-Desktop"),
            "provider": "openai_compatible" if has_openai_key else "local_cli",
            "endpoint_url": "https://api.openai.com/v1" if has_openai_key else f"local://codex?path={codex_cli or ''}",
            "model_name": "gpt-4o-mini" if has_openai_key else codex_model,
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
            "endpoint_url": "local://codex",
            "model_name": codex_model,
            "env_key_var": None,
            "launch_kind": "url",
            "launch_target": "https://chatgpt.com",
        })

    # Gemini CLI / Antigravity / Gemini
    if gemini_cli or agy_cli or has_gemini_key:
        use_agy = bool(agy_cli and not has_gemini_key and not gemini_cli)
        tools.append({
            "tool_id": "gemini",
            "name": "Gemini (本地订阅)" if (gemini_cli or agy_cli) else "Gemini (环境变量 Key)",
            "name_en": "Gemini (Local Plan)" if (gemini_cli or agy_cli) else "Gemini (Env Key)",
            "brand_avatar_id": "ai_gemini",
            "detected": True,
            "badge_zh": "本机订阅套餐 · Gemini CLI" if gemini_cli else ("本机订阅套餐 · agy CLI" if use_agy else "已检测到 GEMINI_API_KEY"),
            "badge_en": "Local Plan · Gemini CLI" if gemini_cli else ("Local Plan · agy CLI" if use_agy else "GEMINI_API_KEY detected"),
            "detail": f"{agy_gemini_model} · agy.exe" if use_agy else (Path(gemini_cli).name if gemini_cli else "GEMINI_API_KEY"),
            "provider": "openai_compatible" if has_gemini_key else "local_cli",
            "endpoint_url": "https://generativelanguage.googleapis.com/v1beta/openai" if has_gemini_key else (
                f"local://gemini?path={gemini_cli}" if gemini_cli else f"local://agy?path={agy_cli or ''}"
            ),
            "model_name": agy_gemini_model if use_agy else "gemini-2.5-flash",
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

    # A desktop app can be launched without providing a callable model.
    connectable = {
        "claude_code": bool(claude_cli or agy_cli or has_anthropic_key),
        "codex": bool(codex_cli),
        "chatgpt": bool(has_openai_key or (chatgpt_app and codex_cli)),
        "gemini": bool(gemini_cli or agy_cli or has_gemini_key),
        "deepseek": has_deepseek_key,
    }
    for tool in tools:
        tool["can_connect"] = connectable[tool["tool_id"]]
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
