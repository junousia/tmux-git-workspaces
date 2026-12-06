#!/usr/bin/env bash
# Select the next/previous window in workspace-tree order (workspaces by their
# first window, windows by index), wrapping around. $1: next|prev, or next-ws|prev-ws to jump to the
# next/previous workspace (landing on the window you last used there).
dir=${1:-next}

source "$(dirname "${BASH_SOURCE[0]}")/session.sh" "${2:-}"

scope=@workspace
if [[ $dir == *-local && $(tmux show-option -gqv @workspaces-scope) == worktree ]]; then scope=@worktree; fi
US=$'\x1f'
fmt="#{window_id}${US}#{window_active}${US}#{?#{$seen_option},#{$seen_option},0}${US}#{$scope}"
declare -A members first seen
# Use compound updates: single-element assignments crash in Bash 5.3-2ubuntu1.
roots=(); current=

while IFS=$US read -r id active seen_at ws; do
  ws=${ws:-"(no repo)"}
  seen+=(["$id"]="$seen_at")
  if [[ -z ${first[$ws]+x} ]]; then first+=(["$ws"]=1); roots+=("$ws"); fi
  members+=(["$ws"]="${members[$ws]}$id ")
  [[ $active == 1 ]] && { current=$id; current_root=$ws; }
done < <(tmux list-windows "${session_target[@]}" -F "$fmt")

if [[ $dir == *-local ]]; then
  group=$(tmux show-option -Aqv "${session_target[@]}" @workspaces-group-windows)
  filter=$(tmux show-option -Aqv "${session_target[@]}" @workspaces-filter)
  if [[ -n $group ]]; then
    # Match the order of the filtered status bar.
    ids=()
    while read -r id; do
      [[ $group == *"|$id|"* || $id == "$current" ]] && ids+=("$id")
    done < <(tmux list-windows "${session_target[@]}" -F '#{window_id}')
  elif [[ $filter == off ]]; then
    mapfile -t ids < <(tmux list-windows "${session_target[@]}" -F '#{window_id}')
  else
    read -ra ids <<< "${members[$current_root]}"
  fi
  dir=${dir%-local}
else
  ids=()
  for r in "${roots[@]}"; do
    for id in ${members[$r]}; do ids+=("$id"); done
  done
fi

if [[ $dir == *-ws ]]; then
  nr=${#roots[@]}; (( nr > 1 )) || exit 0
  for i in "${!roots[@]}"; do [[ ${roots[$i]} == "$current_root" ]] && ci=$i; done
  if [[ $dir == prev-ws ]]; then ti=$(( (ci - 1 + nr) % nr )); else ti=$(( (ci + 1) % nr )); fi
  root=${roots[$ti]}
  # land on the window used most recently there (lowest index if never visited)
  target=; ts=-1
  for id in ${members[$root]}; do
    (( seen[$id] > ts )) && { target=$id; ts=${seen[$id]}; }
  done
  tmux select-window -t "${session}:$target"
  exit 0
fi

n=${#ids[@]}; (( n > 1 )) || exit 0
for i in "${!ids[@]}"; do [[ ${ids[$i]} == "$current" ]] && cur=$i; done
if [[ $dir == prev ]]; then t=$(( (cur - 1 + n) % n )); else t=$(( (cur + 1) % n )); fi

tmux select-window -t "${session}:${ids[$t]}"

exit 0
