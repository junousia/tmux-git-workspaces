"""Browse Git's worktree inventory without adding background refreshes."""
import json
import os
from pathlib import Path
import shlex
import subprocess as sp
import tempfile
from uuid import uuid4

from . import SCRIPTS
from .agents import agent_feed, agent_summary, checkout_agents
from .catalog import Row
from .checkouts import short
from .display import agent_state, clean, color_enabled, show_changes, styled
from .git_state import environment, read, status, worktrees


def preview_tree(file, index):
    tree = json.loads(Path(file).read_text())[int(index)]
    path = tree["path"]
    print(styled(short(path), "1;36"))
    state = status(path)
    if not state:
        print("Git status unavailable")
        return
    print(styled(state.branch, "36") + "  " + styled(state.head[:10], "2"))
    agents = tree["agents"]
    if agents:
        print("\n" + styled("Agents in this checkout", "1"))
        for agent in agents:
            print("  " + agent_state(agent) + "  " + clean(agent["name"]) + "  " + clean(agent.get("address", "")))
        if len(agents) > 1:
            print(styled("  Shared files · coordinate edits", "33"))
    elif tree["feed"] in ("unavailable", "reconnecting"):
        print(styled("Agent status unavailable", "33"))
    print("\n" + styled(state.summary(), "1;31" if state.conflicts else "1"))
    show_changes(state, 100)


def choose(rows, header, keys, preview=None):
    command = ["fzf", "--ansi", "--layout=reverse", "--no-sort", "--delimiter=\t", "--with-nth=2",
               "--prompt", "Worktrees › ", "--header", header, "--expect=" + keys, "--pointer=▌"]
    if preview:
        command.extend(["--preview", shlex.join([str(SCRIPTS / "picker.py"), "--tree-preview", str(preview)])
                        + " {1}", "--preview-window", "right,50%,border-left,<44(down,55%,border-top)",
                        "--bind", "ctrl-/:toggle-preview"])
    if not color_enabled():
        command.append("--color=bw")
    elif os.environ.get("WORKSPACES_COLORS"):
        command.extend(["--color", os.environ["WORKSPACES_COLORS"]])
    result = sp.run(command, input="".join(f"{i}\t{row}\n" for i, row in enumerate(rows)),
                    env={**os.environ, "SHELL": "/bin/sh", "FZF_DEFAULT_OPTS": "", "FZF_DEFAULT_OPTS_FILE": ""},
                    stdout=sp.PIPE, text=True)
    lines = result.stdout.splitlines()
    if result.returncode or len(lines) < 2:
        return None, None
    return lines[0], int(lines[1].split("\t")[0])


def create(path):
    head = read(path, "rev-parse", "--verify", "HEAD")
    if not head:
        raise ValueError("Commit a revision before creating a worktree.")
    head = head.strip()
    root = Path(path)
    dest = root.with_name(root.name + "-work-" + uuid4().hex[:8])
    if not str(dest).isprintable():
        raise ValueError("Cannot display the destination safely.")
    header = (f"Create detached worktree at {head[:12]} · Local edits stay here\n"
              f"From {path}\nTo   {dest}\nCtrl-Y create and open · Esc cancel")
    key, _ = choose(["Create detached worktree"], header, "ctrl-y")
    if key != "ctrl-y":
        return None
    if os.path.lexists(dest) or read(path, "rev-parse", "--verify", "HEAD") != head + "\n":
        raise ValueError("Destination or commit changed. Reopen Worktrees.")
    result = sp.run(["git", "-C", path, "worktree", "add", "--detach", str(dest), head],
                    stdin=sp.DEVNULL, capture_output=True, env=environment())
    if result.returncode:
        raise ValueError("Could not create worktree. Check git worktree list and " + str(dest))
    return str(dest)


def browse(catalog, cwd):
    while True:
        trees = worktrees(cwd)
        if not trees:
            raise ValueError("No accessible Git worktrees for this checkout.")
        feed = agent_feed(catalog.agent_launcher)
        agents = checkout_agents(feed)
        rows = []
        for tree in trees:
            owners = agents.get(os.path.realpath(tree["path"]), [])
            tree.update(agents=owners, feed=feed["state"])
            label = styled(tree["label"], "1;36")
            if tree["locked"]:
                label += styled(" · locked", "33")
            if owners:
                label += "  " + styled(agent_summary(owners), "33" if len(owners) > 1 else "32")
            rows.append(label + "  " + styled(short(tree["path"]), "2"))
        with tempfile.TemporaryDirectory() as directory:
            preview = Path(directory) / "trees.json"
            preview.write_text(json.dumps(trees))
            key, index = choose(rows, "Enter open · Ctrl-N new worktree · Ctrl-R refresh · Esc back",
                                "enter,ctrl-n,ctrl-r", preview)
        if key == "ctrl-r":
            continue
        if key is None:
            return False
        path = trees[index]["path"]
        if key == "ctrl-n":
            path = create(path)
            if not path:
                continue
        if not Path(path).is_dir():
            raise ValueError("Worktree no longer available.")
        existing = catalog.row_in_checkout(str(Path(path).resolve()))
        if existing:
            row = Row(existing.root, existing.label, path, catalog.checkout_window(existing))
        else:
            row = Row(path, Path(path).name, path)
        catalog.select(row)
        return True
