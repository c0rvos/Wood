import base64
import ctypes
from io import BytesIO
import os
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from backend.model_router import private_text
from backend.providers.models import ModelError

PROGRAMS = {"notepad.exe":"Notepad", "calculatorapp.exe":"Calculator", "calc.exe":"Calculator",
            "mspaint.exe":"Paint", "paintapp.exe":"Paint"}


class WindowAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    handle: int
    pid: int
    action: Literal["minimize","restore","maximize"]
    confirmed: Literal[True]


class MediaAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["quieter","louder","mute","play_pause"]
    confirmed: Literal[True]


def windows():
    if os.name != "nt":
        return []
    import win32gui as gui
    import win32process
    import win32api
    rows = []
    def inspect(hwnd, _):
        try:
            if not gui.IsWindowVisible(hwnd) or gui.GetWindow(hwnd,4):
                return
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            process = win32api.OpenProcess(0x1000,False,pid)  # QUERY_LIMITED_INFORMATION
            try:
                path = ctypes.create_unicode_buffer(1024)
                length = ctypes.c_ulong(len(path))
                if not ctypes.windll.kernel32.QueryFullProcessImageNameW(
                        ctypes.c_void_p(int(process)), 0, path, ctypes.byref(length)):
                    return
                app = PROGRAMS.get(Path(path.value).name.lower())
                if app:
                    rows.append({"handle":hwnd,"pid":pid,"app":app,"minimized":bool(gui.IsIconic(hwnd))})
            finally:
                process.Close()
        except (OSError,gui.error):
            pass
    gui.EnumWindows(inspect,None)
    return rows


def window_action(body: WindowAction):
    if not any(w["handle"]==body.handle and w["pid"]==body.pid for w in windows()):
        raise ModelError("window_missing",409)
    command = {"minimize":6,"restore":9,"maximize":3}[body.action]
    if not ctypes.windll.user32.ShowWindowAsync(ctypes.c_void_p(body.handle),command):
        raise ModelError("app_unavailable")
    return {"requested":body.action}


def media(body: MediaAction):
    if os.name != "nt":
        raise ModelError("app_unavailable")
    import win32gui
    code = {"quieter":9,"louder":10,"mute":8,"play_pause":14}[body.action]
    try:
        shell = win32gui.FindWindow("Shell_TrayWnd",None)
        if not shell:
            raise ModelError("app_unavailable")
        win32gui.PostMessage(shell,0x0319,shell,code<<16)  # WM_APPCOMMAND
    except win32gui.error:
        raise ModelError("app_unavailable") from None
    return {"requested":body.action}


class Frame(BaseModel):
    image: str = Field(max_length=1800000)


async def analyze(body: Frame):
    # The browser's screen picker provides exactly one frame. No desktop capture API here.
    try:
        raw = base64.b64decode(body.image,validate=True)
        with Image.open(BytesIO(raw),formats=["JPEG","PNG"]) as src:
            if src.width*src.height > 8000000 or max(src.size)>4096:
                raise ValueError
            image = ImageOps.exif_transpose(src).convert("RGBA")
    except (OSError,ValueError,Image.DecompressionBombError):
        raise ModelError("invalid_frame") from None
    palette = image.convert("RGB").resize((96,96)).quantize(5)
    colors = ["#%02x%02x%02x"%tuple(palette.getpalette()[i*3:i*3+3])
              for _,i in sorted(palette.getcolors(), reverse=True)]
    result = {"width":image.width,"height":image.height,"colors":colors,"text":"","ocr":"unavailable"}
    if os.name!="nt":
        return result
    try:
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
        from winrt.windows.storage.streams import DataWriter
        engine = OcrEngine.try_create_from_user_profile_languages()
        if not engine:
            return result
        writer = DataWriter()
        writer.write_bytes(image.tobytes("raw","BGRA"))
        bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(),BitmapPixelFormat.BGRA8,
                                                        *image.size,BitmapAlphaMode.IGNORE)
        try:
            recognized = await engine.recognize_async(bitmap)
            text = "\n".join(line.text for line in recognized.lines).strip()
        finally:
            bitmap.close()
        if private_text(text):
            result["ocr"]="private"
        else:
            result.update(text=text[:8000],ocr="ok")
    except (ImportError,OSError,RuntimeError):
        pass
    return result
