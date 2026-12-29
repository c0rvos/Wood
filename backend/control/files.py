"""Single-directory text workspace. No client-supplied paths or executable files."""
import os
import ntpath
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from backend.model_router import private_text
from backend.providers.models import ModelError

LIMIT = 128 * 1024
NAME = re.compile(r"[\w-][\w .()-]{0,94}\.(?:txt|md|json|csv)", re.I)


class FileAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["read","create","save","copy","rename","archive","restore"]
    name: str = Field(max_length=100)
    target: str = Field(default="", max_length=100)
    version: str = Field(default="", max_length=128)
    text: str = Field(default="", max_length=LIMIT)
    confirmed: StrictBool = False


def regular(path: Path):
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or getattr(st,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ModelError("file_denied")
    if st.st_size > LIMIT:
        raise ModelError("file_too_large")
    return {"name":path.name, "size":st.st_size, "version":f"{st.st_ino}:{st.st_mtime_ns}:{st.st_size}"}


def valid_name(name):
    return bool(NAME.fullmatch(name)) and not ntpath.isreserved(name) and ".." not in name


class Files:
    def __init__(self, root: Path):
        self.root = root
        self.lock = Lock()

    def folder(self, archived):
        root = self.root
        for folder in ([root, root/"Archive"] if archived else [root]):
            if folder.is_symlink() or folder.is_junction():
                raise ModelError("file_denied")
            folder.mkdir(mode=0o700, exist_ok=True)
        return folder

    def path(self, name, archived=False):
        if not valid_name(name):
            raise ModelError("file_denied")
        return self.folder(archived)/name

    def listing(self):
        with self.lock:
            rows = []
            for archived in (False,True):
                for path in self.folder(archived).iterdir():
                    if valid_name(path.name):
                        try:
                            rows.append({**regular(path), "archived":archived})
                        except (ModelError,OSError):
                            continue
            return sorted(rows, key=lambda r:r["name"].casefold())

    def apply(self, body: FileAction):
        with self.lock:
            action = body.action
            if action != "read" and not body.confirmed:
                raise ModelError("file_confirmation", 409)
            path = self.path(body.name, action=="restore")
            if action != "create":
                info = regular(path)
                if action != "read" and info["version"] != body.version:
                    raise ModelError("file_changed",409)
            if action in ("archive","restore","rename"):
                target = self.path(body.target if action=="rename" else body.name, action=="archive")
                if os.path.lexists(target):
                    raise ModelError("file_exists",409)
                path.rename(target)
                return regular(target)
            text = body.text
            if action in ("read","copy"):
                text = path.read_text(encoding="utf-8-sig")
            if "\x00" in text or private_text(text):
                raise ModelError("secret_detected")
            if action=="read":
                return {**info, "text":text}
            if len(text.encode("utf8")) > LIMIT:
                raise ModelError("file_too_large")
            if action=="copy":
                path = self.path(body.target)
            if action=="save":
                tmp = None
                try:
                    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf8", newline="") as f:
                        tmp = Path(f.name)
                        f.write(text)
                    if regular(path)["version"] != body.version:
                        raise ModelError("file_changed",409)
                    tmp.replace(path)
                finally:
                    if tmp:
                        tmp.unlink(missing_ok=True)
            else:
                with path.open("x",encoding="utf8",newline="") as f:
                    f.write(text)
            return regular(path)
