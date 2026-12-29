"""Standalone edition. Only a local, optional submission list is used."""

import json
import os
from pathlib import Path

APP = "qian-literature"
PORT = 8770
HOME = (
    Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / APP
    if os.name == "nt" else Path.home() / ".local/share" / APP
)
BOARD = HOME / "submissions.json"
EXTRA_TERMS = {}
EXTRA_PHRASES = {}


def board_source(source):
    data = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list) or not all(
        isinstance(r, dict)
        and all(isinstance(r.get(k), str) and r[k].strip() for k in ("id", "title", "status"))
        for r in data
    ):
        raise ValueError("请检查投稿清单。每条记录需要 id、title 和 status。")
    if any(r["status"] not in ("Pending Submit", "Submit", "Under Review", "Revise") for r in data):
        raise ValueError("请按 README 中列出的四种状态填写投稿清单。")
    if len({r["id"] for r in data}) != len(data):
        raise ValueError("投稿清单内的 id 需要唯一。")
    rows = [dict(r, bucket="Working Paper") for r in data]
    days = {r["id"]: r.get("day", "") for r in rows}
    return {"articles": rows, "pendingSubmitDates": days}, ""
