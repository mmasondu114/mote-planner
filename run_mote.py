"""Unified entry point for Mote Planner (Embedded FastAPI + Pure PySide6 Desktop App)."""

from __future__ import annotations

import ctypes
import os
import socket
import sys
import threading
import time
from pathlib import Path

ROOT_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import httpx
import uvicorn
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from backend.app.main import create_app
from desktop.main_window import MoteMainWindow
from desktop.ui import apply_theme


def _resolve_db_path() -> str | None:
    explicit = os.environ.get("MOTE_DB_PATH")
    if explicit:
        return explicit
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MotePlanner"
        base.mkdir(parents=True, exist_ok=True)
        db_file = base / "mote_planner.db"
        os.environ["MOTE_DB_PATH"] = str(db_file)
        return str(db_file)
    return None


def _pick_free_port(preferred: int = 8765) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])


def _start_backend_server(port: int, db_path: str | None) -> tuple[uvicorn.Server, threading.Thread]:
    app = create_app(db_path=db_path)
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
        log_config=None,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True, name="mote-backend")
    thread.start()

    deadline = time.monotonic() + 15.0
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
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MoteStudio.MotePlanner.1")
        except Exception:
            pass

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("Mote Planner")
    qt_app.setOrganizationName("MoteStudio")
    apply_theme(qt_app)

    icon_path = ROOT_DIR / "assets" / "mote.ico"
    if icon_path.exists():
        qt_app.setWindowIcon(QIcon(str(icon_path)))

    try:
        db_path = _resolve_db_path()
        preferred_port = int(os.environ.get("MOTE_PORT", "8765"))
        port = _pick_free_port(preferred_port)
        server, _thread = _start_backend_server(port, db_path)
    except Exception as exc:
        QMessageBox.critical(None, "Mote Planner", f"Failed to start local service:\n{exc}")
        return 1

    base_url = f"http://127.0.0.1:{port}"
    window = MoteMainWindow(base_url=base_url)
    if icon_path.exists():
        window.setWindowIcon(QIcon(str(icon_path)))
    window.show()

    try:
        return qt_app.exec()
    finally:
        server.should_exit = True


if __name__ == "__main__":
    raise SystemExit(main())
