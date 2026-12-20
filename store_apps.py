"""Installed Microsoft Store apps (AppUserModelIds from the Start menu)."""
import json
import re
import subprocess
import threading
import time

from process_utils import hidden_window_options

CACHE_SECONDS = 300
APP_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*![A-Za-z0-9][A-Za-z0-9._-]*$")

_cache = {"time": 0.0, "apps": []}
_lock = threading.Lock()


def parse_apps(raw):
    """Filter Get-StartApps output to Store apps (AppIDs with '!') and sort by name."""
    if not raw or not str(raw).strip():
        return []
    data = json.loads(raw)
    if isinstance(data, dict):
        data = [data]
    apps = {}
    for item in data or []:
        if not isinstance(item, dict):
            continue
        app_id = str(item.get("AppID") or item.get("AppId") or "").strip()
        name = str(item.get("Name") or "").strip()
        if not APP_ID.fullmatch(app_id):
            continue
        apps.setdefault(app_id, name or app_id)
    return [{"id": app_id, "name": apps[app_id]} for app_id in sorted(apps, key=lambda i: apps[i].casefold())]


def list_apps(refresh=False):
    """Return installed Store apps as [{'id': AppID, 'name': Name}], cached for a while."""
    now = time.monotonic()
    with _lock:
        if not refresh and _cache["apps"] and now - _cache["time"] < CACHE_SECONDS:
            return [dict(a) for a in _cache["apps"]]
    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        **hidden_window_options(),
    )
    if result.returncode != 0:
        raise RuntimeError("Store-Apps konnten nicht gelesen werden: " + (result.stderr or "").strip())
    apps = parse_apps(result.stdout)
    with _lock:
        _cache.update(time=now, apps=apps)
    return [dict(a) for a in apps]


def launch(app_id):
    """Start a Store app via its AppUserModelId, for example 4DF9E0F8.Netflix_...!Netflix.App."""
    app_id = str(app_id or "").strip()
    if not APP_ID.fullmatch(app_id):
        raise ValueError("Bitte eine Store-App aus der Liste wählen.")
    subprocess.Popen(["explorer.exe", "shell:appsFolder\\" + app_id])
