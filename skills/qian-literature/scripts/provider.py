"""One isolated, read-only paper-search-mcp search. Input and output are JSON."""

import json
import logging
import re
import sys
from urllib.parse import quote

import requests
from paper_search_mcp.academic_platforms.crossref import CrossRefSearcher
from paper_search_mcp.academic_platforms.europepmc import EuropePMCSearcher
from paper_search_mcp.academic_platforms.openalex import OpenAlexSearcher

ADAPTERS = {"openalex": OpenAlexSearcher, "crossref": CrossRefSearcher, "europepmc": EuropePMCSearcher}


def metadata(source, data):
    if source == "openalex":
        return data["results"]
    if source == "crossref":
        return data["message"]["items"]
    return data["resultList"]["result"]


def identifier(source, item):
    if source == "crossref":
        return item.get("DOI")
    value = item.get("id", "")
    if source == "openalex":
        return value.rsplit("/", 1)[-1]
    if item.get("source") == "MED":
        return "PMID:" + value
    if item.get("source") == "PMC" and not value.startswith("PMC"):
        return "PMC" + value
    return value


class SearchSession(requests.Session):
    """Some upstream adapters log errors but return []; keep HTTP evidence."""

    def __init__(self, source):
        super().__init__()
        self.source = source
        self.headers.update(
            {"User-Agent": "qian-literature/0.7.1 (paper-search-mcp)", "Accept": "application/json"}
        )
        self.http = []
        self.rows = None
        self.failure = None

    def get(self, url, **kw):
        # Omit the upstream sample contact. Do not claim a user's identity.
        if self.source == "crossref":
            kw["params"].pop("mailto", None)
        try:
            response = super().get(url, **kw)
            self.http.append(response.status_code)
            if response.status_code == 200:
                rows = metadata(self.source, response.json())
                if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
                    raise ValueError("unexpected results")
                self.rows = rows
            return response
        except requests.Timeout:
            self.failure = "timeout"
            raise
        except (ValueError, KeyError, TypeError):
            self.failure = "bad_response"
            raise
        except requests.RequestException:
            self.failure = "network_error"
            raise

    def status(self, count):
        if self.failure:
            return self.failure
        code = self.http[-1] if self.http else None
        if code == 429:
            return "rate_limited"
        if code in (401, 403):
            return "access_denied"
        if code != 200 or self.rows is None:
            return "error"
        if not self.rows:
            return "empty"
        if count == 0:
            return "no_usable_records"
        return "ok" if count == len(self.rows) else "partial"


def bib(source, paper, original):
    # Some adapters infer DOI from the abstract (possibly a cited paper),
    # and Crossref may synthesize 1970. Only trust deposited metadata.
    doi = original.get("DOI") or original.get("doi") or original.get("doiId") or ""
    date = str(paper.published_date or "")[:4]
    if source == "crossref":
        dates = [
            original.get(k) or {} for k in ("published", "issued", "published-print", "published-online")
        ]
        date = next(
            (str(d["date-parts"][0][0]) for d in dates if d.get("date-parts") and d["date-parts"][0]), ""
        )
    journal = paper.extra.get("container_title") or paper.extra.get("journal")
    if source == "openalex":
        journal = ((original.get("primary_location") or {}).get("source") or {}).get("display_name")
    elif source == "europepmc":
        journal = journal or ((original.get("journalInfo") or {}).get("journal") or {}).get("title")
    return dict(
        title=paper.title,
        doi=doi,
        year=date,
        authors=paper.authors,
        journal=journal or "",
        record_id=paper.paper_id,
        kind=original.get("type") or original.get("pubType") or "",
        open_access=paper.extra.get("is_oa", paper.extra.get("is_open_access")),
        oa_url=(original.get("open_access") or {}).get("oa_url") or "",
        url=paper.url if doi or source == "openalex" else "",
    )


