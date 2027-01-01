"""Tests run against the installed executor; no real desktop/system actions."""
import ctypes
import os
import subprocess
import tempfile
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import executor
import winctrl_extensions as ext


def block(t, value=None, **fields):
    if value is not None:
        fields['VALUE'] = value
    return {'type': t, 'fields': fields}


def chain(*items):
    for a, b in zip(items, items[1:]):
        a['next'] = {'block': b}
    return items[0]


def inp(b, key, child):
    b.setdefault('inputs', {})[key] = {'block': child}
    return b


def plan(b):
    return {'id': 'test', 'name': 'Mock-Test', 'timeout_minutes': 1,
            'blockly': {'blocks': {'blocks': [b]}}}


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.logs = []
        self.gui = types.ModuleType('pyautogui')
        for name in ('press', 'hotkey', 'write', 'moveTo', 'dragTo', 'doubleClick', 'click', 'scroll'):
            setattr(self.gui, name, Mock())
        self.window = Mock()
        self.window.isMinimized = False
        self.gui.getWindowsWithTitle = Mock(return_value=[self.window])
        self.clip = types.ModuleType('pyperclip')
        self.clip.copy = Mock()
        self.clip.paste = Mock(return_value='Grüße äöü')
        self.ps = types.ModuleType('psutil')
        self.ps.NoSuchProcess = type('NoSuchProcess', (Exception,), {})
        self.ps.AccessDenied = type('AccessDenied', (Exception,), {})
        self.ps.process_iter = Mock(return_value=[types.SimpleNamespace(info={'name': 'notepad.exe'})])
        self.com = types.ModuleType('comtypes')
        self.com.CoInitialize = Mock()
        self.com.CoUninitialize = Mock()
        self.volume = Mock()
        self.caw = types.ModuleType('pycaw.pycaw')
        self.caw.AudioUtilities = types.SimpleNamespace(GetSpeakers=Mock(return_value=types.SimpleNamespace(EndpointVolume=self.volume)))
        self.modules = patch.dict(sys.modules, {'pyautogui': self.gui, 'pyperclip': self.clip,
            'psutil': self.ps, 'comtypes': self.com, 'pycaw': types.ModuleType('pycaw'), 'pycaw.pycaw': self.caw})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def run_plan(self, b, settings=None):
        return executor.execute_plan(plan(b), settings or {'action_timeout_minutes': 1},
                                     lambda level, text: self.logs.append((level, text)))

    def test_start_and_return_unicode(self):
        result = self.run_plan(chain(block('winctrl_when'), block('winctrl_return', 'Grüße äöü')))
        self.assertEqual(result, 'Grüße äöü')

    def test_empty_return(self):
        self.assertEqual(self.run_plan(block('winctrl_return', '')), '')

    def test_return_expression(self):
        b = inp(block('winctrl_return_value'), 'TEXT', block('text', TEXT='Hallo'))
        self.assertEqual(self.run_plan(b), 'Hallo')

    def test_log(self):
        self.run_plan(block('winctrl_log', 'Hallo', LEVEL='WARNING'))
        self.assertIn(('WARNING', 'Hallo'), self.logs)

    def test_value_log(self):
        self.run_plan(inp(block('winctrl_log_value'), 'TEXT', block('text', TEXT='Wert')))
        self.assertIn(('INFO', 'Wert'), self.logs)

    def test_log_value_input(self):
        self.run_plan(inp(block('winctrl_log', LEVEL='WARNING'), 'TEXT', block('text', TEXT='Wert')))
        self.assertIn(('WARNING', 'Wert'), self.logs)

    def test_program(self):
        with patch('executor.shutil.which', return_value='notepad.exe'), patch('executor.subprocess.Popen') as popen:
            popen.return_value.pid = 123
            self.run_plan(block('winctrl_start_app', 'notepad.exe'))
            popen.assert_called_once_with(['notepad.exe'], shell=False)

    def test_program_hidden(self):
        with patch('executor.shutil.which', return_value=None), patch('executor.subprocess.Popen') as popen:
            popen.return_value.pid = 456
            self.run_plan(block('winctrl_start_app_hidden', 'powershell -NoProfile -File shot.ps1'))
            args, kwargs = popen.call_args
            self.assertEqual(args, ('powershell -NoProfile -File shot.ps1',))
            self.assertEqual(kwargs['creationflags'], executor.subprocess.CREATE_NO_WINDOW)
            self.assertEqual(kwargs['startupinfo'].wShowWindow, 0)
            self.assertTrue(kwargs['startupinfo'].dwFlags & executor.subprocess.STARTF_USESHOWWINDOW)
            for stream in ('stdin', 'stdout', 'stderr'):
                self.assertEqual(kwargs[stream], executor.subprocess.DEVNULL)
        self.assertIn(('INFO', 'Windows akzeptiert Prozessstart ohne Fenster; PID=456'), self.logs)

    def test_program_error(self):
        with patch('executor.shutil.which', return_value=None), patch('executor.os.path.isfile', return_value=False), patch('executor.subprocess.Popen', side_effect=FileNotFoundError('fehlt')):
            with self.assertRaisesRegex(RuntimeError, 'Programmstart abgelehnt'):
                self.run_plan(block('winctrl_start_app', 'missing.exe'))

    def test_start_store_app(self):
        with patch('executor.subprocess.Popen') as popen:
            self.run_plan(block('winctrl_start_store_app', '4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App'))
            popen.assert_called_once_with(
                ['explorer.exe', 'shell:appsFolder\\4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App']
            )

    def test_start_store_app_invalid(self):
        with self.assertRaisesRegex(ValueError, 'Store-App'):
            self.run_plan(block('winctrl_start_store_app', 'calc.exe'))

    def test_url(self):
        with patch('executor.webbrowser.open', return_value=True) as browser:
            self.run_plan(block('winctrl_open_url', 'https://example.invalid'))
            browser.assert_called_once()
        with self.assertRaises(ValueError):
            self.run_plan(block('winctrl_open_url', 'file:///secret'))

    def test_key(self):
        self.run_plan(block('winctrl_press_key', 'enter'))
        self.gui.press.assert_called_with('enter')

    def test_hotkey(self):
        self.run_plan(block('winctrl_hotkey', 'ctrl+s'))
        self.gui.hotkey.assert_called_with('ctrl', 's')

    def test_hotkey_choice(self):
        self.run_plan(block('winctrl_hotkey_two', KEY1='ctrl', KEY2='s'))
        self.gui.hotkey.assert_called_with('ctrl', 's')
        self.run_plan(block('winctrl_hotkey_three', KEY1='ctrl', KEY2='shift', KEY3='esc'))
        self.gui.hotkey.assert_called_with('ctrl', 'shift', 'esc')

    def test_set_clipboard(self):
        self.run_plan(block('winctrl_set_clipboard', 'Hallo Welt'))
        self.clip.copy.assert_called_once_with('Hallo Welt')
        self.assertIn(('INFO', 'Text in Zwischenablage kopiert.'), self.logs)

    def test_notify(self):
        with patch('notifications.toast') as toast:
            self.run_plan(block('winctrl_notify', TITLE='Titel', MESSAGE='Nachricht'))
        toast.assert_called_once_with('Titel', 'Nachricht')
        self.assertIn(('INFO', 'Benachrichtigung gesendet: Titel'), self.logs)

    def test_notify_default_title(self):
        with patch('notifications.toast') as toast:
            self.run_plan(block('winctrl_notify', TITLE='', MESSAGE='Text'))
        toast.assert_called_once_with('WinCtrl', 'Text')

    def test_notify_requires_message(self):
        with patch('notifications.toast') as toast:
            with self.assertRaisesRegex(ValueError, 'Benachrichtigungstext'):
                self.run_plan(block('winctrl_notify', TITLE='Titel', MESSAGE='   '))
        toast.assert_not_called()

    def test_notify_popup(self):
        with patch('notifications.popup') as popup:
            self.run_plan(block('winctrl_notify', TYPE='popup', TITLE='Titel', MESSAGE='Text',
                                DURATION='7', SIZE='400,150', POSITION='bottom_left', STYLE='light',
                                BAR='off', CENTER='on', FULLSCREEN='on'))
        popup.assert_called_once_with('Titel', 'Text', duration='7', size='400,150',
                                      position='bottom_left', style='light',
                                      bar='off', center='on', fullscreen='on')
        self.assertIn(('INFO', 'Popup angezeigt: Titel'), self.logs)

    def test_notify_popup_defaults(self):
        with patch('notifications.popup') as popup:
            self.run_plan(block('winctrl_notify', TYPE='popup', TITLE='', MESSAGE='Text'))
        popup.assert_called_once_with('WinCtrl', 'Text', duration=5, size='380,120',
                                      position='top_right', style='dark',
                                      bar='on', center='off', fullscreen='off')

    def test_notify_unknown_type(self):
        with patch('notifications.toast') as toast, patch('notifications.popup') as popup:
            with self.assertRaisesRegex(ValueError, 'Benachrichtigungs-Typ'):
                self.run_plan(block('winctrl_notify', TYPE='banner', TITLE='Titel', MESSAGE='Text'))
        toast.assert_not_called()
        popup.assert_not_called()

    def test_text(self):
        self.run_plan(block('winctrl_type_text', 'Hallo'))
        self.gui.write.assert_called_with('Hallo')

    def test_paste(self):
        self.run_plan(block('winctrl_paste_text', 'Grüße'))
        self.clip.copy.assert_called_with('Grüße')
        self.gui.hotkey.assert_called_with('ctrl', 'v')

    def test_paste_value(self):
        self.run_plan(inp(block('winctrl_paste_text_value'), 'TEXT', block('text', TEXT='Grüße')))
        self.clip.copy.assert_called_with('Grüße')
        self.gui.hotkey.assert_called_with('ctrl', 'v')

    def test_paste_value_from_clipboard_block(self):
        self.run_plan(inp(block('winctrl_paste_text_value'), 'TEXT', block('winctrl_clipboard')))
        self.clip.copy.assert_called_with('Grüße äöü')
        self.gui.hotkey.assert_called_with('ctrl', 'v')

    def test_paste_value_empty(self):
        self.run_plan(block('winctrl_paste_text_value'))
        self.clip.copy.assert_called_with('')
        self.gui.hotkey.assert_called_with('ctrl', 'v')

    def test_mouse_move(self):
        self.run_plan(block('winctrl_mouse_move', '50,60'))
        self.gui.moveTo.assert_called_with(50, 60)

    def test_mouse_drag(self):
        self.run_plan(block('winctrl_mouse_drag', '50,60'))
        self.gui.dragTo.assert_called_with(50, 60, duration=0.5)

    def test_mouse_buttons(self):
        for button in ('left', 'right', 'middle'):
            self.run_plan(block('winctrl_mouse_click', button))
            self.gui.click.assert_called_with(button=button)
        self.run_plan(block('winctrl_mouse_click', 'double'))
        self.gui.doubleClick.assert_called_once()

    def test_mouse_click_at(self):
        for button, method in [('left', 'click'), ('right', 'click'), ('middle', 'click'), ('double', 'doubleClick')]:
            with self.subTest(button=button):
                for name in ('moveTo', 'click', 'doubleClick'):
                    getattr(self.gui, name).reset_mock()
                self.run_plan(block('winctrl_mouse_click_at', '50,60', BUTTON=button))
                self.gui.moveTo.assert_called_once_with(50, 60)
                if method == 'click':
                    self.gui.click.assert_called_once_with(button=button)
                else:
                    self.gui.doubleClick.assert_called_once()

    def test_mouse_click_at_invalid_button(self):
        with self.assertRaisesRegex(ValueError, 'Unbekannte Maustaste'):
            self.run_plan(block('winctrl_mouse_click_at', '50,60', BUTTON='side'))
        self.gui.moveTo.assert_called_once_with(50, 60)
        self.gui.click.assert_not_called()

    def test_image_exists_and_position(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        with patch('winctrl_extensions.vision.locate', return_value=(10, 20)) as locate:
            self.assertTrue(r.value(block('winctrl_image_exists', IMAGE='vorlage.png', SCREEN='primary')))
            locate.assert_called_with('vorlage.png', 'primary', 0.9)
            self.assertEqual(r.value(block('winctrl_image_position', IMAGE='vorlage.png')), '10,20')
            locate.assert_called_with('vorlage.png', 'all', 0.9)
        with patch('winctrl_extensions.vision.locate', return_value=None):
            self.assertFalse(r.value(block('winctrl_image_exists', IMAGE='vorlage.png')))
            self.assertEqual(r.value(block('winctrl_image_position', IMAGE='vorlage.png')), '')

    def test_click_image(self):
        with patch('winctrl_extensions.vision.locate', return_value=(50, 60)) as locate:
            self.run_plan(block('winctrl_click_image', IMAGE='vorlage.png', BUTTON='left'))
            locate.assert_called_with('vorlage.png', 'all', 0.9)
            self.gui.moveTo.assert_called_once_with(50, 60)
            self.gui.click.assert_called_once_with(button='left')
            self.assertIn(('INFO', 'Bild gefunden bei 50,60: vorlage.png'), self.logs)

    def test_image_confidence_setting(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        with patch('winctrl_extensions.vision.locate', return_value=(1, 2)) as locate:
            self.assertTrue(r.value(block('winctrl_image_exists', IMAGE='vorlage.png', CONFIDENCE='0.75')))
            locate.assert_called_with('vorlage.png', 'all', 0.75)
        with patch('winctrl_extensions.vision.locate', return_value=(1, 2)) as locate:
            self.run_plan(block('winctrl_click_image', IMAGE='vorlage.png', CONFIDENCE='0.5'))
            locate.assert_called_with('vorlage.png', 'all', 0.5)

    def test_image_confidence_invalid(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        for value in ('0', '1.5', 'nan', 'abc', '-0.2'):
            with self.subTest(value=value):
                with patch('winctrl_extensions.vision.locate') as locate:
                    with self.assertRaisesRegex(ValueError, 'Konfidenz'):
                        r.value(block('winctrl_image_exists', IMAGE='vorlage.png', CONFIDENCE=value))
                locate.assert_not_called()

    def test_click_image_double(self):
        with patch('winctrl_extensions.vision.locate', return_value=(50, 60)):
            self.run_plan(block('winctrl_click_image', IMAGE='vorlage.png', BUTTON='double', SCREEN='primary'))
        self.gui.doubleClick.assert_called_once()
        self.gui.click.assert_not_called()

    def test_click_image_not_found(self):
        with patch('winctrl_extensions.vision.locate', return_value=None):
            with self.assertRaisesRegex(ValueError, 'Bild nicht gefunden'):
                self.run_plan(block('winctrl_click_image', IMAGE='vorlage.png'))
        self.gui.moveTo.assert_not_called()

    def test_wait_image_found(self):
        with patch('winctrl_extensions.vision.locate', return_value=(1, 2)):
            self.run_plan(block('winctrl_wait_image', IMAGE='vorlage.png', SECONDS=5, SCREEN='all'))
        self.assertIn(('INFO', 'Bild gefunden: vorlage.png'), self.logs)

    def test_wait_image_timeout(self):
        with patch('winctrl_extensions.vision.locate', return_value=None):
            with self.assertRaisesRegex(TimeoutError, 'Bild nicht gefunden nach 0 Sekunden: vorlage.png'):
                self.run_plan(block('winctrl_wait_image', IMAGE='vorlage.png', SECONDS=0))

    def test_wait_image_invalid_seconds(self):
        for value in ('-1', 'nan', 'inf'):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'endliche Zahl'):
                    self.run_plan(block('winctrl_wait_image', IMAGE='vorlage.png', SECONDS=value))

    def test_read_text(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        with patch('winctrl_extensions.ocr.read_screen_text', return_value='Erkannter Text') as read:
            value = r.value(block('winctrl_read_text', AREA='10,20,300,400', SCREEN='primary', LANG='deu'))
        self.assertEqual(value, 'Erkannter Text')
        read.assert_called_once_with('10,20,300,400', 'primary', 'deu')

    def test_read_text_defaults(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        with patch('winctrl_extensions.ocr.read_screen_text', return_value='') as read:
            self.assertEqual(r.value(block('winctrl_read_text')), '')
        read.assert_called_once_with('', 'all', 'deu+eng')

    def test_wait_text_found(self):
        with patch('winctrl_extensions.ocr.locate_text', return_value=(3, 4)) as locate:
            self.run_plan(block('winctrl_wait_text', 'OK', SECONDS=5, AREA='', SCREEN='all', LANG='deu+eng'))
        locate.assert_called_once_with('OK', '', 'all', 'deu+eng')
        self.assertIn(('INFO', 'Text gefunden: OK'), self.logs)

    def test_wait_text_timeout(self):
        with patch('winctrl_extensions.ocr.locate_text', return_value=None):
            with self.assertRaisesRegex(TimeoutError, 'Text nicht gefunden nach 0 Sekunden: OK'):
                self.run_plan(block('winctrl_wait_text', 'OK', SECONDS=0))

    def test_wait_text_invalid_seconds(self):
        for value in ('-1', 'nan', 'inf'):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'endliche Zahl'):
                    self.run_plan(block('winctrl_wait_text', 'OK', SECONDS=value))

    def test_click_text(self):
        with patch('winctrl_extensions.ocr.locate_text', return_value=(50, 60)) as locate:
            self.run_plan(block('winctrl_click_text', 'OK', AREA='', SCREEN='all', LANG='deu+eng'))
        locate.assert_called_once_with('OK', '', 'all', 'deu+eng')
        self.gui.moveTo.assert_called_once_with(50, 60)
        self.gui.click.assert_called_once_with(button='left')
        self.assertIn(('INFO', 'Text gefunden bei 50,60: OK'), self.logs)

    def test_click_text_double(self):
        with patch('winctrl_extensions.ocr.locate_text', return_value=(50, 60)):
            self.run_plan(block('winctrl_click_text', 'OK', BUTTON='double'))
        self.gui.doubleClick.assert_called_once()
        self.gui.click.assert_not_called()

    def test_click_text_not_found(self):
        with patch('winctrl_extensions.ocr.locate_text', return_value=None):
            with self.assertRaisesRegex(ValueError, 'Text nicht gefunden: OK'):
                self.run_plan(block('winctrl_click_text', 'OK'))
        self.gui.moveTo.assert_not_called()

    def test_double_click_block(self):
        self.run_plan(block('winctrl_double_click'))
        self.gui.doubleClick.assert_called_once_with(interval=0.1)

    def test_scroll(self):
        self.run_plan(block('winctrl_scroll', '-3'))
        self.gui.scroll.assert_called_with(-3)

    def test_scroll_direction(self):
        self.run_plan(inp(block('winctrl_scroll_value', DIRECTION='down'), 'VALUE', block('math_number', NUM=2)))
        self.gui.scroll.assert_called_with(-2)
        self.run_plan(inp(block('winctrl_scroll_value', DIRECTION='up'), 'VALUE', block('math_number', NUM=2)))
        self.gui.scroll.assert_called_with(2)
        self.run_plan(inp(block('winctrl_scroll_value', DIRECTION='up'), 'VALUE', block('math_number', NUM=-2)))
        self.gui.scroll.assert_called_with(2)

    def test_scroll_unknown_direction(self):
        with self.assertRaisesRegex(ValueError, 'Unbekannte Scrollrichtung'):
            self.run_plan(inp(block('winctrl_scroll_value', DIRECTION='links'), 'VALUE', block('math_number', NUM=2)))

    def test_press_key_choice(self):
        self.run_plan(block('winctrl_press_key_choice', 'pagedown'))
        self.gui.press.assert_called_with('pagedown')

    def test_media(self):
        for key, expected in executor.MEDIA.items():
            self.run_plan(block('winctrl_media', key))
            self.gui.press.assert_called_with(expected)

    def test_media_separate(self):
        self.run_plan(block('winctrl_media_next'))
        self.gui.press.assert_called_with('nexttrack')
        self.run_plan(block('winctrl_media_previous'))
        self.gui.press.assert_called_with('prevtrack')

    def test_volume(self):
        self.run_plan(block('winctrl_volume', '35'))
        self.volume.SetMasterVolumeLevelScalar.assert_called_with(0.35, None)
        self.com.CoUninitialize.assert_called_once()

    def test_volume_invalid(self):
        for value in ('-1', '101', 'nan'):
            with self.assertRaises(ValueError):
                self.run_plan(block('winctrl_volume', value))

    def test_mute(self):
        self.run_plan(block('winctrl_mute', 'on'))
        self.volume.SetMute.assert_called_with(True, None)
        self.run_plan(block('winctrl_mute', 'off'))
        self.volume.SetMute.assert_called_with(False, None)

    def test_window_actions(self):
        for block_type, method in [('winctrl_close_window', 'close'), ('winctrl_minimize_window', 'minimize'),
                                   ('winctrl_maximize_window', 'maximize'), ('winctrl_focus_window', 'activate')]:
            self.run_plan(block(block_type, 'Editor'))
            getattr(self.window, method).assert_called_once()

    def test_window_missing(self):
        self.gui.getWindowsWithTitle.return_value = []
        with self.assertRaisesRegex(ValueError, 'Fenster nicht gefunden: Editor'):
            self.run_plan(block('winctrl_close_window', 'Editor'))

    def test_move_window(self):
        self.run_plan(block('winctrl_move_window', 'Editor', POS='100,200'))
        self.window.moveTo.assert_called_once_with(100, 200)

    def test_move_window_missing(self):
        self.gui.getWindowsWithTitle.return_value = []
        with self.assertRaisesRegex(ValueError, 'Fenster nicht gefunden: Editor'):
            self.run_plan(block('winctrl_move_window', 'Editor', POS='100,200'))

    def test_resize_window(self):
        self.run_plan(block('winctrl_resize_window', 'Editor', SIZE='800,600'))
        self.window.resizeTo.assert_called_once_with(800, 600)

    def test_resize_window_invalid_size(self):
        with self.assertRaises(ValueError):
            self.run_plan(block('winctrl_resize_window', 'Editor', SIZE='800'))
        self.window.resizeTo.assert_not_called()

    def test_window_bounds_value(self):
        self.window.left, self.window.top, self.window.width, self.window.height = 10, 20, 800, 600
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        self.assertEqual(r.value(block('winctrl_window_bounds', 'Editor')), '10,20,800,600')

    def test_window_bounds_missing(self):
        self.gui.getWindowsWithTitle.return_value = []
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        with self.assertRaisesRegex(ValueError, 'Fenster nicht gefunden: Editor'):
            r.value(block('winctrl_window_bounds', 'Editor'))

    def test_wait_window_found(self):
        self.run_plan(block('winctrl_wait_window', 'Editor', SECONDS=10))

    def test_wait_window_timeout(self):
        self.gui.getWindowsWithTitle.return_value = []
        with self.assertRaisesRegex(TimeoutError, 'Fenster nicht gefunden nach 0 Sekunden: Editor'):
            self.run_plan(block('winctrl_wait_window', 'Editor', SECONDS=0))

    def test_window_exists_value(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        self.assertTrue(r.value(block('winctrl_window_exists', 'Editor')))

    def test_file_exists_value(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        with patch('executor.os.path.exists', return_value=True):
            self.assertTrue(r.value(block('winctrl_file_exists', 'test')))

    def test_clipboard_value(self):
        b = inp(block('winctrl_return_value'), 'TEXT', block('winctrl_clipboard'))
        self.assertEqual(self.run_plan(b), 'Grüße äöü')

    def test_process_value(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        self.assertTrue(r.value(block('winctrl_process_running', 'NOTEPAD.EXE')))
        self.assertFalse(r.value(block('winctrl_process_running', 'missing.exe')))

    def test_process_branches(self):
        for name, expected in [('notepad.exe', 'yes'), ('missing.exe', 'no')]:
            b = block('winctrl_if_process', name)
            inp(b, 'DO', block('winctrl_return', 'yes'))
            inp(b, 'ELSE', block('winctrl_return', 'no'))
            self.assertEqual(self.run_plan(b), expected)

    def test_repeat(self):
        b = inp(block('controls_repeat_ext'), 'TIMES', block('math_number', NUM=3))
        inp(b, 'DO', block('winctrl_log', 'x'))
        self.run_plan(b)
        self.assertEqual(self.logs.count(('INFO', 'x')), 3)

    def test_loop_break(self):
        body = chain(block('winctrl_log', 'x'), block('controls_flow_statements', FLOW='BREAK'), block('winctrl_log', 'unreachable'))
        self.run_plan(inp(block('winctrl_loop'), 'DO', body))
        self.assertEqual(self.logs.count(('INFO', 'x')), 1)
        self.assertNotIn(('INFO', 'unreachable'), self.logs)

    def test_continue(self):
        body = chain(block('controls_flow_statements', FLOW='CONTINUE'), block('winctrl_log', 'unreachable'))
        b = inp(block('controls_repeat_ext'), 'TIMES', block('math_number', NUM=3))
        self.run_plan(inp(b, 'DO', body))
        self.assertNotIn(('INFO', 'unreachable'), self.logs)

    def test_nested_break(self):
        inner = inp(block('winctrl_loop'), 'DO', block('controls_flow_statements', FLOW='BREAK'))
        outer = inp(block('controls_repeat_ext'), 'TIMES', block('math_number', NUM=2))
        inp(outer, 'DO', chain(inner, block('winctrl_log', 'outer')))
        self.run_plan(outer)
        self.assertEqual(self.logs.count(('INFO', 'outer')), 2)

    def test_break_outside(self):
        with self.assertRaisesRegex(ValueError, 'nur innerhalb'):
            self.run_plan(block('controls_flow_statements', FLOW='BREAK'))

    def test_wait_invalid(self):
        self.run_plan(block('winctrl_wait', '0'))
        with self.assertRaises(ValueError):
            self.run_plan(block('winctrl_wait', '-1'))

    def test_timeout(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        r.deadline = 0
        with self.assertRaises(TimeoutError):
            r.check()

    def test_shutdown_blocked(self):
        with self.assertRaisesRegex(ValueError, 'nicht freigegeben'):
            self.run_plan(block('winctrl_shutdown_pc'))

    def test_shutdown_mock(self):
        with patch('executor.subprocess.run') as run:
            self.run_plan(block('winctrl_shutdown_pc'), {'allow_dangerous_actions': True})
            run.assert_called_once_with(['shutdown', '/s', '/t', '10'], check=True, timeout=5)

    def test_shutdown_options(self):
        cases = [
            ({'ACTION': 'restart', 'NOW': 'FALSE', 'DELAY': '5', 'UNIT': 'seconds'}, ['shutdown', '/r', '/t', '5']),
            ({'ACTION': 'restart', 'NOW': 'TRUE'}, ['shutdown', '/r', '/t', '0']),
            ({'NOW': 'TRUE'}, ['shutdown', '/s', '/t', '0']),
            ({'ACTION': 'logoff', 'NOW': 'TRUE'}, ['shutdown', '/l']),
            ({'ACTION': 'hibernate', 'NOW': 'TRUE'}, ['shutdown', '/h']),
            ({'ACTION': 'shutdown', 'NOW': 'FALSE', 'DELAY': '2', 'UNIT': 'minutes'}, ['shutdown', '/s', '/t', '120']),
            ({'ACTION': 'shutdown', 'NOW': 'FALSE', 'DELAY': '1', 'UNIT': 'hours'}, ['shutdown', '/s', '/t', '3600']),
        ]
        for fields, expected in cases:
            with self.subTest(fields=fields), patch('executor.subprocess.run') as run:
                self.run_plan(block('winctrl_shutdown_pc', **fields), {'allow_dangerous_actions': True})
                run.assert_called_once_with(expected, check=True, timeout=5)

    def test_shutdown_option_errors(self):
        cases = [
            ({'ACTION': 'logoff', 'NOW': 'FALSE', 'DELAY': '5'}, 'Abmelden unterstützt keine Verzögerung'),
            ({'ACTION': 'hibernate', 'NOW': 'FALSE', 'DELAY': '5'}, 'Ruhezustand unterstützt keine Verzögerung'),
            ({'ACTION': 'format'}, 'Unbekannte PC-Aktion'),
            ({'NOW': 'FALSE', 'DELAY': 'bald'}, 'Ungültige Wartezeit'),
            ({'NOW': 'FALSE', 'DELAY': '-1'}, 'Ungültige Wartezeit'),
            ({'NOW': 'FALSE', 'DELAY': '5', 'UNIT': 'days'}, 'Ungültige Zeiteinheit'),
            ({'NOW': 'FALSE', 'DELAY': '999999999', 'UNIT': 'hours'}, 'Wartezeit ist zu groß'),
        ]
        for fields, message in cases:
            with self.subTest(fields=fields), patch('executor.subprocess.run') as run:
                with self.assertRaisesRegex(ValueError, message):
                    self.run_plan(block('winctrl_shutdown_pc', **fields), {'allow_dangerous_actions': True})
                run.assert_not_called()

    def test_lock_mock(self):
        win = types.SimpleNamespace(user32=types.SimpleNamespace(LockWorkStation=Mock(return_value=1)))
        with patch.object(ctypes, 'windll', win, create=True):
            self.run_plan(block('winctrl_lock_pc'))
            win.user32.LockWorkStation.assert_called_once()

    def test_monitor_off_mock(self):
        send = Mock(return_value=1)
        user32 = types.SimpleNamespace(SendMessageTimeoutW=send)
        with patch.object(ctypes, 'WinDLL', Mock(return_value=user32), create=True):
            self.run_plan(block('winctrl_monitor_off'))
        send.assert_called_once()
        self.assertEqual(send.call_args.args[:6], (0xFFFF, 0x0112, 0xF170, 2, 0x0002, 2000))
        self.assertIn(('INFO', 'Bildschirm ausgeschaltet'), self.logs)

    def test_monitor_on_mock(self):
        send = Mock(return_value=1)
        user32 = types.SimpleNamespace(SendMessageTimeoutW=send)
        with patch.object(ctypes, 'WinDLL', Mock(return_value=user32), create=True):
            self.run_plan(block('winctrl_monitor_off', VALUE='on'))
        send.assert_called_once()
        self.assertEqual(send.call_args.args[:6], (0xFFFF, 0x0112, 0xF170, -1, 0x0002, 2000))
        self.assertIn(('INFO', 'Bildschirm eingeschaltet'), self.logs)

    def test_monitor_off_failure(self):
        send = Mock(return_value=0)
        user32 = types.SimpleNamespace(SendMessageTimeoutW=send)
        with patch.object(ctypes, 'WinDLL', Mock(return_value=user32), create=True):
            with self.assertRaisesRegex(RuntimeError, 'Bildschirm ausschalten'):
                self.run_plan(block('winctrl_monitor_off'))

    def test_monitor_invalid_value(self):
        with self.assertRaisesRegex(ValueError, 'Bildschirm-Auswahl'):
            self.run_plan(block('winctrl_monitor_off', VALUE='maybe'))

    def test_variables_and_arithmetic(self):
        assign = inp(block('variables_set', VAR='x'), 'VALUE', block('math_number', NUM=2))
        add = inp(block('math_change', VAR='x'), 'DELTA', block('math_number', NUM=3))
        ret = inp(block('winctrl_return_value'), 'TEXT', block('variables_get', VAR='x'))
        self.assertEqual(float(self.run_plan(chain(assign, add, ret))), 5)

    def test_if(self):
        b = inp(block('controls_if'), 'IF0', block('logic_boolean', BOOL='TRUE'))
        inp(b, 'DO0', block('winctrl_return', 'yes'))
        self.assertEqual(self.run_plan(b), 'yes')

    def test_disabled(self):
        b = block('winctrl_return', 'bad'); b['disabled'] = True
        self.assertEqual(self.run_plan(b), '')

    def test_disabled_reason_skips_block(self):
        # Blockly serializes a disabled block as disabledReasons, not disabled.
        start = block('winctrl_when')
        skipped = block('winctrl_return', 'bad')
        skipped['disabledReasons'] = ['MANUALLY_DISABLED']
        keep = block('winctrl_return', 'good')
        self.assertEqual(self.run_plan(chain(start, skipped, keep)), 'good')
        self.assertNotIn('bad', str(self.logs))

    def test_disabled_reason_on_child_block(self):
        loop = inp(block('controls_repeat_ext'), 'TIMES', block('math_number', NUM=1))
        skipped = block('winctrl_return', 'bad')
        skipped['disabledReasons'] = ['MANUALLY_DISABLED']
        inp(loop, 'DO', skipped)
        self.assertEqual(self.run_plan(loop), '')

    def test_reject_disconnected(self):
        a = plan(block('winctrl_when'))
        a['blockly']['blocks']['blocks'].append(block('winctrl_log', 'extra'))
        with self.assertRaises(ValueError):
            executor.execute_plan(a, {})

    def test_while_until(self):
        for mode, op in [('WHILE', 'LT'), ('UNTIL', 'GTE')]:
            assign = inp(block('variables_set', VAR='x'), 'VALUE', block('math_number', NUM=0))
            condition = inp(block('logic_compare', OP=op), 'A', block('variables_get', VAR='x'))
            inp(condition, 'B', block('math_number', NUM=3))
            loop = inp(block('controls_whileUntil', MODE=mode), 'BOOL', condition)
            inp(loop, 'DO', inp(block('math_change', VAR='x'), 'DELTA', block('math_number', NUM=1)))
            ret = inp(block('winctrl_return_value'), 'TEXT', block('variables_get', VAR='x'))
            self.assertEqual(float(self.run_plan(chain(assign, loop, ret))), 3)

    def test_logic_expressions(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        a = inp(block('logic_operation', OP='AND'), 'A', block('logic_boolean', BOOL='TRUE'))
        inp(a, 'B', block('logic_boolean', BOOL='FALSE'))
        self.assertFalse(r.value(a))
        self.assertTrue(r.value(inp(block('logic_negate'), 'BOOL', a)))
        for op, expected in [('EQ', False), ('NEQ', True), ('LT', True), ('LTE', True), ('GT', False), ('GTE', False)]:
            expression = inp(block('logic_compare', OP=op), 'A', block('math_number', NUM=2))
            inp(expression, 'B', block('math_number', NUM=3))
            self.assertEqual(r.value(expression), expected)

    def test_arithmetic_expressions(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        for op, expected in [('ADD', 5), ('MINUS', -1), ('MULTIPLY', 6), ('DIVIDE', 2/3), ('POWER', 8)]:
            expression = inp(block('math_arithmetic', OP=op), 'A', block('math_number', NUM=2))
            inp(expression, 'B', block('math_number', NUM=3))
            self.assertAlmostEqual(r.value(expression), expected)

    def test_focus_restores_minimized(self):
        self.window.isMinimized = True
        self.run_plan(block('winctrl_focus_window', 'Editor'))
        self.window.restore.assert_called_once()
        self.window.activate.assert_called_once()

    def test_try_catch_runs_catch_and_stores_message(self):
        b = inp(block('winctrl_try_catch'), 'DO', block('winctrl_unknown'))
        inp(b, 'CATCH', chain(block('winctrl_log', 'gerettet'),
                              inp(block('winctrl_return_value'), 'TEXT', block('winctrl_error_message'))))
        self.assertEqual(self.run_plan(b), 'Nicht unterstützter Aktionsblock: winctrl_unknown')
        self.assertIn(('INFO', 'gerettet'), self.logs)
        self.assertIn(('WARNING', 'Fehler abgefangen: Nicht unterstützter Aktionsblock: winctrl_unknown'), self.logs)

    def test_try_catch_without_error_skips_catch(self):
        b = inp(block('winctrl_try_catch'), 'DO', block('winctrl_return', 'ok'))
        inp(b, 'CATCH', block('winctrl_return', 'catch'))
        self.assertEqual(self.run_plan(b), 'ok')
        self.assertEqual(self.run_plan(block('winctrl_when')), '')

    def test_try_catch_does_not_swallow_loop_break(self):
        inner = inp(block('winctrl_try_catch'), 'DO', block('controls_flow_statements', FLOW='BREAK'))
        inp(inner, 'CATCH', block('winctrl_log', 'catch'))
        loop = inp(block('winctrl_loop'), 'DO', chain(inner, block('winctrl_log', 'unreachable')))
        self.run_plan(loop)
        self.assertNotIn(('INFO', 'catch'), self.logs)
        self.assertNotIn(('INFO', 'unreachable'), self.logs)

    def test_retry_succeeds_on_later_attempt(self):
        b = inp(block('winctrl_retry', TIMES=3, SECONDS=0), 'DO', block('winctrl_start_app', 'app.exe'))
        with patch('executor.shutil.which', return_value=None), patch('executor.os.path.isfile', return_value=False), \
                patch('executor.subprocess.Popen', side_effect=[FileNotFoundError('fehlt'), Mock(pid=7)]) as popen:
            self.run_plan(b)
        self.assertEqual(popen.call_count, 2)
        self.assertIn(('WARNING', 'Versuch 1 von 3 fehlgeschlagen: Programmstart abgelehnt: fehlt'), self.logs)
        self.assertNotIn(('WARNING', 'Versuch 2 von 3 fehlgeschlagen: Programmstart abgelehnt: fehlt'), self.logs)

    def test_retry_exhausts_attempts(self):
        b = inp(block('winctrl_retry', TIMES=2, SECONDS=0), 'DO', block('winctrl_start_app', 'missing.exe'))
        with patch('executor.shutil.which', return_value=None), patch('executor.os.path.isfile', return_value=False), \
                patch('executor.subprocess.Popen', side_effect=FileNotFoundError('fehlt')) as popen:
            with self.assertRaisesRegex(RuntimeError, 'Programmstart abgelehnt'):
                self.run_plan(b)
        self.assertEqual(popen.call_count, 2)
        self.assertIn(('WARNING', 'Versuch 1 von 2 fehlgeschlagen: Programmstart abgelehnt: fehlt'), self.logs)

    def test_retry_invalid_settings(self):
        for fields, message in [(dict(TIMES=0, SECONDS=0), 'mindestens einen Versuch'),
                                (dict(TIMES=2, SECONDS=-1), 'Pause'),
                                (dict(TIMES='viele', SECONDS=0), 'ganze Male')]:
            with self.subTest(fields=fields):
                b = inp(block('winctrl_retry', **fields), 'DO', block('winctrl_log', 'x'))
                with self.assertRaisesRegex(ValueError, message):
                    self.run_plan(b)

    def test_error_message_empty_without_error(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        self.assertEqual(r.value(block('winctrl_error_message')), '')

    def test_unknown_block(self):
        with self.assertRaises(ValueError):
            self.run_plan(block('winctrl_unknown'))

    def test_start_app_empty(self):
        for block_type in ('winctrl_start_app', 'winctrl_start_app_hidden'):
            with self.subTest(block_type=block_type):
                with self.assertRaisesRegex(ValueError, 'Kein Programm angegeben'):
                    self.run_plan(block(block_type, '   '))

    def test_open_url_browser_failure(self):
        with patch('executor.webbrowser.open', return_value=False):
            with self.assertRaisesRegex(RuntimeError, 'Browserstart fehlgeschlagen'):
                self.run_plan(block('winctrl_open_url', 'https://example.invalid'))

    def test_hotkey_normalizes_keys(self):
        self.run_plan(block('winctrl_hotkey', ' Ctrl + Alt + S '))
        self.gui.hotkey.assert_called_with('ctrl', 'alt', 's')

    def test_hotkey_empty(self):
        for value in ('', ' + '):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'Keine Taste angegeben'):
                    self.run_plan(block('winctrl_hotkey', value))

    def test_mouse_click_unknown(self):
        with self.assertRaisesRegex(ValueError, 'Unbekannte Maustaste'):
            self.run_plan(block('winctrl_mouse_click', 'side'))

    def test_media_unknown(self):
        with self.assertRaises(KeyError):
            self.run_plan(block('winctrl_media', 'unbekannt'))

    def test_wait_window_invalid_seconds(self):
        for value in ('-1', 'nan', 'inf'):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'endliche Zahl'):
                    self.run_plan(block('winctrl_wait_window', 'Editor', SECONDS=value))

    def test_wait_window_empty_title(self):
        with self.assertRaisesRegex(ValueError, 'Fenstertitel'):
            self.run_plan(block('winctrl_wait_window', '', SECONDS=1))

    def test_multiple_windows_warning(self):
        second = Mock()
        second.isMinimized = False
        self.gui.getWindowsWithTitle.return_value = [self.window, second]
        self.run_plan(block('winctrl_close_window', 'Editor'))
        self.window.close.assert_called_once()
        second.close.assert_not_called()
        self.assertIn(('WARNING', '2 passende Fenster; verwende das erste: Editor'), self.logs)

    def test_lock_failure(self):
        win = types.SimpleNamespace(user32=types.SimpleNamespace(LockWorkStation=Mock(return_value=0)))
        with patch.object(ctypes, 'windll', win, create=True):
            with self.assertRaisesRegex(RuntimeError, 'Sperren fehlgeschlagen'):
                self.run_plan(block('winctrl_lock_pc'))

    def test_shutdown_failure(self):
        with patch('executor.subprocess.run', side_effect=subprocess.CalledProcessError(1, 'shutdown')):
            with self.assertRaises(subprocess.CalledProcessError):
                self.run_plan(block('winctrl_shutdown_pc'), {'allow_dangerous_actions': True})

    def test_volume_limits(self):
        self.run_plan(block('winctrl_volume', '0'))
        self.volume.SetMasterVolumeLevelScalar.assert_called_with(0.0, None)
        self.run_plan(block('winctrl_volume', '100'))
        self.volume.SetMasterVolumeLevelScalar.assert_called_with(1.0, None)

    def test_if_elseif_and_else(self):
        b = inp(block('controls_if'), 'IF0', block('logic_boolean', BOOL='FALSE'))
        inp(b, 'DO0', block('winctrl_return', 'first'))
        inp(b, 'IF1', block('logic_boolean', BOOL='TRUE'))
        inp(b, 'DO1', block('winctrl_return', 'second'))
        inp(b, 'ELSE', block('winctrl_return', 'else'))
        self.assertEqual(self.run_plan(b), 'second')

        b = inp(block('controls_if'), 'IF0', block('logic_boolean', BOOL='FALSE'))
        inp(b, 'DO0', block('winctrl_return', 'first'))
        inp(b, 'ELSE', block('winctrl_return', 'else'))
        self.assertEqual(self.run_plan(b), 'else')

    def test_logic_constants(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        self.assertTrue(r.value(block('logic_boolean', BOOL='TRUE')))
        self.assertFalse(r.value(block('logic_boolean', BOOL='FALSE')))
        self.assertIsNone(r.value(block('logic_null')))

    def test_logic_or(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        for a, c, expected in [('FALSE', 'FALSE', False), ('FALSE', 'TRUE', True), ('TRUE', 'FALSE', True)]:
            with self.subTest(a=a, b=c):
                expression = inp(block('logic_operation', OP='OR'), 'A', block('logic_boolean', BOOL=a))
                inp(expression, 'B', block('logic_boolean', BOOL=c))
                self.assertEqual(r.value(expression), expected)

    def test_return_value_without_child(self):
        self.assertEqual(self.run_plan(block('winctrl_return_value')), '')

    def test_while_loop_break(self):
        loop = inp(block('controls_whileUntil', MODE='WHILE'), 'BOOL', block('logic_boolean', BOOL='TRUE'))
        inp(loop, 'DO', chain(block('winctrl_log', 'once'), block('controls_flow_statements', FLOW='BREAK'),
                              block('winctrl_log', 'unreachable')))
        self.run_plan(loop)
        self.assertEqual(self.logs.count(('INFO', 'once')), 1)
        self.assertNotIn(('INFO', 'unreachable'), self.logs)

    def test_while_loop_continue(self):
        assign = inp(block('variables_set', VAR='x'), 'VALUE', block('math_number', NUM=0))
        condition = inp(block('logic_compare', OP='LT'), 'A', block('variables_get', VAR='x'))
        inp(condition, 'B', block('math_number', NUM=3))
        loop = inp(block('controls_whileUntil', MODE='WHILE'), 'BOOL', condition)
        body = chain(inp(block('math_change', VAR='x'), 'DELTA', block('math_number', NUM=1)),
                     block('winctrl_log', 'x'), block('controls_flow_statements', FLOW='CONTINUE'),
                     block('winctrl_log', 'unreachable'))
        inp(loop, 'DO', body)
        self.run_plan(chain(assign, loop))
        self.assertEqual(self.logs.count(('INFO', 'x')), 3)
        self.assertNotIn(('INFO', 'unreachable'), self.logs)

    def test_flow_invalid_mode(self):
        loop = inp(block('winctrl_loop'), 'DO', block('controls_flow_statements', FLOW='JUMP'))
        with self.assertRaisesRegex(ValueError, 'Ungültige Schleifensteuerung'):
            self.run_plan(loop)

    def test_value_variants_table(self):
        self.assertEqual(set(executor.VALUE_VARIANTS), {
            'winctrl_focus_window_value', 'winctrl_close_window_value', 'winctrl_minimize_window_value',
            'winctrl_maximize_window_value', 'winctrl_wait_window_value', 'winctrl_window_exists_value',
            'winctrl_move_window_value', 'winctrl_resize_window_value', 'winctrl_window_bounds_value',
            'winctrl_process_running_value', 'winctrl_if_process_value', 'winctrl_read_text_value',
            'winctrl_wait_text_value', 'winctrl_click_text_value', 'winctrl_type_text_value',
            'winctrl_set_clipboard_value', 'winctrl_press_key_value', 'winctrl_hotkey_value',
            'winctrl_notify_value', 'winctrl_start_app_value', 'winctrl_start_app_hidden_value',
            'winctrl_start_store_app_value', 'winctrl_open_url_value', 'winctrl_mouse_move_value',
            'winctrl_mouse_drag_value', 'winctrl_mouse_click_at_value', 'winctrl_file_exists_value',
            'winctrl_screenshot_value', 'winctrl_image_exists_value', 'winctrl_image_position_value',
            'winctrl_wait_image_value', 'winctrl_click_image_value', 'winctrl_scroll_value',
            'winctrl_wait_value', 'winctrl_volume_value',
        })
        for variant, (base, keys) in executor.VALUE_VARIANTS.items():
            with self.subTest(variant=variant):
                self.assertTrue(variant.endswith('_value'))
                self.assertEqual(variant[:-len('_value')], base)
                self.assertTrue(keys)

    def test_window_value_variants(self):
        for block_type, method in [('winctrl_close_window_value', 'close'), ('winctrl_minimize_window_value', 'minimize'),
                                   ('winctrl_maximize_window_value', 'maximize'), ('winctrl_focus_window_value', 'activate')]:
            with self.subTest(block_type=block_type):
                getattr(self.window, method).reset_mock()
                b = inp(block(block_type), 'VALUE', block('text', TEXT='Editor'))
                self.run_plan(b)
                getattr(self.window, method).assert_called_once()

    def test_wait_window_value(self):
        b = inp(block('winctrl_wait_window_value', SECONDS=10), 'VALUE', block('text', TEXT='Editor'))
        self.run_plan(b)
        self.gui.getWindowsWithTitle.assert_called_with('Editor')

    def test_window_exists_and_bounds_value(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        exists = inp(block('winctrl_window_exists_value'), 'VALUE', block('text', TEXT='Editor'))
        self.assertTrue(r.value(exists))
        self.window.left, self.window.top, self.window.width, self.window.height = 10, 20, 800, 600
        bounds = inp(block('winctrl_window_bounds_value'), 'VALUE', block('text', TEXT='Editor'))
        self.assertEqual(r.value(bounds), '10,20,800,600')

    def test_move_and_resize_window_value(self):
        move = inp(inp(block('winctrl_move_window_value'), 'VALUE', block('text', TEXT='Editor')),
                   'POS', block('text', TEXT='100,200'))
        self.run_plan(move)
        self.window.moveTo.assert_called_once_with(100, 200)
        resize = inp(inp(block('winctrl_resize_window_value'), 'VALUE', block('text', TEXT='Editor')),
                     'SIZE', block('text', TEXT='800,600'))
        self.run_plan(resize)
        self.window.resizeTo.assert_called_once_with(800, 600)

    def test_process_value_variants(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        running = inp(block('winctrl_process_running_value'), 'VALUE', block('text', TEXT='notepad.exe'))
        self.assertTrue(r.value(running))
        b = inp(block('winctrl_if_process_value'), 'VALUE', block('text', TEXT='notepad.exe'))
        inp(b, 'DO', block('winctrl_return', 'yes'))
        inp(b, 'ELSE', block('winctrl_return', 'no'))
        self.assertEqual(self.run_plan(b), 'yes')

    def test_ocr_value_variants(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        read_block = inp(block('winctrl_read_text_value', SCREEN='primary', LANG='deu'), 'AREA',
                         block('text', TEXT='10,20,300,400'))
        with patch('winctrl_extensions.ocr.read_screen_text', return_value='Erkannter Text') as read:
            self.assertEqual(r.value(read_block), 'Erkannter Text')
        read.assert_called_once_with('10,20,300,400', 'primary', 'deu')
        wait_block = inp(block('winctrl_wait_text_value', SECONDS=5), 'VALUE', block('text', TEXT='OK'))
        with patch('winctrl_extensions.ocr.locate_text', return_value=(3, 4)) as locate:
            self.run_plan(wait_block)
        locate.assert_called_once_with('OK', '', 'all', 'deu+eng')
        click_block = inp(block('winctrl_click_text_value'), 'VALUE', block('text', TEXT='OK'))
        with patch('winctrl_extensions.ocr.locate_text', return_value=(50, 60)) as locate:
            self.run_plan(click_block)
        locate.assert_called_once_with('OK', '', 'all', 'deu+eng')
        self.gui.moveTo.assert_called_once_with(50, 60)
        self.gui.click.assert_called_once_with(button='left')

    def test_input_value_variants(self):
        self.run_plan(inp(block('winctrl_type_text_value'), 'VALUE', block('text', TEXT='Hallo')))
        self.gui.write.assert_called_with('Hallo')
        self.run_plan(inp(block('winctrl_set_clipboard_value'), 'VALUE', block('text', TEXT='Hallo Welt')))
        self.clip.copy.assert_called_with('Hallo Welt')
        self.run_plan(inp(block('winctrl_press_key_value'), 'VALUE', block('text', TEXT='enter')))
        self.gui.press.assert_called_with('enter')
        self.run_plan(inp(block('winctrl_hotkey_value'), 'VALUE', block('text', TEXT='ctrl+s')))
        self.gui.hotkey.assert_called_with('ctrl', 's')

    def test_notify_value(self):
        b = inp(inp(block('winctrl_notify_value'), 'TITLE', block('text', TEXT='Titel')),
                'MESSAGE', block('text', TEXT='Nachricht'))
        with patch('notifications.toast') as toast:
            self.run_plan(b)
        toast.assert_called_once_with('Titel', 'Nachricht')

    def test_start_value_variants(self):
        with patch('executor.subprocess.Popen') as popen:
            popen.return_value.pid = 123
            self.run_plan(inp(block('winctrl_start_app_value'), 'VALUE', block('text', TEXT='notepad.exe')))
            self.run_plan(inp(block('winctrl_start_app_hidden_value'), 'VALUE',
                              block('text', TEXT='powershell -NoProfile -File shot.ps1')))
        self.assertEqual(popen.call_count, 2)
        with patch('executor.store_apps.launch') as launch:
            self.run_plan(inp(block('winctrl_start_store_app_value'), 'VALUE',
                              block('text', TEXT='4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App')))
        launch.assert_called_once_with('4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App')
        with patch('executor.webbrowser.open', return_value=True) as opener:
            self.run_plan(inp(block('winctrl_open_url_value'), 'VALUE', block('text', TEXT='https://example.com')))
        opener.assert_called_once_with('https://example.com')

    def test_mouse_value_variants(self):
        self.run_plan(inp(block('winctrl_mouse_move_value'), 'VALUE', block('text', TEXT='50,60')))
        self.gui.moveTo.assert_called_with(50, 60)
        self.run_plan(inp(block('winctrl_mouse_drag_value'), 'VALUE', block('text', TEXT='50,60')))
        self.gui.dragTo.assert_called_with(50, 60, duration=0.5)
        b = inp(block('winctrl_mouse_click_at_value', BUTTON='left'), 'VALUE', block('text', TEXT='50,60'))
        self.run_plan(b)
        self.gui.click.assert_called_with(button='left')

    def test_file_scroll_wait_volume_value_variants(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        with patch('executor.os.path.exists', return_value=True):
            self.assertTrue(r.value(inp(block('winctrl_file_exists_value'), 'VALUE', block('text', TEXT='test'))))
        self.run_plan(inp(block('winctrl_scroll_value'), 'VALUE', block('math_number', NUM=2)))
        self.gui.scroll.assert_called_with(2)
        self.run_plan(inp(block('winctrl_wait_value'), 'VALUE', block('math_number', NUM=0)))
        self.run_plan(inp(block('winctrl_volume_value'), 'VALUE', block('text', TEXT='35')))
        self.volume.SetMasterVolumeLevelScalar.assert_called_with(0.35, None)

    def test_screenshot_value(self):
        b = inp(inp(block('winctrl_screenshot_value'), 'VALUE', block('text', TEXT=r'C:\Bilder\shot.png')),
                'AREA', block('text', TEXT='10,20,300,400'))
        with patch('winctrl_extensions.screenshot', return_value=(r'C:\Bilder\shot.png', (1920, 1080))) as shot, \
                patch('winctrl_extensions.remember_screenshot'):
            self.run_plan(b)
        shot.assert_called_once_with(r'C:\Bilder\shot.png', 'all', '10,20,300,400')

    def test_image_value_variants(self):
        r = executor.Runner(plan(block('winctrl_when')), {}, lambda *args: None)
        exists = inp(block('winctrl_image_exists_value'), 'IMAGE', block('text', TEXT='vorlage.png'))
        position = inp(block('winctrl_image_position_value'), 'IMAGE', block('text', TEXT='vorlage.png'))
        with patch('winctrl_extensions.vision.locate', return_value=(10, 20)) as locate:
            self.assertTrue(r.value(exists))
            self.assertEqual(r.value(position), '10,20')
        locate.assert_called_with('vorlage.png', 'all', 0.9)
        wait_block = inp(block('winctrl_wait_image_value', SECONDS=5), 'IMAGE', block('text', TEXT='vorlage.png'))
        with patch('winctrl_extensions.vision.locate', return_value=(1, 2)):
            self.run_plan(wait_block)
        self.assertIn(('INFO', 'Bild gefunden: vorlage.png'), self.logs)
        click_block = inp(block('winctrl_click_image_value', BUTTON='left'), 'IMAGE', block('text', TEXT='vorlage.png'))
        with patch('winctrl_extensions.vision.locate', return_value=(50, 60)):
            self.run_plan(click_block)
        self.gui.moveTo.assert_called_with(50, 60)
        self.gui.click.assert_called_with(button='left')

    def test_value_variant_with_param(self):
        b = inp(block('winctrl_focus_window_value'), 'VALUE',
                block('winctrl_param', NAME='title', DEFAULT='Editor'))
        self.run_plan(b)
        self.window.activate.assert_called_once()



REAL_REMEMBER_SCREENSHOT = ext.remember_screenshot


class FakeImage:
    """Stands in for a PIL image; save() writes a small marker file."""
    def __init__(self, mode='RGBA'):
        self.mode = mode
        self.size = (3840, 1080)
        self.saved = []

    def convert(self, mode):
        converted = FakeImage(mode)
        converted.saved = self.saved
        return converted

    def save(self, path, format=None, **options):
        self.saved.append((path, format, self.mode, options))
        with open(path, 'wb') as f:
            f.write(b'image')


class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        self.logs = []
        self.image = FakeImage()
        self.grab = types.ModuleType('PIL.ImageGrab')
        self.grab.grab = Mock(return_value=self.image)
        pil = types.ModuleType('PIL')
        pil.ImageGrab = self.grab
        self.modules = patch.dict(sys.modules, {'PIL': pil, 'PIL.ImageGrab': self.grab})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        remember = patch('winctrl_extensions.remember_screenshot')
        self.remember = remember.start()
        self.addCleanup(remember.stop)

    def run_plan(self, b):
        return executor.execute_plan(plan(b), {'action_timeout_minutes': 1},
                                     lambda level, text: self.logs.append((level, text)))

    def test_saves_png_and_returns_path(self):
        target = os.path.join(self.dir, 'neu', 'ordner', 'shot.png')
        result = self.run_plan(chain(block('winctrl_screenshot', target, SCREEN='all'),
                                     inp(block('winctrl_return_value'), 'TEXT', block('winctrl_screenshot_path'))))
        self.assertEqual(result, target)
        self.grab.grab.assert_called_once_with(all_screens=True)
        self.assertEqual(self.image.saved, [(target + '.tmp', 'PNG', 'RGBA', {})])
        self.assertTrue(os.path.isfile(target))
        self.assertFalse(os.path.exists(target + '.tmp'))
        self.assertIn(('INFO', f'Screenshot gespeichert: {target} (3840x1080)'), self.logs)
        self.remember.assert_called_once_with(target, (3840, 1080))

    def test_remember_failure_only_warns(self):
        self.remember.side_effect = OSError('schreibgeschützt')
        target = os.path.join(self.dir, 'shot.png')
        self.run_plan(block('winctrl_screenshot', target))
        self.assertTrue(os.path.isfile(target))
        self.assertIn(('WARNING', 'Screenshot gespeichert, aber /screenshot/last nicht aktualisiert: schreibgeschützt'), self.logs)

    def test_area_crops_screenshot(self):
        target = os.path.join(self.dir, 'shot.png')
        self.run_plan(block('winctrl_screenshot', target, SCREEN='all', AREA='10,20,300,400'))
        self.grab.grab.assert_called_once_with(bbox=(10, 20, 300, 400), all_screens=True)
        self.assertTrue(os.path.isfile(target))

    def test_invalid_area_is_rejected(self):
        target = os.path.join(self.dir, 'shot.png')
        with self.assertRaisesRegex(ValueError, 'Bereich'):
            self.run_plan(block('winctrl_screenshot', target, AREA='10,20'))
        self.grab.grab.assert_not_called()
        self.assertEqual(os.listdir(self.dir), [])

    def test_remember_writes_pointer(self):
        import json
        import storage
        with patch.object(storage, 'DATA', Path(self.dir)):
            REAL_REMEMBER_SCREENSHOT(r'C:\Bilder\shot.png', (1920, 1080))
        with open(os.path.join(self.dir, ext.LAST_SCREENSHOT_FILE), encoding='utf-8') as f:
            record = json.load(f)
        self.assertEqual({k: record[k] for k in ('path', 'width', 'height')},
                         {'path': r'C:\Bilder\shot.png', 'width': 1920, 'height': 1080})
        self.assertRegex(record['time'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$')

    def test_replace_retries_while_target_is_open(self):
        with patch('winctrl_extensions.os.replace', side_effect=[PermissionError('belegt'), PermissionError('belegt'), None]) as replace, \
                patch('winctrl_extensions.time.sleep') as sleep:
            ext.replace_with_retry('a.tmp', 'a.png')
        self.assertEqual(replace.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        with patch('winctrl_extensions.os.replace', side_effect=PermissionError('belegt')), patch('winctrl_extensions.time.sleep'):
            with self.assertRaises(PermissionError):
                ext.replace_with_retry('a.tmp', 'a.png', attempts=3)

    def test_primary_jpeg_and_placeholders(self):
        with patch.dict(os.environ, {'WINCTRL_TEST_DIR': self.dir}), patch('winctrl_extensions.time.strftime', return_value='20261129-120000'):
            result = self.run_plan(chain(block('winctrl_screenshot', r'%WINCTRL_TEST_DIR%\bild_{zeit}.JPG', SCREEN='primary'),
                                         inp(block('winctrl_return_value'), 'TEXT', block('winctrl_screenshot_path'))))
        self.assertEqual(result, os.path.join(self.dir, 'bild_20261129-120000.JPG'))
        self.grab.grab.assert_called_once_with(all_screens=False)
        self.assertEqual(self.image.saved[0][1:], ('JPEG', 'RGB', {'quality': 90}))
        self.assertTrue(os.path.isfile(result))

    def test_secondary_monitor(self):
        monitors = [(False, (3840, 0, 5760, 1080)), (True, (0, 0, 1920, 1080)), (False, (-2560, -360, 0, 1080))]
        target = os.path.join(self.dir, 'shot.png')
        with patch('winctrl_extensions.list_monitors', return_value=monitors):
            self.run_plan(block('winctrl_screenshot', target, SCREEN='secondary'))
        self.grab.grab.assert_called_once_with(bbox=(-2560, -360, 0, 1080), all_screens=True)
        self.assertTrue(os.path.isfile(target))

    def test_secondary_monitor_missing(self):
        target = os.path.join(self.dir, 'shot.png')
        with patch('winctrl_extensions.list_monitors', return_value=[(True, (0, 0, 1920, 1080))]):
            with self.assertRaisesRegex(RuntimeError, 'Kein zweiter Monitor'):
                self.run_plan(block('winctrl_screenshot', target, SCREEN='secondary'))
        self.grab.grab.assert_not_called()
        self.assertEqual(os.listdir(self.dir), [])

    def test_unknown_screen(self):
        with self.assertRaisesRegex(ValueError, 'Bildschirmauswahl'):
            self.run_plan(block('winctrl_screenshot', os.path.join(self.dir, 'shot.png'), SCREEN='third'))
        self.grab.grab.assert_not_called()

    def test_overwrites_existing_file(self):
        target = os.path.join(self.dir, 'shot.png')
        with open(target, 'wb') as f:
            f.write(b'alt')
        self.run_plan(block('winctrl_screenshot', target))
        with open(target, 'rb') as f:
            self.assertEqual(f.read(), b'image')

    def test_path_before_screenshot_is_empty(self):
        self.assertEqual(self.run_plan(inp(block('winctrl_return_value'), 'TEXT', block('winctrl_screenshot_path'))), '')

    def test_rejects_bad_paths(self):
        for value, message in (('', 'Dateipfad'), ('shot.png', 'vollständigen Pfad'),
                               (os.path.join(self.dir, 'shot.gif'), r'\.png, \.jpg oder \.bmp')):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, message):
                    self.run_plan(block('winctrl_screenshot', value))
        self.grab.grab.assert_not_called()

    def test_jpeg_and_bmp_formats(self):
        for name, fmt, mode, options in [('shot.jpg', 'JPEG', 'RGB', {'quality': 90}),
                                         ('shot.jpeg', 'JPEG', 'RGB', {'quality': 90}),
                                         ('shot.bmp', 'BMP', 'RGBA', {})]:
            with self.subTest(name=name):
                target = os.path.join(self.dir, name)
                self.run_plan(block('winctrl_screenshot', target))
                self.assertTrue(os.path.isfile(target))
                self.assertEqual(self.image.saved[-1], (target + '.tmp', fmt, mode, options))

    def test_grab_failure(self):
        self.grab.grab.side_effect = OSError('screen grab failed')
        target = os.path.join(self.dir, 'shot.png')
        with self.assertRaisesRegex(RuntimeError, 'PC gesperrt'):
            self.run_plan(block('winctrl_screenshot', target))
        self.assertEqual(os.listdir(self.dir), [])

    def test_save_failure_removes_temp_file(self):
        def broken_save(path, format=None, **options):
            with open(path, 'wb') as f:
                f.write(b'halb')
            raise OSError('Datenträger voll')
        self.image.save = broken_save
        with self.assertRaisesRegex(OSError, 'Datenträger voll'):
            self.run_plan(block('winctrl_screenshot', os.path.join(self.dir, 'shot.png')))
        self.assertEqual(os.listdir(self.dir), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
