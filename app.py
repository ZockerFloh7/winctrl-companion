"""WinCtrl entry point: Flask management app, security headers and tray startup."""
import logging
import secrets
import sys
import threading
import time
import webbrowser

from flask import Flask, jsonify, render_template, request
from waitress import create_server

import api_actions
import api_backup
import api_runs
import api_settings
import api_wizard
import command_server
import discovery
import job_runtime
import log_buffer
import storage as store
from version import __version__
from winctrl_extensions import LAST_SCREENSHOT_FILE, SCREENSHOT_LAST_PATH
# WINCTRL_FEATURE_UPDATE
# WINCTRL_UI_V2

log_buffer.setup_logging()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
ADMIN_KEY = secrets.token_urlsafe(32)

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


@app.context_processor
def inject_version():
    return {"app_version": __version__}


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
    return response


@app.before_request
def protect():
    if request.host not in ("127.0.0.1:5050", "localhost:5050"):
        return jsonify(error="Ungültiger Host"), 403
    if request.method not in ("GET", "HEAD", "OPTIONS") and not secrets.compare_digest(
        request.headers.get("X-WinCtrl-Key", ""), ADMIN_KEY
    ):
        return jsonify(error="Seite neu laden: Sitzungsschlüssel fehlt"), 403


@app.errorhandler(Exception)
def error(error):
    from werkzeug.exceptions import HTTPException

    if isinstance(error, HTTPException):
        code = error.code
        message = error.description
    elif isinstance(error, (ValueError, KeyError, TypeError)):
        code = 400
        message = str(error)
    else:
        code = 500
        message = "Interner Serverfehler. Details stehen im Log."
    if code >= 500:
        logging.exception("Anfrage fehlgeschlagen")
    else:
        logging.warning("Anfrage abgelehnt (%s): %s", code, error)
    return jsonify(error=message), code


app.register_blueprint(api_actions.bp)
app.register_blueprint(api_backup.bp)
app.register_blueprint(api_runs.bp)
app.register_blueprint(api_settings.bp)
app.register_blueprint(api_wizard.bp)

# Re-exported for existing imports and tests.
find = api_actions.find
validate = api_actions.validate
tray_status_text = job_runtime.tray_status_text


@app.get("/")
def home():
    return render_template("index.html", admin_key=ADMIN_KEY)


@app.get("/settings")
def settings_page():
    return render_template("settings.html", admin_key=ADMIN_KEY)


@app.get("/editor/<action_id>")
def editor(action_id):
    return render_template("editor.html", admin_key=ADMIN_KEY, action=api_actions.find(action_id))


def open_browser_on_start(argv=None):
    """Open the management page only on a manual start, not from Windows autostart."""
    args = sys.argv if argv is None else argv
    return "--autostart" not in args


def tray_tooltip(icon, status_text=None, pause=time.sleep):
    """Keep the tray tooltip in sync with the running action."""
    status_text = status_text or job_runtime.tray_status_text
    while True:
        try:
            title = status_text()
            if icon.title != title:
                icon.title = title
        except Exception:
            logging.exception("Tray-Tooltip konnte nicht aktualisiert werden")
        pause(1)


def tray_setup(icon, status_text=None):
    """Show the icon and start the tooltip thread.

    pystray shows the icon by itself only with the default setup callback.
    A custom setup callback must set visible explicitly.
    """
    icon.visible = True
    threading.Thread(target=tray_tooltip, args=(icon, status_text), daemon=True).start()


def main():
    import pystray
    from PIL import Image, ImageDraw

    admin = create_server(app, host="127.0.0.1", port=5050, threads=6)
    threading.Thread(target=admin.run, daemon=True).start()
    try:
        command_server.apply(store.settings())
    except Exception:
        logging.exception("Kommandoserver nicht gestartet; Einstellungen öffnen")

    icon_path = store.BASE / "assets" / "tray.ico"

    if not icon_path.exists():
        logging.warning("Tray-Icon nicht gefunden: %s – verwende Fallback", icon_path)

    def home(icon=None, item=None):
        webbrowser.open("http://127.0.0.1:5050/")

    tray = pystray.Icon(
        "WinCtrl",
        Image.open(icon_path) if icon_path.exists() else Image.new("RGBA", (64, 64), (59, 130, 246, 255)),
        "WinCtrl",
        menu=pystray.Menu(
            pystray.MenuItem("Konfiguration öffnen", home, default=True),
            pystray.MenuItem("Einstellungen", lambda icon, item: webbrowser.open("http://127.0.0.1:5050/settings")),
            pystray.MenuItem("Beenden", lambda icon, item: icon.stop()),
        ),
    )

    try:
        if open_browser_on_start():
            home()
        tray.run(setup=tray_setup)
    finally:
        with job_runtime.active_process_lock:
            proc = job_runtime.active_process
            if proc and proc.poll() is None:
                try:
                    proc.kill()
                except Exception:
                    pass
        discovery.stop()
        srv = command_server.server
        if srv:
            srv.shutdown()
            srv.server_close()
        admin.close()
        logging.shutdown()


if __name__ == "__main__":
    main()
