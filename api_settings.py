"""Settings, autostart, client and update routes."""
import json
import logging
import re
import time
import urllib.request

from flask import Blueprint, jsonify, request

import autostart
import command_server
import network_policy
import storage as store
from version import __version__

bp = Blueprint("api_settings", __name__)


@bp.get("/api/settings")
def get_settings():
    with command_server.server_lock:
        srv = command_server.server
        return jsonify(
            settings=store.settings(),
            running=bool(srv),
            active={k: v for k, v in srv.config.items() if k != "token"} if srv else None,
            autostart=autostart.is_autostart_enabled(),
        )


@bp.post("/api/settings")
def put_settings():
    c = store.settings()
    d = request.get_json() or {}
    for k in c:
        if k in d:
            c[k] = d[k]
    command_server.apply(c)
    return jsonify(ok=True)


@bp.get("/api/autostart")
def get_autostart():
    return jsonify(enabled=autostart.is_autostart_enabled())


@bp.post("/api/autostart")
def post_autostart():
    d = request.get_json() or {}
    desired = bool(d.get("enabled", False))
    res = autostart.set_autostart(desired)
    logging.info("Autostart gesetzt: %s", res)
    return jsonify(enabled=res)


@bp.get("/api/clients")
def api_clients():
    return jsonify(network_policy.clients())


RELEASES_URL = "https://api.github.com/repos/ZockerFloh7/winctrl-companion/releases/latest"
UPDATE_CACHE_SECONDS = 3600
_update_cache = {"time": 0.0, "data": None}


def version_tuple(text):
    return tuple(int(x) for x in re.findall(r"\d+", str(text)))


def fetch_latest_release():
    req = urllib.request.Request(RELEASES_URL, headers={
        "User-Agent": f"WinCtrl/{__version__}",
        "Accept": "application/vnd.github+json",
    })
    with urllib.request.urlopen(req, timeout=5) as response:
        data = json.load(response)
    return {
        "tag": str(data.get("tag_name") or ""),
        "url": str(data.get("html_url") or ""),
    }


@bp.get("/api/update-check")
def update_check():
    force = request.args.get("force") == "1"
    now = time.time()
    cached = _update_cache["data"]
    if not force and cached and now - _update_cache["time"] < UPDATE_CACHE_SECONDS:
        return jsonify(cached)
    try:
        release = fetch_latest_release()
    except Exception as e:
        logging.warning("Update-Prüfung fehlgeschlagen: %s", e)
        return jsonify(ok=False, current=__version__, error="GitHub ist nicht erreichbar.")
    tag = release["tag"]
    if not tag:
        return jsonify(ok=False, current=__version__, error="Keine veröffentlichte Version gefunden.")
    latest = tag.lstrip("vV")
    result = {
        "ok": True,
        "current": __version__,
        "latest": latest,
        "url": release["url"],
        "update_available": version_tuple(latest) > version_tuple(__version__),
    }
    _update_cache.update(time=now, data=result)
    return jsonify(result)
