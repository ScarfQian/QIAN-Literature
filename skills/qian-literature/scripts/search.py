"""Search using isolated openags adapters and merge optional Zoteus metadata."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from merge import doi, library, reconcile
from catalog import search_snapshot

SOURCES = ("openalex", "crossref", "europepmc")
WORKER = Path(__file__).resolve().with_name("provider.py")


def public_search(source, query, limit, seconds):
    # Only public search terms enter this worker, never Zotero metadata.
    keys = {
        "path",
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "no_proxy",
        "ssl_cert_file",
        "requests_ca_bundle",
        "lang",
        "lc_all",
        "systemroot",
        "windir",
        "systemdrive",
    }
    env = {k: v for k, v in os.environ.items() if k.lower() in keys}
    job = dict(query=query, source=source, limit=limit)
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            proc = subprocess.run(
                [sys.executable, "-IB", "-X", "utf8", str(WORKER)],
                cwd=tmp,
                env=dict(env, HOME=tmp, USERPROFILE=tmp, TMP=tmp, TEMP=tmp),
                input=json.dumps(job),
                capture_output=True,
                encoding="utf-8",
                timeout=seconds,
            )
            if proc.returncode:
                reason = "missing_dependency" if "ModuleNotFoundError" in proc.stderr else "worker_error"
                result = dict(status=reason, items=[])
            else:
                result = json.loads(proc.stdout)
        except subprocess.TimeoutExpired:
            result = dict(status="timeout", items=[])
        except (ValueError, OSError):
            result = dict(status="worker_error", items=[])
    result["seconds"] = round(time.monotonic() - start, 2)
    return result


def query_all(
    query,
    selected,
    limit=5,
    timeout=20,
    *,
    live=None,
    snapshot=False,
    europepmc_query=None,
    self_authors=(),
    keep_batches=False,
):
    sources = {"zotero": live} if live is not None else {}
    if not set(selected) <= set(SOURCES):
        raise ValueError("unknown source")
    identifier = doi(query)
    queries = dict.fromkeys(selected, identifier or query)
    if identifier and "europepmc" in queries:
        queries["europepmc"] = f'DOI:"{identifier}"'
    elif europepmc_query and "europepmc" in queries:
        queries["europepmc"] = europepmc_query
    lookups = {"crossref": "lookup", "openalex": "openalex_doi"} if identifier else {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        local = pool.submit(search_snapshot, identifier or query, limit) if snapshot else None
        jobs = {
            n: pool.submit(public_search, lookups.get(n, n), q, limit, timeout) for n, q in queries.items()
        }
        if local:
            sources["snapshot"] = local.result()
        sources.update({n: dict(j.result(), query=queries[n]) for n, j in jobs.items()})
    if identifier:
        for name, batch in sources.items():
            matches = [i for i in batch["items"] if doi(i.get("doi")) == identifier]
            if len(matches) != len(batch["items"]):
                sources[name] = dict(
                    batch, items=matches, status="partial" if matches else "no_usable_records"
                )
    return combine(query, sources, self_authors, keep_batches=keep_batches)


def combine(query, sources, self_authors=(), *, keep_batches=False):
    results = reconcile(sources, self_authors)
    stats = {
        name: dict({k: v for k, v in batch.items() if k != "items"}, count=len(batch["items"]))
        for name, batch in sources.items()
    }
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result = dict(query=query, retrieved_utc=now, sources=stats, total=len(results), results=results)
    if keep_batches:
        # Keep original rows in this tab only. Reuse the same version and DOI checks on import.
        result["batches"] = {
            k: dict(v, query=v.get("query", query), retrieved_utc=v.get("retrieved_utc", now))
            for k, v in sources.items()
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="Public search phrase, not a manuscript or local key")
    parser.add_argument("--sources", choices=SOURCES, nargs="+")
    parser.add_argument("--europepmc-query", help="Override only the Europe PMC query, e.g. TITLE:sleep")
    parser.add_argument("--limit", type=int, default=5, choices=range(1, 21))
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument(
        "--self-author", action="append", default=[], help="Local full name for a review flag"
    )
    parser.add_argument("--zotero-stdin", action="store_true", help="Read verified parent metadata as JSON")
    parser.add_argument("--local-only", action="store_true", help="Skip all public sources")
    parser.add_argument("--snapshot", action="store_true", help="Add local semantic search on Zotero backup")
    parser.add_argument(
        "--relation", choices=["citations", "references"], help="Look up a DOI's public citation graph"
    )
    args = parser.parse_args()
    if not args.query.strip() or not 1 <= args.timeout <= 120:
        parser.error("provide a nonempty query and 1-120 seconds")
    if args.europepmc_query is not None and (
        args.local_only
        or not args.sources
        or "europepmc" not in args.sources
        or not args.europepmc_query.strip()
    ):
        parser.error("--europepmc-query requires a nonempty query and europepmc in --sources")
    if args.relation:
        if (
            not doi(args.query)
            or args.local_only
            or args.zotero_stdin
            or args.snapshot
            or args.europepmc_query
            or args.sources
        ):
            parser.error("--relation takes a DOI and queries the public citation graph only")
        batch = public_search(args.relation, doi(args.query), args.limit, args.timeout)
        output = combine(args.query, {args.relation: batch}, args.self_author)
        print(json.dumps(output, ensure_ascii=False))
        return 0 if output["total"] or batch["status"] == "empty" else 1
    live = None
    if args.zotero_stdin or (args.local_only and not args.snapshot):
        try:
            live = library(json.load(sys.stdin))
        except (KeyError, AttributeError, ValueError, TypeError):
            parser.error('expected {"status":"ok|empty|partial|unavailable","items":[...]}')
    output = query_all(
        args.query,
        [] if args.local_only else args.sources or SOURCES[:2],
        args.limit,
        args.timeout,
        live=live,
        snapshot=args.snapshot,
        europepmc_query=args.europepmc_query,
        self_authors=args.self_author,
    )
    print(json.dumps(output, ensure_ascii=False))
    return 0 if output["total"] or all(r["status"] == "empty" for r in output["sources"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
