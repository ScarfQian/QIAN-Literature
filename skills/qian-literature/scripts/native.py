"""One framed Chrome native message per process. No browser profile, URL, HTML or network access."""

from contextlib import closing
import json
import sqlite3
import struct
import sys

import access
import shelf
import signals


def dispatch(msg):
    if not isinstance(msg, dict) or type(msg.get("v")) is not int or msg["v"] != signals.PROTOCOL:
        raise ValueError
    op = msg.get("op")
    if op not in ("config", "observe", "network"):
        raise ValueError
    with closing(shelf.database()) as db, db:
        access.prepare(db)
        db.execute("BEGIN" if op == "config" else "BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM disabled_browsers WHERE browser='chrome'").fetchone():
            return dict(ok=False, reason="disabled")
        version = access.revision(db)
        if op == "config":
            if set(msg) != {"op", "v"}:
                raise ValueError
            return dict(
                ok=True,
                revision=version,
                document=signals.document_id(),
                aliases=signals.aliases(shelf.HOME / "desk.json"),
            )
        if type(msg.get("revision")) is not int or msg["revision"] != version:
            return dict(ok=False, reason="network")
        if op == "network":
            if set(msg) != {"op", "v", "revision"}:
                raise ValueError
            access.change_network(db)
            return dict(ok=True)
        return signals.record(db, msg, version)


def serve(origin, incoming, outgoing):
    if origin != signals.ORIGIN:
        return 1
    try:
        (length,) = struct.unpack("=I", incoming.read(4))
        if not 0 < length <= 2048:
            raise ValueError
        body = incoming.read(length)
        if len(body) != length:
            raise ValueError
        reply = dispatch(json.loads(body.decode("utf-8")))
    except (ValueError, struct.error, RecursionError):
        reply = dict(ok=False, reason="invalid")
    except (OSError, sqlite3.Error):
        reply = dict(ok=False, reason="storage")
    payload = json.dumps(reply, ensure_ascii=False).encode("utf-8")
    outgoing.write(struct.pack("=I", len(payload)) + payload)
    outgoing.flush()
    return 0


if __name__ == "__main__":
    if sys.platform == "win32":
        # Chrome frames messages with a binary length prefix, including possible CR/LF bytes.
        import msvcrt
        import os

        for stream in (sys.stdin, sys.stdout):
            msvcrt.setmode(stream.fileno(), os.O_BINARY)
    sys.exit(serve(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin.buffer, sys.stdout.buffer))
