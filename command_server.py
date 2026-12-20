"""HTTP command server for ioBroker and other LAN clients."""
import json
import logging
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import discovery
import network_policy
import storage as store
from winctrl_extensions import LAST_SCREENSHOT_FILE, SCREENSHOT_CONTENT_TYPES, SCREENSHOT_LAST_PATH


def security_headers():
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
    }


def screenshot_marker():
    """Modification time of the last-screenshot pointer, None if there is none yet."""
    try:
        return os.stat(store.DATA / LAST_SCREENSHOT_FILE).st_mtime_ns
    except OSError:
        return None


def screenshot_since(marker):
    """Metadata of a screenshot saved after marker was taken, else None."""
    current = screenshot_marker()
    if current is None or current == marker:
        return None
    try:
        info = store.read(LAST_SCREENSHOT_FILE, {})
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict):
        return None
    return {"url": SCREENSHOT_LAST_PATH, "time": info.get("time"),
            "width": info.get("width"), "height": info.get("height")}


class CommandServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        import job_runtime
        try:
            c = self.server.config
            p = urlsplit(self.path)
            peer = self.client_address[0]
            try:
                permitted = network_policy.allowed(peer, c)
            except ValueError:
                permitted = False
            if not permitted:
                network_policy.observe(peer, False, False)
                return self.reply_json(403, {"status": 0, "status_text": "failed", "response": "IP nicht freigegeben", "error": "IP nicht freigegeben"})
            auth = self.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else parse_qs(p.query).get("token", [""])[0]
            authenticated = bool(c.get("token")) and secrets.compare_digest(token, c["token"])
            network_policy.observe(peer, True, authenticated)
            if not authenticated:
                return self.reply_json(403, {"status": 0, "status_text": "failed", "response": "Unauthorized", "error": "Unauthorized"})
            if p.path == "/ping":
                return self.reply_json(200, {"service": "winctrl", "response": "pong", "status_text": "pong"})
            if p.path == SCREENSHOT_LAST_PATH:
                return self.send_last_screenshot()

            a = next((x for x in store.actions() if x.get("enabled") and x.get("trigger") and x["trigger"] == p.path), None)
            if not a:
                return self.reply_json(404, {"status": 0, "status_text": "failed", "response": "Unbekannte oder deaktivierte Aktion", "error": "Not Found"})
            params = {k: v[-1] for k, v in parse_qs(p.query, keep_blank_values=True).items()}
            a = dict(a, params=params)

            with job_runtime.active_process_lock:
                if job_runtime.active_job_id is not None:
                    return self.reply_json(409, {"status": 1, "status_text": "running", "response": "Aktion läuft bereits", "error": "Conflict"})
                jid = job_runtime.new_job(a, "HTTP")
                job_runtime.active_job_id = jid

            marker = screenshot_marker()
            job_runtime.run_worker_process(jid, a, c, "HTTP")
            with job_runtime.jobs_lock:
                j = job_runtime.jobs[jid]
                failed = j["state"] in ("error", "stopped")
                err_text = j["error"] or ""
                ret_val = j["return_value"]

            if failed:
                payload = {
                    "status": 0,
                    "status_text": "failed",
                    "response": err_text or "Ausführungsfehler",
                    "error": err_text
                }
                self.reply_json(500, payload)
            else:
                payload = {
                    "status": 2,
                    "status_text": "success",
                    "response": ret_val if ret_val else "OK",
                    "return_value": ret_val
                }
                # Tells the client (ioBroker adapter) to fetch the new image from /screenshot/last.
                shot = screenshot_since(marker)
                if shot:
                    payload["screenshot"] = shot
                self.reply_json(200, payload)

        except Exception as e:
            logging.exception("HTTP-Fehler")
            self.reply_json(500, {"status": 0, "status_text": "failed", "response": str(e), "error": str(e)})

    def send_last_screenshot(self):
        # Only the file recorded by the screenshot block is served, never a path from the request.
        data = info = None
        try:
            info = store.read(LAST_SCREENSHOT_FILE, {})
            path = str(info.get("path", "")) if isinstance(info, dict) else ""
            content_type = SCREENSHOT_CONTENT_TYPES.get(os.path.splitext(path)[1].lower())
            if path and content_type:
                with open(path, "rb") as f:
                    data = f.read()
        except (OSError, ValueError):
            data = None
        if data is None:
            return self.reply_json(404, {"status": 0, "status_text": "failed", "response": "Noch kein Screenshot vorhanden", "error": "Not Found"})
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for name, value in security_headers().items():
            self.send_header(name, value)
        if info.get("time"):
            self.send_header("X-WinCtrl-Screenshot-Time", str(info["time"]))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

    def reply_json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for name, value in security_headers().items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

    def log_message(self, *args):
        pass


server = None
server_thread = None
server_lock = threading.RLock()


def bind(config):
    global server, server_thread
    s = CommandServer((config["host"], config["port"]), Handler)
    s.config = dict(config)
    t = threading.Thread(target=s.serve_forever, daemon=True)
    t.start()
    server = s
    server_thread = t


def validate_config(config):
    """Normalize and check a settings dict. Returns the same dict."""
    if not isinstance(config.get("ip_whitelist_enabled", False), bool):
        raise ValueError("Whitelist-Aktivierung muss wahr oder falsch sein.")
    config["ip_whitelist"] = network_policy.normalize_entries(config.get("ip_whitelist", []))
    config["port"] = int(config["port"])
    config["action_timeout_minutes"] = max(1, int(round(float(config.get("action_timeout_minutes", 1)))))
    if config["host"] not in ("0.0.0.0", "127.0.0.1"):
        raise ValueError("Ungültige Bind-Adresse")
    if not 1 <= config["port"] <= 65535 or config["port"] == 5050:
        raise ValueError("Ungültiger Port")
    if not config["token"]:
        raise ValueError("Token darf nicht leer sein")
    if config["log_level"] not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise ValueError("Ungültiger Log-Level")
    if not 1 <= config["action_timeout_minutes"] <= 120:
        raise ValueError("Standard-Timeout: 1 bis 120 Minuten")
    return config


def apply(config):
    global server
    validate_config(config)

    with server_lock:
        old = dict(server.config) if server else None
        rebind = old is None or any(old.get(k) != config.get(k) for k in ("host", "port", "token"))
        if rebind:
            if server:
                server.shutdown()
                server.server_close()
                server_thread.join(timeout=2)
                server = None
            try:
                bind(config)
            except Exception:
                if old:
                    try:
                        bind(old)
                    except Exception:
                        logging.exception("Vorherige Bindung konnte nicht wiederhergestellt werden")
                raise
        else:
            # Only log level, timeouts, whitelist or shutdown permission changed.
            server.config = dict(config)
        store.write("settings.json", config)
        logging.getLogger().setLevel(config["log_level"])
        logging.info("Kommandoserver aktiv: %s:%s", config["host"], config["port"])
        discovery.apply(config)
