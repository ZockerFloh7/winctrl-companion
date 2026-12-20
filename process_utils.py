"""Start helper processes on Windows without a flashing console window."""
import subprocess
import sys


def hidden_window_options():
    """Popen options that hide the console window of a helper process.

    Keep stdout/stderr free so callers can still capture output or use pipes.
    """
    if sys.platform != "win32":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0  # SW_HIDE
    return {"creationflags": subprocess.CREATE_NO_WINDOW, "startupinfo": startupinfo}


def hidden_process_options():
    """Popen options for a hidden program whose stdin/stdout/stderr go to NUL."""
    return dict(
        hidden_window_options(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
