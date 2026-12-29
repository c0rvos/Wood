"""Exercise the real, isolated Windows tab and its shortcuts without moving the mouse."""
from multiprocessing import Pipe
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import win32gui
import win32process

from backend.desktop_pet import DesktopPet, Appearance, configure
from backend.helper import Helper


def resize(folder):
    helper = DesktopPet(folder)
    try:
        helper.enable(True)
        pid = helper.process.pid
        for size in (24, 16, 40, 32):
            configure(helper.flag, Appearance(size=size))
            left, top, right, _ = Helper.bounds((0, 0))
            deadline = monotonic()+5
            windows = []
            def inspect(hwnd, _):
                if win32process.GetWindowThreadProcessId(hwnd)[1] == pid and win32gui.IsWindowVisible(hwnd):
                    windows.append(win32gui.GetWindowRect(hwnd))
            while monotonic() < deadline:
                windows.clear()
                win32gui.EnumWindows(inspect, None)
                if any(x+r == left+right and y == top and r-x == size+22 and b-y == size+6
                       for x,y,r,b in windows):
                    break
                sleep(.1)
            else:
                raise AssertionError((size, windows))
    finally:
        helper.shutdown()


def shortcuts(folder):
    parent, child = Pipe()
    tab = Helper(child, folder/"pip.enabled", folder/"notebook.db", True)
    root = tab.root
    def events():
        root.update()
        tab.canvas.event_generate("<Enter>")
        root.after(300, root.quit)
        root.mainloop()
        assert tab.expanded
        x1,y1,x2,y2,_ = next(area for area in tab.areas if area[4]=="tasks")
        def click(x, y):
            tab.canvas.event_generate("<ButtonPress-1>", x=x, y=y)
            tab.canvas.event_generate("<ButtonRelease-1>", x=x, y=y)
            root.update()
        click((x1+x2)//2, (y1+y2)//2)
        assert parent.poll(1) and parent.recv_bytes()==b"tasks"
        assert not tab.expanded
        click(root.winfo_width()//2, 12)
        assert "Quick chat" in tab.menu.window.title()
        tab.menu.close()
        tab.menu.appearance_menu.invoke(0)
        assert tab.options.size==16
    try:
        tab.draw()
        root.deiconify()
        events()
    finally:
        root.destroy()
        parent.close()
        child.close()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        resize(Path(tmp))
        shortcuts(Path(tmp))
        print("WOOD helper: top center, all sizes, hover, tasks, quick chat and menu passed.")
