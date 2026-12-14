#!/usr/bin/env bash
# TPM entry point. Load after the theme plugin so its window formats get wrapped.
dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tmux set-option -gq @workspaces-picker "$dir/scripts/picker.sh"

opt() { local v; v=$(tmux show-option -gqv "$1"); echo "${v:-$2}"; }

# bindk <key> <command...>: bind in the prefix table, or without the prefix when
# the key is written root:<key> (for example root:M-w).
bindk() {
  local k=$1; shift
  if [[ $k == root:* ]]; then tmux bind-key -n "${k#root:}" "$@"; else tmux bind-key "$k" "$@"; fi
}

# Workspace picker (default prefix + w) and jump back to the previous workspace
# (default prefix + Tab). Unset a key with an empty value.
picker_key=$(tmux show-option -gqv @workspaces-key); [[ -z $picker_key ]] && picker_key=w
[[ $picker_key == off ]] || bindk "$picker_key" run-shell -b \
  "tmux display-popup -c #{q:client_name} -e WORKSPACES_SESSION=#{q:session_id} -e WORKSPACES_CLIENT=#{q:client_name} -e WORKSPACES_CLIENT_PID=#{client_pid} -e WORKSPACES_SOURCE=#{q:pane_id} -E -w 85% -h 70% -b rounded -T ' Workspaces ' '$dir/scripts/picker.sh'"
last_key=$(tmux show-option -gqv @workspaces-last-key); [[ -z $last_key ]] && last_key=Tab
[[ $last_key == off ]] || bindk "$last_key" run-shell "'$dir/scripts/last.sh' #{q:session_id}"
# Optional: step through windows in workspace-tree order (no prefix), e.g.
#   set -g @workspaces-next-key S-Right
#   set -g @workspaces-prev-key S-Left
# and to jump between workspaces: @workspaces-next-ws-key / @workspaces-prev-ws-key
next_key=$(opt @workspaces-next-key '')
prev_key=$(opt @workspaces-prev-key '')
[[ -n $next_key ]] && tmux bind-key -n "$next_key" run-shell "'$dir/scripts/step.sh' next #{q:session_id}"
[[ -n $prev_key ]] && tmux bind-key -n "$prev_key" run-shell "'$dir/scripts/step.sh' prev #{q:session_id}"
# Optional: jump to the next/previous workspace (repo), e.g. S-Down / S-Up
next_ws_key=$(opt @workspaces-next-ws-key '')
prev_ws_key=$(opt @workspaces-prev-ws-key '')
[[ -n $next_ws_key ]] && tmux bind-key -n "$next_ws_key" run-shell "'$dir/scripts/step.sh' next-ws #{q:session_id}"
[[ -n $prev_ws_key ]] && tmux bind-key -n "$prev_ws_key" run-shell "'$dir/scripts/step.sh' prev-ws #{q:session_id}"

for action in next prev; do
  key=$(opt "@workspaces-$action-local-key" '')
  [[ -z $key || $key == off ]] || bindk "$key" run-shell "'$dir/scripts/step.sh' $action-local #{q:session_id}"
done
anchor_key=$(opt @workspaces-anchor-key 'M-w')
[[ $anchor_key == off ]] || bindk "$anchor_key" run-shell "'$dir/scripts/anchor.sh' #{q:session_id} #{window_id}"
back_key=$(opt @workspaces-back-key 'B')
[[ $back_key == off ]] || bindk "$back_key" run-shell "'$dir/scripts/back.sh' #{q:session_id} #{pane_id}"
bindk "$(opt @workspaces-toggle-key F)" run-shell "'$dir/scripts/toggle.sh' #{q:session_id}"

# Wrap the theme's window formats once: other workspaces' windows render empty.
# (The original format is kept in an option and expanded with #{E:...}, which
# avoids comma-escaping problems inside the conditional.)
# The separator is saved once: we blank the real one, so a reload would read ''.
sep=$(tmux show-option -gqv @workspaces-orig-sep)
if [[ -z $sep && -z $(tmux show-option -gqv @workspaces-orig-fmt) ]]; then
  sep=$(tmux show-option -gv window-status-separator)
  tmux set-option -g @workspaces-orig-sep "$sep"
