"""Synthetic records only. No network, library, or credential setup required."""
import io
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/qian-literature/scripts"))
import merge
import provider
import search


def record(doi="10.1234/test", title="Trade & CO₂", **changes):
    r = dict(title=title, authors=["Lin West"], year="2020", doi=doi)
    return dict(r, **changes)


def combine(*batches, names=()):
    return merge.reconcile({k: {"items": rows} for k, rows in zip(
        ("zotero", "openalex", "crossref"), batches)}, names)


class IdentityTests(unittest.TestCase):
    def test_doi_and_date_conflict(self):
        rows = combine([record("https://doi.org/10.1234/TEST")],
                       [record("doi:10.1234/test", "Trade &amp; CO<sub>2</sub>", year="2019")])
        self.assertEqual(1, len(rows))
        self.assertEqual(["check_dates"], rows[0]["flags"])
        self.assertEqual(["2019", "2020"], rows[0]["years"])
        self.assertEqual(["zotero", "openalex"], [r["source"] for r in rows[0]["sources"]])

    def test_separate_versions_never_bridged(self):
        rows = combine([record("")], [record("10.2139/ssrn.12345")], [record()])
        self.assertEqual(3, len(rows))
        self.assertTrue(all("check_versions" in r["flags"] for r in rows))
        self.assertIn("check_preprint", rows[1]["flags"])

    def test_missing_doi(self):
        rows = combine([record("", "Trade & CO2")], [record()])
        self.assertEqual(1, len(rows))
        self.assertEqual(["check_metadata_match"], rows[0]["flags"])
        self.assertEqual(2, len(combine([record("", year="")], [record()])))
        self.assertEqual(2, len(combine([record("", authors=["Other"])], [record()])))

    def test_same_doi_different_titles(self):
        rows = combine([record()], [record(title="Other")])
        self.assertIn("check_title_conflict", rows[0]["flags"])
        self.assertEqual("Other", rows[0]["sources"][1]["title"])

    def test_rank_and_author(self):
        rows = combine([], [record(), record("10.1234/b", "B")],
                       [record("10.1234/c", "C", rank=3)], names=["West, Lin"])
        self.assertEqual(["10.1234/test", "10.1234/c", "10.1234/b"], [r["doi"] for r in rows])
        self.assertEqual(3, rows[1]["sources"][0]["rank"])
        self.assertIn("author_name_match", rows[0]["flags"])

    def test_library_live_only(self):
        batch = merge.library({"status":"ok", "items":[{"itemKey":"SAMPLE01"},
            {"key":"SAMPLE02", "rank":2, "title":"研究", "date":"11/2024", "DOI":"10.1234/abc"},
            {"key":"SAMPLE02", "title":"研究"}, {"key":"SAMPLE03", "title":"PDF","itemType":"attachment"}]})
        self.assertEqual("partial", batch["status"])
        self.assertEqual(["2024"], [i["year"] for i in batch["items"]])
        self.assertEqual(2, batch["items"][0]["rank"])

    def test_local_only_never_starts_worker(self):
        with patch.object(sys, "argv", ["search.py","中文","--local-only"]), \
             patch.object(sys, "stdin", io.StringIO('{"status":"empty","items":[]}')), \
             patch.object(sys, "stdout", new_callable=io.StringIO) as out, \
             patch.object(search,"public_search") as public:
            self.assertEqual(0, search.main())
            public.assert_not_called()
            self.assertEqual(["zotero"], list(json.loads(out.getvalue())["sources"]))


class ProviderTests(unittest.TestCase):
    def test_query_is_specific_to_source(self):
        argv = ["search.py", "urban green space", "--sources", "crossref", "europepmc",
                "--europepmc-query", "TITLE:green AND TITLE:space"]
        with patch.object(sys, "argv", argv), patch.object(sys, "stdout", new_callable=io.StringIO) as out, \
             patch.object(search, "public_search", return_value=dict(status="empty", items=[])) as public:
            self.assertEqual(0, search.main())
            expected = {"crossref":"urban green space", "europepmc":"TITLE:green AND TITLE:space"}
            self.assertEqual(expected, {c.args[0]:c.args[1] for c in public.call_args_list})
            self.assertEqual(expected, {k:v["query"] for k,v in json.loads(out.getvalue())["sources"].items()})

    def test_field_query_respects_source_restrictions(self):
        argv = ["search.py", "sleep", "--sources", "crossref", "--europepmc-query", "TITLE:sleep"]
        with patch.object(sys, "argv", argv), patch.object(sys, "stderr", io.StringIO()), \
             patch.object(search, "public_search") as public, self.assertRaises(SystemExit):
            try:
                search.main()
            finally:
                public.assert_not_called()

    def test_no_doi_mined_from_abstract_or_placeholder_year(self):
        p = SimpleNamespace(title="Study", published_date="1970-01-01", authors=[],
                            paper_id="X", url="", extra={}, doi="10.1234/unrelated")
        self.assertEqual("", provider.bib("openalex", p, {})["doi"])
        self.assertEqual("", provider.bib("crossref", p, {})["year"])

    def test_limit_vs_empty_vs_unusable(self):
        s = provider.SearchSession("crossref")
        s.http = [429, 429]
        self.assertEqual("rate_limited", s.status(0))
        s.http = [429, 200]
        s.rows = []
        self.assertEqual("empty", s.status(0))
        s.rows = [{}]
        self.assertEqual("no_usable_records", s.status(0))
        self.assertEqual("ok", s.status(1))

    def test_authorization_and_bad_response(self):
        with provider.SearchSession("openalex") as session:
            session.http = [401]
            self.assertEqual("access_denied", session.status(0))
            session.http = [200]
            self.assertNotEqual("empty", session.status(0))

    def test_timeout_and_worker_input(self):
        with patch.dict(search.os.environ, {"PRIVATE_EXAMPLE":"test"}), \
             patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("", 1)) as worker:
            result = search.public_search("openalex", "topic", 3, 1)
            self.assertEqual("timeout", result["status"])
            self.assertEqual({"source":"openalex","query":"topic","limit":3},
                             json.loads(worker.call_args.kwargs["input"]))
            self.assertNotIn("PRIVATE_EXAMPLE",worker.call_args.kwargs["env"])

    def test_single_failure_keeps_results(self):
        with patch.object(sys, "argv", ["search.py","example"]), \
             patch.object(sys, "stdout", new_callable=io.StringIO) as out, \
             patch.object(search,"public_search",side_effect=lambda source,*_:
                dict(status="rate_limited", items=[]) if source=="openalex"
                else dict(status="ok", items=[record()])):
            self.assertEqual(0, search.main())
            data = json.loads(out.getvalue())
            self.assertEqual(1, data["total"])
            self.assertEqual("rate_limited", data["sources"]["openalex"]["status"])


if __name__ == "__main__":
    unittest.main()
