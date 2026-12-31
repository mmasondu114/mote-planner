"""Non-blocking HTTP client helpers for the native PySide6 Mote desktop app."""

from __future__ import annotations

import base64
from typing import Any, Callable

import httpx
from PySide6.QtCore import QObject, QThread, Signal


class ApiWorker(QThread):
    """Runs a single blocking httpx call off the Qt UI thread."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], Any], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn()
            self.succeeded.emit(result)
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text
            try:
                body = exc.response.json()
                detail = body.get("detail") or detail
            except Exception:
                pass
            self.failed.emit(f"HTTP {exc.response.status_code}: {detail}")
        except Exception as exc:
            self.failed.emit(str(exc))


class MoteApiClient:
    """Typed synchronous httpx wrapper (always invoke via ApiWorker from Qt UI)."""

    def __init__(self, base_url: str = "http://127.0.0.1:8765", timeout: float = 30.0, api_token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._headers = {"X-Mote-Token": api_token} if api_token else {}
        # Skip loading the TLS CA bundle (~130ms/request on Windows) for plain loopback HTTP.
        self._verify = not self.base_url.startswith("http://")

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        read_timeout: float | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        timeout = httpx.Timeout(self.timeout, read=read_timeout or self.timeout)
        # Retry only connection setup. Never replay a request after any bytes were sent.
        transport = httpx.HTTPTransport(verify=self._verify, trust_env=False, retries=1)
        with httpx.Client(timeout=timeout, trust_env=False, transport=transport) as client:
            resp = client.request(
                method,
                url,
                headers=self._headers,
                json=json,
                params=params,
                files=files,
                data=data,
            )
            resp.raise_for_status()
            return resp.json()

    # Health & Bootstrap
    def health(self) -> dict[str, Any]:
        return self._request("GET", "/api/health")

    def bootstrap(self) -> dict[str, Any]:
        return self._request("GET", "/api/bootstrap", params={"schema_version": "2"})

    def reset_demo(self, mode: str) -> dict[str, Any]:
        return self._request("POST", "/api/demo/reset", json={"mode": mode}, params={"schema_version": "2"})

    # Tasks
    def list_tasks(self, sort: str = "priority", status: str = "all") -> dict[str, Any]:
        return self._request("GET", "/api/tasks", params={"sort": sort, "status": status})

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/tasks", json=payload)

    @staticmethod
    def _task_version(value: str | None) -> dict[str, str]:
        return {"expected_updated_at": value} if value is not None else {}

    def update_task(self, task_id: str, payload: dict[str, Any], *, include_state=False,
                    expected_updated_at: str | None = None) -> dict[str, Any]:
        params = {"include_state": include_state, **self._task_version(expected_updated_at)}
        return self._request("PATCH", f"/api/tasks/{task_id}", json=payload, params=params)

    def delete_task(self, task_id: str, *, expected_updated_at: str | None = None) -> dict[str, Any]:
        return self._request("DELETE", f"/api/tasks/{task_id}", params=self._task_version(expected_updated_at))

    def toggle_complete(self, task_id: str, *, expected_updated_at: str | None = None) -> dict[str, Any]:
        return self._request("POST", f"/api/tasks/{task_id}/complete", params=self._task_version(expected_updated_at))

    def toggle_lock(self, task_id: str, *, expected_updated_at: str | None = None) -> dict[str, Any]:
        return self._request("POST", f"/api/tasks/{task_id}/lock", params=self._task_version(expected_updated_at))

    # Scenario 1: 1-3 Min Onboarding & Multimodal Intake
    def intake_text(
        self,
        text: str,
        *,
        language: str = "zh",
        auto_propose: bool = True,
        agent_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "text": text,
            "language": language,
            "auto_propose": auto_propose,
        }
        if agent_id:
            payload["agent_id"] = agent_id
        return self._request("POST", "/api/intake/text", json=payload, read_timeout=90)

    def intake_voice(
        self,
        transcript: str,
        *,
        duration_sec: float = 5.0,
        language: str = "zh",
        auto_propose: bool = True,
        agent_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "transcript": transcript,
            "duration_sec": duration_sec,
            "language": language,
            "auto_propose": auto_propose,
        }
        if agent_id:
            payload["agent_id"] = agent_id
        return self._request("POST", "/api/intake/voice", json=payload, read_timeout=90)

    def intake_image(
        self,
        filename: str,
        raw_bytes: bytes,
        *,
        hint: str = "",
        from_chat: bool = False,
        message_id: str | None = None,
        language: str = "zh",
        auto_propose: bool = True,
        agent_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "filename": filename or "capture.png",
            "image_base64": base64.b64encode(raw_bytes).decode("ascii"),
            "hint": hint,
            "from_chat": from_chat,
            "message_id": message_id,
            "language": language,
            "auto_propose": auto_propose,
        }
        if agent_id:
            payload["agent_id"] = agent_id
        return self._request("POST", "/api/intake/image", json=payload, read_timeout=120)

    def complete_onboarding(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/onboarding/complete", json=payload)

    def preview_batch(self, drafts, *, source="text", language="zh", start=None, onboarding=None):
        return self._request("POST", "/api/tasks/batch/preview", json={
            "drafts": drafts, "start": start, "onboarding": onboarding, "source": source, "language": language,
        })

    # Scenario 2: Rapid Disruption Replan & Undo
    def quick_replan(
        self,
        signal: str,
        *,
        extra: dict[str, Any] | None = None,
        agent_id: str | None = None,
        language: str = "zh",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"signal": signal, "language": language}
        if extra:
            payload.update(extra)
        if agent_id:
            payload["agent_id"] = agent_id
        return self._request("POST", "/api/replan/quick", json=payload, read_timeout=90)

    def apply_proposal(self, proposal_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/proposals/{proposal_id}/apply")

    def replan_batch(self, proposal_id: str, language: str, edits=None, *, preview_only=False) -> dict[str, Any]:
        return self._request("POST", f"/api/proposals/{proposal_id}/replan", json=edits,
                             params={"language": language, "preview_only": preview_only})

    def dismiss_proposal(self, proposal_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/proposals/{proposal_id}/dismiss")

    def auto_schedule(self) -> dict[str, Any]:
        return self._request("POST", "/api/schedule/auto", read_timeout=90)

    def refresh_proposal(self, proposal_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/proposals/{proposal_id}/refresh", read_timeout=210)

    def undo_schedule(self, expected_proposal_id: str | None = None) -> dict[str, Any]:
        body = {"expected_proposal_id": expected_proposal_id} if expected_proposal_id else None
        return self._request("POST", "/api/schedule/undo", json=body)

    # AI Chat
    def list_messages(self) -> dict[str, Any]:
        return self._request("GET", "/api/chat/messages")

    def send_chat(
        self,
        content: str,
        *,
        input_mode: str = "text",
        message_id: str | None = None,
        agent_id: str | None = None,
        language: str = "zh",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "content": content,
            "input_mode": input_mode,
            "message_id": message_id,
            "language": language,
        }
        if agent_id:
            payload["agent_id"] = agent_id
        return self._request("POST", "/api/chat/send", json=payload, read_timeout=210)

    def clear_chat(self) -> dict[str, Any]:
        return self._request("DELETE", "/api/chat/messages")

    # Scenario 3: Companion Pet
    def get_pet(self) -> dict[str, Any]:
        return self._request("GET", "/api/pet/state")

    def interact_pet(self, action: str) -> dict[str, Any]:
        return self._request("POST", "/api/pet/interact", json={"action": action})

    # Multi-Agent MACP Framework
    def list_agents(self) -> dict[str, Any]:
        return self._request("GET", "/api/agents")

    def discover_agents(self) -> dict[str, Any]:
        return self._request("GET", "/api/agents/discover")

    def get_agent_models(self) -> dict[str, Any]:
        return self._request("GET", "/api/agents/models")

    def quick_connect_agent(self, tool_id: str, model_name: str = "") -> dict[str, Any]:
        payload = {"tool_id": tool_id}
        if model_name:
            payload["model_name"] = model_name
        return self._request("POST", "/api/agents/quick-connect", json=payload, read_timeout=115)

    def launch_local_agent(self, tool_id: str) -> dict[str, Any]:
        return self._request("POST", "/api/agents/launch", json={"tool_id": tool_id})

    def get_protocol(self) -> dict[str, Any]:
        return self._request("GET", "/api/agents/protocol")

    def create_agent(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/agents?connect=true", json=payload, read_timeout=115)

    def update_agent(self, agent_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        query = "?verify=true" if {"model_name", "api_key"} & payload.keys() else ""
        return self._request("PATCH", f"/api/agents/{agent_id}{query}", json=payload, read_timeout=115)

    def activate_agent(self, agent_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/agents/{agent_id}/activate", read_timeout=115)

    def delete_agent(self, agent_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/api/agents/{agent_id}")

    def benchmark_agent(self, agent_id: str) -> dict[str, Any]:
        # Five cases, each with a raw pass and a constrained pass that may retry.
        return self._request("POST", f"/api/agents/{agent_id}/benchmark", read_timeout=600)

    def check_agent(self, agent_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/agents/{agent_id}/check", read_timeout=90)

    # Preferences
    def update_preferences(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", "/api/preferences", json=payload)
