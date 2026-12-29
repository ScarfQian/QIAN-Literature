"""Local bibliographic reconciliation. No I/O or external services."""

from collections import defaultdict
from html import unescape
from itertools import zip_longest
import re
from unicodedata import normalize
from urllib.parse import quote, unquote


def clean(value):
    text = re.sub(r"</?[a-z][^>]*>", "", unescape(str(value or "")), flags=re.I)
    return " ".join(text.split())


def title_key(s):
    return "".join(c for c in normalize("NFKC", clean(s)).casefold() if c.isalnum())


def doi(value):
    value = str(value or "").strip()
    if re.match(r"^https?://(dx\.)?doi\.org/", value, re.I):
        value = unquote(value.split("/", 3)[-1].split("?", 1)[0].split("#", 1)[0])
    value = re.sub(r"^doi:\s*", "", value, flags=re.I).lower()
    return value if re.fullmatch(r"10\.[0-9]{4,9}/\S+", value) else ""


def author_key(s):
    return sorted(re.findall(r"\w+", normalize("NFKC", s).casefold()))


def library(data):
    """Only use live parent items. A semantic hit alone isn't a record."""
    status, raw = data["status"], data["items"]
    if status not in {"ok", "partial", "empty", "unavailable"} or not isinstance(raw, list):
        raise ValueError("invalid library input")
    if (raw and status in {"empty", "unavailable"}) or (not raw and status == "ok"):
        raise ValueError("inconsistent library status")
    items, seen = [], set()
    for r in raw:
        key = r.get("key")
        if not key or not r.get("title") or r.get("itemType") in ("note", "attachment", "annotation"):
            status = "partial"
            continue
        if key in seen:
            continue
        seen.add(key)
        authors = [
            c.get("name") or clean(f"{c.get('firstName', '')} {c.get('lastName', '')}")
            for c in r.get("creators", [])
            if c.get("creatorType") == "author"
        ]
        year = re.search(r"\b(?:1[89]|20)\d{2}\b", str(r.get("date", "")))
        items.append(
            dict(
                record_id=key,
                rank=r.get("rank", len(items) + 1),
                title=r["title"],
                authors=authors,
                doi=r.get("DOI"),
                year=year[0] if year else "",
                journal=r.get("publicationTitle"),
                kind=r.get("itemType"),
            )
        )
    return dict(status=status, items=items)


def fingerprint(r):
    # No fuzzy joining. Retain a separate row if a missing DOI is ambiguous.
    first = tuple(author_key(r["authors"][0])) if r["authors"] else ()
    if first and r["year"] and r["title"]:
        return title_key(r["title"]), first, r["year"]


def reconcile(sources, self_authors=()):
    """Round-robin per-provider ranks. Never let a title bridge two DOIs."""
    lists = []
    known = defaultdict(set)
    for name, result in sources.items():
        rows = []
        for rank, item in enumerate(result["items"], 1):
            row = dict(
                item,
                source=name,
                rank=item.get("rank", rank),
                doi=doi(item.get("doi")),
                title=clean(item["title"]),
                authors=[clean(a) for a in item["authors"] if a],
            )
            rows.append(row)
            if row["doi"] and fingerprint(row):
                known[fingerprint(row)].add(row["doi"])
        lists.append(rows)

    groups = defaultdict(list)
    by_title = defaultdict(set)
    for batch in zip_longest(*lists):
        for r in batch:
            if not r:
                continue
            fp = fingerprint(r)
            key = r["doi"]
            if not key:
                key = (
                    next(iter(known[fp])) if fp and len(known[fp]) == 1 else (fp or (r["source"], r["rank"]))
                )
            groups[key].append(r)
            by_title[title_key(r["title"])].add(key)

    results = []
    for group in groups.values():
        work = next((r for r in group if r["doi"]), group[0])
        identifier = work["doi"]
        years = sorted({r["year"] for r in group if r["year"]})
        flags = []
        if not all(r["doi"] for r in group):
            flags.append("check_metadata_match" if len(group) > 1 else "no_doi")
        if len({title_key(r["title"]) for r in group}) > 1:
            flags.append("check_title_conflict")
        if any(len(by_title[title_key(r["title"])]) > 1 for r in group):
            flags.append("check_versions")
        if len(years) > 1:
            flags.append("check_dates")
        if identifier.startswith("10.2139/ssrn.") or any(
            r.get("kind") in {"posted-content", "preprint"} for r in group
        ):
            flags.append("check_preprint")
        if any(
            author_key(name) == author_key(a)
            for name in self_authors
            if name
            for r in group
            for a in r["authors"]
        ):
            flags.append("author_name_match")
        evidence = []
        for r in group:
            ref = {
                k: r[k]
                for k in ("source", "rank", "record_id", "year", "kind", "open_access", "attachment")
                if r.get(k) is not None and r.get(k) != ""
            }
            if not r["doi"]:
                ref["missing_doi"] = True
            if r["title"] != work["title"]:
                ref["title"] = r["title"]
            evidence.append(ref)
        link = "https://doi.org/" + quote(identifier, safe="/:()") if identifier else work.get("url", "")
        results.append(
            dict(
                title=work["title"],
                doi=identifier,
                url=link,
                years=years,
                authors=work["authors"],
                author_count=len(work["authors"]),
                oa_url=next((r["oa_url"] for r in group if r.get("oa_url")), ""),
                journal=next((clean(r["journal"]) for r in group if r.get("journal")), ""),
                flags=flags,
                sources=evidence,
            )
        )
    return results
