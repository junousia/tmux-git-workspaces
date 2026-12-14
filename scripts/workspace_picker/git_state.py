"""Local Git snapshots. No fetches, optional index locks or status-bar hooks."""
from dataclasses import dataclass, field
import os
from pathlib import Path
import subprocess as sp


def environment():
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        env.pop(key, None)
    return env


def read(cwd, *args):
    try:
        result = sp.run(["git", "-C", cwd, *args], env=environment(), capture_output=True,
                        timeout=4, stdin=sp.DEVNULL)
    except (OSError, sp.TimeoutExpired):
        return None
    if not result.returncode:
        return result.stdout.decode(errors="replace")


@dataclass
class Status:
    branch: str = ""
    head: str = ""
    upstream: str = ""
    divergence: str = ""
    files: list = field(default_factory=list)
    staged: int = 0
    unstaged: int = 0
    untracked: int = 0
    conflicts: int = 0

    def summary(self):
        counts = [(self.conflicts, "conflicted"), (self.staged, "staged"),
                  (self.unstaged, "unstaged"), (self.untracked, "untracked")]
        return " · ".join(f"{n} {name}" for n, name in counts if n) or "clean"


def status(cwd):
    raw = read(cwd, "status", "--porcelain=v2", "--untracked-files=normal", "--branch", "-z")
    if raw is None:
        return None
    state = Status()
    records = iter(raw.split("\0"))
    for row in records:
        if row.startswith("# branch."):
            name, _, value = row[9:].partition(" ")
            if name == "head":
                state.branch = value
            elif name == "oid":
                state.head = value
            elif name == "upstream":
                state.upstream = value
            elif name == "ab":
                ahead, behind = value.split()
                state.divergence = f"↑{ahead[1:]} ↓{behind[1:]}"
        elif row.startswith("? "):
            state.untracked += 1
            state.files.append(("??", row[2:]))
        elif row[:1] in ("1", "2", "u"):
            kind, xy = row[0], row[2:4]
            path = row.split(" ", {"1": 8, "2": 9, "u": 10}[kind])[-1]
            if kind == "2":
                path = next(records) + " → " + path
            if kind == "u":
                state.conflicts += 1
            else:
                state.staged += xy[0] != "."
                state.unstaged += xy[1] != "."
            state.files.append((xy, path))
    if state.branch == "(detached)":
        state.branch = "detached " + state.head[:9]
    return state


def worktrees(cwd):
    raw = read(cwd, "worktree", "list", "--porcelain", "-z")
    if raw is None:
        return []
    trees = []
    for block in raw.split("\0\0"):
        fields = {}
        for record in block.split("\0"):
            name, _, value = record.partition(" ")
            fields[name] = value
        path = fields.get("worktree")
        if not path or "bare" in fields or not Path(path).is_dir():
            continue
        label = fields.get("branch", "")[len("refs/heads/"):]
        if not label:
            label = "detached " + fields.get("HEAD", "")[:9]
        trees.append(dict(path=path, label=label, locked="locked" in fields))
    return sorted(trees, key=lambda tree: os.path.realpath(tree["path"]) != os.path.realpath(cwd))
