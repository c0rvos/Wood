"""Local Git operations. Fixed argv, literal paths, no hooks, pagers or external diffs."""
import os
from pathlib import Path
import shutil
import subprocess
from functools import lru_cache

from backend.providers.models import ModelError
from .source import inspect, read, source_path

GIT = shutil.which("git")


@lru_cache(maxsize=1)
def identity():
    # Use global identity as a fallback without importing global filters or hooks.
    options = []
    for field in ("user.name","user.email"):
        result = subprocess.run([GIT,"config","--global","--no-includes","--get",field],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if result.returncode==0:
            options.append((field,result.stdout.decode("utf8").strip()))
    return options


def git(root, *args, optional=False):
    if not GIT:
        raise ModelError("git_missing")
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("GIT_", "WOOD_"))}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CEILING_DIRECTORIES=str(root.parent), LC_ALL="C")
    argv = [GIT, "--no-pager", "--literal-pathspecs",
            "-c", "core.hooksPath="+os.devnull, "-c", "core.fsmonitor=false",
            "-c", "commit.gpgSign=false", "-c", "gc.auto=0", "-c", "maintenance.auto=false",
            "-c", "core.quotePath=false", "-c", "submodule.recurse=false"]
    try:
        if args[0]=="commit":
            for field,value in identity():
                if not git(root,"config","--local","--get",field,optional=True).strip():
                    argv.extend(["-c",field+"="+value])
        result = subprocess.run([*argv, *args], cwd=root, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=12, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except (OSError, subprocess.TimeoutExpired):
        raise ModelError("git_failed") from None
    if result.returncode and not optional:
        if b"identity unknown" in result.stderr or b"auto-detect email" in result.stderr:
            raise ModelError("git_identity")
        raise ModelError("git_failed")
    if len(result.stdout) > 2_000_000:
        raise ModelError("git_large")
    return result.stdout.decode("utf8", "replace")


def repository(root):
    folder = root/".git"
    if not os.path.lexists(folder):
        return False
    inspect(folder, True)
    inspect(folder/"config")
    # Local filters can run programs even on a status check. Reject includes and
    # worktree redirection before inspecting any working files.
    keys = git(root, "config", "--local", "--no-includes", "--name-only", "--list")
    if any(key.lower().startswith(("filter.", "include.", "includeif.", "core.worktree",
                                    "extensions.worktreeconfig")) for key in keys.splitlines()):
        raise ModelError("git_config")
    if Path(git(root,"rev-parse","--show-toplevel").strip()).resolve() != root:
        raise ModelError("git_config")
    return True


def status(root):
    if not repository(root):
        return {"repo":False}
    changes, hidden = [], False
    state = git(root,"status","--porcelain=v1","--no-renames","--ignore-submodules=all","-z","-uall")
    for row in state.split("\0"):
        if not row:
            continue
        path = row[3:]
        try:
            source_path(root, path)
        except (ModelError,OSError):
            hidden = True
            continue
        changes.append({"code":row[:2], "path":path})
    branch = git(root,"symbolic-ref","--short","-q","HEAD",optional=True).strip() or "Detached HEAD"
    log = git(root,"log","-8","--format=%h  %s", optional=True).splitlines()
    return dict(repo=True, branch=branch, changes=changes, hidden=hidden, log=log)


def diff(root, path, staged=False):
    if not repository(root):
        raise ModelError("git_failed")
    source_path(root,path)
    if not staged and not git(root,"ls-files","--",path):
        _, text, revision = read(root,path)
        return f"--- /dev/null\n+++ b/{path}\nRevision: {revision}\n"+"".join("+"+s for s in text.splitlines(True))
    return git(root,"diff","--no-ext-diff","--no-textconv","--no-renames",
               *(["--cached"] if staged else []),"--",path)


def review(root, action, path, message):
    if action == "init":
        if os.path.lexists(root/".git"):
            raise ModelError("git_changed")
        return "Create a Git repository in "+str(root)
    if not repository(root):
        raise ModelError("git_failed")
    head = git(root, "rev-parse", "--verify","HEAD",optional=True).strip()
    if action == "commit":
        if not message.strip() or len(message)>200:
            raise ModelError("invalid_request")
        names = git(root,"diff","--cached","--no-renames","--name-only","-z").split("\0")
        for name in filter(None,names):
            source_path(root, name)
        patch = git(root,"diff","--cached","--no-ext-diff","--no-textconv","--no-renames")
    else:
        patch = diff(root, path, action=="unstage")
        if action=="stage" and patch:
            patch = "Revision: "+read(root,path,optional=True)[2]+"\n"+patch
    if not patch or "Binary files " in patch:
        raise ModelError("git_changed")
    branch = git(root,"symbolic-ref","--short","-q","HEAD",optional=True).strip()
    return f"Branch: {branch or 'detached'}\nHEAD: {head or 'unborn'}\n{message}\n{patch}"


def change(root, action, path, message):
    if action == "init":
        git(root,"init","--template=")
    elif action == "stage":
        git(root,"add","--",path)
    elif action == "unstage":
        if git(root,"rev-parse","--verify","HEAD",optional=True):
            git(root,"restore","--staged","--",path)
        else:
            git(root,"rm","--cached","--",path)
    elif action == "commit":
        git(root,"commit","-m",message)
    return status(root)
