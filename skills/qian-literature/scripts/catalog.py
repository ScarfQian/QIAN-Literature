"""Read only the dated user-library snapshot. No PDF or abstract goes online."""

import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import unicodedata
from contextlib import closing
from datetime import datetime
from pathlib import Path

# The isolated subprocess imports only the sibling modules of this installation.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from edition import EXTRA_PHRASES, EXTRA_TERMS
from merge import doi

BACKUP = Path.home() / "Zotero/zotero.sqlite.bak"
SLOT = threading.Lock()
# Only expand known subject terms. Unrecognized Chinese terms remain searchable.
TERMS = {
    "气候": "climate",
    "减排": "mitigation abatement reduction",
    "成本": "cost costs",
    "碳排放": "carbon emissions co2",
    "排放": "emissions",
    "碳足迹": "carbon footprint",
    "优化": "optimization",
    "转移": "transfer transfers",
    "国际贸易": "international trade",
    "贸易": "trade",
    "公平": "equity fairness",
    "不确定性": "uncertainty",
    "农业": "agricultural agriculture",
    "卫星": "satellite",
    "中国": "china",
    "规制": "regulation",
    "监管": "regulations",
    "能源": "energy",
    "供应链": "supply chain",
    "可再生能源": "renewable energy",
    "空气质量": "air quality",
    "公共交通": "public transport",
    "城市": "urban city cities",
    "绿地": "green space",
    "教育": "education learning",
    "睡眠": "sleep",
    "健康": "health",
    "社会": "social society",
    "学习": "learning",
    "心理": "mental psychology",
    **EXTRA_TERMS,
}


def tokens(value):
    s = unicodedata.normalize("NFKC", value or "").casefold()
    words = re.findall(r"[a-z0-9]{2,}", s)
    for line in re.findall(r"[\u3400-\u9fff]+", s):
        words.extend(line[i : i + 2] for i in range(len(line) - 1))
    return words


def expand(q):
    return " ".join(dict.fromkeys(w for k, v in TERMS.items() if k in q for w in v.split()))


def concepts(query):
    """Count a bilingual concept just once, including nested terms such as 碳排放 and 排放."""
    groups = []
    phrases = {
        "碳排放": ("carbon emissions", "co2", "carbon emission"),
        "公共交通": ("public transport", "public transportation", "public transit"),
        "绿地": ("green space", "green spaces", "greenspace"),
        **EXTRA_PHRASES,
    }
    for term in sorted(TERMS, key=len, reverse=True):
        if term not in query:
            continue
        query = query.replace(term, " ")
        translations = phrases.get(term)
        if not translations:
            translations = (
                (TERMS[term],)
                if term in ("碳足迹", "国际贸易", "供应链", "空气质量", "可再生能源")
                else TERMS[term].split()
            )
        groups.append((term, [set(p.split()) for p in translations]))
    return groups


def snapshot():
    p = BACKUP.resolve()
    if not p.is_file() or p.suffix != ".bak":
        raise FileNotFoundError("Zotero snapshot unavailable")
    db = sqlite3.connect(p.as_uri() + "?mode=ro&immutable=1", uri=True)
    db.execute("PRAGMA temp_store=MEMORY")
    return db


def corpus(db, library_id):
    return db.execute(
        """
        SELECT i.key, max(CASE WHEN f.fieldName='title' THEN v.value END) title,
               max(CASE WHEN f.fieldName='abstractNote' THEN substr(v.value,1,360) END),
               max(CASE WHEN f.fieldName='DOI' THEN v.value END)
          FROM items i JOIN itemTypes t USING(itemTypeID)
          JOIN itemData d USING(itemID) JOIN fields f USING(fieldID)
          JOIN itemDataValues v USING(valueID)
         WHERE i.libraryID=? AND t.typeName NOT IN ('note','annotation','attachment')
           AND f.fieldName IN ('title','abstractNote','DOI')
           AND NOT EXISTS (SELECT 1 FROM deletedItems x WHERE x.itemID=i.itemID)
         GROUP BY i.itemID HAVING title IS NOT NULL ORDER BY i.key
    """,
        (library_id,),
    ).fetchall()


