#!/usr/bin/env python3
"""Browse workspace, window and pane destinations in fzf."""
import fcntl
import json
import os
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import shlex
import subprocess as sp
import sys
import tempfile

DIR = Path(__file__).resolve().parent
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "tmux-workspaces"
NO_REPO = "(no repo)"
SEP = "\x1f"


def tmux(*args):
    return sp.check_output(["tmux", *args], text=True).rstrip("\n")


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


def clean(text):
    return "".join(char if char.isprintable() else " " for char in text)


def color_enabled():
    return not os.environ.get("NO_COLOR") and os.environ.get("TERM", "dumb") != "dumb"


def styled(text, sgr):
    text = clean(text)
    return f"\x1b[{sgr}m{text}\x1b[0m" if color_enabled() and text else text


ROW_COLORS = {"current": "1;36", "open": "32", "recent": "2",
              "checkout": "35", "window": "94", "pane": "36"}


@dataclass
class Row:
    root: str
    label: str
    cwd: str
    window: str = ""
    pane: str = ""
    keywords: str = ""
    kind: str = ""


@dataclass
class Workspace:
    root: str
    label: str
    windows: list = field(default_factory=list)
    directories: list = field(default_factory=list)


class Picker:
    def __init__(self, session):
        self.session = session
        self.workspaces = {}
        self.rows = []
        self.root_rows = []
        self.details = defaultdict(list)
        self.previews = {}
        self.group = set(self.option("@workspaces-group").splitlines())
        self.collect()

    def option(self, name):
        return tmux("show-option", "-Aqv", "-t", self.session, name)

    def collect(self):
        remember_option = "@workspaces-seen-" + self.session.lstrip("$")
        keys = ["window_id", "window_active", "window_index", remember_option, "window_name",
                "@worktree", "@workspace-label", "@workspace", "pane_current_path", "@workspace-anchor"]
        fmt = SEP.join("#{" + key + "}" for key in keys)
        for line in tmux("list-windows", "-t", self.session, "-F", fmt).split("\n"):
            wid, active, index, seen, name, worktree, label, root, cwd, anchor = line.split(SEP)
            root = root or NO_REPO
            workspace = self.workspaces.setdefault(root, Workspace(root, label or root))
            worktree = worktree if worktree and worktree != NO_REPO else cwd
            workspace.windows.append((wid, active == "1", index, int(seen or 0), name, worktree, anchor))
            if worktree not in workspace.directories:
                workspace.directories.append(worktree)
            if active == "1" and root != NO_REPO:
                remember([worktree])
        with history() as data:
            self.pins = data.get("pins", [])
            for path in [*self.pins, *data.get("recent", [])]:
                found = checkout(path)
                if found is None:
                    continue
                root, worktree = found
                workspace = self.workspaces.setdefault(root, Workspace(root, Path(root).stem
                                                        if root.endswith(".git") else Path(root).name))
                marker = Path(root) / ".tmux-workspace"
                if marker.is_file():
                    label = marker.read_text(errors="replace").partition("\n")[0]
                    if label:
                        workspace.label = label
                if worktree not in workspace.directories:
                    workspace.directories.append(worktree)
        panes = defaultdict(list)
        fmt = SEP.join("#{" + key + "}" for key in
                       ("window_id", "pane_id", "pane_index", "pane_current_command",
                        "pane_title", "pane_current_path"))
        for line in tmux("list-panes", "-s", "-t", self.session, "-F", fmt).split("\n"):
            wid, pane, index, command, title, cwd = line.split(SEP)
            panes[wid].append((pane, index, command, title, cwd))
        roots = list(self.workspaces.values())
        if self.option("@workspaces-order") != "created":
            def order(workspace):
                return (any(win[1] for win in workspace.windows),
                        any(d in self.pins for d in workspace.directories),
                        max((win[3] for win in workspace.windows), default=-1))
            roots.sort(key=order, reverse=True)
        for workspace in roots:
            root = workspace.root
            label = workspace.label
            self.previews[root] = {
                "directories": workspace.directories,
                "windows": [(index, name, panes[wid][0][2] if panes[wid] else "")
                            for wid, _, index, _, name, _, _ in workspace.windows],
            }
            best = max(workspace.windows, key=lambda w: (w[1], w[3]), default=None)
            cwd = best[5] if best else workspace.directories[0]
            pinned = any(path in self.pins for path in workspace.directories)
            kind = "current" if best and best[1] else "open" if best else "recent"
            markers = ("★ " if pinned else "") + ("✓ " if root in self.group else "")
            count = len(workspace.windows)
            summary = [f"{count} window{'s' if count != 1 else ''}"]
            if root != NO_REPO:
                if len(workspace.directories) > 1:
                    summary.append(f"{len(workspace.directories)} checkouts")
                if branch(cwd):
                    summary.append(branch(cwd))
                summary.append(short(root))
            self.root_rows.append(self.add(Row(root, markers + label, cwd,
                                               best[0] if best else "",
                                               keywords=" · ".join(summary), kind=kind)))
            for worktree in workspace.directories:
                worktree_branch = branch(worktree) if root != NO_REPO else ""
                tree_name = worktree_branch or Path(worktree).name or "/"
                if root != NO_REPO:
                    star = "★ " if worktree in self.pins else ""
                    self.detail(Row(root, f"{label} › {star}{tree_name}", worktree,
                                    keywords=short(worktree), kind="checkout"))
                for wid, _, index, _, name, directory, anchor in workspace.windows:
                    if directory != worktree:
                        continue
                    mark = " ⚓" if anchor else ""
                    self.detail(Row(root, f"{label} › {name} [{index}]{mark}", worktree, wid,
                                    keywords=f"{worktree_branch}  {short(worktree)}", kind="window"))
                    if len(panes[wid]) > 1:
                        for pane, number, command, title, path in panes[wid]:
                            self.detail(Row(root, f"{label} › {name} › {command} [{number}]",
                                            worktree, wid, pane,
                                            f"{title}  {worktree_branch}  {short(path)}", kind="pane"))

    def add(self, row):
        self.rows.append(row)
        return len(self.rows) - 1

    def detail(self, row):
        self.details[row.root].append(self.add(row))

    def render(self, ids):
        lines = []
        for i in ids:
            row = self.rows[i]
            kind = styled(row.kind.ljust(8), ROW_COLORS[row.kind])
            lines.append(f"{i}\t{kind}  {clean(row.label)}  {styled(row.keywords, '2')}\n")
        return "".join(lines)

    def select(self, row, fresh=False):
        if row.root != NO_REPO:
            remember([row.cwd])
        if fresh or not row.window:
            tmux("new-window", "-t", self.session + ":", "-c", row.cwd)
        else:
            args = ["select-window", "-t", self.session + ":" + row.window]
            if row.pane:
                args.extend([";", "select-pane", "-t", row.pane])
            tmux(*args)

    def toggle_group(self, row):
        if not self.group:
            current = self.option("@workspace-active")
            if current:
                self.group.add(current)
            self.group.add(row.root)
        elif row.root in self.group:
            self.group.remove(row.root)
        else:
            self.group.add(row.root)
        tmux("set-option", "-t", self.session, "@workspaces-group", "\n".join(sorted(self.group)))
        sp.run([DIR / "sync.sh", self.session, "--layout"], check=True)

    def run(self):
        tree = self.option("@workspaces-view") == "tree"
        query, selection, parent = "", None, None
        preview_window = "right,45%,border-left,wrap,<44(down,45%,border-top,wrap)"
        root = None
        with tempfile.TemporaryDirectory(prefix="tmux-workspaces-") as directory:
            tmp = Path(directory)
            preview_data = tmp / "preview.json"
            preview_data.write_text(json.dumps([
                [(row.cwd, row.root) for row in self.rows], self.previews
            ]))
            while True:
                all_rows = [item for repo in self.root_rows
                            for item in [repo, *self.details[self.rows[repo].root]]]
                if root is not None:
                    base = candidates = self.details[root] or [selection]
                else:
                    base = all_rows if tree else self.root_rows
                    candidates = all_rows
                if selection is not None:
                    base = sorted(base, key=lambda n: n != selection)
                    candidates = sorted(candidates, key=lambda n: n != selection)
                (tmp / "base").write_text(self.render(base))
                (tmp / "all").write_text(self.render(candidates))
                reload_rows = f"if [ -n {{q}} ]; then cat {shlex.quote(str(tmp / 'all'))}; else cat {shlex.quote(str(tmp / 'base'))}; fi"
                if root:
                    header = f"{clean(self.workspaces[root].label)} · Enter open · Shift-Tab back"
                else:
                    header = "Enter open · Tab details · Shift-Tab back"
                header += "\nCtrl-N new · Ctrl-P pin · Ctrl-G group · Ctrl-/ preview"
                command = ["fzf", "--ansi", "--no-sort", "--layout=reverse", "--no-border",
                           "--delimiter=\t", "--with-nth=2", "--print-query", "--pointer=▌",
                           "--expect=enter,tab,shift-tab,ctrl-n,ctrl-p,ctrl-g",
                           "--bind", f"change:reload-sync({reload_rows})", "--bind", "ctrl-/:toggle-preview",
                           "--prompt", "Search › ",
                           "--header", header,
                           "--preview", shlex.join([str(DIR / "picker.py"), "--preview", str(preview_data)]) + " {1}",
                           "--preview-window", preview_window, "--query", query]
                colors = os.environ.get("WORKSPACES_COLORS")
                if not color_enabled():
                    command.append("--color=bw")
                elif colors:
                    command.extend(["--color", colors])
                env = {**os.environ, "SHELL": "/bin/sh",
                       "FZF_DEFAULT_OPTS": "", "FZF_DEFAULT_OPTS_FILE": ""}
                result = sp.run(command, input=self.render(candidates if query else base),
                                stdout=sp.PIPE, text=True, env=env)
                lines = result.stdout.split("\n")
                if result.returncode or len(lines) < 3 or not lines[2]:
                    return
                query, key = lines[:2]
                index = int(lines[2].split("\t", 1)[0])
                row = self.rows[index]
                if key == "tab" and root is None:
                    parent = (query, index)
                    root, query, selection = row.root, "", index
                elif key == "shift-tab" and parent:
                    query, selection = parent
                    parent, root = None, None
                elif key == "ctrl-p":
                    if row.root != NO_REPO:
                        remember([row.cwd], pin=True)
                        return
                elif key == "ctrl-g":
                    self.toggle_group(row)
                    return
                elif key in ("enter", "ctrl-n"):
                    self.select(row, fresh=key == "ctrl-n")
                    return


