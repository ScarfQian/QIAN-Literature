"""Only the Chrome / ScienceDirect pilot. Keep one observation per dimension, never a visit log."""

import json
import re
import time

PROTOCOL = 1
HOST = "org.qian.literature.public"
ORIGIN = "chrome-extension://llfjlggdleiopipfmalegjieimgkmbji/"
ACCOUNT = ("in", "login", "unknown")
INSTITUTION = ("target", "target_prompt", "other", "recognized", "prompt", "unknown")
ARTICLE = ("body", "full", "restricted", "link", "unknown")
# Only the publisher's displayed DOI. Never store parameters or arbitrary identifiers.
PAPER = re.compile(r"10\.1016/[a-z0-9][-a-z0-9._()/:]{0,148}")


def aliases(path):
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    items = settings.get("institution_aliases") if isinstance(settings, dict) else None
    if not isinstance(items, list):
        return []
    return [
        item.strip()
        for item in items[:8]
        if isinstance(item, str)
        and 2 <= len(item.strip()) <= 100
        and item.isprintable()
        and not re.search(r"[@/?#=]", item)
    ]


def prepare(db):
    db.execute("""CREATE TABLE IF NOT EXISTS sd_signals (
        kind TEXT PRIMARY KEY, value TEXT, checked INTEGER, revision INTEGER,
        doi TEXT, oa INTEGER, recent INTEGER)""")
    # Only the latest document can update its observations after a newer page was seen.
    db.execute("""CREATE TABLE IF NOT EXISTS sd_latest (
        id INTEGER PRIMARY KEY CHECK(id=1), document INTEGER, seen INTEGER)""")
    # Issuing a number to a background tab must not change the last visible observation.
    db.execute("""CREATE TABLE IF NOT EXISTS sd_sequence (
        id INTEGER PRIMARY KEY CHECK(id=1), issued INTEGER NOT NULL)""")


def clear(db):
    db.execute("DELETE FROM sd_signals")
    db.execute("INSERT OR REPLACE INTO sd_latest VALUES (1,?,0)", (document_id(db),))


def document_id(db):
    # The native host starts afresh per message. Serialize across processes even when
    # Windows repeats a clock tick. Seed from the previous edition's last observation.
    db.execute(
        """INSERT INTO sd_sequence (id,issued)
           VALUES (1, max(?, coalesce((SELECT document+1 FROM sd_latest WHERE id=1),1)))
           ON CONFLICT(id) DO UPDATE SET issued=max(issued+1, excluded.issued)""",
        (time.time_ns() // 1000,),
    )
    return db.execute("SELECT issued FROM sd_sequence WHERE id=1").fetchone()[0]


def read(db, revision, disabled, code=""):
    result = dict(site="sciencedirect", browser="chrome", enabled=not disabled, revision=revision)
    if disabled:
        return result
    latest = db.execute("SELECT seen FROM sd_latest WHERE id=1").fetchone()
    if not latest or not latest[0]:
        return result
    result["seen"] = latest[0]
    for kind, value, checked, rev, paper, oa, recent in db.execute("SELECT * FROM sd_signals"):
        if kind == "article" and (not code or code != paper):
            continue
        stale = "network" if rev != revision and kind != "account" else "" if recent else "uncertain"
        item = dict(value=value, checked=checked, stale=stale)
        if kind == "article":
            item.update(doi=paper, open_access=bool(oa))
        result[kind] = item
    return result


def record(db, msg, revision):
    if set(msg) != {
        "v",
        "op",
        "revision",
        "document",
        "page",
        "account",
        "institution",
        "article",
        "doi",
        "oa",
    }:
        raise ValueError
    paper, article, oa, document = msg["doi"], msg["article"], msg["oa"], msg["document"]
    issued = db.execute("SELECT issued FROM sd_sequence WHERE id=1").fetchone()
    # A page opened by the previous edition may still be active before the first new config.
    upper = issued[0] if issued else time.time_ns() // 1000
    if (
        msg["page"] not in ("normal", "unrecognized", "verification")
        or (
            msg["page"] == "verification"
            and (paper or msg["account"] != "unknown" or msg["institution"] != "unknown")
        )
        or msg["account"] not in ACCOUNT
        or msg["institution"] not in INSTITUTION
        or article not in ARTICLE
        or not isinstance(paper, str)
        or type(oa) is not bool
        or (article == "full" and oa)
        or (paper and not PAPER.fullmatch(paper))
        or (not paper and (article != "unknown" or oa))
        or type(document) is not int
        or not 0 < document <= upper
    ):
        raise ValueError
    last = db.execute("SELECT document FROM sd_latest WHERE id=1").fetchone()
    if last and document < last[0]:
        return dict(ok=False, reason="older")
    now = int(time.time())
    db.execute("INSERT OR REPLACE INTO sd_latest VALUES (1,?,?)", (document, now))
    if msg["page"] == "verification":
        db.execute("UPDATE sd_signals SET recent=0 WHERE kind='article'")
    for kind in ("page", "account", "institution", "article"):
        is_article = kind == "article"
        if is_article and not paper:
            continue
        if is_article:
            db.execute("DELETE FROM sd_signals WHERE kind='article' AND doi<>?", (paper,))
        # An incomplete page lowers confidence. It never asserts logout or denial.
        if msg[kind] == "unknown" and not (is_article and oa):
            known = db.execute("UPDATE sd_signals SET recent=0 WHERE kind=? AND value<>'unknown'", (kind,))
            if known.rowcount:
                continue
        db.execute(
            "INSERT OR REPLACE INTO sd_signals VALUES (?,?,?,?,?,?,1)",
            (kind, msg[kind], now, revision, paper if is_article else "", int(is_article and oa)),
        )
    return dict(ok=True)
