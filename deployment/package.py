"""Build a self-contained x64 folder using the project's clean Windows venv."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from backend.winicon import set_exe_icon

OUT=ROOT/"releases"


def ignore(folder,names):
    return {n for n in names if n.startswith((".","__pycache__","pip-")) or
            n in ("pip","test","tests","idlelib","ensurepip","site-packages","_pytest","pytest")
            or n.endswith((".pyc",".pyo",".log",".sqlite3"))}


def build():
    if sys.platform!="win32" or sys.prefix==sys.base_prefix:
        raise RuntimeError("Run this with the WOOD Windows virtual environment")
    OUT.mkdir(exist_ok=True)
    subprocess.run(["cargo","build","--release","--locked"],cwd=ROOT/"native",check=True)
    with TemporaryDirectory(dir=OUT) as temp:
        root=Path(temp)/"WOOD"
        runtime=root/"runtime"
        runtime.mkdir(parents=True)
        base=Path(sys.base_prefix)
        for file in ["python.exe","pythonw.exe","LICENSE.txt","python3.dll","python314.dll",
                     "vcruntime140.dll","vcruntime140_1.dll"]:
            shutil.copy2(base/file,runtime/file)
        for folder in ("Lib","DLLs","tcl"):
            shutil.copytree(base/folder,runtime/folder,ignore=ignore)
        shutil.copytree(Path(sys.prefix)/"Lib/site-packages",runtime/"Lib/site-packages",ignore=ignore)
        for directory in ("backend","frontend/dist","documentation","database/migrations"):
            shutil.copytree(ROOT/directory,root/directory,ignore=ignore)
        shutil.copy2(ROOT/"native/target/release/wood_rank.dll",root/"backend")
        shutil.copytree(ROOT/"desktop",root/"desktop",ignore=shutil.ignore_patterns("wood.ico"))
        shutil.copytree(ROOT/"frontend/node_modules/electron/dist",root/"desktop/runtime")
        runtime_exe=root/"desktop/runtime"
        (runtime_exe/"electron.exe").replace(runtime_exe/"WOOD.exe")
        set_exe_icon(runtime_exe/"WOOD.exe",ROOT/"art/wood.ico")
        shutil.copy2(ROOT/"art/wood.ico",root/"desktop/wood.ico")
        shutil.copy2(ROOT/"README.md",root)
        shutil.copy2(ROOT/"deployment/Portable.txt",root/"Start here.txt")
        icon=ROOT/"art/wood.ico"
        compiler=Path(os.environ["SystemRoot"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([compiler,"/nologo","/target:winexe","/platform:x64","/win32icon:"+str(icon),
                        "/out:"+str(root/"WOOD.exe"),ROOT/"deployment/Launcher.cs"],check=True)
        subprocess.run([runtime/"python.exe","-E","-s","-B","-c",
            "import webview, win32api, tkinter, mcp, backend.desktop, backend.helper, backend.mobile; "
            "from backend import native_rank, electron; assert native_rank._rank and electron.executable(); "
            "from backend.voice import devices; devices()"],
            cwd=root,check=True)
        target=OUT/"WOOD-windows-x64.zip"
        archive=Path(temp)/"release.zip"
        with ZipFile(archive,"w",compression=ZIP_DEFLATED,compresslevel=5) as output:
            for file in root.rglob("*"):
                if file.is_file():
                    if file.name.startswith(".env") or file.name in {"api-models.json","mcp.json"} or ".wood" in file.parts:
                        raise ValueError("Private configuration in staging directory")
                    output.write(file,file.relative_to(temp))
        archive.replace(target)
        print(target,target.stat().st_size,"bytes")


if __name__=="__main__":
    build()
