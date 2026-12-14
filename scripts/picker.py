#!/usr/bin/env python3
"""Browse workspace, window and pane destinations in fzf."""
import os
import subprocess as sp
import sys

from workspace_picker import SCRIPTS
from workspace_picker.catalog import WorkspaceCatalog, tmux
from workspace_picker.checkouts import remember
from workspace_picker.display import preview
from workspace_picker.interactive import run_picker
from workspace_picker.live import follow
from workspace_picker.trees import browse, preview_tree


def main(args):
    if args and args[0] == "--remember":
        remember(args[1:])
    elif args and args[0] == "--tree-preview":
        preview_tree(*args[1:])
    elif args and args[0] == "--preview":
        preview(*args[1:])
    elif args and args[0] == "--follow-agents":
        follow(args[1])
    else:
        session = os.environ.get("WORKSPACES_SESSION") or tmux("display-message", "-p", "#{session_id}")
        sp.run([SCRIPTS / "sync.sh", session], check=True)
        catalog = WorkspaceCatalog(session)
        if args and args[0] == "--worktrees":
            browse(catalog, args[1])
        else:
            run_picker(catalog)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, sp.CalledProcessError) as error:
        sys.exit(f"Workspace picker: {error}")
