"""`python -m app [--no-browser]` — start ACS and open it in the browser."""
import asyncio
import logging
import sys
import threading
import webbrowser

import uvicorn

from .config import HOST, PORT


class _QuietCancel(logging.Filter):
    """Requests cut off by Ctrl+C end with CancelledError; that's expected, not an error."""

    def filter(self, record):
        cancelled = record.exc_info and issubclass(record.exc_info[0], asyncio.CancelledError)
        return not cancelled and "CancelledError" not in record.getMessage()


class Server(uvicorn.Server):
    def handle_exit(self, sig, frame):
        # Browsers keep <video> streams open, so a graceful shutdown would wait
        # forever. Stop renders and sign-in now and exit without waiting.
        from . import claude, render

        render.kill_running()
        claude.login_cancel()
        logging.getLogger("uvicorn.error").addFilter(_QuietCancel())
        self.force_exit = True
        super().handle_exit(sig, frame)


if __name__ == "__main__":
    # Apply a download finished during the previous run, then load the (possibly new) app.
    try:
        from .updates import apply_pending, read_state
        before = read_state()
        apply_pending()
        after = read_state()
        # Files on disk changed: reload this process so the new code actually runs.
        if before.get("phase") == "ready" and after.get("phase") == "idle" and not after.get("error"):
            os_exec = __import__("os").execv
            os_exec(sys.executable, [sys.executable, "-m", "app", *sys.argv[1:]])
    except Exception as e:
        logging.getLogger("autoclip.updates").info("pending update not applied: %s", e)
    url = f"http://{'localhost' if HOST in ('127.0.0.1', '0.0.0.0') else HOST}:{PORT}"
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    print(f"ACS → {url}   (press Ctrl+C to stop)")
    Server(uvicorn.Config("app.main:app", host=HOST, port=PORT)).run()