def rank(rows, query, limit):
    query = query.strip()
    words = tokens(query + " " + expand(query))
    docs = [" ".join(tokens(f"{t} {t} {a or ''}")) for _, t, a, _ in rows]
    if not docs or not words:
        return [], "keywords"
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.decomposition import TruncatedSVD
        from sklearn.preprocessing import normalize

        vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True, max_features=32000)
        x = vectorizer.fit_transform(docs)
        q = vectorizer.transform([" ".join(words)])
        values = (x @ q.T).toarray().ravel()
        method = "tfidf"
        if q.nnz and min(x.shape) > 10:
            # Semantic reranking complements lexical evidence on this personal corpus.
            model = TruncatedSVD(n_components=min(48, min(x.shape) - 1), n_iter=4, random_state=8)
            topics = normalize(model.fit_transform(x))
            similarity = topics @ normalize(model.transform(q))[0]
            values = 0.65 * values + 0.35 * similarity.clip(min=0)
            method = "tfidf_lsa"
    except (ImportError, ValueError):
        method = "keywords"
        values = [len(set(words) & set(d.split())) / len(set(words)) for d in docs]
    ranked = []
    groups = concepts(query)
    query_terms = set(words)
    for n, (key, title, _, identifier) in enumerate(rows):
        score = float(values[n])
        # LSA reranks matches. Shared latent topics alone are too weak for a positive result.
        if not query_terms.intersection(docs[n].split()) and query.casefold() not in title.casefold():
            continue
        if len(groups) > 1:
            headline = set(tokens(title))
            covered = sum(term in title or any(alt <= headline for alt in alts) for term, alts in groups)
            score += covered / len(groups)
        if query.casefold() in title.casefold() or query.casefold() == (identifier or "").casefold():
            score += 2
        if score > 0.00001:
            ranked.append((score, key))
    return [k for _, k in sorted(ranked, reverse=True)[:limit]], method


def matching_dois(db, lib, target, limit):
    rows = db.execute(
        """SELECT i.key, v.value FROM items i JOIN itemTypes t USING(itemTypeID)
           JOIN itemData d USING(itemID) JOIN fields f USING(fieldID)
           JOIN itemDataValues v USING(valueID)
           WHERE i.libraryID=? AND f.fieldName='DOI'
             AND t.typeName NOT IN ('note', 'annotation', 'attachment')
             AND NOT EXISTS (SELECT 1 FROM deletedItems x WHERE x.itemID=i.itemID)
           ORDER BY i.key""",
        (lib,),
    )
    # A DOI may be stored as a URL, a bare value or a "doi:" label.
    return [key for key, value in rows if doi(value) == target][:limit]


def read_item(db, lib, key, include_abstract):
    entry = db.execute(
        """SELECT i.itemID, t.typeName FROM items i JOIN itemTypes t USING(itemTypeID)
           WHERE i.libraryID=? AND i.key=? AND t.typeName NOT IN ('note','annotation','attachment')
             AND NOT EXISTS (SELECT 1 FROM deletedItems x WHERE x.itemID=i.itemID)""",
        (lib, key),
    ).fetchone()
    if not entry:
        return None
    ident, kind = entry
    fields = dict(db.execute(
        """SELECT f.fieldName, v.value FROM itemData d JOIN fields f USING(fieldID)
           JOIN itemDataValues v USING(valueID)
           WHERE d.itemID=? AND (f.fieldName IN ('title','DOI','date','publicationTitle')
                                  OR (? AND f.fieldName='abstractNote'))""",
        (ident, include_abstract),
    ))
    if not fields.get("title"):
        return None
    people = db.execute(
        """SELECT t.creatorType, c.fieldMode, c.firstName, c.lastName FROM itemCreators ic
           JOIN creators c USING(creatorID) JOIN creatorTypes t USING(creatorTypeID)
           WHERE ic.itemID=? ORDER BY ic.orderIndex""",
        (ident,),
    )
    creators = [
        dict(creatorType=role, firstName="" if single else first or "",
             lastName="" if single else last or "", name=last if single else None)
        for role, single, first, last in people
    ]
    pdf = pdf_for(db, key)
    return dict(
        key=key, DOI=doi(fields.get("DOI")), title=fields["title"], date=fields.get("date", ""),
        itemType=kind, creators=creators, publicationTitle=fields.get("publicationTitle"),
        pdf=pdf[0] if pdf else "", abstract=(fields.get("abstractNote") or "")[:2400],
    )


