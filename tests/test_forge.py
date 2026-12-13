"""The optional review feed does not require the presence of live agents."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workspace_picker.display import render_rows


class ForgeTest(unittest.TestCase):
    @patch.dict(os.environ, {"NO_COLOR": "1"})
    def test_scoped_review_and_legacy_feed(self):
        rows = [SimpleNamespace(kind="checkout", cwd=cwd, label="api", keywords="branch")
                for cwd in ("/main", "/other")]
        feed = {"agents": []}
        original = render_rows(rows, feed, [0, 1])
        feed["forge"] = {"/other": {"label": "!42 failed", "state": "failed", "stale": False}}
        result = render_rows(rows, feed, [0, 1])
        self.assertEqual(result.replace("!42 failed · ", ""), original)
        self.assertNotIn("!42", result.splitlines()[0])
        self.assertIn("!42 failed", result.splitlines()[1])
