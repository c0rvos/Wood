"""First-run setup for the portable Windows distribution."""
from multiprocessing import freeze_support
from pathlib import Path
from secrets import token_urlsafe


if __name__=="__main__":
    freeze_support()
    try:
        if not Path(".env").exists():
            with Path(".env").open("x",encoding="ascii") as file:
                file.write("WOOD_API_TOKEN="+token_urlsafe(48)+"\n")
        from backend.desktop import run
        run()
    except Exception as exc:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,"Startup failed ("+type(exc).__name__+
            "). Extract the complete archive into a writable folder and install WebView2.","WOOD",0x10)
