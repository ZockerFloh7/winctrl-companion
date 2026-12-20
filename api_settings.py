"""Settings, autostart and client routes."""
import logging

from flask import Blueprint, jsonify, request

import autostart
import command_server
import network_policy
import storage as store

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