def graph(action, value, limit):
    from paper_search_mcp.academic_platforms.openalex_relations import OpenAlexRelationError

    if not re.fullmatch(r'10\.\d{4,9}/[^\s"<>]+', value):
        raise ValueError("invalid DOI")
    if action in ("lookup", "openalex_doi"):
        crossref = action == "lookup"
        root = (
            "https://api.crossref.org/works/"
            if crossref
            else "https://api.openalex.org/works/https://doi.org/"
        )
        r = requests.get(root + quote(value, safe="/"), timeout=9)
        if r.status_code != 200:
            status = {404: "not_found", 401: "access_denied", 403: "access_denied", 429: "rate_limited"}
            return dict(status=status.get(r.status_code, "error"), http=[r.status_code], items=[])
        row = r.json()["message"] if crossref else r.json()
        adapter = CrossRefSearcher() if crossref else OpenAlexSearcher(email="", api_key="")
        try:
            p = adapter._parse_crossref_item(row) if crossref else adapter._parse_work(row)
        finally:
            adapter.session.close()
        if not p or not p.title:
            return dict(status="no_usable_records", items=[])
        name = "Crossref" if crossref else "OpenAlex"
        return dict(status="ok", database=name, items=[bib(name.lower(), p, row)])
    outgoing = action == "references"
    api = OpenAlexSearcher(email="", api_key="")
    raw = {}

    def keep(response, **kw):
        if response.status_code == 200:
            for row in response.json().get("results", []):
                raw[identifier("openalex", row)] = row

    api.session.hooks["response"].append(keep)
    previous = ""
    try:
        task = api.get_references if outgoing else api.get_citations
        answer = task(value, max_results=limit, max_pages=1, timeout_seconds=8)
        items = []
        for i, p in enumerate(answer["papers"], 1):
            row = raw.get(p["paper_id"], {})
            # Exclude identifiers inferred from a DOI mentioned in the abstract.
            items.append(
                dict(
                    title=p["title"],
                    doi=row.get("doi") or "",
                    year=str(row.get("publication_year") or ""),
                    authors=p["authors"].split("; ") if p["authors"] else [],
                    record_id=p["paper_id"],
                    url="https://openalex.org/" + p["paper_id"],
                    rank=i,
                    journal=((row.get("primary_location") or {}).get("source") or {}).get("display_name"),
                )
            )
        if items:
            return dict(status="ok", database="OpenAlex", items=items, available=answer["total_available"])
        previous = "OpenAlex 未检出"
    except OpenAlexRelationError as error:
        previous = "OpenAlex 限流" if "429" in str(error) else "OpenAlex 暂不可用"
    finally:
        api.session.close()
    # A provider can have partial coverage. Keep its own count separate.
    root = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
    r = requests.get(
        root + "search", params={"query": 'DOI:"' + value + '"', "format": "json", "pageSize": 2}, timeout=6
    )
    r.raise_for_status()
    seed = next(
        (
            x
            for x in r.json()["resultList"]["result"]
            if str(x.get("doi", "")).casefold() == value.casefold()
            and x.get("source") == "MED"
            and str(x.get("id", "")).isdigit()
        ),
        None,
    )
    if not seed:
        return dict(status="no_coverage", items=[], database="Europe PMC", previous=previous)
    r = requests.get(
        root + "MED/" + str(seed["id"]) + "/" + action,
        params={"format": "json", "pageSize": limit},
        timeout=7,
    )
    r.raise_for_status()
    data = r.json()
    tag = "reference" if outgoing else "citation"
    rows = data.get(tag + "List", {}).get(tag, [])
    items = []
    for i, row in enumerate(rows, 1):
        if not row.get("title"):
            continue
        item = str(row.get("id") or "")
        link = (
            "https://pubmed.ncbi.nlm.nih.gov/" + item + "/"
            if row.get("source") == "MED" and item.isdigit()
            else ""
        )
        items.append(
            dict(
                record_id=item or str(i),
                title=row["title"],
                year=str(row.get("pubYear") or ""),
                journal=row.get("journalAbbreviation"),
                authors=[row.get("authorString", "")],
                url=link,
                doi=row.get("doi") or "",
                rank=i,
            )
        )
    return dict(
        status="ok" if items else ("empty" if data.get("hitCount") == 0 else "no_usable_records"),
        items=items,
        database="Europe PMC",
        available=data.get("hitCount"),
        previous=previous,
    )


def fetch(source, query, limit):
    if source in ("citations", "references", "lookup", "openalex_doi"):
        try:
            return graph(source, query, limit)
        except requests.Timeout:
            return dict(status="timeout", items=[])
        except requests.HTTPError as err:
            code = err.response.status_code
            status = {429: "rate_limited", 401: "access_denied", 403: "access_denied"}.get(
                code, "network_error"
            )
            return dict(status=status, http=[code], items=[])
        except requests.RequestException:
            return dict(status="network_error", items=[])
        except (KeyError, ValueError, TypeError):
            return dict(status="bad_response", items=[])
    searcher = ADAPTERS[source]()
    searcher.session.close()
    with SearchSession(source) as session:
        searcher.session = session
        papers = searcher.search(query, max_results=limit)
        records = {}
        for rank, row in enumerate(session.rows or [], 1):
            records.setdefault(identifier(source, row), (rank, row))
        items = []
        for paper in papers:
            if paper.title and paper.paper_id and paper.paper_id in records:
                rank, row = records.pop(paper.paper_id)
                items.append(dict(bib(source, paper, row), rank=rank))
        return dict(
            status=session.status(len(items)),
            http=session.http,
            received=len(session.rows or []),
            items=items,
        )


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    print(json.dumps(fetch(**json.load(sys.stdin)), ensure_ascii=False))
