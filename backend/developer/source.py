"""Project registry, bounded source views and revision-checked text edits."""
from codecs import BOM_UTF8
from collections import Counter
from difflib import unified_diff
from hashlib import sha256
import json
import ntpath
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile, gettempdir
from uuid import uuid4

from backend.providers.models import ModelError

LIMIT = 256 * 1024
SKIP = {"node_modules", "dist", "build", "target", "venv", "__pycache__", "vendor",
        "coverage", "bin", "obj", "appdata", "windows", "programdata", "program files",
        "program files (x86)", "system volume information", "desktop-profile"}
EXTENSIONS = set(("py pyi js ts tsx jsx mjs cjs vue svelte css scss less html htm xml svg "
                  "md rst txt toml yaml yml json jsonc csv sql sh ps1 bat cmd go rs cs fs java "
                  "kt swift cpp c h hpp rb php dart lua r scala zig ini cfg graphql proto").split())
SYMBOL = re.compile(
    r"^\s*(?:(?:export|default|public|private|static|async|pub|abstract)\s+)*"
    r"(?:class|def|function|interface|type|enum|struct|fn|func|trait|const|let)\s+([\w$]+)")


def check_name(name):
    if (not name or name.startswith((".", "$")) or name.endswith((" ", ".")) or
            ntpath.isreserved(name) or name.casefold() in SKIP or
            re.search(r'[/\\:~\x00-\x1f\u202a-\u202e\u2066-\u2069]', name) or
            re.search(r"(?i)(?:^|[._-])(?:credentials?|secrets?|tokens?|passwords?|id_rsa|api-models|"
                      r"service.account|private.key|mcp\.json)(?:[._-]|$)", name)):
        raise ModelError("source_denied")


def inspect(path, folder=False):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or stat.S_ISLNK(info.st_mode)
            or (not stat.S_ISDIR(info.st_mode) if folder else
                not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > LIMIT)):
        raise ModelError("source_denied")
    return info


def project_root(path, *, parent=False):
    if (not path.is_absolute() or path.parent == path or (path == Path.home() and not parent)
            or str(path).startswith(("\\\\", "//"))):
        raise ModelError("project_denied")
    temp = Path(gettempdir()).resolve()
    current = temp if temp in path.parents else Path(path.anchor)
    for part in path.relative_to(current).parts:
        check_name(part)
        current /= part
        inspect(current, True)
    if path.resolve(strict=True) != path:
        raise ModelError("project_denied")
    return path


def source_path(root, relative):
    parts = relative.split("/")
    if len(parts) > 32 or len(relative) > 450:
        raise ModelError("source_denied")
    path = root
    for part in parts[:-1]:
        check_name(part)
        path /= part
        inspect(path, True)
    check_name(parts[-1])
    path /= parts[-1]
    if path.suffix[1:].lower() not in EXTENSIONS and path.name.lower() not in ("makefile","dockerfile","license"):
        raise ModelError("source_denied")
    if os.path.lexists(path):
        inspect(path)
    return path


def atomic(path, data, before=None):
    temporary = NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temporary as out:
            out.write(data)
        if before:
            before()
        os.replace(temporary.name, path)
    finally:
        # Explicit cleanup is required on Windows, where delete-on-close is not used.
        try:
            os.unlink(temporary.name)
        except FileNotFoundError:
            pass


class Projects:
    def __init__(self, file):
        self.file = file

    def all(self):
        return json.loads(self.file.read_text("utf8")) if self.file.exists() else []

    def save(self, rows):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        atomic(self.file, json.dumps(rows).encode())
        return rows

    def add(self, folder, name=""):
        path = project_root(Path(folder), parent=bool(name))
        if name:
            check_name(name)
            path /= name
            if os.path.lexists(path):
                raise ModelError("file_exists", 409)
            path.mkdir()
        rows = self.all()
        old = next((r for r in rows if Path(r["path"]) == path), None)
        row = old or {"id":uuid4().hex, "path":str(path), "name":path.name}
        return self.save([row] + [r for r in rows if r != old][:39])

    def get(self, project):
        for row in self.all():
            if row["id"] == project:
                return project_root(Path(row["path"]))
        raise ModelError("project_denied", 404)


def read(root, relative, optional=False):
    path = source_path(root, relative)
    if optional and not path.exists():
        return b"", "", ""
    with path.open("rb") as f:
        data = f.read(LIMIT+1)
    if b"\0" in data or len(data) > LIMIT:
        raise ModelError("source_denied")
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeError:
        raise ModelError("source_denied") from None
    return data, text, sha256(data).hexdigest()


def symbols(text):
    return [{"line":n, "name":m[1]} for n,line in enumerate(text.splitlines(), 1)
            if (m := SYMBOL.match(line[:400]))][:250]


def document(root, relative):
    _, text, version = read(root, relative)
    return {"path":relative, "text":text, "version":version, "symbols":symbols(text)}


def scan(root, query=""):
    files, matches = [], []
    counts = Counter()
    budget, entries = 16*1024*1024, 12000
    pending = [root]
    while pending:
        base = pending.pop()
        try:
            inspect(base, True)
            with os.scandir(base) as listing:
                for entry in listing:
                    entries -= 1
                    if entries <= 0 or len(files) >= 3000 or len(matches) >= 150 or budget <= 0:
                        return dict(files=sorted(files), counts=counts, matches=matches, truncated=True)
                    try:
                        check_name(entry.name)
                        path = Path(entry.path)
                        if entry.is_dir(follow_symlinks=False):
                            inspect(path, True)
                            pending.append(path)
                            continue
                        relative = path.relative_to(root).as_posix()
                        source_path(root, relative)
                        counts[path.suffix[1:].lower() or "other"] += 1
                        files.append(relative)
                        if query:
                            data, text, _ = read(root, relative)
                            budget -= len(data)
                            for number, line in enumerate(text.splitlines(), 1):
                                pos = line.casefold().find(query.casefold())
                                if pos >= 0:
                                    matches.append(dict(path=relative, line=number,
                                                        text=line[max(0,pos-45):pos+120].strip()))
                                if len(matches) >= 150:
                                    break
                    except (ModelError, OSError):
                        continue
        except (ModelError, OSError):
            continue
    return dict(files=sorted(files), counts=counts, matches=matches, truncated=len(matches)>=150)


def edit(root, relative, version, text, apply=False):
    raw, old, current = read(root, relative, optional=True)
    if current != version:
        raise ModelError("file_changed", 409)
    if old == text and current:
        raise ModelError("source_unchanged")
    newline = "\r\n" if b"\r\n" in raw else "\n"
    data = (BOM_UTF8 if raw.startswith(BOM_UTF8) else b"") + text.replace("\n", newline).encode()
    if len(data) > LIMIT or b"\0" in data or "\r" in text:
        raise ModelError("source_denied")
    if not apply:
        lines = unified_diff(old.splitlines(True), text.splitlines(True),
                             "a/"+relative if current else "/dev/null", "b/"+relative)
        return "".join(line if line.endswith("\n") else line+"\n\\ No newline at end of file\n"
                       for line in lines) or "Create empty file: "+relative
    path = source_path(root, relative)
    if current:
        def check():
            if read(root, relative)[2] != current:
                raise ModelError("file_changed", 409)
        atomic(path, data, check)
    else:
        with path.open("xb") as out:
            out.write(data)
    return document(root, relative)
