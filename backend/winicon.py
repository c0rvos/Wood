"""Embed a Windows .ico into a PE executable and maintain the branded Electron runtime.

Pure ctypes (kernel32 resource updater) with no third-party build tools. Safe to import on any platform.
"""
import os
from pathlib import Path
import struct
import sys
import tempfile

RT_ICON = 1
RT_GROUP_ICON = 14
LOAD_LIBRARY_AS_DATAFILE = 0x00000002


def parse_ico(ico_bytes: bytes):
    if len(ico_bytes) < 6:
        raise ValueError("ICO file is too small")
    reserved, kind, count = struct.unpack_from("<HHH", ico_bytes, 0)
    if reserved != 0 or kind != 1 or not 0 < count <= 256 or len(ico_bytes) < 6 + 16 * count:
        raise ValueError("Invalid ICO directory")
    entries = []
    for index in range(count):
        offset = 6 + 16 * index
        w, h, colors, res, planes, bpp, size, image_offset = struct.unpack_from("<BBBBHHII", ico_bytes, offset)
        if not size or image_offset + size > len(ico_bytes):
            raise ValueError("Invalid ICO image entry")
        entries.append(((w, h, colors, res, planes, bpp, size), ico_bytes[image_offset:image_offset + size]))
    return entries


def set_exe_icon(exe_path, ico_path):
    """Replace every RT_GROUP_ICON group in exe_path with the images from ico_path."""
    if sys.platform != "win32":
        raise OSError("Windows executables are only branded on Windows")
    import ctypes
    from ctypes import wintypes

    exe = Path(exe_path)
    ico = Path(ico_path)
    if not exe.is_file() or not ico.is_file():
        raise FileNotFoundError(f"Missing executable or icon: {exe} / {ico}")
    entries = parse_ico(ico.read_bytes())

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    kernel32.LoadLibraryExW.restype = wintypes.HMODULE
    kernel32.FreeLibrary.argtypes = [wintypes.HMODULE]
    kernel32.FreeLibrary.restype = wintypes.BOOL
    kernel32.EnumResourceNamesExW.argtypes = [
        wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.LPARAM,
        wintypes.DWORD, wintypes.WORD,
    ]
    kernel32.EnumResourceNamesExW.restype = wintypes.BOOL
    kernel32.EnumResourceLanguagesExW.argtypes = [
        wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.LPARAM, wintypes.DWORD, wintypes.WORD,
    ]
    kernel32.EnumResourceLanguagesExW.restype = wintypes.BOOL
    kernel32.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    kernel32.BeginUpdateResourceW.restype = wintypes.HANDLE
    kernel32.UpdateResourceW.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.WORD, ctypes.c_void_p, wintypes.DWORD,
    ]
    kernel32.UpdateResourceW.restype = wintypes.BOOL
    kernel32.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    kernel32.EndUpdateResourceW.restype = wintypes.BOOL

    enum_name_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p,
                                      ctypes.c_void_p, wintypes.LPARAM)
    enum_lang_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p,
                                      ctypes.c_void_p, wintypes.WORD, wintypes.LPARAM)

    def is_int_resource(value):
        return bool(value) and value < 0xFFFF

    module = kernel32.LoadLibraryExW(str(exe), None, LOAD_LIBRARY_AS_DATAFILE)
    if not module:
        raise ctypes.WinError(ctypes.get_last_error())
    keep_alive = []
    icon_ids, groups = [], []
    try:
        def on_icon_name(_m, _t, name, _p):
            if is_int_resource(name):
                icon_ids.append(name)
            return True

        def on_group_name(_m, _t, name, _p):
            if is_int_resource(name):
                langs = []

                def on_lang(_mm, _tt, _nn, lang, _pp):
                    langs.append(lang)
                    return True

                cb = enum_lang_type(on_lang)
                keep_alive.append(cb)
                kernel32.EnumResourceLanguagesExW(module, RT_GROUP_ICON, name, cb, 0, 0, 0)
                groups.append((name, tuple(langs) or (0x0409,)))
            return True

        name_cb = enum_name_type(on_icon_name)
        group_cb = enum_name_type(on_group_name)
        keep_alive.extend([name_cb, group_cb])
        kernel32.EnumResourceNamesExW(module, RT_ICON, name_cb, 0, 0, 0)
        kernel32.EnumResourceNamesExW(module, RT_GROUP_ICON, group_cb, 0, 0, 0)
    finally:
        kernel32.FreeLibrary(module)
        keep_alive.clear()

    if not groups:
        groups = [(1, (0x0409,))]
    langs = sorted({lang for _, ls in groups for lang in ls})
    first_id = max(max(icon_ids, default=0) + 1, 1000)
    new_ids = [first_id + i for i in range(len(entries))]

    handle = kernel32.BeginUpdateResourceW(str(exe), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    def update(resource_type, name, lang, payload):
        buf = ctypes.create_string_buffer(payload)
        if not kernel32.UpdateResourceW(handle, resource_type, name, lang, buf, len(payload)):
            raise ctypes.WinError(ctypes.get_last_error())

    committed = False
    try:
        for lang in langs:
            for icon_id, (_, image) in zip(new_ids, entries):
                update(RT_ICON, icon_id, lang, image)
        group_payload = struct.pack("<HHH", 0, 1, len(entries)) + b"".join(
            struct.pack("<BBBBHHIH", *meta, icon_id) for (meta, _), icon_id in zip(entries, new_ids)
        )
        for name, group_langs in groups:
            for lang in group_langs:
                update(RT_GROUP_ICON, name, lang, group_payload)
        committed = True
        if not kernel32.EndUpdateResourceW(handle, False):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        if not committed:
            kernel32.EndUpdateResourceW(handle, True)
    # Nudge Explorer icon cache for in-place updates at the same path.
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.SHChangeNotify.argtypes = [ctypes.c_int, wintypes.UINT, wintypes.LPCWSTR, wintypes.LPCWSTR]
        shell32.SHChangeNotify(0x00002000, 0x0005, str(exe), None)
    except Exception:
        pass


def ensure_branded_electron(dist_dir, ico_path):
    """Return a branded WOOD.exe next to electron.exe, creating/updating it if needed."""
    dist = Path(dist_dir)
    source = dist / "electron.exe"
    target = dist / "WOOD.exe"
    if sys.platform != "win32" or not source.is_file():
        return target if target.is_file() else (source if source.is_file() else None)
    try:
        ico_mtime = Path(ico_path).stat().st_mtime_ns
        stale = (not target.is_file()
                 or target.stat().st_mtime_ns < max(source.stat().st_mtime_ns, ico_mtime))
        if stale:
            fd, temp_name = tempfile.mkstemp(suffix=".exe", prefix=".wood-electron-", dir=str(dist))
            os.close(fd)
            temp = Path(temp_name)
            try:
                import shutil
                shutil.copyfile(source, temp)
                set_exe_icon(temp, ico_path)
                os.replace(temp, target)
            finally:
                temp.unlink(missing_ok=True)
        return target if target.is_file() else source
    except Exception:
        # Never block desktop startup over icon branding; electron.exe remains usable.
        return target if target.is_file() else source
