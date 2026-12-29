"""WOOD's Windows entry point. One native window and one private, in-process API."""
import ctypes
import json
import multiprocessing
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
from threading import Event, Thread
import time

import uvicorn
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.staticfiles import StaticFiles

from backend.api import create_app
from backend.config import Settings
from backend.voice import Voice

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "frontend"
DIST = FRONT / "dist"
PORT = 17483
HOST = f"127.0.0.1:{PORT}"
ORIGIN = "http://"+HOST
PANELS = {"chat","tasks","memory","calendar","notifications","knowledge","focus","computer","voice","developer","workflows","runs"}


def choose_folder():
    import webview
    from System import Action
    from backend.developer.picker import pick
    window = webview.windows[0]
    selected = []

    def show():
        selected.append(pick(window.native))

    # Run the native picker on the WebView's STA thread.
    window.native.Invoke(Action(show))
    return selected[0] if selected else None


class DesktopHost:
    """Serve bundled UI assets and authenticate only the window launched by this process."""
    def __init__(self, settings, assets=DIST, picker=None):
        self.voice = Voice()
        self.api = create_app(settings, voice=self.voice, picker=picker or choose_folder)
        self.auth = b"Bearer "+settings.api_token.get_secret_value().encode()
        self.boot = "/start/"+secrets.token_urlsafe(32)
        self.session = secrets.token_urlsafe(32)
        self.files = StaticFiles(directory=assets)
        self.index = (assets/"index.html").read_text("utf8").replace(
            "<head>", '<head><meta name="wood-desktop" content="windows">')

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.api(scope, receive, send)
        path = scope["path"]
        headers = Headers(scope=scope)
        request = Request(scope)
        response = Response(status_code=403)
        local = (request.client and request.client.host=="127.0.0.1" and headers.get("host")==HOST
                 and headers.get("origin", ORIGIN)==ORIGIN)
        if local and self.boot and path == self.boot and request.method == "GET":
            self.boot = None
            response = RedirectResponse("/", status_code=303)
            response.set_cookie("wood_desktop", self.session, httponly=True, samesite="strict")
            response.headers["Referrer-Policy"] = "no-referrer"
        elif local and secrets.compare_digest(request.cookies.get("wood_desktop","").encode(), self.session.encode()):
            if path.startswith("/api/v1/") or path=="/api/launch":
                if headers.get("x-wood-client")=="local" and request.method in ("GET","PATCH","POST","DELETE"):
                    if path=="/api/v1/auth/sign-out":
                        self.voice.stop()
                        self.api.state.workspace.reset()
                    forwarded = [(k,v) for k,v in scope["headers"] if k.lower()!=b"authorization"]
                    forwarded.append((b"authorization",self.auth))
                    return await self.api({**scope, "path":"/launch" if path=="/api/launch" else path,
                                           "headers":forwarded}, receive, send)
            elif request.method == "GET":
                if path in ("/", "/index.html"):
                    self.voice.stop()
                    self.api.state.workspace.reset()
                    response = HTMLResponse(self.index, headers={
                        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                            "img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; "
                            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
                        "Referrer-Policy":"no-referrer"})
                else:
                    try:
                        return await self.files(scope, receive, send)
                    except HTTPException:
                        response = Response(status_code=404)
        response.headers["Cache-Control"] = "no-store"
        await response(scope, receive, send)


def build():
    index = DIST/"index.html"
    sources = [FRONT/"index.html", FRONT/"package.json", FRONT/"vite.config.ts",
               *(FRONT/"src").rglob("*"), *(FRONT/"public").rglob("*")]
    if index.is_file() and not any(p.is_file() and p.stat().st_mtime > index.stat().st_mtime for p in sources):
        return
    npm = shutil.which("npm.cmd")
    if not npm:
        raise RuntimeError("Install Node.js and build the interface. See README.md.")
    subprocess.run([npm, "run", "build"], cwd=FRONT, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run():
    from backend.electron import Electron, executable
    import win32api
    import win32event
    import win32gui
    from PIL import Image

    os.chdir(ROOT)
    mutex = win32event.CreateMutex(None, False, r"Local\WOOD.PersonalAssistant")
    if win32api.GetLastError()==183:
        hwnd = win32gui.FindWindow(None,"WOOD")
        if hwnd:
            win32gui.ShowWindow(hwnd,9)
            win32gui.SetForegroundWindow(hwnd)
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WOOD.PersonalAssistant")
    build()
    settings = Settings()
    folder = settings.sqlite_path.parent.resolve()
    folder.mkdir(exist_ok=True, parents=True)
    icon = folder/"wood.ico"
    with Image.open(DIST/"wood-512.png") as image:
        image.save(icon, sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
    exe = executable()
    shell = Electron() if exe else None
    host = DesktopHost(settings, picker=shell.choose_folder if shell else None)
    server = uvicorn.Server(uvicorn.Config(host, interface="asgi3", log_config=None, access_log=False,
                                           ws="none", proxy_headers=False, timeout_graceful_shutdown=3))
    done = Event()
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", PORT))
        thread = Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            limit = time.monotonic()+15
            while not server.started:
                if time.monotonic()>limit or not thread.is_alive():
                    raise RuntimeError("The local WOOD service could not start.")
                done.wait(.05)
            if shell:
                return shell.run(exe, folder, ORIGIN, host, PANELS)
            import webview
            webview.settings["ALLOW_DOWNLOADS"] = True
            webview.settings["ALLOW_FILE_URLS"] = False
            window = webview.create_window("WOOD", ORIGIN+host.boot, width=1140, height=820,
                                           min_size=(690,570), background_color="#1c1730")
            def helper_events():
                while not done.wait(.25):
                    panel = host.api.state.pet.next_panel()
                    wake = host.voice.attention.is_set()
                    if panel in PANELS or wake:
                        host.voice.attention.clear()
                        window.restore()
                        window.show()
                    if panel in PANELS:
                        window.evaluate_js("window.dispatchEvent(new CustomEvent('wood-panel',{detail:"
                                           +json.dumps(panel)+"}))")
            webview.start(helper_events, gui="edgechromium", private_mode=False, icon=str(icon),
                          storage_path=str(folder/"desktop-profile"))
        finally:
            done.set()
            server.should_exit = True
            thread.join(8)
            mutex.Close()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        run()
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, f"WOOD could not start ({type(exc).__name__}). "
            "Check the Windows setup in README.md and that port 17483 is free.", "WOOD", 0x10)
