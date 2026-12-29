"""Offline recovery and online SQLite snapshots. No credentials or executable settings."""
import argparse
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

DATABASE = re.compile(r"(?:wood|pip-(?:local|[a-f0-9-]{36}))\.sqlite3")
LIMIT = 1024**3


def check(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.execute("pragma trusted_schema=off")
        tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
        required = {"facts","options"} if path.name.startswith("pip-") else {"messages","conversations","settings"}
        if not required <= tables or db.execute("pragma integrity_check").fetchone()[0]!="ok":
            raise ValueError("Invalid WOOD database")
    with path.open("rb") as data:
        return hashlib.file_digest(data,"sha256").hexdigest()


def create(folder,archive,*,local_database=None):
    if local_database is None:
        files = {p.name:p for p in folder.iterdir() if DATABASE.fullmatch(p.name) and p.is_file() and not p.is_symlink()}
    else:
        # A desktop download must never include other accounts sharing this directory.
        files = {"wood.sqlite3":local_database, "pip-local.sqlite3":folder/"pip-local.sqlite3"}
        if any(not p.is_file() or p.is_symlink() for p in files.values()):
            raise ValueError("Missing or linked desktop database")
    if not files:
        raise ValueError("No WOOD databases found")
    with TemporaryDirectory(dir=folder) as temp:
        manifest = {}
        for name,src in files.items():
            target = Path(temp).resolve()/name
            with closing(sqlite3.connect(src.resolve().as_uri()+"?mode=ro",uri=True)) as db, \
                    closing(sqlite3.connect(target)) as backup:
                db.backup(backup)
            manifest[name] = check(target)
        if sum((Path(temp)/n).stat().st_size for n in manifest)>LIMIT or len(manifest)>30:
            raise ValueError("Backup exceeds supported size")
        with ZipFile(archive,"x",compression=ZIP_DEFLATED) as out:
            for name in manifest:
                out.write(Path(temp)/name,name)
            out.writestr("manifest.json",json.dumps({"version":1,"files":manifest}))
    return sorted(manifest)


def recover(folder,archive,*,restore=False,replace=False):
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=folder) as stage, ZipFile(archive) as package:
        items=package.infolist()
        if (not 2<=len(items)<=31 or sum(i.file_size for i in items)>LIMIT+8192 or
                len(set(package.namelist()))!=len(items) or package.getinfo("manifest.json").file_size>8192):
            raise ValueError("Invalid backup layout")
        manifest=json.loads(package.read("manifest.json"))
        files=manifest["files"]
        if manifest["version"]!=1 or set(files)|{"manifest.json"}!=set(package.namelist()):
            raise ValueError("Unknown backup format")
        stage=Path(stage).resolve()
        for name,checksum in files.items():
            if not DATABASE.fullmatch(name):
                raise ValueError("Unexpected backup entry")
            with package.open(name) as src, (stage/name).open("xb") as target:
                shutil.copyfileobj(src,target)
            if check(stage/name)!=checksum:
                raise ValueError("Backup checksum mismatch")
        if not restore:
            return sorted(files)
        for name in files:
            target=folder/name
            if target.is_symlink() or any((folder/(name+extra)).exists() for extra in ("-wal","-shm","-journal")):
                raise ValueError("Close WOOD and check for database links or active journals")
        if any((folder/name).exists() for name in files):
            if not replace:
                raise ValueError("Existing database; close WOOD and explicitly use --replace")
            before=folder/datetime.now().strftime("before-restore-%Y%m%d-%H%M%S.wood-backup.zip")
            create(folder,before)
            print("Safety snapshot:",before)
        replaced=[]
        try:
            for name in files:
                target=folder/name
                if target.exists():
                    os.replace(target,stage/(name+".old"))
                replaced.append(name)
                os.replace(stage/name,target)
        except OSError:
            for name in reversed(replaced):
                old=stage/(name+".old")
                if old.exists():
                    os.replace(old,folder/name)
                else:
                    (folder/name).unlink(missing_ok=True)
            raise
    return sorted(files)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["create","verify","restore"])
    parser.add_argument("archive",type=Path)
    parser.add_argument("--data",type=Path,default=Path(".wood"))
    parser.add_argument("--replace",action="store_true")
    args=parser.parse_args()
    if args.action=="restore" and os.name=="nt":
        import win32event,win32api
        mutex=win32event.CreateMutex(None,False,r"Local\WOOD.PersonalAssistant")
        if win32api.GetLastError()==183:
            parser.error("Close WOOD before restoring a backup.")
    result=create(args.data,args.archive) if args.action=="create" else recover(
        args.data,args.archive,restore=args.action=="restore",replace=args.replace)
    print(args.action,"OK:",", ".join(result))


if __name__=="__main__":
    main()
