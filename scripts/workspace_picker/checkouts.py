"""Find checkouts, inspect Git, and remember recent or pinned paths."""
import fcntl
import json
import os
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
import subprocess as sp


STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "tmux-workspaces"
NO_REPO = "(no repo)"


@contextmanager
def history(edit=False):
    if not edit and not STATE.exists():
        yield {}
        return
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if edit else fcntl.LOCK_SH)
        path = STATE / "checkouts.json"
        data = json.loads(path.read_text()) if path.exists() else {}
        yield data
        if edit:
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(data))
            temporary.replace(path)


def remember(paths, pin=False):
    paths = [path for path in dict.fromkeys(paths) if path and path != NO_REPO]
    with history(edit=True) as data:
        if pin:
            pins = data.setdefault("pins", [])
            for path in paths:
                if path in pins:
                    pins.remove(path)
                else:
                    pins.insert(0, path)
        data["recent"] = (paths + [d for d in data.get("recent", []) if d not in paths])[:50]


def git(path, *args):
    result = sp.run(["git", "-C", path, *args], stdout=sp.PIPE,
                    stderr=sp.DEVNULL, text=True)
    return result.stdout.rstrip("\n") if result.returncode == 0 else None


@lru_cache(maxsize=None)
def checkout(path):
    if not Path(path).is_dir():
        return None
    result = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel")
    if result:
        common, top = result.split("\n", 1)
        common = Path(common).resolve()
        return str(common.parent if common.name == ".git" else common), top
    marker = Path(path) / ".tmux-workspace"
    if marker.is_file():
        return path, path
    return None


@lru_cache(maxsize=None)
def branch(path):
    if not path or path == NO_REPO:
        return ""
    return git(path, "branch", "--show-current") or git(path, "rev-parse", "--short", "HEAD") or ""


def short(path):
    return path.replace(str(Path.home()) + "/", "~/", 1) if path.startswith(str(Path.home()) + "/") else path
