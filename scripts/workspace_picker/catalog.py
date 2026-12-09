"""Collect selectable workspace, worktree, window, and pane destinations."""
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import subprocess as sp

from . import SCRIPTS
from .agents import agent_feed
from .checkouts import NO_REPO, branch, checkout, history, remember, short


SEP = "\x1f"


def tmux(*args):
    return sp.check_output(["tmux", *args], text=True).rstrip("\n")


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


class WorkspaceCatalog:
    def __init__(self, session):
        self.session = session
        self.workspaces = {}
        self.rows = []
        self.root_rows = []
        self.details = defaultdict(list)
        self.previews = {}
        self.agent_launcher = self.option("@agent-panes-launcher")
        self.feed = agent_feed(self.agent_launcher)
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
        for line in tmux("list-panes", "-s", "-t", self.session, "-F", fmt,
                         "-f", "#{!:#{||:#{@agent-panes-toast},#{@agent-panes-monitor}}}").splitlines():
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

    def checkout_window(self, row):
        if row.window:
            return row.window
        windows = [window for window in self.workspaces[row.root].windows if window[5] == row.cwd]
        best = max(windows, key=lambda window: (window[1], window[3]), default=None)
        return best[0] if best else ""

    def row_in_checkout(self, directory):
        return next((row for row in self.rows if row.kind in ("checkout", "window")
                     and str(Path(row.cwd).resolve()) == directory), None)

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
        sp.run([SCRIPTS / "sync.sh", self.session, "--layout"], check=True)
