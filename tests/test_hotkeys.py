"""Hotkey parsing and listener tests with a fake user32; no real key registration."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import hotkeys


class ParseTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(hotkeys.normalize(""), "")
        self.assertEqual(hotkeys.normalize(None), "")
        self.assertEqual(hotkeys.normalize(" Ctrl + Alt + H "), "ctrl+alt+h")
        self.assertEqual(hotkeys.normalize("shift+win+f5"), "shift+win+f5")
        self.assertEqual(hotkeys.normalize("alt+ctrl+ctrl+1"), "ctrl+alt+1")

    def test_parse_modifiers_and_keys(self):
        self.assertEqual(hotkeys.parse("ctrl+alt+h"), (0x0002 | 0x0001, ord("H")))
        self.assertEqual(hotkeys.parse("win+r"), (0x0008, ord("R")))
        self.assertEqual(hotkeys.parse("ctrl+7"), (0x0002, ord("7")))
        self.assertEqual(hotkeys.parse("ctrl+f12"), (0x0002, 0x7B))
        self.assertEqual(hotkeys.parse("ctrl+enter"), (0x0002, 0x0D))
        self.assertEqual(hotkeys.parse("alt+del"), (0x0001, 0x2E))
        self.assertEqual(hotkeys.parse("shift+pageup"), (0x0004, 0x21))

    def test_invalid(self):
        cases = [
            ("h", "mindestens"),
            ("ctrl+", "leeres Teil"),
            ("ctrl+alt", "genau eine Taste"),
            ("ctrl+a+b", "genau eine Taste"),
            ("ctrl+foo", "Unbekannte Taste"),
            ("ctrl+f13", "Unbekannte Taste"),
        ]
        for value, message in cases:
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, message):
                    hotkeys.normalize(value)

    def test_parse_empty(self):
        with self.assertRaisesRegex(ValueError, "nicht leer"):
            hotkeys.parse("")


class FakeUser32:
    def __init__(self, listener_ref, register_result=1, target_id=1):
        self.listener_ref = listener_ref
        self.register_result = register_result
        self.target_id = target_id
        self.register_calls = []
        self.unregister_calls = []
        self.polls = 0

    def RegisterHotKey(self, hwnd, hotkey_id, modifiers, vk):
        self.register_calls.append((hwnd, hotkey_id, modifiers, vk))
        return self.register_result

    def UnregisterHotKey(self, hwnd, hotkey_id):
        self.unregister_calls.append((hwnd, hotkey_id))
        return 1

    def PeekMessageW(self, message_ref, hwnd, low, high, remove):
        self.polls += 1
        if self.polls == 1:
            message = message_ref._obj
            message.message = hotkeys.WM_HOTKEY
            message.wParam = self.target_id
            return 1
        self.listener_ref[0].stop()
        return 0


class ListenerTests(unittest.TestCase):
    def make_listener(self, bindings, register_result=1):
        pressed = []
        holder = [None]
        user32 = FakeUser32(holder, register_result)
        listener = hotkeys.HotkeyListener(bindings, pressed.append, user32=user32, poll=0)
        holder[0] = listener
        return listener, user32, pressed

    def test_hotkey_press_calls_callback_and_unregisters(self):
        listener, user32, pressed = self.make_listener([("a1", "ctrl+alt+h")])
        listener.run()
        self.assertEqual(pressed, ["a1"])
        self.assertEqual(user32.register_calls, [(None, 1, 0x0002 | 0x0001 | hotkeys.MOD_NOREPEAT, ord("H"))])
        self.assertEqual(user32.unregister_calls, [(None, 1)])

    def test_invalid_entry_is_skipped(self):
        listener, user32, pressed = self.make_listener([("a1", "kaputt"), ("a2", "ctrl+alt+h")])
        user32.target_id = 2
        listener.run()
        self.assertEqual(pressed, ["a2"])
        self.assertEqual([call[1] for call in user32.register_calls], [2])
        self.assertEqual(user32.unregister_calls, [(None, 2)])

    def test_register_failure_stops_quietly(self):
        listener, user32, pressed = self.make_listener([("a1", "ctrl+alt+h")], register_result=0)
        listener.run()
        self.assertEqual(pressed, [])
        self.assertEqual(user32.polls, 0)
        self.assertEqual(user32.unregister_calls, [])

    def test_callback_error_does_not_stop_listener(self):
        holder = [None]

        def explode(_action_id):
            raise RuntimeError("kaputt")

        user32 = FakeUser32(holder)
        listener = hotkeys.HotkeyListener([("a1", "ctrl+alt+h")], explode, user32=user32, poll=0)
        holder[0] = listener
        listener.run()  # logs the error, continues and stops on second poll
        self.assertEqual(user32.polls, 2)
        self.assertEqual(user32.unregister_calls, [(None, 1)])


class AppGlueTests(unittest.TestCase):
    def test_validate_normalizes_hotkey(self):
        action = {"id": "a1", "name": "A", "trigger": "/a", "enabled": True, "blockly": {},
                  "hotkey": " Alt + Ctrl + H "}
        app.validate(action, [])
        self.assertEqual(action["hotkey"], "ctrl+alt+h")
        action = {"id": "a2", "name": "B", "trigger": "/b", "enabled": True, "blockly": {}}
        app.validate(action, [])
        self.assertEqual(action["hotkey"], "")

    def test_validate_rejects_bad_hotkey(self):
        with self.assertRaisesRegex(ValueError, "mindestens"):
            app.validate({"id": "a1", "name": "A", "trigger": "/a", "enabled": True, "blockly": {},
                          "hotkey": "h"}, [])

    def test_hotkey_action_runs_only_enabled(self):
        action = {"id": "a1", "name": "A", "enabled": True}
        with patch("app.store.actions", return_value=[action]), patch("app.run_action_background") as run:
            app.hotkey_action("a1")
            app.hotkey_action("missing")
        run.assert_called_once_with(action, "HOTKEY")
        action["enabled"] = False
        with patch("app.store.actions", return_value=[action]), patch("app.run_action_background") as run:
            app.hotkey_action("a1")
        run.assert_not_called()

    def test_reload_hotkeys_binds_enabled_actions(self):
        actions = [
            {"id": "a1", "enabled": True, "hotkey": "ctrl+alt+h"},
            {"id": "a2", "enabled": True, "hotkey": ""},
            {"id": "a3", "enabled": False, "hotkey": "ctrl+alt+j"},
        ]
        fake = Mock()
        with patch("app.store.actions", return_value=actions), \
                patch("app.hotkeys.HotkeyListener", return_value=fake) as listener_class, \
                patch.object(app, "hotkey_listener", None):
            app.reload_hotkeys()
            self.assertIs(app.hotkey_listener, fake)
        listener_class.assert_called_once_with([("a1", "ctrl+alt+h")], app.hotkey_action)
        fake.start.assert_called_once()

    def test_reload_hotkeys_stops_old_listener(self):
        old = Mock()
        with patch("app.store.actions", return_value=[]), patch.object(app, "hotkey_listener", old):
            app.reload_hotkeys()
            self.assertIsNone(app.hotkey_listener)
        old.stop.assert_called_once()
        old.join.assert_called_once_with(timeout=1)

    def test_refresh_hotkeys_does_nothing_when_disabled(self):
        with patch.object(app, "hotkeys_enabled", False), patch("app.reload_hotkeys") as reload:
            app.refresh_hotkeys()
        reload.assert_not_called()
        with patch.object(app, "hotkeys_enabled", True), patch("app.reload_hotkeys") as reload:
            app.refresh_hotkeys()
        reload.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
