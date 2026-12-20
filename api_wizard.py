"""Wizard routes: pointer, screen area, reference images, app list."""
import logging

from flask import Blueprint, jsonify, send_file

import store_apps
import storage as store
import vision
import wizards
from winctrl_extensions import SCREENSHOT_CONTENT_TYPES

bp = Blueprint("api_wizard", __name__)


@bp.get("/api/store-apps")
def store_app_list():
    try:
        return jsonify(apps=store_apps.list_apps())
    except Exception as e:
        logging.warning("Store-Apps konnten nicht geladen werden: %s", e)
        return jsonify(apps=[], error=str(e))


@bp.get("/api/wizard/pointer")
def wizard_pointer():
    try:
        x, y = wizards.pointer_position()
        return jsonify(ok=True, x=x, y=y)
    except Exception as e:
        return jsonify(error=str(e)), 500


@bp.post("/api/wizard/cancel")
def wizard_cancel():
    wizards.cancel_wait()
    return jsonify(ok=True)


@bp.post("/api/wizard/pointer/capture")
def wizard_pointer_capture():
    try:
        x, y = wizards.select_point()
        return jsonify(ok=True, x=x, y=y)
    except wizards.WaitCancelled as e:
        return jsonify(error=str(e)), 409
    except TimeoutError as e:
        return jsonify(error=str(e)), 408
    except Exception as e:
        return jsonify(error=str(e)), 500


@bp.get("/api/wizard/windows")
def wizard_windows():
    try:
        return jsonify(ok=True, titles=wizards.window_titles())
    except Exception as e:
        return jsonify(error=str(e)), 500


@bp.post("/api/wizard/area/capture")
def wizard_area_capture():
    try:
        return jsonify(ok=True, area=wizards.area_text())
    except wizards.WaitCancelled as e:
        return jsonify(error=str(e)), 409
    except TimeoutError as e:
        return jsonify(error=str(e)), 408
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error=str(e)), 500


@bp.get("/api/wizard/images")
def wizard_images():
    return jsonify(ok=True, images=vision.list_references(store.DATA))


@bp.get("/api/wizard/images/<name>")
def wizard_image_file(name):
    try:
        path = vision.reference_file(store.DATA, name)
    except ValueError as e:
        return jsonify(error=str(e)), 404
    response = send_file(path, mimetype=SCREENSHOT_CONTENT_TYPES.get(path.suffix.lower(), "image/png"), max_age=0)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.delete("/api/wizard/images/<name>")
def wizard_image_delete(name):
    try:
        vision.delete_reference(store.DATA, name)
    except ValueError as e:
        return jsonify(error=str(e)), 404
    return jsonify(ok=True)


@bp.post("/api/wizard/image/capture")
def wizard_image_capture():
    try:
        return jsonify(ok=True, path=vision.capture_reference(store.DATA))
    except wizards.WaitCancelled as e:
        return jsonify(error=str(e)), 409
    except TimeoutError as e:
        return jsonify(error=str(e)), 408
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error=str(e)), 500
