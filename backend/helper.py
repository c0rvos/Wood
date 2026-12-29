"""Small, non-activating WOOD tab at the top of the Windows work area."""
from pathlib import Path
import tkinter as tk
from tkinter import font

from PIL import Image, ImageTk
import win32api
import win32con as wc
import win32gui as gui

from backend.desktop_pet import activity, appearance, configure
from backend.helper_menu import ACCENT, BG, CARD, TEXT, HelperMenu, open_wood

TRANSPARENT = "#ff00fe"


class Helper:
    def __init__(self, pipe, flag, memory_path, in_app):
        self.pipe, self.flag, self.memory_path, self.in_app = pipe, flag, memory_path, in_app
        self.previous = gui.GetForegroundWindow()
        root = self.root = tk.Tk()
        root.withdraw()
        root.title("WOOD · Helper")
        root.overrideredirect(True)
        root.configure(bg=TRANSPARENT)
        root.attributes("-transparentcolor", TRANSPARENT, "-toolwindow", True, "-topmost", True)
        self.canvas = tk.Canvas(root, bg=TRANSPARENT, bd=0, highlightthickness=0, cursor="hand2")
        self.canvas.pack(fill="both", expand=True)
        self.font = font.Font(family="Segoe UI", size=9, weight="bold")
        self.cell = max(52, self.font.measure("Tasks")+20)
        self.options = appearance(flag)
        front = Path(__file__).resolve().parents[1] / "frontend"
        path = next(p for p in (front/"dist/wood-sprite.png", front/"public/wood-sprite.png") if p.is_file())
        with Image.open(path) as image:
            self.source = image.convert("RGBA")
        self.resize_logo()
        self.notice = self.drag = self.timer = None
        self.expanded = False
        self.areas = []
        self.work = self.bounds((0, 0))
        self.anchor = None
        self.menu = HelperMenu(root, memory_path, self.dismiss, self.center, self.open_panel)
        picker = self.menu.appearance_menu = tk.Menu(self.menu.menu, tearoff=False)
        self.size = tk.IntVar(value=self.options.size)
        for pixels in (16, 24, 32, 40):
            picker.add_radiobutton(label=f"{pixels} px", value=pixels, variable=self.size,
                                   command=self.set_size)
        self.canvas.bind("<Enter>", lambda _: self.hover(True))
        self.canvas.bind("<Leave>", lambda _: self.hover(False))
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Button-3>", lambda e: self.more(e.x_root, e.y_root))
        root.update_idletasks()
        self.hwnd = gui.GetParent(root.winfo_id())
        style = gui.GetWindowLong(self.hwnd, wc.GWL_EXSTYLE)
        gui.SetWindowLong(self.hwnd, wc.GWL_EXSTYLE, style | wc.WS_EX_NOACTIVATE)

    @staticmethod
    def bounds(point):
        monitor = win32api.MonitorFromPoint(point, wc.MONITOR_DEFAULTTONEAREST)
        return win32api.GetMonitorInfo(monitor)["Work"]

    def resize_logo(self):
        n = self.options.size
        self.logo = ImageTk.PhotoImage(self.source.resize((n, n), Image.Resampling.NEAREST))

    def set_size(self):
        options = appearance(self.flag).model_copy(update={"size": self.size.get()})
        configure(self.flag, options)
        self.refresh()

    def center(self):
        self.anchor = None
        self.draw()

    def draw(self):
        left, top, right, _ = self.work
        n = self.options.size
        header = n + 6
        row = max(28, self.font.metrics("linespace")+10)
        width = 4*self.cell+12 if self.expanded else n+22
        height = header + (row+5 if self.expanded else 0)
        if self.expanded and self.notice:
            height += row
        anchor = (left+right)//2 if self.anchor is None else self.anchor
        x = max(left, min(right-width, anchor-width//2))
        cx = min(width-n//2-11, max(n//2+11, anchor-x))
        c = self.canvas
        c.delete("all")
        self.areas.clear()
        # Square against the screen edge, rounded on the two exposed corners.
        w, h = width, height
        c.create_polygon(0,0, w,0, w,h-10, w-2,h-5, w-5,h-2, w-10,h,
                         10,h, 5,h-2, 2,h-5, 0,h-10, fill=BG)
        c.create_image(cx, header//2, image=self.logo)
        if self.notice:
            dot = cx+n//2+3
            c.create_oval(dot-3, 5, dot+3, 11, fill=ACCENT, outline="")
        if self.expanded:
            def shortcut(label, action, x1, y1, span, color=TEXT):
                x2, y2 = x1+span, y1+row
                tag = f"item{len(self.areas)}"
                rect = c.create_rectangle(x1+1, y1+1, x2-1, y2-1, fill=BG, outline="", tags=tag)
                c.create_text((x1+x2)//2, (y1+y2)//2, text=label, font=self.font, fill=color, tags=tag)
                c.tag_bind(tag, "<Enter>", lambda _: c.itemconfigure(rect, fill=CARD))
                c.tag_bind(tag, "<Leave>", lambda _: c.itemconfigure(rect, fill=BG))
                self.areas.append((x1, y1, x2, y2, action))
            for i, name in enumerate(("Chat", "Tasks", "Voice", "More")):
                shortcut(name, name.lower(), 6+i*self.cell, header, self.cell)
            if self.notice:
                shortcut(self.notice[0]+"  ›", self.notice[1], 6, header+row, width-12, ACCENT)
        self.root.geometry(f"{width}x{height}")
        self.root.update_idletasks()
        gui.SetWindowPos(self.hwnd, wc.HWND_TOPMOST, x, top, width, height, wc.SWP_NOACTIVATE)

    def cancel_hover(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    def hover(self, expand):
        self.cancel_hover()
        if self.drag or self.expanded == expand:
            return

        def change():
            self.timer = None
            self.expanded = expand
            self.draw()
        self.timer = self.root.after(220 if expand else 300, change)

    def press(self, event):
        self.cancel_hover()
        action = next((a for l,t,r,b,a in self.areas if l <= event.x < r and t <= event.y < b), "quick")
        self.drag = (event.x_root, event.y_root, action)

    def move(self, event):
        if not self.drag:
            return
        x, y, action = self.drag
        if action and max(abs(event.x_root-x), abs(event.y_root-y)) < 5:
            return
        self.drag = (x, y, None)
        self.expanded = False
        self.work = self.bounds((event.x_root, event.y_root))
        self.anchor = event.x_root
        self.draw()

    def release(self, event):
        if not self.drag:
            return
        action = self.drag[2]
        self.drag = None
        if not action:
            return
        if action == "more":
            self.more(event.x_root, event.y_root)
            return
        self.expanded = False
        self.draw()
        if action == "quick" and self.memory_path:
            self.menu.chat()
        else:
            self.open_panel("chat" if action == "quick" else action)

    def more(self, x, y):
        self.cancel_hover()
        self.expanded = False
        self.draw()
        self.size.set(self.options.size)
        self.menu.open(x, y)

    def open_panel(self, panel):
        if self.in_app:
            self.pipe.send_bytes(panel.encode("ascii"))
        else:
            open_wood(panel)

    def dismiss(self):
        self.flag.unlink(missing_ok=True)
        self.root.destroy()

    def refresh(self):
        self.options = appearance(self.flag)
        self.resize_logo()
        self.notice = activity(self.memory_path) if self.options.alerts else None
        self.draw()

    def tick(self, step=0):
        try:
            if self.pipe.poll():
                self.root.destroy()
                return
        except (EOFError, OSError):
            self.root.destroy()
            return
        if not self.drag:
            if self.options != appearance(self.flag):
                self.refresh()
            elif step == 0:
                work = self.bounds((self.root.winfo_rootx()+self.root.winfo_width()//2,
                                    self.root.winfo_rooty()))
                notice = activity(self.memory_path) if self.options.alerts else None
                if work != self.work or notice != self.notice:
                    self.work, self.notice = work, notice
                    self.draw()
        self.root.after(400, self.tick, (step+1) % 10)

    def run(self):
        self.draw()
        self.root.deiconify()
        self.root.update()
        if self.previous and gui.GetForegroundWindow() == self.hwnd and gui.IsWindow(self.previous):
            try:
                gui.SetForegroundWindow(self.previous)
            except gui.error:
                pass
        self.pipe.send_bytes(b"ready")
        self.tick()
        self.root.mainloop()
