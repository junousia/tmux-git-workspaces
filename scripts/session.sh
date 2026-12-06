# Load with the target tmux session ID (or use tmux's current session).
session=${1:-$(tmux display-message -p '#{session_id}')}
session_target=(-t "$session")
seen_option="@workspaces-seen-${session#\$}"
