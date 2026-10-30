"""Chrome DevTools Protocol mijozi: GibLab sahifasini brauzer orqali boshqarish.

GibLabPP' dagi xato tuzatilgan: brauzerning tizim oynalari (alert/confirm, masalan
"Файлы созданы успешно") ochilganda sahifa JS'i to'xtab qolardi. Endi `Page.javascriptDialogOpening`
hodisasi kelishi bilan oyna darhol yopiladi va matni `dialogs` ro'yxatiga yoziladi.
"""
import json
import os
import shutil
import subprocess
import time
import urllib.request

import websocket

from modules.stanok_jonatish import js_steps

PORT = 9333


def find_browser() -> str:
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")
    for p in (rf"{pf}\Google\Chrome\Application\chrome.exe", rf"{pf86}\Google\Chrome\Application\chrome.exe",
              rf"{local}\Google\Chrome\Application\chrome.exe", rf"{pf86}\Microsoft\Edge\Application\msedge.exe",
              rf"{pf}\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p):
            return p
    found = shutil.which("chrome") or shutil.which("msedge")
    if found:
        return found
    raise RuntimeError("Google Chrome yoki Microsoft Edge topilmadi")


class CdpError(Exception):
    pass


class Cdp:
    def __init__(self, port: int = PORT, log=lambda m: None):
        self.port = port
        self.log = log
        self.ws: websocket.WebSocket | None = None
        self.proc: subprocess.Popen | None = None
        self._next_id = 1
        self.dialogs: list[str] = []   # yopilgan tizim oynalarining matnlari
        self._loading = False          # sahifa yuklanmoqda (Page.* hodisalari bo'yicha)
        self._loaded_at = 0.0

    # ---------- ulanish ----------
    def _page_ws(self, url: str) -> str | None:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=3) as r:
                pages = json.loads(r.read().decode("utf-8"))
        except OSError:
            return None
        page = next((p for p in pages if p.get("type") == "page" and p.get("url", "").startswith(url)), None)
        return page and page.get("webSocketDebuggerUrl")

    def start(self, url: str, show: bool = False) -> None:
        url = url.rstrip("/")
        ws_url = self._page_ws(url)
        if not ws_url:
            profile = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "EmanStudio", "chrome-profile")
            os.makedirs(profile, exist_ok=True)
            args = [find_browser(), f"--remote-debugging-port={self.port}", f"--user-data-dir={profile}",
                    "--no-first-run", "--no-default-browser-check", "--disable-background-timer-throttling",
                    "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
                    "--window-size=1400,900"]
            args += [f"--app={url}/#projects"] if show else ["--headless=new", f"{url}/#projects"]
            self.proc = subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            t0 = time.time()
            while not ws_url and time.time() - t0 < 30:
                time.sleep(0.3)
                ws_url = self._page_ws(url)
            if not ws_url:
                raise CdpError("Brauzerga ulanib bo'lmadi")
        self.ws = websocket.create_connection(ws_url, timeout=5, suppress_origin=True)
        self.call("Page.enable", {}, 10)
        self._wait_ready()
        # zaxira: alert umuman chiqmasin (sahifa yangilansa ham)
        guard = "window.alert=m=>{(window.__esAlerts=window.__esAlerts||[]).push(String(m));};"
        self.call("Page.addScriptToEvaluateOnNewDocument", {"source": guard}, 10)
        self.call("Runtime.evaluate", {"expression": guard}, 10)

    def _wait_ready(self, timeout: float = 30) -> None:
        """Sahifa haqiqatan yuklanguncha kutadi.

        Brauzer ochilganda boshida bo'sh hujjat "complete" holatida turadi, haqiqiy yuklash keyinroq
        boshlanadi — shuning uchun Page hodisalari kuzatiladi va holat 1 soniya barqaror bo'lishi talab qilinadi.
        """
        t0 = time.time()
        stable_since = None
        while time.time() - t0 < timeout:
            try:
                r = self.call("Runtime.evaluate", {"expression": "document.readyState+'|'+performance.getEntriesByType('navigation').length",
                                                   "returnByValue": True}, 5)
                ready = r.get("result", {}).get("value") == "complete|1" and not self._loading
            except CdpError:
                ready = False
            if ready:
                stable_since = stable_since or time.time()
                if time.time() - stable_since >= 1.0:
                    return
            else:
                stable_since = None
            time.sleep(0.25)

    # ---------- xabar almashish ----------
    def _send(self, method: str, params: dict) -> int:
        mid = self._next_id
        self._next_id += 1
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        return mid

    def call(self, method: str, params: dict | None = None, timeout: float = 30) -> dict:
        mid = self._send(method, params or {})
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise CdpError(f"GibLab javob bermadi ({int(timeout)} s)")
            self.ws.settimeout(min(left, 1.0))
            try:
                raw = self.ws.recv()
            except websocket.WebSocketTimeoutException:
                continue
            except (websocket.WebSocketConnectionClosedException, OSError):
                raise CdpError("Brauzer yopildi")
            msg = json.loads(raw)
            method = msg.get("method")
            if method == "Page.javascriptDialogOpening":
                self._handle_dialog(msg.get("params", {}))
            elif method in ("Page.frameStartedNavigating", "Page.frameStartedLoading"):
                self._loading = True
            elif method in ("Page.loadEventFired", "Page.frameStoppedLoading"):
                self._loading = False
                self._loaded_at = time.time()
            elif msg.get("id") == mid:
                if "error" in msg:
                    raise CdpError(f"CDP: {msg['error']}")
                return msg.get("result", {})

    def _handle_dialog(self, p: dict) -> None:
        text = f"{p.get('type', 'alert')}: {p.get('message', '')}"
        self.dialogs.append(p.get("message", ""))
        self.log(f"  GibLab oynasi avtomatik yopildi — {text}")
        self._send("Page.handleJavaScriptDialog", {"accept": True})

    def run(self, body: str, timeout: float = 120) -> dict:
        """JS qadamini GibLab yordamchilari bilan bajaradi; qadam `return` bilan qiymat qaytaradi.

        Bajarilish paytida sahifa almashib qolsa (yuklanish) — sahifa tayyor bo'lgach bir marta qayta uriniladi.
        """
        try:
            return self._run_once(body, timeout)
        except CdpError as e:
            if "context was destroyed" not in str(e) and "Cannot find context" not in str(e):
                raise
            self.log("  sahifa qayta yuklandi — qadam takrorlanmoqda")
            self._wait_ready()
            return self._run_once(body, timeout)

    def _run_once(self, body: str, timeout: float) -> dict:
        expr = ("(async()=>{" + js_steps.HELPERS + "try{const __v=await (async()=>{" + body + "})();"
                "return JSON.stringify({ok:true,v:__v});}catch(e){return JSON.stringify({ok:false,err:String(e&&e.message||e)});}})()")
        res = self.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True}, timeout + 5)
        value = res.get("result", {}).get("value")
        if not isinstance(value, str):
            raise CdpError(f"Kutilmagan javob: {res}")
        outer = json.loads(value)
        if not outer.get("ok"):
            raise CdpError(outer.get("err", "noma'lum xato"))
        v = outer.get("v")
        return v if isinstance(v, dict) else {"value": v}

    def close(self) -> None:
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
