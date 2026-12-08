# Working on tmux-git-workspaces

- Workspaces owns repository and worktree navigation, session-local workspace
  history, and tmux window filtering. Keep these features usable without
  Agent Panes. Preserve the native tmux status-bar fast path.
- Agent Panes owns terminal identity, lifecycle, pane selection, and the
  workspace feed. Use its checkout IDs and advertised capabilities for
  agent rows. Agent row IDs must stay stable across live picker updates.
- Run `python3 -B -m unittest discover -s tests` for the standalone suite.
  When changing agent rows or actions, run the companion Agent Panes suite
  with `TEST_TMUX_WORKSPACES` pointing to this checkout. Use isolated tmux
  servers for UI tests and screenshots.
- Document integration requirements in the README and put release changes
  through a GitHub pull request.
