#!/usr/bin/env bash
# Step backward through workspace visits, keeping the pane used on each visit.
session=$1 current=$2
read -ra entries <<< "$(tmux show-option -qv -t "$session" @workspaces-history)"
while (( ${#entries[@]} )); do
  entry=${entries[0]}
  target=${entry%:}
  entries=("${entries[@]:1}")
  [[ $entry != *: || $target == "$current" || ! $target =~ ^%[0-9]+$ ]] && continue
  window=$(tmux display-message -p -t "$target" '#{window_id}' 2>/dev/null)
  [[ -n $window && $(tmux list-windows -t "$session" -f "#{==:#{window_id},$window}" -F '#{window_id}') ]] || continue
  if ! tmux set-option -t "$session" @workspaces-history-back on \; \
    select-window -t "${session}:$window" \; select-pane -t "$target" \; \
    set-option -qu -t "$session" @workspaces-history-back; then
    tmux set-option -qu -t "$session" @workspaces-history-back
    continue
  fi
  break
done
tmux set-option -t "$session" @workspaces-history "${entries[*]}"
