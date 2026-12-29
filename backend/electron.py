"""The private parent/child channel never exposes a desktop token to the renderer."""
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
from threading import Lock
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT/"desktop/main.cjs"


def executable():
    for base in (ROOT/"desktop/runtime", ROOT/"frontend/node_modules/electron/dist"):
        branded = base/"WOOD.exe"
        exe = base/"electron.exe"
        if exe.is_file():
            icon = next((p for p in (ROOT/"art/wood.ico", ROOT/"desktop/wood.ico",
                                     ROOT/"frontend/dist/wood.ico") if p.is_file()), None)
            if icon:
                from backend.winicon import ensure_branded_electron
                return ensure_branded_electron(base, icon)
            return branded if branded.is_file() else exe
        if branded.is_file():
            return branded
    return None


def prepare_profile(folder):
    profile = folder/"electron-profile"
    profile.mkdir(exist_ok=True)
    old = folder/"desktop-profile/EBWebView/Default/Local Storage/leveldb"
    target = profile/"Local Storage/leveldb"
    # Copy only this app's Chromium local storage once; leave WebView2 untouched.
    if old.is_dir() and not target.exists():
        stage = profile/"import-leveldb"
        shutil.copytree(old, stage, ignore=shutil.ignore_patterns("LOCK", "LOG", "LOG.old"),
                        dirs_exist_ok=True)
        target.parent.mkdir(exist_ok=True)
        stage.rename(target)
    return profile


class Electron:
    def __init__(self):
        self.channel = None
        self.writes = Lock()
        self.picks = Lock()

    def send(self, **data):
        with self.writes:
            self.channel.sendall((json.dumps(data)+"\n").encode("ascii"))

    def choose_folder(self):
        if not self.channel or not self.picks.acquire(blocking=False):
            return None
        try:
            self.send(type="folder")
            line = self.replies.readline(131072)
            if line:
                path = json.loads(line)
                return path if isinstance(path, str) else None
        except (OSError, ValueError):
            return None
        finally:
            self.picks.release()

    def run(self, exe, folder, origin, host, panels):
        profile = prepare_profile(folder)
        keep = {"SYSTEMROOT","WINDIR","PATH","TEMP","TMP","APPDATA","LOCALAPPDATA",
                "USERPROFILE","HOMEDRIVE","HOMEPATH","PROGRAMDATA","COMSPEC",
                "PROGRAMFILES","PROGRAMFILES(X86)","COMMONPROGRAMFILES","USERNAME"}
        env = {k:v for k,v in os.environ.items() if k.upper() in keep}
        env["WOOD_PROFILE"] = str(profile)
        # Windows GUI executables lack reliable stdin. Authenticate a one-use
        # loopback channel before handing the child the single-use start URL.
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1",0))
            listener.listen(1)
            listener.settimeout(.5)
            env["WOOD_CHANNEL"] = str(listener.getsockname()[1])
            env["WOOD_NONCE"] = secrets.token_hex(32)
            proc = subprocess.Popen([exe, ENTRY], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                deadline = monotonic()+15
                while proc.poll() is None and monotonic()<deadline:
                    try:
                        channel, _ = listener.accept()
                    except TimeoutError:
                        continue
                    with channel:
                        channel.settimeout(2)
                        with channel.makefile("rb") as replies:
                            try:
                                proof = replies.readline(66)
                            except OSError:
                                continue
                            if not secrets.compare_digest(proof, (env["WOOD_NONCE"]+"\n").encode()):
                                continue
                            listener.close()
                            channel.settimeout(None)
                            self.channel, self.replies = channel, replies
                            self.send(type="start", url=origin+host.boot)
                            try:
                                self.events(proc, host, panels)
                            finally:
                                channel.shutdown(socket.SHUT_RDWR)
                            return
                raise RuntimeError("Electron failed to connect")
            finally:
                self.channel = None
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait()

    def events(self, proc, host, panels):
        while True:
            try:
                if proc.wait(timeout=.25):
                    raise RuntimeError("Electron exited unexpectedly")
                return
            except subprocess.TimeoutExpired:
                pass
            panel = host.api.state.pet.next_panel()
            if panel in panels or host.voice.attention.is_set():
                host.voice.attention.clear()
                self.send(type="show", panel=panel if panel in panels else None)
