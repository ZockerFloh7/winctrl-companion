"""Job state and worker process control for WinCtrl actions."""
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import deque
from datetime import datetime

import storage as store
from process_utils import hidden_window_options

jobs = {}
jobs_lock = threading.RLock()
active_process = None
active_process_lock = threading.RLock()
active_job_id = None


def new_job(action, source):
    with jobs_lock:
        for key in list(jobs):
            if len(jobs) < 50:
                break
            if jobs[key]["state"] in ("done", "error", "stopped"):
                del jobs[key]
        jid = uuid.uuid4().hex
        jobs[jid] = dict(
            id=jid,
            action_id=action["id"],
            state="starting",
            error=None,
            return_value="",
            logs=deque(maxlen=1000),
            seq=0,
            started_at=None,
            finished_at=None,
        )
    return jid


def emit(jid, level, text):
    if level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        level = "INFO"
    with jobs_lock:
        j = jobs[jid]
        j["seq"] += 1
        j["logs"].append(
            dict(
                seq=j["seq"],
                time=datetime.now().isoformat(timespec="milliseconds"),
                level=level,
                message=str(text),
            )
        )
    logging.log(getattr(logging, level), "[%s] %s", jid[:8], text)


def worker_output_lines(proc, output_path):
    if output_path is None:
        yield from proc.stdout
        return
    with open(output_path, "rb") as stream:
        pending = b""
        while True:
            chunk = stream.read(65536)
            if chunk:
                pending += chunk
                while b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    yield line.decode("utf-8", errors="replace")
            elif proc.poll() is not None:
                # Process has exited: perform a final read after observing exit.
                pending += stream.read()
                if pending:
                    yield from pending.decode("utf-8", errors="replace").splitlines()
                break
            else:
                time.sleep(0.05)


def run_worker_process(jid, action, config, source):
    global active_process, active_job_id
    temp_file = None
    stderr_file = None
    worker_dir = None
    output_path = None
    error_path = None
    proc = None
    try:
        with jobs_lock:
            if jobs[jid]["state"] == "stopped":
                return
            jobs[jid].update(state="running", started_at=datetime.now().isoformat())
        emit(jid, "INFO", f"{source} gestartet: {action['name']}")

        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as tf:
            temp_file = tf.name
            json.dump({"action": action, "settings": config, "source": source}, tf, ensure_ascii=False)

        python_exe = sys.executable
        worker_script = str(store.BASE / "worker.py")

        # Bestehende Umgebung erhalten und Python-Worker auf UTF-8 setzen.
        worker_env = os.environ.copy()
        worker_env["PYTHONIOENCODING"] = "utf-8"
        worker_env["PYTHONUNBUFFERED"] = "1"

        worker_command = [python_exe, worker_script, temp_file]
        if getattr(sys, "frozen", False):
            worker_dir = tempfile.TemporaryDirectory(prefix="winctrl_worker_")
            output_path = os.path.join(worker_dir.name, "events.jsonl")
            error_path = os.path.join(worker_dir.name, "stderr.log")
            for path in (output_path, error_path):
                with open(path, "wb"):
                    pass
            worker_command = [python_exe, "--worker", temp_file, output_path, error_path]
        stderr_file = tempfile.TemporaryFile(mode="w+b")
        proc = subprocess.Popen(
            worker_command,
            stdout=subprocess.PIPE,
            stderr=stderr_file,
            text=True,
            encoding="utf-8",
            errors="strict",
            bufsize=1,
            env=worker_env,
            stdin=subprocess.DEVNULL,
            **hidden_window_options(),
        )

        with active_process_lock:
            active_process = proc
            active_job_id = jid
            with jobs_lock:
                stopped = jobs[jid]["state"] == "stopped"
            if stopped:
                proc.kill()

        for line in worker_output_lines(proc, output_path):
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
                if msg.get("type") == "log":
                    emit(jid, msg.get("level", "INFO"), msg.get("message", ""))
                elif msg.get("type") == "error":
                    with jobs_lock:
                        jobs[jid]["state"] = "error"
                        jobs[jid]["error"] = str(msg.get("message", "Ausführung fehlgeschlagen"))
                elif msg.get("type") == "result":
                    ret = msg.get("return_value", "")
                    with jobs_lock:
                        jobs[jid]["return_value"] = str(ret)
                else:
                    emit(jid, "INFO", line)
            except Exception:
                emit(jid, "INFO", line)

        proc.wait()
        stderr_file.seek(0)
        stderr_out = stderr_file.read().decode("utf-8", errors="replace")
        if error_path:
            with open(error_path, "r", encoding="utf-8", errors="replace") as ef:
                stderr_out += ef.read()
        if stderr_out:
            for l in stderr_out.strip().splitlines():
                emit(jid, "DEBUG", f"[stderr] {l}")

        with jobs_lock:
            if jobs[jid]["state"] not in ("stopped", "error"):
                if proc.returncode == 0:
                    emit(jid, "INFO", f"{source} erfolgreich abgeschlossen")
                    jobs[jid]["state"] = "done"
                else:
                    err_msg = f"Worker mit Exit-Code {proc.returncode} beendet"
                    emit(jid, "ERROR", err_msg)
                    jobs[jid]["state"] = "error"
                    jobs[jid]["error"] = err_msg

    except Exception as e:
        emit(jid, "ERROR", str(e))
        logging.exception("Ausführung fehlgeschlagen")
        with jobs_lock:
            jobs[jid].update(state="error", error=str(e))
    finally:
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            if proc.stdout:
                proc.stdout.close()
        if stderr_file is not None:
            stderr_file.close()
        if worker_dir is not None:
            try:
                worker_dir.cleanup()
            except OSError:
                logging.exception('Worker-Temporaerdateien konnten nicht entfernt werden')
        with active_process_lock:
            if active_job_id == jid:
                active_process = None
                active_job_id = None
        if temp_file and os.path.exists(temp_file):
            try:
                os.remove(temp_file)
            except Exception:
                pass
        with jobs_lock:
            jobs[jid]["finished_at"] = datetime.now().isoformat()


def run_action_background(action, source):
    """Start an action in a worker process unless another action is running."""
    global active_process, active_job_id
    with active_process_lock:
        if active_job_id is not None:
            logging.warning("Aktion %s (%s) übersprungen: eine andere Aktion läuft bereits", action.get("name"), source)
            return None
        jid = new_job(action, source)
        active_job_id = jid
    threading.Thread(target=run_worker_process, args=(jid, action, store.settings(), source), daemon=True).start()
    return jid


def tray_status_text():
    """Text for the tray tooltip: shows the running action, or that WinCtrl is ready."""
    with active_process_lock:
        jid = active_job_id
    if not jid:
        return "WinCtrl – bereit"
    with jobs_lock:
        job = dict(jobs.get(jid) or {})
    action = next((a for a in store.actions() if a.get("id") == job.get("action_id")), None)
    name = action.get("name") if action else "Aktion"
    return f"WinCtrl – {name} läuft"
