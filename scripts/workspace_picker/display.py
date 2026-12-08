"""Format the workspace list and its contextual preview."""
import json
import os
from pathlib import Path

from .agents import agent_summary, checkout_agents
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


def render_rows(rows, feed, ids):
    agents_by_checkout = checkout_agents(feed)
    lines = []
    for i in ids:
        row = rows[i]
        kind = styled(row.kind.ljust(8), ROW_COLORS[row.kind])
        details = row.keywords
        agents = agents_by_checkout.get(os.path.realpath(row.cwd), [])
        if row.kind in ("checkout", "current", "open", "recent") and agents:
            details = agent_summary(agents) + " · " + details
        lines.append(f"{i}\t{kind}  {clean(row.label)}  {styled(details, '2')}\n")
    return "".join(lines)


AGENT_COLORS = {"blocked": "1;33", "working": "36", "done": "32", "error": "1;31"}


def preview(path, index, feed_path=None):
    rows, workspaces = json.loads(Path(path).read_text())
    cwd, root = rows[int(index)]
    workspace = workspaces[root]
    print(styled(short(cwd), "1;36"))
    feed = json.loads(Path(feed_path).read_text()) if feed_path else {"state": "disabled", "agents": []}
    agents = checkout_agents(feed).get(os.path.realpath(cwd), [])
    if agents or feed["state"] in ("live", "reconnecting", "unavailable"):
        print("\n" + styled("Agents", "1"))
        if agents:
            for agent in agents:
                status = agent.get("state") or ("blocked" if agent["blocked"] else "live")
                state = styled("waiting" if status == "blocked" else status, AGENT_COLORS.get(status, "2"))
                print(f"  {state}  {clean(agent['name'])}")
        else:
            print("  " + styled({"live": "0 agents", "reconnecting": "Core reconnecting",
                                 "unavailable": "Agent bridge unavailable"}[feed["state"]], "2"))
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
