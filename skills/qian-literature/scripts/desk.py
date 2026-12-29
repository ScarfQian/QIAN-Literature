"""On-demand, loopback-only literature desk. No access log or background agents."""

import argparse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import re
import sqlite3
import threading
import time
from urllib.request import ProxyHandler, build_opener
import webbrowser

import access
from access import load_settings
from catalog import BACKUP, page, read_candidates
from edition import APP, PORT
from merge import doi
from search import SOURCES, combine, public_search, query_all
from shelf import BOARD, HOME, board, export_ris, names, parse_file, shelf, set_journal

VERSION = "0.7.1"
WEB = Path(__file__).resolve().parent.parent / "web"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/desk.css": ("desk.css", "text/css"),
    "/desk.js": ("desk.js", "text/javascript"),
    "/access.js": ("access.js", "text/javascript"),
    "/access.css": ("access.css", "text/css"),
}
ACTIVE = threading.BoundedSemaphore(5)


SETTINGS = load_settings(HOME / "desk.json")


def identity():
    return dict(app=APP, version=VERSION, parent=SETTINGS["parent"])


def dispatch(path, obj, port=None):
    if path == "access":
        return access.handle(obj, SETTINGS, port)
    if path == "about":
        return dict(
            version=VERSION,
            revision=access.handle({"op": "revision"}, SETTINGS)["revision"],
            settings=SETTINGS,
            board=BOARD.is_file(),
            snapshot=datetime.fromtimestamp(BACKUP.stat().st_mtime).isoformat(timespec="minutes")
            if BACKUP.is_file()
            else None,
        )
    if path == "board":
        return board()
    if path == "journal":
        return set_journal(obj["id"], obj["url"])
    if path == "shelf":
        return shelf(
            obj.get("op", "list"),
            obj.get("id", ""),
            obj.get("work"),
            obj.get("status", "later"),
            obj.get("note", ""),
        )
    if path == "export":
        return dict(ris=export_ris())
    if path == "import":
        return parse_file(obj["content"], obj["format"], obj["source"], obj.get("batches"))
    if path == "page":
        return page(obj["key"], int(obj["page"]))
    if path == "detail":
        if not re.fullmatch(r"[A-Z0-9]{8}", obj["key"]):
            raise ValueError("无效馆藏键。")
        items = read_candidates("", 1, obj["key"])["items"]
        if not items:
            raise ValueError("本机备份中未找到条目。")
        return items[0]
    q = obj["q"].strip()
    limit = int(obj.get("limit", 8))
    if not 1 <= len(q) <= 450 or not 1 <= limit <= 20:
        raise ValueError("请检查检索词和条数。")
    if path == "search":
        selected = obj["sources"]
        if not isinstance(selected, list) or not selected or set(selected) - set(SOURCES) - {"snapshot"}:
            raise ValueError("至少选择一个有效来源。")
        online = [s for s in selected if s != "snapshot"]
        inline = obj.get("epmc", "").strip()
        if len(inline) > 450:
            raise ValueError("题名检索式过长。")
        return query_all(
            q,
            online,
            limit,
            16,
            snapshot="snapshot" in selected,
            europepmc_query=inline,
            self_authors=names(),
            keep_batches=True,
        )
    if path in ("references", "citations"):
        if not doi(q):
            raise ValueError("请提供有效 DOI。")
        result = public_search(path, doi(q), limit, 25)
        return combine(q, {path: result}, names())
    raise ValueError("未知请求。")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, mime="application/json"):
        if mime == "application/json":
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        allowed_parent = SETTINGS["parent"] or "'none'"
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; "
            f"frame-ancestors {allowed_parent}; object-src 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {})
        if self.path == "/health":
            return self.send(200, identity())
        if self.path not in ASSETS:
            return self.send(404, {})
        self.server.last = time.monotonic()
        file, mime = ASSETS[self.path]
        self.send(200, (WEB / file).read_bytes(), mime)

    def do_POST(self):
        if (
            not self.allowed()
            or self.headers.get("Origin") != "http://" + self.headers["Host"]
            or self.headers.get_content_type() != "application/json"
            or not self.path.startswith("/api/")
        ):
            return self.send(403, {"error": "只允许从本机工作台操作。"})
        if not ACTIVE.acquire(False):
            return self.send(429, {"error": "请等待进行中的请求完成。"})
        self.server.last = time.monotonic()
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 2 * 1024 * 1024:
                return self.send(413, {"error": "内容过长，单次请求上限为 2 MiB。"})
            obj = json.loads(self.rfile.read(size))
            if not isinstance(obj, dict):
                return self.send(400, {"error": "无效输入。"})
            data = dispatch(self.path[5:], obj, self.server.server_port)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            message = (
                str(e)
                if type(e) is ValueError and re.search(r"[\u3400-\u9fff]", str(e))
                else "请检查输入内容。"
            )
            return self.send(400, dict(error=message[:120]))
        except (OSError, sqlite3.Error, ImportError):
            return self.send(503, {"error": "本机数据暂不可用，请核对来源或重新启动工作台。"})
        except Exception:
            return self.send(500, {"error": "本次读取未完成。若为 PDF，请在 Zotero 中打开。"})
        finally:
            ACTIVE.release()
        self.send(200, data)


def run(port=PORT, launch=False, idle=1800, access_page=False):
    url = f"http://127.0.0.1:{port}/"
    landing = "#access" if access_page else ""
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        with build_opener(ProxyHandler({})).open(url + "health", timeout=2) as r:
            if json.load(r) != identity():
                raise SystemExit("端口被占用。")
        if launch or access_page:
            webbrowser.open(url + landing)
        return
    with server:
        server.timeout = 1
        server.last = time.monotonic()
        local = f"http://127.0.0.1:{server.server_port}/"
        print(local, flush=True)
        if launch or access_page:
            webbrowser.open(local + landing)
        while time.monotonic() - server.last < idle:
            server.handle_request()


if __name__ == "__main__":
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--access", action="store_true", help="在系统默认浏览器打开账号与访问")
    args = parser.parse_args()
    run(args.port, args.open, access_page=args.access)
