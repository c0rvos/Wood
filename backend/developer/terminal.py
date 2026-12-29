"""One explicitly approved, noninteractive PowerShell command per job."""
import os
from pathlib import Path
import subprocess
from threading import Lock, Thread
from time import monotonic
from uuid import uuid4

from backend.providers.models import ModelError


class Terminal:
    def __init__(self):
        self.lock = Lock()
        self.process = self.job = None
        self.id = ""
        self.output = b""
        self.status = ""

    def start(self, root, command):
        if os.name != "nt":
            raise ModelError("terminal_failed")
        import win32api
        import win32job
        import win32con
        shell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
        allowed = {"SYSTEMROOT","WINDIR","COMSPEC","PROCESSOR_ARCHITECTURE","NUMBER_OF_PROCESSORS",
                   "PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMDATA","PROGRAMW6432","PATHEXT","PATH",
                   "APPDATA","LOCALAPPDATA","USERPROFILE","USERNAME","TEMP","TMP","HOMEDRIVE",
                   "HOMEPATH","SYSTEMDRIVE","OS","PSMODULEPATH","PUBLIC"}
        env = {k:v for k,v in os.environ.items() if k.upper() in allowed}
        with self.lock:
            if self.process:
                raise ModelError("terminal_busy", 409)
            job = win32job.CreateJobObject(None, "")
            info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
            info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
            # Wait for stdin so no user command runs before the job owns the process.
            script = ("[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
                      "$null = [Console]::ReadLine(); & {\n"+command+"\n}; "
                      "if (!$?) {exit 1}")
            proc = subprocess.Popen([str(shell),"-NoLogo","-NoProfile","-NonInteractive","-Command",script],
                                    cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                handle = win32api.OpenProcess(win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE,
                                              False, proc.pid)
                try:
                    win32job.AssignProcessToJobObject(job, handle)
                finally:
                    handle.Close()
                proc.stdin.write(b"\r\n")
                proc.stdin.close()
            except Exception:
                proc.kill()
                job.Close()
                raise ModelError("terminal_failed") from None
            self.process, self.job = proc, job
            self.id, self.output, self.status = uuid4().hex, b"", "Running"
            self.deadline = monotonic()+15
            reader = Thread(target=self._read, args=(proc,), daemon=True)
            reader.start()
            Thread(target=self._watch, args=(proc,reader), daemon=True).start()
            return {"job":self.id}

    def _read(self, proc):
        with proc.stdout:
            while chunk := proc.stdout.read1(8192):
                with self.lock:
                    if self.process is not proc:
                        return
                    self.output = (self.output+chunk)[-65536:]

    def _watch(self, proc, reader):
        limit = monotonic()+180
        while True:
            try:
                code = proc.wait(timeout=.25)
                reason = f"Exit {code}"
            except subprocess.TimeoutExpired:
                if monotonic() < min(limit, self.deadline):
                    continue
                reason = "Timed out"
            with self.lock:
                if self.process is not proc:
                    return
                self.job.Close()
                self.job = None
            reader.join(1)
            with self.lock:
                if self.process is not proc:
                    return
                self.status = reason
                self.process = None
            return

    def poll(self, job, stop=False):
        with self.lock:
            if job != self.id or not job:
                raise ModelError("terminal_failed")
            self.deadline = monotonic()+15
            if stop and self.process:
                self._stop()
            return dict(output=self.output.decode("utf8","replace"), status=self.status, running=bool(self.process))

    def _stop(self):
        if self.job:
            self.job.Close()
        self.process = self.job = None
        self.status = "Stopped"

    def shutdown(self):
        with self.lock:
            self._stop()
            self.id, self.output = "", b""
