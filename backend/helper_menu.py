"""WOOD shortcuts and quick chat. No browser tokens or hosted credentials in this process."""
import asyncio
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
import webbrowser

BG, CARD, TEXT, ACCENT = "#241e37", "#3e3354", "#fff3e2", "#ffcb99"


def open_wood(panel):
    webbrowser.open("http://127.0.0.1:5173/#"+panel)


async def local_chat(text, history, context):
    from backend.config import Settings
    from backend.model_router import Generation, context as build, select
    from backend.providers.models import complete

    settings = Settings(_env_file=None, api_token="desktop-local-only"*2)
    body = Generation(message=text, strategy="auto", local_only=True, history=history,
                      memories=context, memory_for=["ollama"], style="concise", max_tokens=512)
    route = (await select(body, settings))[0]
    return await complete(build(body, route), settings)


class HelperMenu:
    def __init__(self, root, memory_path, dismiss, center, open_panel=open_wood):
        self.root, self.dismiss, self.center = root, dismiss, center
        self.open_panel = open_panel
        self.memory_path = memory_path
        self.memory = None
        self.window = None
        self.menu = tk.Menu(root, tearoff=False, font=("Segoe UI", 11),
                            bg=BG, fg=TEXT, activebackground=CARD, activeforeground=ACCENT)

    def close(self):
        if self.window is not None:
            self.window.destroy()
            self.window = None

    def open(self, x, y):
        self.menu.delete(0, "end")
        def add(label, action):
            self.menu.add_command(label=label, command=action)
        if self.memory_path:
            add("Quick chat…", self.chat)
        for title, panel in (("Open WOOD chat","chat"), ("Voice controls","voice"),
                             ("Review actions","runs"),
                             ("Developer workspace","developer"),
                             ("Workflows","workflows"),
                             ("Computer control","computer"), ("My memories","memory"),
                             ("Calendar","calendar"), ("Notifications","notifications"),
                             ("Personal knowledge","knowledge"), ("Tasks","tasks"), ("Focus timer","focus")):
            add(title, lambda p=panel: self.open_panel(p))
        self.menu.add_separator()
        self.menu.add_cascade(label="Logo size",menu=self.appearance_menu)
        add("Center at top", self.center)
        self.menu.add_separator()
        add("Turn off WOOD helper", self.dismiss)
        try:
            self.menu.tk_popup(x, y)
        finally:
            self.menu.grab_release()

    def panel(self, title):
        import win32api
        import win32con
        self.close()
        win = self.window = tk.Toplevel(self.root, bg=BG)
        win.withdraw()
        win.title("WOOD  ·  "+title)
        win.attributes("-toolwindow", True, "-topmost", True)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda _: self.close())
        box = tk.Frame(win, background=BG, padx=14, pady=12)
        box.pack(fill="both", expand=True)

        def position():
            if self.window is not win:
                return
            x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
            monitor = win32api.MonitorFromPoint((x+self.root.winfo_width()//2,y), win32con.MONITOR_DEFAULTTONEAREST)
            left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
            win.update_idletasks()
            w, h = win.winfo_reqwidth(), win.winfo_reqheight()
            px = max(left,min(x+self.root.winfo_width()//2-w//2,right-w-10))
            py = max(top,min(bottom-h,y+self.root.winfo_height()+8 if y-h-40<top else y-h-40))
            # Tk interprets a leading minus as distance from the opposite edge.
            gx = f"+{px}" if px >= 0 else str(px+w-win.winfo_screenwidth())
            gy = f"+{py}" if py >= 0 else str(py+h-win.winfo_screenheight())
            win.geometry(gx+gy)
            win.deiconify()
        win.after_idle(position)
        return box

    def button(self, parent, label, command):
        button = tk.Button(parent, text=label, command=command, font=("Segoe UI", 10),
                           bg=CARD, fg=TEXT, activebackground=ACCENT, activeforeground=BG,
                           relief="flat", cursor="hand2", padx=8, pady=3)
        button.pack(side="left", padx=2, fill="x", expand=True)
        return button

    def message(self, box, text):
        label = tk.Label(box, text=text, font=("Segoe UI", 11), wraplength=310,
                         bg=BG, fg=ACCENT, justify="left", anchor="w")
        label.pack(fill="x", pady=(0, 9))
        return label

    def chat(self):
        if self.window is not None:
            self.window.lift()
            self.window.focus_force()
            return
        from backend.companion import Companion
        from backend.providers.models import ModelError
        if self.memory is None:
            self.memory = Companion(self.memory_path)
        box = self.panel("Quick chat")
        win = self.window
        self.message(box, "Quick chat  ·  Local to this PC")
        log = tk.Text(box, width=39, height=9, wrap="word", state="disabled", bg=CARD,
                      fg=TEXT, font=("Segoe UI", 10), relief="flat", padx=9, pady=8)
        log.tag_configure("wood", foreground=ACCENT)
        log.pack(fill="both")
        entry = tk.Entry(box, font=("Segoe UI", 11), bg=TEXT, fg=BG, relief="flat")
        entry.pack(fill="x", ipady=5, pady=(10, 5))
        win.after(120, entry.focus_force)
        ai = tk.BooleanVar(value=False)
        tk.Checkbutton(box, text="Use local Ollama + relevant memories", variable=ai, bg=BG,
                       fg=TEXT, activebackground=BG, activeforeground=TEXT, selectcolor=CARD,
                       font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 5))
        history = []

        def append(text, assistant=True):
            log.configure(state="normal")
            log.insert("end", ("WOOD   " if assistant else "You   ")+text+"\n\n", "wood" if assistant else "")
            log.see("end")
            log.configure(state="disabled")

        def send(_event=None):
            text = entry.get().strip()
            if not text or entry["state"] == "disabled":
                return
            if len(text) > 2000:
                append("Try a shorter message, or open WOOD for a longer chat.")
                return
            if text.strip().casefold() in ("start focus", "focus timer", "tasks", "show tasks"):
                entry.delete(0, "end")
                self.open_panel("focus" if "focus" in text.casefold() else "tasks")
                return
            try:
                data = self.memory.respond(text)
            except ModelError as exc:
                append("Please remove private credentials." if exc.code == "secret_detected"
                       else "Keep each memory under 500 characters.")
                return
            entry.delete(0, "end")
            append(text, False)
            if data["learned"]:
                append("Saved a detail in Memory on this PC.")
            if data["reply"] or not ai.get():
                append(data["reply"] or data["fallback"] or
                       "For a longer conversation, turn on local Ollama or open WOOD. I can also save a note with “Remember: …”.")
                return
            entry.configure(state="disabled")
            button.configure(state="disabled", text="Thinking…")
            queue = Queue()
            def generate():
                try:
                    queue.put(asyncio.run(local_chat(text, history[-4:], data["context"])))
                except Exception:
                    queue.put(None)
            def finish():
                if win is not self.window:
                    return
                try:
                    answer = queue.get_nowait()
                except Empty:
                    win.after(100, finish)
                    return
                if answer:
                    history.append({"provider":"ollama","question":text,"answer":answer[:12000]})
                append(answer or data["fallback"] or "I couldn’t reach a local chat model. Check Ollama or open WOOD.")
                entry.configure(state="normal")
                button.configure(state="normal", text="Send")
                entry.focus_set()
            Thread(target=generate, daemon=True).start()
            win.after(100, finish)
        entry.bind("<Return>", send)
        button = self.button(box, "Send", send)
        self.button(box, "Open WOOD", lambda: self.open_panel("chat"))
        self.button(box, "Memory", lambda: self.open_panel("memory"))
