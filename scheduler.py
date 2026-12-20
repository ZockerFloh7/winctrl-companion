"""Time-based action triggers: run an action daily at HH:MM on selected weekdays."""


def normalize(schedule):
    """Return {'time': 'HH:MM' or '', 'days': sorted weekday numbers 0=Monday..6=Sunday}."""
    if schedule in (None, ""):
        return {"time": "", "days": []}
    if not isinstance(schedule, dict):
        raise ValueError("Zeitplan muss ein Objekt sein.")
    time_text = str(schedule.get("time", "") or "").strip()
    days = schedule.get("days", [])
    if days is None:
        days = []
    if not isinstance(days, list):
        raise ValueError("Tage müssen eine Liste sein (0=Montag bis 6=Sonntag).")
    clean_days = []
    for day in days:
        if isinstance(day, bool) or not isinstance(day, int) or not 0 <= day <= 6:
            raise ValueError("Tage müssen ganze Zahlen von 0 (Montag) bis 6 (Sonntag) sein.")
        if day not in clean_days:
            clean_days.append(day)
    if time_text:
        parts = time_text.split(":")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise ValueError("Uhrzeit muss im Format HH:MM sein, z.B. 07:30.")
        hour, minute = int(parts[0]), int(parts[1])
        if not 0 <= hour <= 23 or not 0 <= minute <= 59:
            raise ValueError("Uhrzeit muss gültig sein (00:00 bis 23:59).")
        time_text = f"{hour:02d}:{minute:02d}"
    return {"time": time_text, "days": sorted(clean_days)}


def due_actions(actions, now, last_runs):
    """Actions that are due at now (datetime) and did not run in this minute yet."""
    current = now.strftime("%H:%M")
    stamp = now.strftime("%Y-%m-%d %H:%M")
    result = []
    for action in actions:
        if not action.get("enabled"):
            continue
        schedule = normalize(action.get("schedule"))
        if not schedule["time"] or schedule["time"] != current:
            continue
        if schedule["days"] and now.weekday() not in schedule["days"]:
            continue
        if last_runs.get(action["id"]) == stamp:
            continue
        result.append(action)
    return result