fi
# Filter scope: a repo's worktrees share one workspace (default), or each worktree
# filters on its own (@workspaces-scope worktree).
scope=@workspace; [[ $(opt @workspaces-scope repo) == worktree ]] && scope=@worktree
fmt=$(tmux show-option -gv window-status-format)
if [[ $fmt != *@workspaces-orig-fmt* ]]; then
  cur=$(tmux show-option -gv window-status-current-format)
  tmux set-option -g @workspaces-orig-fmt "$fmt"
  tmux set-option -g @workspaces-orig-current-fmt "$cur"
  tmux set-option -g window-status-separator ''
  # The empty #() also re-syncs workspaces every status-interval (catches cd).
  tmux set-option -g window-status-current-format \
    "#('$dir/scripts/sync.sh' #{q:session_id})#{E:@workspaces-orig-current-fmt}$sep"
fi
# (Re)write the filter wrapper on every load so a changed @workspaces-scope applies.
visible="#{?@workspaces-group-windows,#{m:*|#{window_id}|*,#{@workspaces-group-windows}},#{||:#{==:#{@workspaces-filter},off},#{==:#{$scope},#{W:,#{$scope}}}}}"
tmux set-option -g window-status-format "#{?$visible,#{E:@workspaces-orig-fmt}$sep,}"

# Keep hook indexes stable across plugin reloads, and remove the old selection
# sync hooks so upgrading an existing server actually takes the fast path.
sync="run-shell -b '$dir/scripts/sync.sh' #{q:session_id}"
tmux set-hook -g 'after-new-window[40]' "run-shell '$dir/scripts/sync.sh' #{q:session_id}"
tmux set-hook -g 'after-split-window[41]' "$sync"
tmux set-hook -g 'window-linked[42]' "$sync"
tmux set-hook -g 'pane-focus-in[43]' "$sync"
tmux set-hook -gu 'session-window-changed[44]'
tmux set-hook -gu 'client-session-changed[45]'
# Tab positions are cached for every workspace. Selection needs no layout hook.
tmux set-hook -gu 'session-window-changed[50]'
tmux set-hook -gu 'client-session-changed[51]'
layout="run-shell -b '$dir/scripts/layout.sh' #{q:session_id}"
tmux set-hook -g 'window-linked[52]' "$layout"
tmux set-hook -g 'window-unlinked[53]' "run-shell -b '$dir/scripts/sync.sh' #{q:session_id} --layout"
# Recent use: a counter ticks on every window change and each window remembers
# the tick it was last selected at (@workspaces-seen). Plain tmux commands, no
# process is started, so switching stays instant. The picker, the workspace jump
# keys and prefix + Tab read it.
tmux set-hook -g 'session-window-changed[60]' \
  "set-option -F @workspaces-clock '#{e|+:#{@workspaces-clock},1}' ; set-option -wF '@workspaces-seen-#{s/[$]//:session_id}' '#{@workspaces-clock}'"

# Record the outgoing pane when moving to another workspace. Work within a
# workspace updates the pane to return to without growing the history.
record='if-shell -F "#{&&:#{@workspaces-current-pane},#{&&:#{!=:#{@workspaces-current-root},#{@workspace}},#{!=:#{@workspaces-history-back},on}}}" "set-option -F @workspaces-history \"#{@workspaces-current-pane}: #{=500:@workspaces-history}\"" ; set-option -F @workspaces-current-pane "#{pane_id}" ; set-option -F @workspaces-current-root "#{@workspace}"'
tmux set-hook -g 'session-window-changed[61]' "$record"
tmux set-hook -g 'after-select-pane[61]' "$record"
tmux set-hook -g 'after-split-window[61]' "$record"
tmux set-hook -g 'client-attached[61]' "$record"

while IFS= read -r session; do
  "$dir/scripts/sync.sh" "$session" --refresh
  if [[ -z $(tmux show-option -qv -t "$session" @workspaces-clock) ]]; then
    old_clock=$(tmux show-option -gqv @workspaces-clock)
    seen_option="@workspaces-seen-${session#\$}"
    while IFS=$'\t' read -r window seen; do
      [[ -n $seen ]] && tmux set-option -wq -t "$window" "$seen_option" "$seen"
    done < <(tmux list-windows -t "$session" -F $'#{window_id}\t#{@workspaces-seen}')
    clock=$(( ${old_clock:-0} + 1 ))
    window=$(tmux display-message -p -t "$session" '#{window_id}')
    tmux set-option -t "$session" @workspaces-clock "$clock" \; \
      set-option -wq -t "$window" "$seen_option" "$clock"
  fi
  tmux set-option -Ft "$session" @workspaces-current-pane '#{pane_id}'
  tmux set-option -Ft "$session" @workspaces-current-root '#{@workspace}'
done < <(tmux list-sessions -F '#{session_id}')
