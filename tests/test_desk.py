"""Exercise the desk with synthetic records, never the actual library or the network."""

import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/qian-literature/scripts"))
import catalog
import desk
import provider
import search
import shelf

DOI = "10.1234/test"
RIS = "TY  - JOUR\nTI  - 碳排放与贸易\nDO  - 10.1234/TEST\nAU  - Lin West\nPY  - 2021\nER  - \n"
BIB = "@article{paper, title={碳排放与贸易}, author={Lin West and Yu Wu}, year={2020}, doi={10.1234/test}}"


def batch(value=DOI):
    return dict(
        items=[
            dict(
                doi=value,
                title="碳排放与贸易",
                authors=["Lin West"],
                year="2020",
                record_id="SAMPLE01",
                attachment="SAMPLE02",
            )
        ],
        status="ok",
    )


class DeskTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(shelf, "HOME", Path(folder.name)))

    def test_embed_is_opt_in_and_loopback_only(self):
        path = shelf.HOME / "desk.json"
        self.assertEqual("", desk.load_settings(path)["parent"])
        for invalid in ("{}", '{"embed_port":"https://example.org"}', '{"embed_port":70000}', "[]"):
            path.write_text(invalid)
            self.assertEqual("", desk.load_settings(path)["parent"])
        path.write_text('{"embed_port":8901,"example":"sample","unused":"other"}')
        self.assertEqual({"parent": "http://127.0.0.1:8901", "example": "sample"}, desk.load_settings(path))

    def test_standalone_does_not_require_board_or_library(self):
        with (
            patch.object(desk, "BOARD", shelf.HOME / "missing"),
            patch.object(desk, "BACKUP", shelf.HOME / "missing"),
        ):
            about = desk.dispatch("about", {})
            self.assertFalse(about["board"])
            self.assertIsNone(about["snapshot"])

    def test_snapshot_only(self):
        with (
            patch.object(search, "search_snapshot", return_value=batch()),
            patch.object(search, "public_search") as web,
        ):
            r = desk.dispatch("search", {"q": "排放", "sources": ["snapshot"]})
            self.assertEqual("SAMPLE02", r["results"][0]["sources"][0]["attachment"])
            web.assert_not_called()

    def test_doi_rejects_topics_and_unrelated_results(self):
        with patch.object(
            search,
            "public_search",
            side_effect=lambda op, *a: batch("10.1234/wrong" if op == "europepmc" else DOI),
        ) as web:
            r = search.query_all("https://doi.org/10.1234/TEST", search.SOURCES)
            self.assertEqual(1, r["total"])
            self.assertEqual(
                {"lookup", "openalex_doi", "europepmc"}, {call.args[0] for call in web.call_args_list}
            )
            self.assertEqual("no_usable_records", r["sources"]["europepmc"]["status"])
            self.assertEqual('DOI:"10.1234/test"', r["sources"]["europepmc"]["query"])

    def test_relation_requires_network_permission(self):
        with (
            patch.object(sys, "argv", ["search.py", DOI, "--local-only", "--relation", "citations"]),
            patch.object(sys, "stderr", io.StringIO()),
            patch.object(search, "public_search") as web,
        ):
            with self.assertRaises(SystemExit):
                search.main()
            web.assert_not_called()

    def test_topics(self):
        records = [("A", "Digital education and sleep quality", "", ""), ("B", "Water footprint", "", "")]
        self.assertEqual(["A"], catalog.rank(records, "教育和睡眠", 1)[0])
        self.assertEqual([], catalog.rank(records, "不存在的词", 2)[0])

    def test_independent_concepts(self):
        groups = catalog.concepts("城市公共交通碳排放")
        self.assertEqual({"城市", "公共交通", "碳排放"}, {x[0] for x in groups})
        rows = [
            ("A", "Transport in cities", "", ""),
            ("B", "Air quality and public transport in cities", "", ""),
        ]
        self.assertEqual("B", catalog.rank(rows, "城市公共交通空气质量", 2)[0][0])

    def test_reconcile_imports(self):
        report = search.combine("贸易", dict(snapshot=batch()), keep_batches=True)
        first = shelf.parse_file(BIB, "bib", "scholar", report["batches"])
        self.assertEqual("贸易", first["sources"]["snapshot"]["query"])
        r = desk.dispatch("import", dict(content=RIS, format="ris", source="cnki", batches=first["batches"]))
        self.assertEqual(1, r["total"])
        work = r["results"][0]
        self.assertEqual(["snapshot", "scholar", "cnki"], [x["source"] for x in work["sources"]])
        self.assertEqual("SAMPLE02", work["sources"][0]["attachment"])
        self.assertIn("check_dates", work["flags"])
        self.assertEqual([], shelf.shelf())

    def test_repeat_source_and_distinct_edition(self):
        a = shelf.parse_file(RIS, "ris", "wanfang")
        b = shelf.parse_file(RIS.replace("TEST", "edition"), "ris", "wanfang", a["batches"])
        self.assertEqual(2, b["sources"]["wanfang"]["count"])
        self.assertEqual([1, 2], [w["sources"][0]["rank"] for w in b["results"]])
        self.assertTrue(all("check_versions" in w["flags"] for w in b["results"]))

    def test_saved_work_roundtrip(self):
        w = shelf.parse_file(BIB, "bib", "import")["results"][0]
        note = "reading note <text>"
        shelf.shelf("save", work=w, note=note)
        shelf.shelf("save", work=w, note=note, status="reading")
        saved = shelf.shelf()
        self.assertEqual(1, len(saved))
        self.assertEqual(("reading", note), (saved[0]["status"], saved[0]["note"]))
        ris = shelf.export_ris()
        self.assertNotIn(note, ris)
        rr = shelf.parse_file(ris, "ris", "import")["results"][0]
        self.assertEqual((w["doi"], w["authors"]), (rr["doi"], rr["authors"]))
        self.assertEqual([], shelf.shelf("remove", saved[0]["id"]))

    def test_bad_input(self):
        for operation, data in [
            ("search", dict(q="topic", sources=["unknown"])),
            ("citations", dict(q="a topic")),
            ("search", dict(q="topic", sources=["snapshot"], limit=200)),
            ("import", dict(content=RIS, source="snapshot", format="ris")),
            ("import", dict(content=RIS * 201, source="cnki", format="ris")),
            ("shelf", dict(op="save", work={"title": "A"}, status="unknown")),
        ]:
            with self.subTest(operation), self.assertRaises(ValueError):
                desk.dispatch(operation, data)

    def test_submission_boundaries(self):
        a = dict(id="s", title="Example", bucket="Working Paper", status="Pending Submit")
        data = dict(
            articles=[
                a,
                dict(a, id="d", archived=True),
                dict(a, id="u", status="Under Review"),
                dict(a, id="p", bucket="Published"),
            ],
            pendingSubmitDates={"s": "2026-01-02", "u": "old"},
        )
        rows = shelf.submission_rows(data, "http://127.0.0.1:18080")["items"]
        self.assertEqual([("s", "2026-01-02"), ("u", "")], [(r["id"], r["day"]) for r in rows])
        self.assertIn("Under%20Review", rows[1]["link"])

    def test_local_journal_link(self):
        data = dict(id="paper1", url="https://journal.example.org/submit/")
        desk.dispatch("journal", data)
        db = shelf.database()
        self.addCleanup(db.close)
        self.assertEqual([("paper1", data["url"])], db.execute("SELECT * FROM journals").fetchall())
        self.assertEqual([], shelf.shelf())
        desk.dispatch("journal", dict(data, url=""))
        self.assertEqual([], db.execute("SELECT * FROM journals").fetchall())

    def test_reject_private_or_unsafe_entry_urls(self):
        for link in (
            "https://example.org/?key=test",
            "https://example.org/#step",
            "https://a@example.org/",
            "http://example.org/",
            "file:///example",
        ):
            with self.assertRaises(ValueError):
                shelf.set_journal("paper1", link)

    def test_off_origin_request_cannot_write(self):
        handler = Mock()
        handler.allowed.return_value = True
        handler.headers = {"Host": "127.0.0.1:18081", "Origin": "https://example.org"}
        desk.Handler.do_POST(handler)
        self.assertEqual(403, handler.send.call_args.args[0])
        handler.rfile.read.assert_not_called()


