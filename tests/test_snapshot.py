"""A small, disposable personal library with a group and a deleted article."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/qian-literature/scripts"))
import catalog
import desk
import edition
import shelf


def fixture(folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "zotero.sqlite.bak"
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE libraries(libraryID, type);
            CREATE TABLE items(itemID, libraryID, itemTypeID, key);
            CREATE TABLE itemTypes(itemTypeID, typeName);
            CREATE TABLE fields(fieldID, fieldName);
            CREATE TABLE itemData(itemID, fieldID, valueID);
            CREATE TABLE itemDataValues(valueID, value);
            CREATE TABLE creators(creatorID, fieldMode, firstName, lastName);
            CREATE TABLE creatorTypes(creatorTypeID, creatorType);
            CREATE TABLE itemCreators(itemID, creatorID, creatorTypeID, orderIndex);
            CREATE TABLE deletedItems(itemID);
            CREATE TABLE itemAttachments(itemID, parentItemID, contentType, path);
            INSERT INTO libraries VALUES (1, 'user'), (2, 'group');
            INSERT INTO itemTypes VALUES (1, 'journalArticle'), (2, 'attachment'), (3, 'note');
            INSERT INTO items VALUES (1,1,1,'SAMPLE01'), (2,1,2,'SAMPLE02'),
                (3,2,1,'SAMPLE03'), (4,1,1,'SAMPLE04'), (5,1,3,'SAMPLE05');
            INSERT INTO deletedItems VALUES (4);
            INSERT INTO fields VALUES (1,'title'), (2,'DOI'), (3,'date'), (4,'publicationTitle'),
                (5,'abstractNote');
            INSERT INTO itemDataValues VALUES (1,'Urban green space and health'),
                (2,'https://doi.org/10.1234/DEMO'), (3,'2024'), (4,'Example Journal'),
                (5,'Example abstract, stored locally.');
            INSERT INTO itemData SELECT itemID,valueID,valueID FROM items CROSS JOIN itemDataValues;
            INSERT INTO creators VALUES (1,0,'Alex','Lee'), (2,1,'','Example Team');
            INSERT INTO creatorTypes VALUES (1,'author');
            INSERT INTO itemCreators VALUES (1,2,1,1), (1,1,1,0);
            INSERT INTO itemAttachments VALUES (2,1,'application/pdf','storage:sample.pdf');
        """)
    return path


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        backup = fixture(self.home / "Zotero")
        self.enterContext(patch.object(catalog, "BACKUP", backup))
        self.enterContext(patch.object(desk, "BACKUP", backup))
        self.enterContext(patch.object(shelf, "HOME", self.home / "data"))

    def test_no_additional_skill_or_live_database(self):
        self.assertTrue(desk.dispatch("about", {})["snapshot"])
        with patch.dict("os.environ", {"HOME": str(self.home), "USERPROFILE": str(self.home)}):
            result = catalog.search_snapshot("城市绿地健康", 5)
        self.assertEqual("ok", result["status"])
        self.assertEqual(["SAMPLE01"], [r["record_id"] for r in result["items"]])
        self.assertEqual(["Alex Lee", "Example Team"], result["items"][0]["authors"])
        self.assertEqual("2024", result["items"][0]["year"])
        self.assertFalse((self.home / ".codex").exists())

    def test_doi_and_detail(self):
        result = catalog.read_candidates("doi:10.1234/demo", 3)
        self.assertEqual("doi", result["method"])
        self.assertEqual(["SAMPLE01"], [row["key"] for row in result["items"]])
        self.assertEqual("", result["items"][0]["abstract"])
        row = desk.dispatch("detail", {"key": "SAMPLE01"})
        self.assertEqual("10.1234/demo", row["DOI"])
        self.assertEqual("Example Journal", row["publicationTitle"])
        self.assertIn("Example abstract", row["abstract"])
        for k in ("SAMPLE02", "SAMPLE03", "SAMPLE04", "SAMPLE05"):
            with self.subTest(key=k), self.assertRaises(ValueError):
                desk.dispatch("detail", {"key": k})
        with closing(catalog.snapshot()) as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("DELETE FROM items")

    def test_managed_pdf(self):
        from pypdf import PdfWriter

        folder = catalog.BACKUP.parent / "storage/SAMPLE02"
        folder.mkdir(parents=True)
        pdf = PdfWriter()
        pdf.add_blank_page(width=300, height=300)
        pdf.write(folder / "sample.pdf")
        self.assertEqual("SAMPLE02", desk.dispatch("detail", {"key": "SAMPLE01"})["pdf"])
        self.assertEqual(1, desk.dispatch("page", {"key": "SAMPLE01", "page": 1})["total"])


class SubmissionsTests(unittest.TestCase):
    def test_edition_source(self):
        if edition.BOARD.name != "submissions.json":
            with tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / "location.json"
                source.write_text(
                    json.dumps({"project_root": folder, "base_url": "https://example.org/"})
                )
                with self.assertRaises(ValueError):
                    edition.board_source(source)
            return
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            path = home / "submissions.json"
            with (
                patch.object(desk, "BOARD", path),
                patch.object(shelf, "BOARD", path),
                patch.object(shelf, "HOME", home),
            ):
                self.assertFalse(desk.dispatch("about", {})["board"])
                row = dict(id="a", title="Example", status="Submit", link="https://example.org/")
                path.write_text(json.dumps([row]))
                self.assertTrue(desk.dispatch("about", {})["board"])
                result = desk.dispatch("board", {})
                self.assertEqual("", result["url"])
                self.assertEqual("", result["items"][0]["link"])
                self.assertEqual("Example", result["items"][0]["title"])
                path.write_text(json.dumps([row, row]))
                with self.assertRaises(ValueError):
                    desk.dispatch("board", {})
