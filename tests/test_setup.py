import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.access import Access
from server import admin_users


@patch.dict(os.environ, {}, clear=True)
class FirstRunTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "data" / "admins.json"

    def test_first_run_then_restart(self):
        with patch("server.sys.stdin.isatty", return_value=True), \
             patch("builtins.input", return_value=""), patch("server.getpass", return_value="test-pass"):
            users = admin_users(self.path)
        self.assertNotIn("test-pass", self.path.read_text())
        self.assertEqual(users, admin_users(self.path))
        self.assertTrue(Access(self.path.with_name("access.json"), users).password_matches("admin", "test-pass"))

    def test_mismatch_does_not_write(self):
        with patch("server.sys.stdin.isatty", return_value=True), \
             patch("builtins.input", return_value="user"), patch("server.getpass", side_effect=["test-pass", "other"]):
            with self.assertRaises(SystemExit):
                admin_users(self.path)
        self.assertFalse(self.path.exists())

    def test_no_unattended_default_login(self):
        with patch("server.sys.stdin.isatty", return_value=False):
            with self.assertRaises(SystemExit):
                admin_users(self.path)
        self.assertFalse(self.path.exists())
