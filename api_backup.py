"""Backup and restore of all actions and settings."""
import io
import json
import logging
import uuid
from datetime import datetime

from flask import Blueprint, jsonify, request, send_file

import api_actions
import command_server
import storage as store
from version import __version__

bp = Blueprint("api_backup", __name__)

BACKUP_FORMAT = "winctrl-backup"
BACKUP_VERSION = 1


@bp.get("/api/backup")
def download_backup():
    payload = {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "app_version": __version__,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "actions": store.actions(),
        "settings": store.settings(),
    }
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    name = "winctrl-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json"
    return send_file(io.BytesIO(data), as_attachment=True, download_name=name, mimetype="application/json")


def _clean_actions(raw_actions):
    if not isinstance(raw_actions, list):
        raise ValueError("Backup enthält keine Aktionsliste.")
    cleaned = []
    seen_ids = set()
    for item in raw_actions:
        if not isinstance(item, dict):
            raise ValueError("Backup enthält eine ungültige Aktion.")
        a = dict(item)
        action_id = a.get("id")
        if not isinstance(action_id, str) or not action_id.strip():
            action_id = uuid.uuid4().hex
        if action_id in seen_ids:
            raise ValueError("Backup enthält doppelte Aktions-IDs.")
        seen_ids.add(action_id)
        a["id"] = action_id
        a.setdefault("enabled", False)
        a.setdefault("category", "")
        a.setdefault("timeout_minutes", None)
        a.setdefault("blockly", {"blocks": {"languageVersion": 0, "blocks": []}})
        api_actions.validate(a, cleaned)
        cleaned.append(a)
    return cleaned


def _clean_settings(raw_settings):
    current = store.settings()
    if raw_settings is None:
        return current
    if not isinstance(raw_settings, dict):
        raise ValueError("Backup enthält ungültige Einstellungen.")
    merged = dict(current)
    for key in current:
        if key in raw_settings:
            merged[key] = raw_settings[key]
    return command_server.validate_config(merged)


@bp.post("/api/backup/restore")
def restore_backup():
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        raise ValueError("Backup-Datei ist kein gültiges JSON-Objekt.")
    if "format" in d and d["format"] != BACKUP_FORMAT:
        raise ValueError("Unbekanntes Backup-Format.")
    if "actions" not in d:
        raise ValueError("Backup enthält keine Aktionen.")
    actions = _clean_actions(d["actions"])
    settings = _clean_settings(d.get("settings"))
    with store.LOCK:
        store.write("actions.json", actions)
    command_server.apply(settings)
    logging.info("Backup wiederhergestellt: %d Aktionen", len(actions))
    return jsonify(ok=True, actions=len(actions))
