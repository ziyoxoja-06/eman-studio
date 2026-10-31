"""Windows bildirishnomasi (o'ng pastki burchakdagi xabar). Qo'shimcha kutubxonasiz — PowerShell orqali.

Hech qachon xato tashlamaydi va asosiy ishni kutdirmaydi.
"""
import subprocess
import sys
import threading

_PS = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$t = [System.Security.SecurityElement]::Escape($env:ES_TITLE)
$b = [System.Security.SecurityElement]::Escape($env:ES_BODY)
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$t</text><text>$b</text></binding></visual></toast>")
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($xml))
"""


def notify(title: str, body: str) -> None:
    if sys.platform != "win32":
        return

    def run():
        try:
            import os
            env = dict(os.environ, ES_TITLE=title[:120], ES_BODY=body[:400])
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _PS],
                           env=env, timeout=20, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            pass
    threading.Thread(target=run, daemon=True, name="Notify").start()
