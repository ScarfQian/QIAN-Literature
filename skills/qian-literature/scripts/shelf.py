"""Local filing, structured bibliography exchange and read-only submission view."""

from contextlib import closing
from datetime import datetime
import json
import os
import re
import sqlite3
from urllib.parse import quote, unquote, urlsplit

from edition import BOARD, HOME, board_source
from merge import clean, doi, title_key
from search import SOURCES, combine

STAGES = ("Pending Submit", "Submit", "Under Review", "Revise")


def names():
    try:
        return (HOME / "authors.txt").read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return []


def board():
    source, base = board_source(BOARD)
    if source is None:
        return dict(status="offline", url=base + "/#working", items=[])
    data = submission_rows(source, base)
    with closing(database()) as db:
        links = dict(db.execute("SELECT manuscript,url FROM journals"))
    for row in data["items"]:
        row["journal_url"] = links.get(str(row["id"]), "")
    return data


def database():
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = HOME / "reading.sqlite"
    if not path.exists():
        path.touch(mode=0o600)
    # Older installs may have inherited group/world read bits from the shell.
    if os.name != "nt" and path.is_file() and not path.is_symlink():
        mode = path.stat().st_mode
        if mode & 0o077:
            path.chmod(mode & 0o600)
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE IF NOT EXISTS reading (id TEXT PRIMARY KEY, paper TEXT, stage TEXT, notes TEXT, updated TEXT)"
    )
    db.execute("CREATE TABLE IF NOT EXISTS journals (manuscript TEXT PRIMARY KEY, url TEXT)")
    return db


def public_entry(url):
    """Only a durable public HTTPS entry, never a sign-in callback or a local service."""
    if isinstance(url, str) and 0 < len(url) <= 500:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if (
            parts.scheme == "https"
            and parts.netloc.lower() == host
            and re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}", host)
            and not host.endswith((".local", ".localhost", ".internal", ".lan", ".home.arpa"))
            and not re.search(r"[?#\s\\\x00-\x1f\x7f]", unquote(url))
        ):
            return url
    raise ValueError("请使用不含账号和临时参数的 HTTPS 公开入口。")


def set_journal(key, url):
    if not isinstance(key, str) or not key or len(key) > 160 or not isinstance(url, str):
        raise ValueError("请先选择稿件。")
    if url:
        public_entry(url)
    with closing(database()) as db, db:
        if url:
            db.execute("INSERT OR REPLACE INTO journals VALUES (?,?)", (key, url))
        else:
            db.execute("DELETE FROM journals WHERE manuscript=?", (key,))
    return {"journal_url": url}


def submission_rows(data, base):
    items = []
    for row in data["articles"]:
        if row.get("archived") or row.get("bucket") != "Working Paper":
            continue
        status = row.get("status")
        if status not in STAGES:
            continue
        x = {k: row.get(k) or "" for k in ("id", "title", "chineseTitle", "venue", "status", "dueDate")}
        x["day"] = data.get("pendingSubmitDates", {}).get(row["id"], "") if status == STAGES[0] else ""
        x["link"] = base + "/#working?status=" + quote(status) if base else ""
        items.append(x)
    return dict(status="ok", url=base + "/#working" if base else "", items=items)


def parse_file(content, kind, origin, current=None):
    import bibtexparser
    import rispy

    imports = ("scholar", "cnki", "wanfang", "import")
    if origin not in imports:
        raise ValueError("未知导入来源。")
    batches = dict(current or {})
    if set(batches) - set(SOURCES + imports + ("snapshot",)):
        raise ValueError("请重新检索后合并。")
    raw = content.lstrip("\ufeff").strip()
    try:
        if kind == "bib":
            rows = bibtexparser.loads(raw).entries
        elif kind == "ris":
            rows = rispy.loads(raw + "\n")
        else:
            raise ValueError()
    except Exception as e:
        raise ValueError("无法读取，请使用 UTF-8 的 RIS 或 BibTeX 题录。") from e
    if not rows or len(rows) > 200:
        raise ValueError("请每次导入 1 至 200 条题录。")
    items = []
    for i, r in enumerate(rows, 1):
        title = clean(r.get("title") or r.get("primary_title") or "").replace("{", "").replace("}", "")
        if not title:
            continue
        people = r.get("authors") or re.split(r"\s+and\s+", r.get("author", ""))
        date = re.search(r"\b(18|19|20)\d{2}", r.get("year") or r.get("date") or "")
        items.append(
            dict(
                record_id=str(i),
                rank=i,
                title=title,
                doi=doi(r.get("doi")),
                year=date[0] if date else "",
                authors=[clean(a) for a in people if a],
                journal=r.get("journal") or r.get("journal_name") or r.get("secondary_title") or "",
            )
        )
    if not items:
        raise ValueError("文件中没有带题名的有效记录。")
    previous = batches.get(origin, {})
    offset = previous.get("received", 0)
    for obj in items:
        obj["record_id"] = str(offset + obj["rank"])
        obj["rank"] += offset
    items = previous.get("items", []) + items
    received = len(rows) + offset
    batches[origin] = dict(
        items=items,
        status="ok" if len(items) == received else "partial",
        received=received,
        query="本机文件或粘贴的题录",
    )
    if sum(len(v["items"]) for v in batches.values()) > 500:
        raise ValueError("合并后超过 500 条，请取消合并或分批处理。")
    return combine("导入题录", batches, names(), keep_batches=True)


def paper_id(work):
    value = doi(work.get("doi"))
    if value:
        return value
    title = title_key(work["title"])
    authors = work.get("authors") or [""]
    years = work.get("years") or [""]
    return "title:" + "|".join([title, title_key(authors[0]), str(years[0])])


def shelf(op="list", key="", work=None, status="later", note=""):
    with closing(database()) as db, db:
        if op == "remove":
            db.execute("DELETE FROM reading WHERE id=?", (key,))
        elif op == "save":
            if (
                not isinstance(work, dict)
                or not clean(work.get("title"))
                or status not in ("later", "reading", "done")
            ):
                raise ValueError("题录或阅读状态无效。")
            if len(note) > 10000 or len(json.dumps(work)) > 120000:
                raise ValueError("题录或笔记过长。")
            data = {
                k: work[k]
                for k in (
                    "title",
                    "doi",
                    "years",
                    "authors",
                    "journal",
                    "url",
                    "oa_url",
                    "sources",
                    "flags",
                    "author_count",
                )
                if k in work
            }
            data["doi"] = doi(data.get("doi"))
            db.execute(
                "INSERT OR REPLACE INTO reading VALUES (?,?,?,?,?)",
                (
                    paper_id(data),
                    json.dumps(data, ensure_ascii=False),
                    status,
                    note,
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                ),
            )
        elif op != "list":
            raise ValueError("未知操作。")
        rows = db.execute("SELECT * FROM reading ORDER BY updated DESC,rowid DESC").fetchall()
        return [dict(id=k, work=json.loads(w), status=s, note=n, updated=u) for k, w, s, n, u in rows]


def export_ris():
    import rispy

    rows = []
    for entry in shelf():
        w = entry["work"]
        years = w.get("years", [])
        rows.append(
            dict(
                type_of_reference="GEN",
                title=w["title"],
                authors=w.get("authors", []),
                doi=w.get("doi", ""),
                journal_name=w.get("journal", ""),
                year=years[0] if len(years) == 1 else "",
            )
        )
    return rispy.dumps(rows)
