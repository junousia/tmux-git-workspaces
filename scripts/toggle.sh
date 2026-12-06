#!/usr/bin/env bash
# Toggle the workspace filter for the invoking session.
dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source "$dir/session.sh" "${1:-}"
if [[ -n $(tmux show-option -qv "${session_target[@]}" @workspaces-group) ]]; then
  tmux set-option -qu "${session_target[@]}" @workspaces-group
elif [[ $(tmux show-option -Aqv "${session_target[@]}" @workspaces-filter) == off ]]; then
  tmux set-option "${session_target[@]}" @workspaces-filter on
else
  tmux set-option "${session_target[@]}" @workspaces-filter off
fi
"$dir/sync.sh" "$session" --layout
