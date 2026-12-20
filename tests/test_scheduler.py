"""Time schedule helpers and scheduler glue; no real worker start."""
from datetime import datetime
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import scheduler

MONDAY = datetime(2026, 12, 21, 7, 30)


def action(**values):
    base = {"id": "a1", "name": "A", "enabled": True, "schedule": {"time": "07:30", "days": []}}
    base.update(values)
    return base


class NormalizeTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(scheduler.normalize(None), {"time": "", "days": []})
        self.assertEqual(scheduler.normalize(""), {"time": "", "days": []})
        self.assertEqual(scheduler.normalize({"time": "", "days": None}), {"time": "", "days": []})

    def test_time_and_days(self):
        self.assertEqual(scheduler.normalize({"time": "7:05", "days": [4, 0, 4]}), {"time": "07:05", "days": [0, 4]})

    def test_invalid_time(self):
        for value in ("25:00", "07:60", "abc", "7", "7:5:1", "-1:00"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "Uhrzeit"):
                    scheduler.normalize({"time": value})

    def test_invalid_days(self):
        for days in ([-1], [7], ["1"], [True], [1.5], "mo"):
            with self.subTest(days=days):
                with self.assertRaisesRegex(ValueError, "Tage"):
                    scheduler.normalize({"time": "07:00", "days": days})

    def test_not_object(self):
        with self.assertRaisesRegex(ValueError, "Objekt"):
            scheduler.normalize("07:00")


class DueTests(unittest.TestCase):
    def test_due_at_time(self):
        due = scheduler.due_actions([action()], MONDAY, {})
        self.assertEqual([a["id"] for a in due], ["a1"])
        self.assertEqual(scheduler.due_actions([action()], datetime(2026, 12, 21, 7, 31), {}), [])

    def test_disabled_or_empty_schedule(self):
        self.assertEqual(scheduler.due_actions([action(enabled=False)], MONDAY, {}), [])
        self.assertEqual(scheduler.due_actions([action(schedule={"time": "", "days": []})], MONDAY, {}), [])

    def test_weekday_filter(self):
        monday_only = action(schedule={"time": "07:30", "days": [0]})
        self.assertEqual(len(scheduler.due_actions([monday_only], MONDAY, {})), 1)
        self.assertEqual(scheduler.due_actions([monday_only], datetime(2026, 12, 22, 7, 30), {}), [])

    def test_runs_only_once_per_minute(self):
        runs = {}
        self.assertEqual(len(scheduler.due_actions([action()], MONDAY, runs)), 1)
        runs["a1"] = "2026-12-21 07:30"
        self.assertEqual(scheduler.due_actions([action()], MONDAY, runs), [])
        self.assertEqual(len(scheduler.due_actions([action()], datetime(2026, 12, 22, 7, 30), runs)), 1)


class ValidateTests(unittest.TestCase):
    def test_validate_normalizes_schedule(self):
        a = {"id": "a1", "name": "A", "trigger": "/a", "enabled": True, "blockly": {},
             "schedule": {"time": "7:30", "days": [2, 0, 2]}}
        app.validate(a, [])
        self.assertEqual(a["schedule"], {"time": "07:30", "days": [0, 2]})
        b = {"id": "a2", "name": "B", "trigger": "/b", "enabled": True, "blockly": {}}
        app.validate(b, [])
        self.assertEqual(b["schedule"], {"time": "", "days": []})

    def test_validate_rejects_bad_schedule(self):
        with self.assertRaisesRegex(ValueError, "Uhrzeit"):
            app.validate({"id": "a1", "name": "A", "trigger": "/a", "enabled": True, "blockly": {},
                          "schedule": {"time": "99:99"}}, [])


class ImmediateThread:
    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self.target, self.args, self.kwargs = target, args, kwargs or {}

    def start(self):
        self.target(*self.args, **self.kwargs)


class SchedulerTickTests(unittest.TestCase):
    def setUp(self):
        app.scheduler_last_runs.clear()
        self.addCleanup(app.scheduler_last_runs.clear)
        self.action = action()

    def test_tick_starts_due_action_once(self):
        with patch("app.store.actions", return_value=[self.action]), \
                patch("app.threading.Thread", ImmediateThread), \
                patch("app.store.settings", return_value={"token": "x"}), \
                patch("app.new_job", return_value="job1") as new_job, \
                patch("app.run_worker_process") as worker, \
                patch.object(app, "active_process_lock", threading.RLock()), \
                patch.object(app, "active_job_id", None), \
                patch.object(app, "active_process", None):
            started = app.scheduler_tick(datetime(2026, 12, 21, 7, 30))
            again = app.scheduler_tick(datetime(2026, 12, 21, 7, 30))
        self.assertEqual(started, ["job1"])
        self.assertEqual(again, [])
        new_job.assert_called_once_with(self.action, "SCHEDULE")
        worker.assert_called_once_with("job1", self.action, {"token": "x"}, "SCHEDULE")

    def test_tick_skips_while_other_action_runs(self):
        with patch("app.store.actions", return_value=[self.action]), \
                patch("app.new_job") as new_job, \
                patch.object(app, "active_process_lock", threading.RLock()), \
                patch.object(app, "active_job_id", "busy"):
            self.assertEqual(app.scheduler_tick(datetime(2026, 12, 21, 7, 30)), [])
        new_job.assert_not_called()
        self.assertEqual(app.scheduler_last_runs, {})

    def test_run_action_background_busy(self):
        with patch.object(app, "active_process_lock", threading.RLock()), \
                patch.object(app, "active_job_id", "busy"), patch("app.new_job") as new_job:
            self.assertIsNone(app.run_action_background(self.action, "SCHEDULE"))
        new_job.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
