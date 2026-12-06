#!/usr/bin/env bash
# Show the workspace tree in fzf and jump to the chosen window.
dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=palette.sh
source "$dir/palette.sh"

export WORKSPACES_COLORS="bg+:$(fzf_color "$P_SURFACE"),fg+:$(fzf_color "$P_TEXT"),hl:$(fzf_color "$P_ACCENT"),hl+:$(fzf_color "$P_ACCENT"),pointer:$(fzf_color "$P_ACCENT"),prompt:$(fzf_color "$P_ACCENT"),header:$(fzf_color "$P_MUTED"),info:$(fzf_color "$P_MUTED"),border:$(fzf_color "$P_MUTED"),gutter:-1"
exec "$dir/picker.py"
