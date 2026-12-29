"""Exercise the one-shot protocol and local desk against disposable state. No real browser profile."""

from contextlib import closing, redirect_stdout
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/qian-literature/scripts"))
import access
import connector
import native
import shelf
import signals

PAPER = "10.1016/j.example.2025.123"
ASK = dict(op="config", v=1)


def frame(data):
    raw = json.dumps(data).encode()
    return struct.pack("=I", len(raw)) + raw


def decode(raw):
    assert len(raw) >= 4 and struct.unpack("=I", raw[:4])[0] == len(raw) - 4
    return json.loads(raw[4:])


class SignalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        data_dir = self.home / ".local/share"
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.home), "USERPROFILE": str(self.home),
                                                  "LOCALAPPDATA": str(data_dir)}))
        self.enterContext(patch.object(shelf, "HOME", data_dir / shelf.HOME.name))
        shelf.HOME.mkdir(parents=True)
        (shelf.HOME / "desk.json").write_text(
            json.dumps(
                {
                    "institution_aliases": [
                        "Example University",
                        "示例大学",
                        "",
                        "other@example.org",
                        "a?b=3",
                        None,
                    ],
                    "example": "private topic",
                    "campus": "https://university.example.org/",
                }
            )
        )
        self.start = native.dispatch(ASK)
        self.data = dict(
            op="observe",
            v=1,
            document=self.start["document"],
            revision=0,
            page="normal",
            account="in",
            institution="target",
            doi=PAPER,
            article="body",
            oa=False,
        )

    def see(self, **changes):
        return native.dispatch(self.data | changes)

    def read(self, doi=None):
        return access.handle(dict(op="status", doi=doi), {})

    def test_config_contains_only_required_approved_fields(self):
        self.assertEqual({"ok", "revision", "document", "aliases"}, set(self.start))
        self.assertEqual(["Example University", "示例大学"], self.start["aliases"])
        (shelf.HOME / "desk.json").write_text("[]")
        self.assertEqual([], native.dispatch(ASK)["aliases"])
        self.assertNotIn("seen", self.read())

    def test_doi_isolated_and_one_article_only(self):
        self.assertTrue(self.see()["ok"])
        self.assertNotIn("article", self.read())
        self.assertNotIn("article", self.read("10.9999/unrelated"))
        current = self.read("https://doi.org/" + PAPER.upper())
        self.assertEqual("body", current["article"]["value"])
        self.assertFalse(current["article"]["open_access"])
        self.see(doi="", article="unknown", account="login", institution="target")
        self.assertEqual("login", self.read()["account"]["value"])
        self.assertEqual("target", self.read()["institution"]["value"])
        self.assertEqual("body", self.read(PAPER)["article"]["value"])
        self.see(doi=PAPER + "b", article="link", oa=True, institution="prompt")
        self.assertNotIn("article", self.read(PAPER))
        self.assertTrue(self.read(PAPER + "b")["article"]["open_access"])
        self.assertEqual("prompt", self.read()["institution"]["value"])
        self.see(doi=PAPER + "c", article="unknown")
        self.assertNotIn("article", self.read(PAPER + "b"))
        with closing(shelf.database()) as db:
            self.assertEqual(4, db.execute("SELECT count(*) FROM sd_signals").fetchone()[0])
            self.assertEqual(0, db.execute("SELECT count(*) FROM access_checks").fetchone()[0])

    def test_verification_and_incomplete_page_keep_qualified_previous_evidence(self):
        self.see()
        first = self.read(PAPER)
        self.see(account="unknown", institution="unknown", article="unknown")
        self.assertEqual("uncertain", self.read(PAPER)["article"]["stale"])
        self.see(page="verification", doi="", article="unknown", account="unknown", institution="unknown")
        snap = self.read()
        for key in ("institution", "account"):
            self.assertEqual("uncertain", snap[key]["stale"])
            self.assertEqual(first[key]["checked"], snap[key]["checked"])
            self.assertEqual(first[key]["value"], snap[key]["value"])
        self.assertEqual("verification", snap["page"]["value"])
        self.assertEqual("uncertain", self.read(PAPER)["article"]["stale"])
        self.see(institution="other", article="restricted")
        self.assertEqual("", self.read()["institution"]["stale"])
        self.assertEqual("other", self.read()["institution"]["value"])

    def test_institutional_access_transition_on_same_doi(self):
        self.see(institution="target_prompt", article="restricted")
        self.see(document=native.dispatch(ASK)["document"], institution="target", article="full")
        snap = self.read(PAPER)
        self.assertEqual(
            ["in", "target", "full"], [snap[k]["value"] for k in ("account", "institution", "article")]
        )
        self.assertNotIn("article", self.read("10.1016/example"))
        with self.assertRaises(ValueError):
            self.see(article="full", oa=True)

    def test_target_login_prompt_does_not_grant_access(self):
        self.see(institution="target_prompt", article="restricted")
        result = self.read(PAPER)
        self.assertEqual("target_prompt", result["institution"]["value"])
        self.assertEqual("in", result["account"]["value"])
        self.assertEqual("restricted", result["article"]["value"])

    def test_network_event_deduplicated_and_old_page_rejected(self):
        self.see()
        event = dict(op="network", v=1, revision=0)
        self.assertTrue(native.dispatch(event)["ok"])
        self.assertEqual("network", native.dispatch(event)["reason"])
        self.assertEqual("network", self.see(account="login")["reason"])
        current = self.read(PAPER)
        self.assertEqual(1, current["revision"])
        self.assertEqual("in", current["account"]["value"])
        self.assertEqual("", current["account"]["stale"])
        for key in ("institution", "article"):
            self.assertEqual("network", current[key]["stale"])
        self.see(
            revision=1, document=native.dispatch(ASK)["document"], institution="prompt", article="restricted"
        )
        self.assertEqual("", self.read()["institution"]["stale"])
        self.assertEqual("restricted", self.read(PAPER)["article"]["value"])
        self.assertEqual(2, access.handle(dict(op="reset"), {})["revision"])

    def test_stamps_are_unique_with_a_frozen_or_rewound_clock(self):
        first = self.start["document"]
        with patch.object(signals.time, "time_ns", return_value=first * 1000) as clock:
            second = native.dispatch(ASK)["document"]
            self.assertGreater(second, first)
            self.assertTrue(self.see(document=second, account="login")["ok"])
            self.assertEqual("older", self.see()["reason"])
            clock.return_value -= 20_000_000
            with closing(shelf.database()) as db, db:
                signals.clear(db)
            self.assertEqual("older", self.see(document=second)["reason"])
            current = native.dispatch(ASK)["document"]
            self.assertGreater(current, second)
            self.assertTrue(self.see(document=current)["ok"])
            with self.assertRaises(ValueError):
                self.see(document=current + 1)

    def test_out_of_order_and_clearing(self):
        newer = native.dispatch(ASK)["document"]
        self.see(document=newer, account="login")
        self.assertEqual("older", self.see()["reason"])
        self.assertEqual("login", self.read()["account"]["value"])
        with patch.object(access, "discover", return_value=({"chrome"}, "")):
            access.handle(
                dict(
                    op="confirm",
                    site="sciencedirect",
                    browser="chrome",
                    revision=0,
                    account="in",
                    rights="",
                    url="https://www.sciencedirect.com/",
                ),
                {},
            )
            reply = access.handle(dict(op="clear-signal"), {})
            self.assertIn("sciencedirect", reply["checks"])
        self.assertNotIn("seen", self.read(PAPER))
        self.assertEqual("older", self.see(document=newer)["reason"])

    def test_disabled_chrome_does_not_send_or_expose_previous_results(self):
        self.see()
        with patch.object(access, "discover", return_value=({"chrome"}, "")):
            access.handle(dict(op="enable", browser="chrome", enabled=False), {})
            self.assertEqual("disabled", native.dispatch(ASK)["reason"])
            self.assertEqual("disabled", self.see(account="login")["reason"])
            self.assertNotIn("seen", self.read())
            self.assertFalse(self.read()["enabled"])
            access.handle(dict(op="enable", browser="chrome", enabled=True), {})
        self.assertEqual("in", self.read()["account"]["value"])

    def test_reject_unknown_fields_stale_inputs_and_unexpected_scope(self):
        for diff in [
            {"url": "https://example.org/"},
            {"title": "text"},
            {"other": True},
            {"account": "name"},
            {"institution": "Example University"},
            {"doi": PAPER + "?user=1"},
            {"doi": "10.9999/fake"},
            {"doi": ""},
            {"doi": None},
            {"article": "subscribed"},
            {"document": True},
            {"oa": 1},
            {"page": "verification"},
            {"v": True},
            {"v": 2},
            {"op": "launch"},
            {"site": "other"},
            {"browser": "edge"},
        ]:
            with self.subTest(diff), self.assertRaises(ValueError):
                self.see(**diff)
        self.assertNotIn("seen", self.read())
        with self.assertRaises(ValueError):
            native.dispatch(ASK | {"path": "anything"})
        self.assertEqual("network", self.see(revision=False)["reason"])

    def test_one_shot_binary_protocol_and_origin(self):
        for bad in (b"", b"abc", struct.pack("=I", 2500), struct.pack("=I", 6) + b"{}", frame({}), frame([])):
            with self.subTest(bad):
                out = io.BytesIO()
                self.assertEqual(0, native.serve(signals.ORIGIN, io.BytesIO(bad), out))
                self.assertEqual("invalid", decode(out.getvalue())["reason"])
        for untrusted in ("", "https://www.sciencedirect.com/", signals.ORIGIN + "extra"):
            out = io.BytesIO()
            self.assertEqual(1, native.serve(untrusted, io.BytesIO(frame(self.data)), out))
            self.assertFalse(out.getvalue())
        self.assertNotIn("seen", self.read())
        out = io.BytesIO()
        native.serve(signals.ORIGIN, io.BytesIO(frame(self.data) + frame(ASK)), out)
        self.assertEqual({"ok": True}, decode(out.getvalue()))

    def test_cli_status_does_not_open_browser(self):
        self.see()
        with (
            patch.object(sys, "argv", ["access.py", "--status", "--doi", PAPER]),
            patch.object(access, "discover", side_effect=AssertionError),
            patch.object(access, "launch", side_effect=AssertionError),
            redirect_stdout(io.StringIO()) as stream,
        ):
            access.main()
        self.assertEqual("body", json.loads(stream.getvalue())["article"]["value"])

    def test_register_run_and_remove_in_disposable_home(self):
        windows = os.name == "nt"
        # This test also runs on a new user's computer. Do not touch the real registry.
        if windows:
            import win_support

            self.enterContext(patch.object(win_support, "registration",
                                          side_effect=lambda host, path, op: op != "remove" and path.is_file()))
        with patch.object(sys, "platform", "win32" if windows else "darwin"):
            self.assertFalse(connector.configure("status")["registered"])
            self.assertTrue(connector.configure("install")["current"])
            self.assertTrue(connector.configure("install")["registered"])
            folder = shelf.HOME / "connector"
            registration = (
                self.home
                / "Library/Application Support/Google/Chrome/NativeMessagingHosts"
                / (signals.HOST + ".json")
            )
            if windows:
                registration = folder / (signals.HOST + ".json")
            spec = json.loads(registration.read_text(encoding="utf-8"))
            self.assertEqual([signals.ORIGIN], spec["allowed_origins"])
            if windows:
                self.assertEqual(connector.ROOT / "extension/native-host.cmd", Path(spec["path"]))
            else:
                self.assertEqual(0o700, (folder / "native-host").stat().st_mode & 0o777)

            def invoke(data):
                proc = subprocess.run(
                    ([os.environ["COMSPEC"], "/d", "/c"] if windows else []) + [spec["path"], signals.ORIGIN],
                    input=frame(data),
                    capture_output=True,
                    timeout=8,
                    check=True,
                )
                self.assertFalse(proc.stderr)
                return decode(proc.stdout)

            self.assertEqual(self.start["aliases"], invoke(ASK)["aliases"])
            self.assertTrue(invoke(self.data)["ok"])
            self.assertEqual("in", self.read()["account"]["value"])
            original = registration.read_text(encoding="utf-8")
            registration.write_text("{}")
            with self.assertRaises(ValueError):
                connector.configure("install")
            self.assertEqual("{}", registration.read_text())
            registration.write_text(original, encoding="utf-8")
            self.assertFalse(connector.configure("remove")["registered"])
            self.assertFalse(registration.exists())
            self.assertFalse((folder / "native-host").exists())
            self.assertEqual("in", self.read()["account"]["value"])


if __name__ == "__main__":
    unittest.main()
