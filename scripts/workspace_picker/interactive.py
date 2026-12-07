"""Run fzf and dispatch picker actions."""
import json
import os
from pathlib import Path
import shlex
import subprocess as sp
import tempfile

from . import SCRIPTS
from .agents import invoking_client, open_agents
from .checkouts import NO_REPO, remember
from .display import clean, color_enabled, render_rows


def run_picker(catalog):
    tree = catalog.option("@workspaces-view") == "tree"
    query, selection, parent = "", None, None
    preview_window = "right,45%,border-left,wrap,<44(down,45%,border-top,wrap)"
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
            (tmp / "base").write_text(render_rows(catalog.rows, catalog.agents, base))
            (tmp / "all").write_text(render_rows(catalog.rows, catalog.agents, candidates))
            reload_rows = f"if [ -n {{q}} ]; then cat {shlex.quote(str(tmp / 'all'))}; else cat {shlex.quote(str(tmp / 'base'))}; fi"
            if root:
                header = f"{clean(catalog.workspaces[root].label)} · Enter open · Shift-Tab back"
            else:
                header = "Enter open · Tab details · Shift-Tab back"
            header += "\nCtrl-N new · Ctrl-P pin · Ctrl-G group · Ctrl-/ preview"
            client = invoking_client()
            keys = "enter,tab,shift-tab,ctrl-n,ctrl-p,ctrl-g"
            if catalog.agent_launcher and all(client):
                keys += ",ctrl-o"
                header += "\nCtrl-O agents in this checkout"
            command = ["fzf", "--ansi", "--no-sort", "--layout=reverse", "--no-border",
                       "--delimiter=\t", "--with-nth=2", "--print-query", "--pointer=▌",
                       f"--expect={keys}",
                       "--bind", f"change:reload-sync({reload_rows})", "--bind", "ctrl-/:toggle-preview",
                       "--prompt", "Search › ",
                       "--header", header,
                       "--preview", shlex.join([str(SCRIPTS / "picker.py"), "--preview", str(preview_data)]) + " {1}",
                       "--preview-window", preview_window, "--query", query]
            colors = os.environ.get("WORKSPACES_COLORS")
            if not color_enabled():
                command.append("--color=bw")
            elif colors:
                command.extend(["--color", colors])
            env = {**os.environ, "SHELL": "/bin/sh",
                   "FZF_DEFAULT_OPTS": "", "FZF_DEFAULT_OPTS_FILE": ""}
            result = sp.run(command, input=render_rows(catalog.rows, catalog.agents, candidates if query else base),
                            stdout=sp.PIPE, text=True, env=env)
            lines = result.stdout.split("\n")
            if result.returncode or len(lines) < 3 or not lines[2]:
                return
            query, key = lines[:2]
            index = int(lines[2].split("\t", 1)[0])
            row = catalog.rows[index]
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
                catalog.toggle_group(row)
                return
            elif key == "ctrl-o":
                open_agents(catalog.agent_launcher, client, row.cwd)
                return
            elif key in ("enter", "ctrl-n"):
                catalog.select(row, fresh=key == "ctrl-n")
                return
