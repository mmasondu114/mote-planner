"""Unified entry point for Mote Planner (Embedded FastAPI + Pure PySide6 Desktop App)."""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import httpx
import uvicorn
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from backend.app.main import create_app
from desktop.main_window import MoteMainWindow
from desktop.ui import apply_theme


def _pick_free_port(preferred: int = 8765) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])


def _start_backend_server(port: int) -> tuple[uvicorn.Server, threading.Thread]:
    app = create_app()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True, name="mote-backend")
    thread.start()

    deadline = time.monotonic() + 12.0
    health_url = f"http://127.0.0.1:{port}/api/health"
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(health_url, timeout=0.5)
            if resp.status_code == 200:
                return server, thread
        except Exception:
            pass
        time.sleep(0.1)

    raise RuntimeError(f"Mote local backend failed to start on {health_url}")


def main() -> int:
    preferred_port = int(os.environ.get("MOTE_PORT", "8765"))
    port = _pick_free_port(preferred_port)
    server, _thread = _start_backend_server(port)
    base_url = f"http://127.0.0.1:{port}"

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("Mote Planner")
    qt_app.setOrganizationName("MoteStudio")
    apply_theme(qt_app)

    window = MoteMainWindow(base_url=base_url)
    window.show()

    try:
        return qt_app.exec()
    finally:
        server.should_exit = True


if __name__ == "__main__":
    raise SystemExit(main())
