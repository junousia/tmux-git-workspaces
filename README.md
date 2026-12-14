# tmux-git-workspaces

Group your tmux windows by git repository.

- A keyboard-driven **workspace picker** (`prefix + w`): recent and pinned repos, direct search for windows and splits, and a Git preview for each checkout.
- The **status bar window list is filtered** to the current workspace, so you only see the windows of the repo you're working in.

Windows outside Git or a named workspace are grouped under `(no repo)`.

![Standalone Workspaces picker with the api, docs, and tools repositories and a Git preview for api](docs/screenshots/workspace-picker.png)

## Worktrees

A workspace is a git **repository**, not a checkout: the main checkout and all of its `git worktree`s share one workspace, identified by the repository's common git directory. Bare-repository layouts (`repo.git` plus sibling worktree folders) work too.

- The workspace is named after the repo folder (`api`); when two repos would look the same, the parent folder is added (`acme/api`, `other/api`).
- The status bar shows the windows of the whole repo, all worktrees together. `set -g @workspaces-scope 'worktree'` filters per worktree instead.
- The picker shows one row per repo, with its current, open, or recent state, window count, and branch. Tab shows checkouts, windows, and splits.
- Each window is tagged with `@workspace` (repo root), `@worktree` (its checkout) and `@workspace-label` (display name). Themes can use them; with tmux-axolotl 0.9.0+ the workspace pill shows the repo and the branch pill the branch of the checkout you are in.
- Submodules have their own git directory and stay separate workspaces.

## Requirements

