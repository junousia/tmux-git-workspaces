"""Format the workspace list and its contextual preview."""
import json
import os
from pathlib import Path

from .agents import AGENT_ROW, agent_summary, checkout_agents, preview_agent
from .checkouts import NO_REPO, git, short
from .git_state import status


def clean(text):
    return "".join(char if char.isprintable() else " " for char in text)


def color_enabled():
    return not os.environ.get("NO_COLOR") and os.environ.get("TERM", "dumb") != "dumb"


def styled(text, sgr):
    text = clean(text)
    return f"\x1b[{sgr}m{text}\x1b[0m" if color_enabled() and text else text


ROW_COLORS = {"current": "1;36", "open": "32", "recent": "2",
              "checkout": "35", "window": "94", "pane": "36"}
AGENT_COLORS = {"blocked": "1;33", "working": "36", "done": "32", "error": "1;31"}


def agent_state(agent):
    status = agent.get("state") or ("blocked" if agent["blocked"] else "live")
    return styled(("waiting" if status == "blocked" else status).ljust(8), AGENT_COLORS.get(status, "2"))


def review_badge(feed, checkout):
    review = feed.get("forge", {}).get(checkout)
    if not review:
        return ""
    style = {"failed": "1;31", "running": "36", "passed": "32"}.get(review["state"], "33")
    return styled(review["label"], "33" if review["stale"] else style)


def render_rows(rows, feed, ids, agent_rows=False):
    agents_by_checkout = checkout_agents(feed)
    lines = []
    listed = set()
    for i in ids:
        row = rows[i]
        kind = styled(row.kind.ljust(8), ROW_COLORS[row.kind])
        details = row.keywords
        checkout = os.path.realpath(row.cwd)
        agents = agents_by_checkout.get(checkout, [])
        if row.kind in ("checkout", "current", "open", "recent") and agents:
            details = agent_summary(agents) + " · " + details
        review = review_badge(feed, checkout) if row.kind in ("checkout", "current", "open", "recent") else ""
        if review:
            details = review + " · " + styled(details, "2")
        else:
            details = styled(details, "2")
        lines.append(f"{i}\t{kind}  {clean(row.label)}  {details}\n")
        if (agent_rows and feed.get("view_actions") and checkout not in listed
                and (row.kind == "checkout" or (row.kind == "window" and row.root == NO_REPO))):
            listed.add(checkout)
            for agent in sorted(agents, key=lambda item: not item["blocked"]):
                attachment = "" if agent["attached"] else " · detached"
                lines.append(f"{AGENT_ROW}{agent['address']}\t{agent_state(agent)}  "
                             f"{clean(row.label)} › {clean(agent['name'])}{styled(attachment, '2')}\n")
    return "".join(lines)


def preview(path, index, feed_path=None):
    if index.startswith(AGENT_ROW):
        return preview_agent(os.environ["WORKSPACES_AGENT_LAUNCHER"], os.environ["WORKSPACES_CLIENT"],
                             index[len(AGENT_ROW):])
    rows, workspaces = json.loads(Path(path).read_text())
    cwd, root = rows[int(index)]
    workspace = workspaces[root]
    print(styled(short(cwd), "1;36"))
    feed = json.loads(Path(feed_path).read_text()) if feed_path else {"state": "disabled", "agents": []}
    agents = checkout_agents(feed).get(os.path.realpath(cwd), [])
    review = review_badge(feed, os.path.realpath(cwd))
    if review:
        print(review)
    if agents or feed["state"] in ("live", "reconnecting", "unavailable"):
        print("\n" + styled("Agents", "1"))
        if agents:
            for agent in agents:
                print(f"  {agent_state(agent)}  {clean(agent['name'])}")
        else:
            print("  " + styled({"live": "0 agents", "reconnecting": "Core reconnecting",
                                 "unavailable": "Agent bridge unavailable"}[feed["state"]], "2"))
    if root != NO_REPO:
        print("\n" + styled("Checkouts", "1"))
        for tree in workspace["directories"]:
            state = status(tree)
            marker = "▸" if tree == cwd else " "
            if not state:
                print(marker + " " + styled(short(tree), "2"))
                continue
            label = state.summary()
            print(f"{marker} {styled(state.branch, '36')}  "
                  f"{styled(label, '32' if label == 'clean' else '33')}  {styled(short(tree), '2')}")
            if tree == cwd:
                show_changes(state, 6)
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

def show_changes(state, limit):
    tracking = (state.upstream + " " + state.divergence) if state.upstream else "No upstream"
    print("  " + styled(tracking, "2"))
    for xy, path in state.files[:limit]:
        tone = "1;31" if "U" in xy or xy in ("AA", "DD") else "33" if xy[1] != "." else "32"
        print(f"  {styled(xy, tone)}  {clean(path)}")
    if len(state.files) > limit:
        print(styled(f"  … {len(state.files)-limit} more", "2"))
