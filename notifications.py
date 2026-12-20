"""Windows toast notifications from the worker process (PowerShell/WinRT, no extra module)."""
import base64
import html
import subprocess
import sys


def _script(title, message):
    safe_title = html.escape(str(title), quote=True)
    safe_message = html.escape(str(message), quote=True)
    return (
        "$ErrorActionPreference = 'Stop'\n"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null\n"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null\n"
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument\n"
        "$xml.LoadXml('<toast><visual><binding template=\"ToastGeneric\">"
        f"<text>{safe_title}</text><text>{safe_message}</text>"
        "</binding></visual></toast>')\n"
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)\n"
        "$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'\n"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)\n"
    )


def toast(title, message, timeout=15):
    """Show a Windows toast notification; raises RuntimeError when PowerShell fails."""
    script = _script(title, message)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    command = ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    options = {}
    if sys.platform == "win32":
        try:
            from executor import hidden_process_options

            options = hidden_process_options()
        except Exception:
            options = {}
    try:
        subprocess.run(command, check=True, timeout=timeout, **options)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("Windows-Benachrichtigung fehlgeschlagen: " + str(error)) from error
