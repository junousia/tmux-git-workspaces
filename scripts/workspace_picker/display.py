"""Format the workspace list and its contextual preview."""
import json
import os
from pathlib import Path

from .agents import agent_summary
from .checkouts import NO_REPO, branch, git, short


def clean(text):
    return "".join(char if char.isprintable() else " " for char in text)


def color_enabled():
    return not os.environ.get("NO_COLOR") and os.environ.get("TERM", "dumb") != "dumb"


def styled(text, sgr):
    text = clean(text)
    return f"\x1b[{sgr}m{text}\x1b[0m" if color_enabled() and text else text


ROW_COLORS = {"current": "1;36", "open": "32", "recent": "2",
              "checkout": "35", "window": "94", "pane": "36"}


def render_rows(rows, agents_by_checkout, ids):
    lines = []
    for i in ids:
        row = rows[i]
        kind = styled(row.kind.ljust(8), ROW_COLORS[row.kind])
        details = row.keywords
        agents = agents_by_checkout.get(row.cwd, [])
        if row.kind == "checkout" and agents:
            details = agent_summary(agents) + " · " + details
        lines.append(f"{i}\t{kind}  {clean(row.label)}  {styled(details, '2')}\n")
    return "".join(lines)


def preview(path, index):
    rows, workspaces = json.loads(Path(path).read_text())
    cwd, root = rows[int(index)]
    workspace = workspaces[root]
    print(styled(short(cwd), "1;36"))
    agents = workspace["agents"].get(cwd, [])
    if agents:
        print("\n" + styled("Agents", "1"))
        for agent in agents:
            state = styled("waiting", "1;33") if agent["blocked"] else styled("live", "32")
            print(f"  {state}  {clean(agent['name'])}")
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
