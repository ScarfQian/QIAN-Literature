"""Verify an optional Skill installation entirely below disposable directories."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "示例 User"
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "HOME": str(self.home),
                    "USERPROFILE": str(self.home),
                    "CODEX_HOME": str(self.home / ".codex"),
                },
            )
        )
        self.target = install.skill_location()
        self.assertEqual(self.home / ".agents/skills/qian-literature", self.target)

    def test_idempotent_install_and_check(self):
        with self.assertRaises(ValueError):
            install.registration(self.target, check=True)
        self.assertFalse(self.target.exists())
        install.registration(self.target)
        entry = self.target / "SKILL.md"
        stamp = entry.stat().st_mtime_ns
        for check in [False, True]:
            self.assertEqual("verified", install.registration(self.target, check))
        self.assertEqual(stamp, entry.stat().st_mtime_ns)
        recorded = (self.target / install.MARKER).read_text(encoding="utf-8").strip()
        self.assertEqual(install.ROOT, Path(recorded))
        self.assertFalse((self.home / ".codex").exists())

    def test_preserve_new_or_edited_entries(self):
        install.registration(self.target)
        file = self.target / "SKILL.md"
        file.write_text("my changes", encoding="utf-8")
        with self.assertRaises(ValueError):
            install.registration(self.target)
        self.assertEqual("my changes", file.read_text(encoding="utf-8"))

    def test_no_overlap_with_legacy_install(self):
        older = self.home / ".codex/skills" / install.NAME
        older.mkdir(parents=True)
        with self.assertRaises(ValueError):
            install.skill_location()
        self.assertFalse(self.target.exists())

    def test_update_only_unmodified_entry(self):
        prior = self.home / "prior"
        for rel in install.ENTRY:
            dest = prior / "skills" / install.NAME / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("old release", encoding="utf-8")
        with patch.object(install, "ROOT", prior):
            install.registration(self.target)
        install.registration(self.target)
        self.assertEqual(
            (install.SKILL / "SKILL.md").read_bytes(), (self.target / "SKILL.md").read_bytes()
        )
        self.assertTrue(prior.is_dir())
