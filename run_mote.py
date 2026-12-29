"""Unified entry point for Mote Planner (Embedded FastAPI + Pure PySide6 Desktop App)."""

from __future__ import annotations

import ctypes
import os
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

ROOT_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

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


def _start_backend_server(port: int, db_path: str | None, auth_token: str | None = None) -> tuple[uvicorn.Server, int]:
    config = uvicorn.Config(create_app(db_path=db_path, auth_token=auth_token), log_level="warning", access_log=False, log_config=None)
    server = uvicorn.Server(config)
    sock = socket.socket()
    try:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True, name="mote-backend")
        thread.start()
        deadline = time.monotonic() + 15
        while thread.is_alive() and time.monotonic() < deadline:
            if server.started:
                return server, port
            time.sleep(0.05)
        raise RuntimeError(f"Mote local backend failed to start on port {port}")
    except BaseException:
        server.should_exit = True
        sock.close()
        raise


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

    icon_path = ROOT_DIR / "assets" / "mote-paper.ico"
    if icon_path.exists():
        qt_app.setWindowIcon(QIcon(str(icon_path)))

    try:
        db_path = _resolve_db_path()
        preferred_port = int(os.environ.get("MOTE_PORT", "8765"))
        api_token = os.environ.get("MOTE_API_TOKEN") or secrets.token_urlsafe(32)
        server, port = _start_backend_server(preferred_port, db_path, api_token)
    except Exception as exc:
        QMessageBox.critical(None, "Mote Planner", f"Failed to start local service:\n{exc}")
        return 1

    base_url = f"http://127.0.0.1:{port}"
    window = MoteMainWindow(base_url=base_url, api_token=api_token)
    if icon_path.exists():
        window.setWindowIcon(QIcon(str(icon_path)))
    window.show()

    try:
        return qt_app.exec()
    finally:
        server.should_exit = True


if __name__ == "__main__":
    raise SystemExit(main())