class RelationsTests(unittest.TestCase):
    def test_both_directions(self):
        paper = dict(title="Example", paper_id="W123", authors="A West; B West")
        for action in ("references", "citations"):
            with patch.object(provider, "OpenAlexSearcher") as cls:
                adapter = cls.return_value
                target = getattr(adapter, "get_" + action)
                target.return_value = dict(papers=[paper], total_available=20)
                x = provider.graph(action, DOI, 1)
                target.assert_called_once()
                self.assertEqual((20, 1, ""), (x["available"], len(x["items"]), x["items"][0]["doi"]))

    def test_europepmc_secondary_source(self):
        seed = Mock()
        seed.json.return_value = dict(resultList=dict(result=[dict(source="MED", doi=DOI, id="123")]))
        page = Mock()
        page.json.return_value = dict(
            hitCount=6, citationList=dict(citation=[dict(source="MED", id="987", title="Work")])
        )
        with (
            patch.object(provider, "OpenAlexSearcher") as cls,
            patch.object(provider.requests, "get", side_effect=[seed, page]) as get,
        ):
            cls.return_value.get_citations.return_value = {"papers": []}
            x = provider.graph("citations", DOI, 1)
            self.assertEqual("Europe PMC", x["database"])
            self.assertTrue(get.call_args.args[0].endswith("MED/123/citations"))
            self.assertEqual((6, 1), (x["available"], len(x["items"])))
            self.assertIn("OpenAlex", x["previous"])


if __name__ == "__main__":
    unittest.main()
