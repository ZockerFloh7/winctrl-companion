"""Run routes: test run, stop, status and central log."""
import logging
import threading

from flask import Blueprint, jsonify, request

import api_actions
import job_runtime
import storage as store
from log_buffer import log_lock, recent

bp = Blueprint("api_runs", __name__)


@bp.post("/api/actions/<action_id>/test")
def test(action_id):
    a = api_actions.find(action_id)
    d = request.get_json(silent=True) or {}
    if "blockly" in d:
        a["blockly"] = d["blockly"]
    if "timeout_minutes" in d:
        raw = d["timeout_minutes"]
        if raw is None or str(raw).strip() == "":
            a["timeout_minutes"] = None
        else:
            try:
                a["timeout_minutes"] = max(1, min(120, int(raw)))
            except Exception:
                a["timeout_minutes"] = 1
    if "params" in d:
        raw_params = d["params"]
        if isinstance(raw_params, dict):
            a["params"] = {str(k): str(v) for k, v in raw_params.items()}

    with job_runtime.active_process_lock:
        if job_runtime.active_job_id is not None:
            return jsonify(error="Eine andere Aktion läuft bereits"), 409

        jid = job_runtime.new_job(a, "TEST")
        job_runtime.active_job_id = jid
        t = threading.Thread(target=job_runtime.run_worker_process, args=(jid, a, store.settings(), "TEST"), daemon=True)
        t.start()

    return jsonify(id=jid), 202


@bp.post("/api/tests/<jid>/stop")
def stop_test(jid):
    with job_runtime.active_process_lock:
        if (job_runtime.active_job_id == jid and job_runtime.active_process is not None
                and job_runtime.active_process.poll() is None):
            job_runtime.emit(jid, "WARNING", "Force-Stop (Beenden) durch Benutzer angefordert …")
            try:
                job_runtime.active_process.kill()
                job_runtime.emit(jid, "WARNING", "Prozess wurde hart beendet (SIGKILL/TerminateProcess).")
            except Exception as e:
                job_runtime.emit(jid, "ERROR", f"Fehler beim Beenden: {e}")

            with job_runtime.jobs_lock:
                if jid in job_runtime.jobs:
                    job_runtime.jobs[jid]["state"] = "stopped"
                    job_runtime.jobs[jid]["error"] = "Vom Benutzer abgebrochen"
            return jsonify(ok=True)

    with job_runtime.jobs_lock:
        if jid in job_runtime.jobs and job_runtime.jobs[jid]["state"] in ("starting", "running"):
            job_runtime.jobs[jid]["state"] = "stopped"
            job_runtime.jobs[jid]["error"] = "Abgebrochen"
            return jsonify(ok=True)

    return jsonify(error="Kein laufender Test mit dieser ID"), 404


@bp.get("/api/tests/<jid>")
def status(jid):
    with job_runtime.jobs_lock:
        j = job_runtime.jobs.get(jid)
        if not j:
            return jsonify(error="Lauf nicht gefunden"), 404
        result = {k: v for k, v in j.items() if k != "logs"}
        result["logs"] = list(j["logs"])
        return jsonify(result)


@bp.get("/api/logs")
def logs():
    with log_lock:
        return jsonify(list(recent))