- tmux 3.3+ (popup borders)
- [fzf](https://github.com/junegunn/fzf) and git
- Bash and Python 3.8+

## Install

With [TPM](https://github.com/tmux-plugins/tpm), add this to your `~/.tmux.conf`:

```tmux
set -g @plugin 'junousia/tmux-git-workspaces'
```

Then press `prefix + I` to install.

**Plugin order matters.** The plugin wraps your theme's `window-status-format`, and how the theme sets it decides which order works. If the status bar isn't filtered, move the `@plugin` line to the other side of your theme plugin (with tmux2k, placing it *before* the theme worked).

## Usage

Press `prefix + w` to open Workspaces. Type a repository name and press Enter
to resume its last-used window. Press Tab for individual checkouts, windows,
and splits. `prefix` means your configured tmux prefix, which defaults to
Ctrl-B.

| Key | Action |
| --- | --- |
| `prefix + w` | Open the workspace picker. Enter resumes the last-used window or opens a recently closed checkout. |
| `prefix + Tab` | Toggle between the current and previous workspaces. |
| `prefix + B` | Walk back through workspace visits and return to the last pane you used on each visit. |
| `prefix + Alt-w` | Anchor or unanchor the active window. An anchored window stays in its checkout while you move between splits. |
| `prefix + F` | Exit a workspace group or toggle the status filter. |

Add a window name, branch, or pane command to your search to find a specific
destination. The preview shows the branches and changed-file
counts of available worktrees and the highlighted checkout's recent commits.

![Expanded api workspace with a checkout row, editor and tests windows, and two shell panes](docs/screenshots/workspace-details.png)

In the expanded view, Enter on a checkout opens a shell there. Enter on a
window or split jumps straight to it.

| In the picker | Action |
| --- | --- |
| `Tab` / `Shift-Tab` | Show the workspace's checkouts, windows, and splits. Return to the previous query and selected row. |
| `Ctrl-t` | Browse all accessible Git worktrees of the selected repository. |
| `Ctrl-n` | Open a fresh shell in the selected checkout. |
| `Ctrl-p` | Pin or unpin the selected checkout. |
| `Ctrl-g` | Add or remove the highlighted repo from the status bar group. The first use starts the group with your current and selected repos. |
| `Ctrl-/` | Toggle the preview. Narrow terminals start with the preview hidden. |

The default picker puts your current workspace first, then pinned workspaces
and other repos by recency. The last 50 known checkouts and all pins persist in
`${XDG_STATE_HOME:-$HOME/.local/state}/tmux-workspaces/checkouts.json`. To name a
non-Git workspace, put a `.tmux-workspace` file in its root. The first line
becomes the label. An empty marker uses the directory name.

### Browse linked worktrees

In **prefix + w**, highlight a Git checkout and press **Ctrl-T**. The browser
uses Git's worktree list, including checkouts without a tmux window. Type
to search, then press **Enter** to resume a window or open a shell there.
**Ctrl-R** refreshes the list and agent snapshot. **Ctrl-/** toggles the
preview.

![Three worktrees and two test agents sharing a checkout in an isolated tmux session](docs/screenshots/worktree-browser.png)

The preview shows staged, unstaged, untracked and conflicted entries.
The first status column describes the index and the second the working
tree. A file can count in both. Untracked directories are grouped. The
main picker shows six entries and the browser shows up to 100. **↑** and
**↓** count commits ahead of and behind the locally known upstream.
The picker never fetches. Run `git fetch` separately to update remote refs.

Press **Ctrl-N** inside the worktree browser to preview a new sibling
directory at the highlighted commit. **Ctrl-Y** creates and opens the
detached worktree. **Esc** cancels. Local edits stay in the original
directory. Use `git switch -c my-branch` to keep new commits on a branch.
Check `git worktree list` and remove an unused clean checkout with
`git worktree remove PATH` from another checkout.

With Agent Panes installed, a shared-files warning means multiple live
agents have the same checkout. It cannot tell which agent changed a file.
You can also open this browser from native Agents with **Ctrl-W** in
[tmux-agent-panes v0.21.0](https://github.com/junousia/tmux-agent-panes/releases/tag/v0.21.0)
or newer. Workspaces alone supports all Git actions.

## Status bar filtering

The status bar shows the windows in the current repository. With no
workspace group active, `prefix + F` switches between all windows and the
current workspace's windows.

![The same tmux status bar showing all four windows above and only the api editor and tests windows below](docs/screenshots/workspace-status-filter.png)

The top row shows all windows in one session. The bottom row is filtered
to the `api` workspace.

## Stepping through windows

`next-window` / `previous-window` walk the windows by index, which also visits windows hidden by the filter and jumps between repos in an arbitrary order. The plugin can bind keys that step in **tree order** instead (each repo's windows together, repos in the order the tree shows them), wrapping around and crossing into the next workspace naturally.

```tmux
set -g @workspaces-next-key 'S-Right'   # bound without prefix
set -g @workspaces-prev-key 'S-Left'
set -g @workspaces-next-ws-key 'S-Down'   # jump to the next workspace (repo)
set -g @workspaces-prev-ws-key 'S-Up'     # ... and the previous one
```

To step through the windows visible in the status bar, set
`@workspaces-next-local-key` and `@workspaces-prev-local-key`. Use a key name
for a prefix binding or `root:` before it for a direct binding.

## Agents in Workspaces

With [Agent Panes](https://github.com/junousia/tmux-agent-panes) installed and
its bridge running, `prefix + w` shows agent counts for the selected checkout.
The preview shows which agents are working or waiting.

![Workspaces overview with a waiting agent count and agent states in the checkout preview](docs/screenshots/workspaces.png)

| Action | Key |
| --- | --- |
| Launch Codex in the selected checkout | `Ctrl-L` |
| Browse agents in just that checkout | `Ctrl-O` |
| Preview and resume an agent directly | `Tab`, select the agent row, then `Enter` |
| Return to the exact pane you jumped from | `prefix + Alt-b` |

![Expanded Workspaces view with a detached agent selected and its terminal in the preview](docs/screenshots/workspace-agent.png)

`Ctrl-L` launches in a split when the checkout has a window in this session,
or in a new window otherwise. Enter on an agent row focuses an attachment in
your session when possible and reattaches detached agents.

With Agent Panes v0.15.0 or later, run `hr forge --watch` inside a checkout
to see GitHub or GitLab CI status in its row and preview. Run
`hr forge --watches` to list active watches and `hr forge --unwatch` to
stop watching the current checkout. Agent Panes handles provider requests.
Workspaces reads cached results and still works without the plugin.

![Watched checkouts with passing, failing and running pipelines](docs/screenshots/workspace-ci.png)

Launching and live counts require Agent Panes v0.5.0 or newer. Direct
agent rows require v0.6.0 or newer. With fzf 0.73 or newer, counts and
agent states refresh while Workspaces is open. Earlier fzf versions show
a snapshot each time you open it.

To launch a different agent with `Ctrl-L`, set its command and arguments.

```tmux
set -g @workspaces-agent-program 'kiro --agent reviewer'
```

For missing agents, PATH problems, or a Core registry error, see the
[Agent Panes troubleshooting guide](https://github.com/junousia/tmux-agent-panes/blob/main/docs/troubleshooting.md).

## Options

```tmux
set -g @workspaces-key 'w'          # key for the workspace picker (default w; 'root:M-w' binds without the prefix; 'off' disables)
set -g @workspaces-last-key 'Tab'   # key for the previous workspace (same rules; default Tab)
set -g @workspaces-order 'mru'      # picker order: mru (default) | created
set -g @workspaces-view 'collapsed' # picker view: collapsed (default) | tree
set -g @workspaces-scope 'repo'     # status bar filter: repo (default; worktrees together) | worktree
set -g @workspaces-back-key 'B'     # walk back through workspace visits
set -g @workspaces-anchor-key 'M-w' # anchor or unanchor the current window
set -g @workspaces-toggle-key 'F'   # key to toggle the status bar filter
set -g @workspaces-filter 'off'     # start with the filter disabled
```

## Colours

The picker has the same rounded layout and `Search ›` prompt as tmux-agent-panes.
The preview shows checkouts, windows, and recent commits under separate headings.
It moves below the list when the popup is narrow. Ctrl-/ toggles it, and
`NO_COLOR=1` makes the picker monochrome.

The picker uses the terminal's own ANSI colours, so they follow your terminal theme. If [tmux-axolotl](https://github.com/junousia/tmux-axolotl) is installed, they inherit its colour scheme instead (`@axolotl-scheme`), matching the status bar. Truecolor, 256-colour and basic terminals each get the best colours they support.

## How it works

- Each window is tagged (`@workspace`) with the git root of its active pane. A new window is tagged before its first redraw. Tags refresh on window and focus hooks on status redraws, with a full git recheck about every 30 seconds, so a window moves to another workspace shortly after you `cd` into a different repo.
- The plugin wraps your theme's `window-status-format` so windows from other workspaces render empty. The current workspace comes directly from tmux during rendering, while tab positions are cached for every workspace, so selection starts no layout job. The original format is kept in `@workspaces-orig-fmt`.

## Tips

New windows start in the session's start directory by default. To open them in the directory you're in, so they land in the same workspace:

```tmux
bind c new-window -c "#{pane_current_path}"
bind '"' split-window -v -c "#{pane_current_path}"
bind % split-window -h -c "#{pane_current_path}"
```

## Limitations

- Navigation, recent-window order, and status filtering are scoped to each tmux session. Windows linked into several sessions share their workspace tags and theme tab-position metadata.
- The built-in `next-window` / `previous-window` still cycle through hidden windows; use the stepping keys above for tree order.

## Development checks

Run `python3 -m unittest discover -s tests -v` to check workspace tagging,
layout/filter updates, picker grouping, and navigation. The checks require tmux,
git, Bash, and Python 3 and use a temporary tmux server without touching existing sessions.

For a local switch benchmark, run `python3 -B tests/bench_switch.py` with a
sibling `tmux-axolotl` checkout. It compares v0.7.2 with the working tree on
private tmux servers pinned to one CPU core. Results depend on the host; run it
on the target machine to measure its actual latency.

## License

MIT
