"""Optional integration with the Agent Panes bridge."""
from collections import defaultdict
import json
import os
from pathlib import Path
import subprocess as sp

from .checkouts import checkout


def checkout_agents(launcher):
    if not launcher:
        return {}
    agents = defaultdict(list)
    try:
        snapshot = sp.run([launcher, "workspace-agents"], check=True, text=True,
                          capture_output=True, timeout=4)
        for agent in json.loads(snapshot.stdout):
            found = checkout(agent["cwd"])
            if found:
                agents[found[1]].append(agent)
    except (OSError, ValueError, sp.SubprocessError):
        return {}
    return agents


def agent_summary(agents):
    count = len(agents)
    waiting = sum(agent["blocked"] for agent in agents)
    return f"{count} agent{'s' if count != 1 else ''}" + (f" · {waiting} waiting" if waiting else "")


def invoking_client():
    return [os.environ.get("WORKSPACES_" + key) for key in ("CLIENT", "CLIENT_PID", "SOURCE")]


def open_agents(launcher, client, cwd):
    sp.run([launcher, "pick-agents", *client, str(Path(cwd).resolve())], check=True)
