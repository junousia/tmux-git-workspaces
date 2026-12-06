#!/usr/bin/env bash
# Jump to the workspace you were in before this one, landing on the window you
# last used there. Press again to come back (like alt-tab).
source "$(dirname "${BASH_SOURCE[0]}")/session.sh" "${1:-}"

US=$'\x1f'
fmt="#{window_id}${US}#{window_active}${US}#{?#{$seen_option},#{$seen_option},0}${US}#{@workspace}"
declare -A seen ws
ids=(); current=
while IFS=$US read -r id active seen_at root; do
  root=${root:-"(no repo)"}
  ids+=("$id"); seen+=(["$id"]="$seen_at"); ws+=(["$id"]="$root")
  [[ $active == 1 ]] && current=$root
done < <(tmux list-windows "${session_target[@]}" -F "$fmt")

target=; ts=0
for id in "${ids[@]}"; do
  [[ ${ws[$id]} == "$current" ]] && continue
  (( seen[$id] > ts )) && { target=$id; ts=${seen[$id]}; }
done
[[ -n $target ]] && tmux select-window -t "${session}:$target"
exit 0