def preview(path, index):
    rows, workspaces = json.loads(Path(path).read_text())
    cwd, root = rows[int(index)]
    workspace = workspaces[root]
    print(styled(short(cwd), "1;36"))
    if root != NO_REPO:
        print("\n" + styled("Checkouts", "1"))
        for tree in workspace["directories"]:
            changes = git(tree, "status", "--porcelain")
            label = "clean" if changes == "" else f"{len(changes.splitlines())} changed" if changes else ""
            marker = "▸" if tree == cwd else " "
            print(f"{marker} {styled(branch(tree) or 'checkout', '36')}  "
                  f"{styled(label, '32' if label == 'clean' else '33')}  {styled(short(tree), '2')}")
    if workspace["windows"]:
        print("\n" + styled("Windows", "1"))
        for number, name, command in workspace["windows"]:
            print(f"  {styled(number, '36')}  {clean(name)}  {styled(command, '2')}")
    if root != NO_REPO:
        recent = git(cwd, "log", "-3", "--format=%h %s (%cr)")
        if recent:
            print("\n" + styled("Recent commits", "1"))
            for entry in recent.splitlines():
                commit, _, subject = entry.partition(" ")
                print(f"  {styled(commit, '33')}  {clean(subject)}")


def main(args):
    if args and args[0] == "--remember":
        remember(args[1:])
    elif args and args[0] == "--preview":
        preview(*args[1:])
    else:
        session = os.environ.get("WORKSPACES_SESSION") or tmux("display-message", "-p", "#{session_id}")
        sp.run([DIR / "sync.sh", session], check=True)
        Picker(session).run()


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, sp.CalledProcessError) as error:
        sys.exit(f"Workspace picker: {error}")
