"""Action management routes: list, create, update, delete, export, import."""
import io
import json
import logging
import re
import uuid

from flask import Blueprint, jsonify, request, send_file
from werkzeug.exceptions import NotFound

import storage as store
from winctrl_extensions import SCREENSHOT_LAST_PATH

bp = Blueprint("api_actions", __name__)


def find(action_id):
    a = next((x for x in store.actions() if x["id"] == action_id), None)
    if not a:
        raise NotFound("Aktion nicht gefunden")
    return a


def validate(a, others):
    a["name"] = str(a.get("name", "")).strip()
    a["trigger"] = str(a.get("trigger", "")).strip()
    if not a["name"]:
        raise ValueError("Name darf nicht leer sein")

    # If trigger is empty or doesn't start with '/', normalize or validate
    if not a["trigger"]:
        raise ValueError("Trigger darf nicht leer sein (z.B. /netflix)")
    if not a["trigger"].startswith("/"):
        a["trigger"] = "/" + a["trigger"]

    if not re.fullmatch(r"/[A-Za-z0-9_/-]+", a["trigger"]):
        raise ValueError("Trigger muss mit / beginnen und darf nur Buchstaben, Ziffern, Unterstrich und Bindestrich enthalten (z.B. /netflix)")
    if any(x["id"] != a["id"] and x.get("trigger") == a["trigger"] for x in others):
        raise ValueError("Trigger schon vergeben")
    if not isinstance(a.get("enabled"), bool):
        raise ValueError("Aktiv muss ein boolescher Wert sein")
    if not isinstance(a.get("blockly"), dict):
        raise ValueError("Ungültiger Workspace")

    category = str(a.get("category", "")).strip()
    a["category"] = category if category in {"", "blue", "green", "yellow", "orange", "red", "purple"} else ""
    a.pop("tags", None)
    if a["trigger"] == "/ping":
        raise ValueError("/ping ist für die Verbindungsprüfung reserviert.")
    if a["trigger"] == SCREENSHOT_LAST_PATH:
        raise ValueError(SCREENSHOT_LAST_PATH + " ist für den Abruf des letzten Screenshots reserviert.")
    raw_to = a.get("timeout_minutes")
    if raw_to is None or str(raw_to).strip() == "":
        a["timeout_minutes"] = None
    else:
        try:
            val = int(raw_to)
            a["timeout_minutes"] = max(1, min(120, val))
        except Exception:
            a["timeout_minutes"] = 1
    a.pop("hotkey", None)


@bp.get("/api/actions")
def actions():
    return jsonify(store.actions())


@bp.post("/api/actions")
def create():
    d = request.get_json() or {}
    with store.LOCK:
        all_actions = store.actions()
        raw_to = d.get("timeout_minutes")
        to_min = int(raw_to) if raw_to is not None and str(raw_to).strip() != "" else None
        a = dict(
            id=uuid.uuid4().hex,
            name=d.get("name", "Neue Aktion"),
            category=d.get("category", ""),
            trigger=d.get("trigger", ""),
            enabled=False,
            timeout_minutes=to_min,
            blockly=d.get("blockly", {"blocks": {"languageVersion": 0, "blocks": [{"type": "winctrl_when", "x": 50, "y": 50}]}}),
        )
        validate(a, all_actions)
        all_actions.append(a)
        store.write("actions.json", all_actions)
    logging.info("Neue Aktion erstellt: %s (%s)", a["name"], a["trigger"])
    return jsonify(a), 201


@bp.put("/api/actions/<action_id>")
def update(action_id):
    d = request.get_json() or {}
    with store.LOCK:
        a = find(action_id)
        all_actions = store.actions()
        for k in ("name", "trigger", "enabled", "blockly", "category"):
            if k in d:
                a[k] = d[k]
        if "timeout_minutes" in d:
            raw_to = d["timeout_minutes"]
            a["timeout_minutes"] = int(raw_to) if raw_to is not None and str(raw_to).strip() != "" else None

        validate(a, all_actions)
        store.write("actions.json", [a if x["id"] == action_id else x for x in all_actions])
    logging.info("Aktion gespeichert: %s; trigger=%s; timeout=%s; aktiv=%s", a["name"], a["trigger"], a.get("timeout_minutes"), a["enabled"])
    return jsonify(ok=True)


@bp.delete("/api/actions/<action_id>")
def delete(action_id):
    with store.LOCK:
        a = find(action_id)
        store.write("actions.json", [x for x in store.actions() if x["id"] != action_id])
    logging.info("Aktion gelöscht: %s", a["name"])
    return jsonify(ok=True)


@bp.get("/api/actions/<action_id>/export")
def export(action_id):
    return send_file(
        io.BytesIO(json.dumps(find(action_id), ensure_ascii=False, indent=2).encode()),
        as_attachment=True,
        download_name="aktion.winaction.json",
        mimetype="application/json",
    )


@bp.post("/api/actions/import")
def import_action():
    d = request.get_json() or {}
    with store.LOCK:
        all_actions = store.actions()
        raw_to = d.get("timeout_minutes")
        to_min = int(raw_to) if raw_to is not None and str(raw_to).strip() != "" else None

        imp_trigger = d.get("trigger", "").strip()
        if not imp_trigger or not imp_trigger.startswith("/"):
            imp_trigger = "/" + imp_trigger.lstrip("/") if imp_trigger else f"/import_{uuid.uuid4().hex[:6]}"

        # avoid collision on import
        base_trig = imp_trigger
        counter = 1
        while any(x.get("trigger") == imp_trigger for x in all_actions):
            imp_trigger = f"{base_trig}_{counter}"
            counter += 1

        a = dict(
            id=uuid.uuid4().hex,
            name=d.get("name", "Importierte Aktion"),
            category=d.get("category", ""),
            trigger=imp_trigger,
            enabled=False,
            timeout_minutes=to_min,
            blockly=d.get("blockly", d),
        )
        validate(a, all_actions)
        all_actions.append(a)
        store.write("actions.json", all_actions)
    return jsonify(ok=True)
