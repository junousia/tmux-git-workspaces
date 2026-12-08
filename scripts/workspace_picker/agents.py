"""Optional integration with the Agent Panes bridge."""
from collections import defaultdict
import json
import os
from pathlib import Path
import subprocess as sp

from .checkouts import checkout


def agent_feed(launcher, cursor=None):
    if not launcher:
        return {"state": "disabled", "agents": []}
    try:
        args = [launcher, "workspace-feed"] + ([cursor] if cursor else [])
        result = sp.run(args, check=True, text=True, capture_output=True, timeout=26 if cursor else 4)
        feed = json.loads(result.stdout)
        if feed["version"] == 1:
            return feed
    except (OSError, ValueError, KeyError, sp.SubprocessError):
        pass
    if not cursor:
        try:
            result = sp.run([launcher, "workspace-agents"], check=True, text=True,
                            capture_output=True, timeout=4)
            agents = []
            for agent in json.loads(result.stdout):
                found = checkout(agent["cwd"])
                if found:
                    agents.append(dict(agent, checkout=found[1]))
            return {"state": "legacy", "agents": agents}
        except (OSError, ValueError, sp.SubprocessError):
            pass
    return {"state": "unavailable", "agents": []}


def checkout_agents(feed):
    agents = defaultdict(list)
    for agent in feed["agents"]:
        agents[agent["checkout"]].append(agent)
    return agents


def launch_agent(launcher, client, cwd, window, program):
    args = [launcher, "workspace-launch", *client[:2], window, str(Path(cwd).resolve()), *program]
    try:
        sp.run(args, check=True, text=True, capture_output=True, timeout=26)
    except sp.CalledProcessError as error:
        message = error.stderr.strip() or "Unable to open the agent view."
    except sp.TimeoutExpired:
        message = "The agent view was not confirmed. Check Agents before trying again."
    else:
        return
    sp.run(["tmux", "display-message", "-c", client[0], "-d", "8000", "-l", message], check=True)


def agent_summary(agents):
    count = len(agents)
    waiting = sum(agent["blocked"] for agent in agents)
    return f"{count} agent{'s' if count != 1 else ''}" + (f" · {waiting} waiting" if waiting else "")


def invoking_client():
    return [os.environ.get("WORKSPACES_" + key) for key in ("CLIENT", "CLIENT_PID", "SOURCE")]


def open_agents(launcher, client, cwd):
    sp.run([launcher, "pick-agents", *client, str(Path(cwd).resolve())], check=True)
