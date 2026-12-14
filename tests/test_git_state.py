"""Git fixtures for the picker. No remotes or live sessions."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workspace_picker.git_state import status, worktrees
from workspace_picker.trees import create


class StateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve() / "api project"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "status.showUntrackedFiles", "no")
        (self.repo / "main.txt").write_text("v1")
        self.git("add", "main.txt")
        self.git("commit", "-qm", "base")

    def git(self, *args, check=True):
        return sp.run(["git", "-C", self.repo, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                       *args], capture_output=True, check=check)

    def test_divergence_and_rename(self):
        self.git("switch", "-qc", "upstream")
        self.git("commit", "--allow-empty", "-qm", "up")
        self.git("switch", "-q", "main")
        self.git("branch", "--set-upstream-to=upstream")
        self.git("commit", "--allow-empty", "-qm", "local")
        self.git("mv", "main.txt", "a file.txt")
        (self.repo / "a file.txt").write_text("changed")
        (self.repo / "other.txt").touch()
        state = status(self.repo)
        self.assertEqual(state.divergence, "↑1 ↓1")
        self.assertEqual(state.upstream, "upstream")
        self.assertEqual((state.staged, state.unstaged, state.untracked), (1, 1, 1))
        self.assertIn(("RM", "main.txt → a file.txt"), state.files)

    def test_conflict(self):
        self.git("switch", "-qc", "other")
        for value in ("other", "local"):
            (self.repo / "main.txt").write_text(value)
            self.git("commit", "-qam", value)
            self.git("switch", "-q", "main")
        self.git("merge", "other", check=False)
        self.assertEqual(status(self.repo).conflicts, 1)
        self.assertIn(("UU", "main.txt"), status(self.repo).files)

    def test_inventory_and_creation(self):
        with patch("workspace_picker.trees.choose", return_value=(None, None)):
            self.assertIsNone(create(str(self.repo)))
        self.assertEqual(len(worktrees(self.repo)), 1)
        with patch("workspace_picker.trees.choose", return_value=("ctrl-y", 0)):
            new = create(str(self.repo))
        self.git("worktree", "lock", new)
        trees = worktrees(new)
        self.assertEqual(len(trees), 2)
        self.assertEqual(trees[0]["path"], new)
        self.assertTrue(trees[0]["locked"])
        self.assertTrue(trees[0]["label"].startswith("detached "))
        self.assertEqual(status(new).head, status(self.repo).head)
