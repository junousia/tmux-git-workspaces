"""Refresh agent data while keeping fzf's workspace rows and selection."""
import json
from pathlib import Path
import re
import subprocess as sp
import time

from .agents import agent_feed
from .catalog import Row
from .display import render_rows


RELOAD = ('reload-sync(if [ -n {q} ]; then cat "$WORKSPACES_SCOPE/all"; '
          'else cat "$WORKSPACES_SCOPE/base"; fi)')


def supports_live_updates(feed):
    if feed.get("version") != 1:
        return False
    version = re.match(r"(\d+)\.(\d+)", sp.check_output(["fzf", "--version"], text=True))
    # Older fzf releases can drop a reload returned by bg-transform.
    return bool(version and tuple(map(int, version.groups())) >= (0, 73))


def write_atomic(path, text):
    pending = path.with_suffix(".new")
    pending.write_text(text)
    pending.replace(path)


def write_scope(scope, rows, base, candidates, feed, agent_rows):
    write_atomic(scope / "base", render_rows(rows, feed, base, agent_rows))
    write_atomic(scope / "all", render_rows(rows, feed, candidates, agent_rows))
    write_atomic(scope / "feed.json", json.dumps(feed))


def follow(scope):
    scope = Path(scope)
    launcher, records, base, candidates, agent_rows = json.loads((scope / "inputs.json").read_text())
    rows = [Row(**record) for record in records]
    previous = json.loads((scope / "feed.json").read_text())
    cursor = previous.get("cursor")
    while scope.exists():
        if not cursor:
            time.sleep(1)
        feed = agent_feed(launcher, cursor)
        cursor = feed.get("cursor")
        if any(feed.get(key) != previous.get(key) for key in ("state", "agents", "view_actions", "forge")):
            try:
                write_scope(scope, rows, base, candidates, feed, agent_rows)
            except FileNotFoundError:
                return  # The picker closed during the long poll.
            print(RELOAD)
            return
