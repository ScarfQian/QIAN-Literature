"""Test with isolated storage and simulated browser registrations. Never launch an application."""

from contextlib import closing
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/qian-literature/scripts"))
import access
import desk
import shelf
import win_support


class AccessTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(shelf, "HOME", Path(folder.name)))
        self.enterContext(patch.object(desk, "SETTINGS", {"library": "https://library.example.edu/"}))
        self.enterContext(patch.object(sys, "platform", "darwin"))
        self.run_command = self.enterContext(patch.object(subprocess, "run"))
        self.run_command.return_value.stdout = json.dumps(
            ["com.apple.Safari", "com.other.viewer", "com.google.Chrome", "com.google.Chrome"]
        )

    def call(self, op="list", **kwargs):
        return desk.dispatch("access", dict(op=op, **kwargs), port=9988)

    def enabled(self):
        return [r["id"] for r in self.call()["browsers"] if r["enabled"]]

    def mark(self, **changes):
        data = dict(
            site="wiley",
            browser="chrome",
            url="https://onlinelibrary.wiley.com/",
            revision=0,
            account="in",
            rights="denied",
        )
        return self.call("confirm", **(data | changes))["checks"]

    def test_only_installed_known_browsers_enabled_and_exclusions_persist(self):
        self.assertEqual(["chrome", "safari"], self.enabled())
        self.assertEqual([], [x for x in self.call()["browsers"] if x["installed"] != x["enabled"]])
        with self.assertRaises(ValueError):
            self.call("enable", browser="firefox", enabled=True)
        self.call("enable", browser="safari", enabled=False)
        self.run_command.return_value.stdout = '["org.mozilla.firefox"]'
        self.assertEqual(["firefox"], self.enabled())
        self.run_command.return_value.stdout = '["com.apple.Safari","org.mozilla.firefox"]'
        self.assertEqual(["firefox"], self.enabled())
        with self.assertRaises(ValueError):
            self.call("open", browser="safari", kind="site", site="wiley")
        self.call("enable", browser="safari", enabled=True)
        self.assertEqual(["safari", "firefox"], self.enabled())

    def test_windows_discovery_and_open(self):
        folder = shelf.HOME / "应用 Programs"
        chrome = folder / "Google/Chrome/Application/chrome.exe"
        chrome.parent.mkdir(parents=True)
        chrome.touch()
        with patch.object(sys, "platform", "win32"), patch.dict(os.environ, {"LOCALAPPDATA": str(folder)}, clear=True), \
             patch.object(win_support, "app_path", return_value=None), patch.object(subprocess, "Popen") as launch:
            self.assertEqual(["chrome"], self.enabled())
            self.call("open", browser="chrome", kind="doi", doi="10.1234/demo")
            self.assertEqual([str(chrome), "https://doi.org/10.1234/demo"], launch.call_args.args[0])
            self.assertFalse(launch.call_args.kwargs.get("shell"))
            chrome.unlink()
            self.assertEqual([], self.enabled())
            with self.assertRaises(ValueError):
                self.call("open", browser="chrome", kind="site", site="wiley")
            launch.assert_called_once()

    def test_windows_utf8_settings_and_authors(self):
        file = shelf.HOME / "desk.json"
        file.write_text('{"institution":"示例大学"}', encoding="utf-8-sig")
        (shelf.HOME / "authors.txt").write_text("样例作者", encoding="utf-8-sig")
        self.assertEqual("示例大学", access.load_settings(file)["institution"])
        self.assertEqual(["样例作者"], shelf.names())

    def test_migration_preserves_shelf_and_restricts_local_database(self):
        path = shelf.HOME / "reading.sqlite"
        with closing(shelf.database()) as db, db:
            db.execute("INSERT INTO reading VALUES ('saved','{}','later','personal note','2026-01-01')")
            db.execute("INSERT INTO journals VALUES ('manuscript','https://example.org/')")
        if os.name != "nt":
            self.assertEqual(0o600, path.stat().st_mode & 0o777)
            path.chmod(0o644)
        self.mark()
        if os.name != "nt":
            self.assertEqual(0o600, path.stat().st_mode & 0o777)
        else:
            self.assertTrue(os.access(path, os.W_OK))
        with closing(shelf.database()) as db:
            self.assertEqual(("personal note",), db.execute("SELECT notes FROM reading").fetchone())
            self.assertEqual(("https://example.org/",), db.execute("SELECT url FROM journals").fetchone())

    def test_registration_unavailable_and_unsupported_system(self):
        self.run_command.side_effect = subprocess.TimeoutExpired("scan", 5)
        self.assertTrue(self.call()["warning"])
        self.assertEqual([], self.enabled())
        with patch.object(sys, "platform", "linux"):
            self.assertEqual([], self.enabled())
            self.assertTrue(self.call()["sites"])

    def test_distinct_account_subscription_and_full_text(self):
        result = self.mark()
        self.assertEqual(["chrome"], list(result["wiley"]))
        result = self.mark(browser="safari", account="", rights="allowed")
        self.assertEqual("denied", result["wiley"]["chrome"]["rights"])
        self.assertEqual("", result["wiley"]["safari"]["account"])
        self.assertNotIn("fulltext", result["wiley"]["safari"])
        self.assertEqual([], shelf.shelf())
        result = self.mark(account="", rights="")
        self.assertEqual(["safari"], list(result["wiley"]))

    def test_network_change_between_windows_without_time_expiry(self):
        with patch.object(access.time, "time", return_value=1000):
            self.mark()
        with patch.object(access.time, "time", return_value=2799):
            self.assertEqual("", self.call()["checks"]["wiley"]["chrome"]["stale"])
        with patch.object(access.time, "time", return_value=2800):
            self.assertEqual("", self.call()["checks"]["wiley"]["chrome"]["stale"])
        with patch.object(access.time, "time", return_value=987654):
            self.assertEqual("", self.call()["checks"]["wiley"]["chrome"]["stale"])
        self.assertEqual(1, self.call("reset")["revision"])
        self.assertEqual(1, self.call("revision")["revision"])
        self.assertEqual("network", self.call()["checks"]["wiley"]["chrome"]["stale"])
        with self.assertRaisesRegex(ValueError, "网络"):
            self.mark()
        self.assertEqual("", self.mark(revision=1)["wiley"]["chrome"]["stale"])

    def test_reject_inconsistent_confirmations(self):
        for changes in (
            {"browser": "edge"},
            {"account": "admin"},
            {"rights": "in"},
            {"url": "https://example.org/"},
            {"site": "wiley-author", "url": "https://authors.wiley.com/"},
        ):
            with self.subTest(changes), self.assertRaises(ValueError):
                self.mark(**changes)
        self.assertEqual({}, self.call()["checks"])

    def test_custom_site_edit_deletion_and_duplicate(self):
        url = "https://journal.example.org/submit/"
        first = self.call("site", name="新期刊", url=url)["sites"][-1]
        key = first["id"]
        self.mark(site=key, url=url)
        with self.assertRaises(ValueError):
            self.call("site", name="重复", url=url.rstrip("/"))
        self.call("site", name="更名", url=url, site=key)
        self.assertIn(key, self.call()["checks"])
        new = "https://other.example.org/"
        self.call("site", name="更名", url=new, site=key)
        self.assertNotIn(key, self.call()["checks"])
        with self.assertRaises(ValueError):
            self.mark(site=key, url=url)
        self.mark(site=key, url=new)
        self.call("remove", site=key)
        self.assertNotIn(key, [s["id"] for s in self.call()["sites"]])
        with closing(shelf.database()) as db:
            self.assertEqual([], db.execute("SELECT site FROM access_checks").fetchall())
        with self.assertRaises(ValueError):
            self.call("remove", site="wiley")

    def test_site_validation_and_privacy(self):
        for url in (
            "https://a@example.org",
            "https://127.0.0.1/",
            "https://a.local/",
            "https://example.org:5000/",
            "file:///tmp/abc",
            "https://example.org/?ticket=test",
            "https://example.org/%0a",
            "https://example.org/#code",
            "https://example.org/a b",
        ):
            with self.subTest(url), self.assertRaises(ValueError):
                self.call("site", name="拒绝", url=url)
        path = shelf.HOME / "desk.json"
        path.write_text(
            '{"library":"https://example.org/","vpn":"http://localhost:12/", "campus":"https://example.org/?temp=test"}'
        )
        self.assertEqual({"parent": "", "library": "https://example.org/"}, access.load_settings(path))

    def test_exact_launch_arguments_for_site_doi_desk_and_bound_journal(self):
        journal = "https://journal.example.org/submit/"
        shelf.set_journal("paper", journal)
        for args, expected in [
            (dict(kind="site", site="library"), "https://library.example.edu/"),
            (dict(kind="doi", doi="https://doi.org/10.1234/TEST?source=x"), "https://doi.org/10.1234/test"),
            (dict(kind="desk"), "http://127.0.0.1:9988/#access"),
            (dict(kind="journal", journal="paper"), journal),
        ]:
            self.call("open", browser="safari", **args)
            self.assertEqual(
                ["/usr/bin/open", "-b", "com.apple.Safari", expected], self.run_command.call_args.args[0]
            )
        self.call("open", browser="default", kind="site", site="wiley")
        self.assertEqual(
            ["/usr/bin/open", "https://onlinelibrary.wiley.com/"], self.run_command.call_args.args[0]
        )

    def test_no_launch_for_unknown_browser_or_missing_target(self):
        for args in (
            dict(browser="--bad", kind="site", site="nature"),
            dict(kind="url", url="https://example.org/"),
            dict(kind="journal", journal="missing"),
            dict(kind="doi", doi="plain title"),
            dict(kind="site", site="unknown"),
        ):
            with self.subTest(args), self.assertRaises((KeyError, ValueError)):
                self.call("open", **({"browser": "chrome"} | args))
        self.assertFalse(any(c.args[0][0] == "/usr/bin/open" for c in self.run_command.call_args_list))

    def test_failed_launch_does_not_confirm(self):
        with patch.object(subprocess, "run", side_effect=OSError):
            with self.assertRaisesRegex(ValueError, "系统未能打开"):
                self.call("open", browser="default", kind="site", site="nature")
        self.assertEqual({}, self.call()["checks"])

    def test_open_access_tab_uses_actual_bound_port(self):
        with (
            patch.object(desk, "ThreadingHTTPServer") as server,
            patch.object(desk.webbrowser, "open") as launch,
            patch.object(sys, "stdout", io.StringIO()),
        ):
            server.return_value.server_port = 9876
            desk.run(port=0, idle=0, access_page=True)
            launch.assert_called_once_with("http://127.0.0.1:9876/#access")

    def test_codex_list_does_not_export_user_confirmations(self):
        self.mark()
        stream = io.StringIO()
        with patch.object(sys, "argv", ["access.py", "--list"]), patch.object(sys, "stdout", stream):
            access.main()
        self.assertEqual({"browsers", "sites", "warning"}, set(json.loads(stream.getvalue())))


if __name__ == "__main__":
    unittest.main()
