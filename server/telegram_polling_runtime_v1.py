"""Own the local Telegram polling child for the API server lifecycle."""
import logging
import os
from pathlib import Path
import subprocess
import sys

log = logging.getLogger(__name__)


def start(app):
    if os.getenv("CRM_TELEGRAM_LOCAL_POLLING_ENABLED", "0") != "1":
        return
    child = getattr(app.state, "telegram_polling_child_v1", None)
    if child is not None and child.poll() is None:
        return
    script = Path(__file__).resolve().with_name("telegram_local_polling.py")
    try:
        app.state.telegram_polling_child_v1 = subprocess.Popen(
            [sys.executable, "-B", "-u", str(script)],
            cwd=str(script.parent.parent),
            stdin=subprocess.DEVNULL,
        )
    except OSError as exc:
        log.error("Telegram polling startup failed: %s", type(exc).__name__)


def shutdown(app):
    child = getattr(app.state, "telegram_polling_child_v1", None)
    if child is None:
        return
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
    app.state.telegram_polling_child_v1 = None
