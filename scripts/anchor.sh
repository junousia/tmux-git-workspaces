#!/usr/bin/env bash
# Keep the current window assigned to the active checkout until unlocked.
dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
session=$1 window=$2
anchor=$(tmux show-option -wqv -t "$window" @workspace-anchor)
if [[ -n $anchor ]]; then
  tmux set-option -wqu -t "$window" @workspace-anchor
  message='Workspace follows the active pane'
else
  "$dir/sync.sh" "$session"
  anchor=$(tmux display-message -p -t "$window" '#{@worktree}')
  [[ -n $anchor && $anchor != "(no repo)" ]] || anchor=$(tmux display-message -p -t "$window" '#{pane_current_path}')
  tmux set-option -wq -t "$window" @workspace-anchor "$anchor"
  message="Workspace anchored to $anchor"
fi
"$dir/sync.sh" "$session" --refresh
tmux display-message -t "$window" "$message"
