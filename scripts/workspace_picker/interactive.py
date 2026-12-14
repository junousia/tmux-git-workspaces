"""Run fzf and dispatch picker actions."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import shlex
import subprocess as sp
import tempfile

from . import SCRIPTS
from .agents import AGENT_ROW, focus_agent, invoking_client, launch_agent, open_agents
from .checkouts import NO_REPO, remember
from .display import clean, color_enabled, render_rows
from .live import RELOAD, supports_live_updates, write_scope
from .trees import browse


def pick(catalog, directory, preview, base, candidates, root, query, feed, live, client, program):
    agent_rows = bool(catalog.agent_launcher and all(client))
    wrap = "nowrap" if agent_rows and feed.get("view_actions") else "wrap"
    preview_window = f"right,45%,border-left,{wrap},<44(down,45%,border-top,{wrap})"
    header = (f"{clean(catalog.workspaces[root].label)} · Enter open · Shift-Tab back" if root else
              "Enter open · Tab details · Shift-Tab back")
    header += "\nCtrl-N new · Ctrl-T worktrees · Ctrl-P pin · Ctrl-G group · Ctrl-/ preview"
    keys = "enter,tab,shift-tab,ctrl-n,ctrl-p,ctrl-g,ctrl-t"
    if agent_rows:
        keys += ",ctrl-o"
        header += "\nCtrl-O agents in this checkout"
        if feed.get("version") == 1 and program:
            keys += ",ctrl-l"
            header += f" · Ctrl-L launch {clean(program[0])}"
    with tempfile.TemporaryDirectory(dir=directory) as path:
        scope = Path(path)
        write_scope(scope, catalog.rows, base, candidates, feed, agent_rows)
        env = {**os.environ, "SHELL": "/bin/sh", "FZF_DEFAULT_OPTS": "", "FZF_DEFAULT_OPTS_FILE": "",
               "WORKSPACES_SCOPE": path, "WORKSPACES_AGENT_LAUNCHER": catalog.agent_launcher}
        command = ["fzf", "--ansi", "--no-sort", "--layout=reverse", "--no-border",
                   "--delimiter=\t", "--with-nth=2", "--print-query", "--pointer=▌",
                   f"--expect={keys}", "--bind", "ctrl-/:toggle-preview",
                   "--prompt", "Search › ", "--header", header,
                   "--preview", shlex.join([str(SCRIPTS / "picker.py"), "--preview", str(preview)])
                   + ' {1} "$WORKSPACES_SCOPE/feed.json"',
                   "--preview-window", preview_window, "--query", query]
        if base != candidates:
            command.extend(["--bind", f"change:{RELOAD}"])
        if live:
            (scope / "inputs.json").write_text(json.dumps([
                catalog.agent_launcher, [asdict(row) for row in catalog.rows], base, candidates, agent_rows
            ]))
            follow = shlex.join([str(SCRIPTS / "picker.py"), "--follow-agents"])
            command.extend(["--track", "--id-nth=1", "--bind",
                            f'load:refresh-preview+bg-transform:{follow} "$WORKSPACES_SCOPE"'])
        colors = os.environ.get("WORKSPACES_COLORS")
        if not color_enabled():
            command.append("--color=bw")
        elif colors:
            command.extend(["--color", colors])
        result = sp.run(command, input=render_rows(catalog.rows, feed, candidates if query else base, agent_rows),
                        stdout=sp.PIPE, text=True, env=env)
        return result, json.loads((scope / "feed.json").read_text())


def run_picker(catalog):
    tree = catalog.option("@workspaces-view") == "tree"
    program = shlex.split(catalog.option("@workspaces-agent-program") or "codex")
    client = invoking_client()
    feed = catalog.feed
    live = supports_live_updates(feed)
    query, selection, parent = "", None, None
    root = None
    with tempfile.TemporaryDirectory(prefix="tmux-workspaces-") as directory:
        tmp = Path(directory)
        preview_data = tmp / "preview.json"
        preview_data.write_text(json.dumps([
            [(row.cwd, row.root) for row in catalog.rows], catalog.previews
        ]))
        while True:
            all_rows = [item for repo in catalog.root_rows
                        for item in [repo, *catalog.details[catalog.rows[repo].root]]]
            if root is not None:
                base = candidates = catalog.details[root] or [selection]
            else:
                base = all_rows if tree else catalog.root_rows
                candidates = all_rows
            if selection is not None:
                base = sorted(base, key=lambda n: n != selection)
                candidates = sorted(candidates, key=lambda n: n != selection)
            result, feed = pick(catalog, tmp, preview_data, base, candidates, root, query,
                                feed, live, client, program)
            lines = result.stdout.split("\n")
            if result.returncode or len(lines) < 3 or not lines[2]:
                return
            query, key = lines[:2]
            row_id = lines[2].split("\t", 1)[0]
            if row_id.startswith(AGENT_ROW):
                address = row_id[len(AGENT_ROW):]
                if key == "enter":
                    focus_agent(catalog.agent_launcher, client, address)
                    return
                agent = next((agent for agent in feed["agents"] if agent["address"] == address), None)
                row = catalog.row_in_checkout(agent["checkout"]) if agent else None
                if row is None:
                    continue
                index = catalog.rows.index(row)
            else:
                index = int(row_id)
                row = catalog.rows[index]
            if key == "tab" and root is None:
                parent = (query, index)
                root, query, selection = row.root, "", index
            elif key == "shift-tab" and parent:
                query, selection = parent
                parent, root = None, None
            elif key == "ctrl-t":
                if row.root != NO_REPO and browse(catalog, row.cwd):
                    return
            elif key == "ctrl-p":
                if row.root != NO_REPO:
                    remember([row.cwd], pin=True)
                    return
            elif key == "ctrl-g":
                catalog.toggle_group(row)
                return
            elif key == "ctrl-o":
                open_agents(catalog.agent_launcher, client, row.cwd)
                return
            elif key == "ctrl-l":
                launch_agent(catalog.agent_launcher, client, row.cwd, catalog.checkout_window(row), program)
                return
            elif key in ("enter", "ctrl-n"):
                catalog.select(row, fresh=key == "ctrl-n")
                return
