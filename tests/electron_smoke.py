"""Native Electron smoke test, isolated from the owner's profile and credentials."""
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch

import uvicorn
import win32con
import win32gui
import win32process

from backend import desktop, electron
from backend.config import Settings
from backend.providers import keys


class TestWindow(electron.Electron):
    def events(self, proc, host, panels):
        windows = []
        def inspect(hwnd, _):
            if win32process.GetWindowThreadProcessId(hwnd)[1]==proc.pid and win32gui.IsWindowVisible(hwnd):
                windows.append(hwnd)
        deadline = monotonic()+15
        while not windows and monotonic()<deadline and proc.poll() is None:
            win32gui.EnumWindows(inspect, None)
            sleep(.1)
        assert windows and host.boot is None, (windows, proc.poll())
        hwnd = windows[0]
        try:
            self.channel.settimeout(9)
            assert win32gui.GetWindowText(hwnd)=="WOOD",win32gui.GetWindowText(hwnd)
            ready = self.replies.readline(1024)
            assert ready==b"rendered\n",ready
            self.send(type="show",panel="tasks")
            assert self.replies.readline(1024)==b"tasks\n"
        finally:
            win32gui.PostMessage(hwnd,win32con.WM_CLOSE,0,0)
        assert proc.wait(timeout=8)==0


def main(preview=None):
    with TemporaryDirectory() as tmp, socket.socket() as sock:
        folder = Path(tmp)
        sock.bind(("127.0.0.1",0))
        address = f"127.0.0.1:{sock.getsockname()[1]}"
        origin = "http://"+address
        # Instrument only the disposable test window; no remote debugging port.
        entry = folder/"smoke.cjs"
        entry.write_text((electron.ENTRY.read_text().replace("__dirname",repr(str(electron.ENTRY.parent)))) + """
app.on('browser-window-created', (_, window) => {
  const page=window.webContents
  async function rendered(selector, label) {
    const present=await page.executeJavaScript(`new Promise(resolve=>{
      const found=()=>document.querySelector('${selector}')
      if(found())return resolve(true)
      const changes=new MutationObserver(()=>{if(found()){changes.disconnect();resolve(true)}})
      changes.observe(document.body,{childList:true,subtree:true})
      setTimeout(()=>resolve(false),5000)
    })`)
    if(label==='rendered' && present && PREVIEW) {
      await page.executeJavaScript("document.fonts.ready.then(()=>document.querySelector('.landscape img').decode())")
      await page.executeJavaScript("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))")
      require('fs').writeFileSync(PREVIEW,(await page.capturePage()).toPNG())
    }
    channel.write((present ? label : 'missing '+label)+'\\n')
  }
  page.once('did-finish-load',async ()=>{
    await rendered('html[data-shell=electron] .desktop .desk-new','rendered')
    await rendered('dialog[data-panel=tasks]','tasks')
  })
})
""".replace("PREVIEW",repr(str(preview)) if preview else "null"),encoding="utf-8")
        with patch.object(electron,"ENTRY",entry),patch.object(desktop,"HOST",address), patch.object(desktop,"ORIGIN",origin), \
             patch.object(keys,"CONFIG_JSON",folder/"providers.json"):
            shell = TestWindow()
            host = desktop.DesktopHost(Settings(_env_file=None,api_token="dummy"*9,
                                                sqlite_path=folder/"db"),picker=shell.choose_folder)
            server = uvicorn.Server(uvicorn.Config(host,interface="asgi3",log_level="error",ws="none"))
            thread = Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
            thread.start()
            try:
                shell.run(electron.executable(),folder,origin,host,desktop.PANELS)
            finally:
                server.should_exit=True
                thread.join(8)
            print("Electron bootstrap, React sidebar, helper shortcut and clean shutdown passed.")


if __name__ == "__main__":
    main()
