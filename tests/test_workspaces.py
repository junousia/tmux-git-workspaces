"""Exercise workspace scripts against a private tmux server, never live sessions."""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WorkspaceScriptsTest(unittest.TestCase):
    def setUp(self):
        for command in ("tmux", "git", "bash"):
            if shutil.which(command) is None:
                self.skipTest(f"{command} is required")
        self.temp = tempfile.TemporaryDirectory(prefix="tmux-workspaces-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.socket = str(self.root / "socket")
        self.tmux_binary = shutil.which("tmux")
        self.bash = shutil.which("bash")
        self.env = os.environ.copy()
        self.env.pop("TMUX", None)
        self.env["XDG_STATE_HOME"] = str(self.root / "state")
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        wrapper = bin_dir / "tmux"
        wrapper.write_text(
            f"#!/bin/sh\nexec {shlex.quote(self.tmux_binary)} "
            f"-S {shlex.quote(self.socket)} \"$@\"\n"
        )
        wrapper.chmod(0o755)
        self.env["PATH"] = str(bin_dir) + os.pathsep + self.env["PATH"]
        self.addCleanup(self.stop_server)
        self.repo_a = self.root / "repo one"
        self.repo_b = self.root / "repo two"
        for repo in (self.repo_a, self.repo_b):
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
        self.a1 = self.tmux(
            "-f", "/dev/null", "new-session", "-d", "-s", "test",
            "-P", "-F", "#{window_id}", "-c", str(self.repo_a), "/bin/sh",
        )
        self.b = self.new_window(self.repo_b)
        self.no_repo = self.new_window(self.root)
        self.a2 = self.new_window(self.repo_a)
        self.script("sync.sh")

    def stop_server(self):
        subprocess.run(
            [self.tmux_binary, "-S", self.socket, "kill-server"],
            capture_output=True,
        )

    def tmux(self, *args):
        return subprocess.run(
            [self.tmux_binary, "-S", self.socket, *args],
            env=self.env, check=True, text=True, capture_output=True, timeout=15,
        ).stdout.strip()

    def new_window(self, directory):
        return self.tmux(
            "new-window", "-P", "-F", "#{window_id}", "-c", str(directory),
            "/bin/sh",
        )

    def script(self, name, *args):
        return subprocess.run(
            [self.bash, str(ROOT / "scripts" / name), *args],
            env=self.env, check=True, text=True, capture_output=True, timeout=15,
        ).stdout

    def window_option(self, window, name):
        return self.tmux("show-option", "-wqv", "-t", window, name)

    def active_window(self):
        return self.tmux("display-message", "-p", "#{window_id}")

    def test_sync_layout_and_filter(self):
        self.assertEqual(self.window_option(self.a1, "@workspace"), str(self.repo_a))
        self.assertEqual(self.window_option(self.b, "@workspace"), str(self.repo_b))
        self.assertEqual(self.window_option(self.no_repo, "@workspace"), "(no repo)")
        for _ in range(2):
            self.script("sync.sh")
            self.assertEqual(self.window_option(self.a1, "@workspace-pos"), "first")
            self.assertEqual(self.window_option(self.a2, "@workspace-pos"), "last")
            self.assertEqual(self.window_option(self.a2, "@workspace-slot"), "1")
            self.assertEqual(self.window_option(self.a1, "@workspace-slot"), "0")
        self.script("toggle.sh")
        self.assertEqual(self.window_option(self.a2, "@workspace-slot"), "3")
        self.script("toggle.sh")
        self.assertEqual(self.window_option(self.a2, "@workspace-slot"), "1")

    def test_new_window_has_rounded_layout_before_first_redraw(self):
        self.script("../tmux-git-workspaces.tmux")
        hooks = self.tmux("show-hooks", "-g", "session-window-changed")
        self.assertNotIn("scripts/sync.sh", hooks)
        self.assertNotIn("scripts/layout.sh", hooks)
        created = self.new_window(self.repo_a)
        self.assertEqual(self.window_option(created, "@workspace"), str(self.repo_a))
        self.assertIn(self.window_option(created, "@workspace-pos"),
                      ("first", "mid", "last", "only"))
        self.assertNotEqual(self.window_option(created, "@workspace-slot"), "")

    def test_periodic_refresh_detects_repo_at_same_path(self):
        new_repo = self.root / "new repo"
        new_repo.mkdir()
        window = self.new_window(new_repo)
        self.script("sync.sh")
        self.assertEqual(self.window_option(window, "@workspace"), "(no repo)")
        subprocess.run(["git", "init", "-q", str(new_repo)], check=True)
        self.script("sync.sh", "test", "--refresh")
        self.assertEqual(self.window_option(window, "@workspace"), str(new_repo))

    def test_tree_view_groups_windows_by_repo(self):
        rows = self.script("list.sh", "--tree").splitlines()
        ids = [row.split("\t")[0] for row in rows]
        self.assertEqual(ids, [self.a1, self.a1, self.a2, self.b, self.b,
                               self.no_repo, self.no_repo])

    def test_picker_has_one_row_per_workspace_most_recent_first(self):
        self.script("../tmux-git-workspaces.tmux")
        for window in (self.b, self.no_repo, self.a2):
            self.tmux("select-window", "-t", window)
        rows = [r.split("\t") for r in self.script("list.sh").splitlines()]
        # where you are, then where you were (the no-repo window), then repo two
        self.assertEqual([r[2] for r in rows],
                         [str(self.repo_a), "(no repo)", str(self.repo_b)])
        # each row jumps to the window last used in that workspace
        self.assertEqual([r[0] for r in rows], [self.a2, self.no_repo, self.b])
        self.tmux("set-option", "-g", "@workspaces-order", "created")
        rows = [r.split("\t")[2] for r in self.script("list.sh").splitlines()]
        self.assertEqual(rows, [str(self.repo_a), str(self.repo_b), "(no repo)"])

    def test_workspace_catalog_excludes_agent_overlays(self):
        create = ("split-window", "-hdP", "-F", "#{pane_id}", "-t", self.a1, "/bin/sh")
        ordinary = self.tmux(*create)
        for marker in ("@agent-panes-monitor", "@agent-panes-toast"):
            auxiliary = self.tmux(*create)
            self.tmux("set-option", "-p", "-t", auxiliary, marker, "1")
        result = subprocess.check_output(
            ["python3", "-B", "-c",
             "from workspace_picker.catalog import WorkspaceCatalog\n"
             "print(*[row.pane for row in WorkspaceCatalog('test').rows if row.pane], sep='\\n')"],
            cwd=ROOT / "scripts", env=self.env, text=True, timeout=15)
        panes = result.split()
        self.assertIn(ordinary, panes)
        self.assertEqual(len(panes), 2)

    def test_previous_workspace_key_toggles_between_two_workspaces(self):
        self.script("../tmux-git-workspaces.tmux")
        for window in (self.a1, self.b, self.a2):
            self.tmux("select-window", "-t", window)
        self.script("last.sh")
        self.assertEqual(self.active_window(), self.b)
        self.script("last.sh")
        self.assertEqual(self.active_window(), self.a2)

    def test_navigation_and_workspace_memory(self):
        self.script("../tmux-git-workspaces.tmux")  # installs the recent-use hook
        self.tmux("select-window", "-t", self.a1)
        for target in (self.a2, self.b, self.no_repo, self.a1):
            self.script("step.sh", "next")
            self.assertEqual(self.active_window(), target)
        self.script("step.sh", "prev")
        self.assertEqual(self.active_window(), self.no_repo)
        self.tmux("select-window", "-t", self.a2)
        self.script("sync.sh")
        self.script("step.sh", "next-ws")
        self.assertEqual(self.active_window(), self.b)
        self.script("sync.sh")
        self.script("step.sh", "prev-ws")
        self.assertEqual(self.active_window(), self.a2)

    def test_workspace_history_restores_the_original_split(self):
        self.script("../tmux-git-workspaces.tmux")
        self.tmux("select-window", "-t", self.a1)
        pane = self.tmux("split-window", "-P", "-F", "#{pane_id}", "-t", self.a1,
                         "-c", str(self.repo_a), "/bin/sh")
        for window in (self.b, self.no_repo):
            self.tmux("select-window", "-t", window)
        session = self.tmux("display-message", "-p", "#{session_id}")
        for window in (self.b, self.a1):
            current = self.tmux("display-message", "-p", "#{pane_id}")
            self.script("back.sh", session, current)
            self.assertEqual(self.active_window(), window)
        self.assertEqual(self.tmux("display-message", "-p", "#{pane_id}"), pane)

    def test_anchor_and_named_workspace(self):
        notes = self.root / "notes"
        nested = notes / "nested"
        nested.mkdir(parents=True)
        (notes / ".tmux-workspace").write_text("Notes\n")
        session = self.tmux("display-message", "-p", "#{session_id}")
        self.script("anchor.sh", session, self.a1)
        self.tmux("split-window", "-t", self.a1, "-c", str(nested), "/bin/sh")
        self.script("sync.sh", session)
        self.assertEqual(self.window_option(self.a1, "@workspace"), str(self.repo_a))
        self.script("anchor.sh", session, self.a1)
        self.assertEqual(self.window_option(self.a1, "@workspace"), str(notes))
        self.assertEqual(self.window_option(self.a1, "@workspace-label"), "Notes")

    def test_group_and_filter_are_session_local(self):
        self.tmux("new-session", "-ds", "other", "-c", str(self.repo_b), "/bin/sh")
        self.script("../tmux-git-workspaces.tmux")
        self.tmux("set-option", "-t", "test", "@workspaces-group",
                  f"{self.repo_a}\n{self.repo_b}")
        self.script("sync.sh", "test", "--layout")
        members = self.tmux("show-option", "-qv", "-t", "test", "@workspaces-group-windows")
        self.assertIn(f"|{self.b}|", members)
        self.assertNotIn(f"|{self.no_repo}|", members)
        visible = self.tmux("display-message", "-p", "-t", f"test:{self.b}",
                            "#{E:window-status-format}")
        self.assertTrue(visible)
        hidden = self.tmux("display-message", "-p", "-t", f"test:{self.no_repo}",
                           "#{E:window-status-format}")
        self.assertFalse(hidden)
        self.assertEqual(self.tmux("show-option", "-qv", "-t", "other",
                                   "@workspaces-group-windows"), "")
        self.script("toggle.sh", "other")
        self.assertEqual(self.tmux("show-option", "-qv", "-t", "other", "@workspaces-filter"), "off")
        self.assertEqual(self.tmux("show-option", "-qv", "-t", "test", "@workspaces-filter"), "")
        self.tmux("select-window", "-t", f"test:{self.a1}")
        self.script("step.sh", "next-local", "test")
        self.assertEqual(self.tmux("display-message", "-p", "-t", "test", "#{window_id}"), self.b)


if __name__ == "__main__":
    unittest.main()