def read_candidates(query, limit, exact=""):
    with closing(snapshot()) as db:
        lib = db.execute("SELECT libraryID FROM libraries WHERE type='user'").fetchone()[0]
        if exact:
            keys, method = [exact], "key"
        elif target := doi(query):
            keys, method = matching_dois(db, lib, target, limit), "doi"
        else:
            keys, method = rank(corpus(db, lib), query, limit)
        items = [row for key in keys[:limit] if (row := read_item(db, lib, key, bool(exact)))]
        return dict(
            items=items,
            method=method,
            status="ok" if items else "empty",
            as_of=datetime.fromtimestamp(BACKUP.stat().st_mtime).isoformat(timespec="seconds"),
        )


def pdf_for(db, key):
    # Only managed, stored Zotero attachments can be rendered inside the desk.
    if not re.fullmatch(r"[A-Z0-9]{8}", key):
        raise ValueError("invalid key")
    rows = db.execute(
        """SELECT child.key, a.path FROM itemAttachments a
          JOIN items child ON child.itemID=a.itemID JOIN items parent ON parent.itemID=a.parentItemID
          JOIN libraries l ON l.libraryID=parent.libraryID
          WHERE l.type='user' AND parent.key=? AND a.contentType='application/pdf'
          AND NOT EXISTS (SELECT 1 FROM deletedItems d WHERE d.itemID IN (parent.itemID,child.itemID))
          ORDER BY child.itemID""",
        (key,),
    )
    storage = (BACKUP.parent / "storage").resolve()
    candidates = []
    for aid, value in rows:
        if not value or not value.startswith("storage:") or not re.fullmatch(r"[A-Z0-9]{8}", aid):
            continue
        name = value.removeprefix("storage:")
        path = (storage / aid / name).resolve()
        if path.parent == storage / aid and path.suffix.lower() == ".pdf" and path.is_file():
            candidates.append((aid, path))
    return max(candidates, key=lambda x: x[1].stat().st_size, default=None)


def page(key, number):
    from pypdf import PdfReader

    with closing(snapshot()) as db:
        pdf = pdf_for(db, key)
    if not pdf:
        raise ValueError("馆藏备份中没有可读的本机附件，请用 Zotero 核查。")
    with pdf[1].open("rb") as handle:
        reader = PdfReader(handle)
        total = len(reader.pages)
        if not 1 <= number <= total:
            raise ValueError("页码超出附件范围。")
        body = reader.pages[number - 1].extract_text() or ""
    return dict(attachment=pdf[0], page=number, total=total, text=body[:20000], truncated=len(body) > 20000)


def search_snapshot(query, limit):
    # Use the existing Python analytics installation only for the lifetime of the query.
    from merge import library

    base = Path(sys.base_prefix) / ("python.exe" if os.name == "nt" else "bin/python")
    allow = {"home", "path", "lang", "userprofile", "systemroot", "systemdrive",
             "windir", "temp", "tmp", "localappdata", "appdata"}
    env = {k: v for k, v in os.environ.items() if k.casefold() in allow}
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")
    with SLOT:
        try:
            p = subprocess.run(
                [str(base if base.exists() else sys.executable), "-EPB", "-X", "utf8", __file__],
                input=json.dumps([query, limit]),
                encoding="utf-8",
                capture_output=True,
                timeout=22,
                env=env,
                check=True,
            )
            raw = json.loads(p.stdout)
            data = library(raw)
            info = {r["key"]: r["pdf"] for r in raw["items"]}
            for item in data["items"]:
                item["attachment"] = info[item["record_id"]]
            return dict(data, method=raw["method"], as_of=raw["as_of"])
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            return dict(status="unavailable", items=[])


if __name__ == "__main__":
    print(json.dumps(read_candidates(*json.load(sys.stdin)), ensure_ascii=False))
