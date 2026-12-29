"""Local browser choices, manual notes and the Chrome / ScienceDirect observation summary."""

import argparse
from contextlib import closing
import json
import sqlite3
import subprocess
import sys
import time
from urllib.parse import quote
import webbrowser

from merge import doi
import shelf
import signals

# Only applications known to be browsers. Other HTTPS handlers may be editors or VM proxies.
BROWSERS = {
    "chrome": ("Google Chrome", "com.google.Chrome"),
    "safari": ("Safari", "com.apple.Safari"),
    "edge": ("Microsoft Edge", "com.microsoft.edgemac"),
    "firefox": ("Firefox", "org.mozilla.firefox"),
    "brave": ("Brave", "com.brave.Browser"),
    "arc": ("Arc", "company.thebrowser.Browser"),
    "chromium": ("Chromium", "org.chromium.Chromium"),
    "opera": ("Opera", "com.operasoftware.Opera"),
    "vivaldi": ("Vivaldi", "com.vivaldi.Vivaldi"),
}
SITES = (
    ("sciencedirect", "ScienceDirect", "publisher", "https://www.sciencedirect.com/"),
    ("wiley", "Wiley Online Library", "publisher", "https://onlinelibrary.wiley.com/"),
    ("springer", "Springer Nature Link", "publisher", "https://link.springer.com/"),
    ("nature", "Nature", "publisher", "https://www.nature.com/"),
    ("wos", "Web of Science", "database", "https://www.webofscience.com/"),
    ("scopus", "Scopus", "database", "https://www.scopus.com/"),
    ("scholar", "Google Scholar", "database", "https://scholar.google.com/"),
    ("cnki", "中国知网", "database", "https://www.cnki.net/"),
    ("wanfang", "万方数据", "database", "https://www.wanfangdata.com.cn/"),
    (
        "elsevier-author",
        "Elsevier · Editorial Manager",
        "author",
        "https://www.elsevier.com/en-gb/researcher/author/login-to-editorial-manager",
    ),
    ("wiley-author", "Wiley Authors", "author", "https://authors.wiley.com/"),
)
# This URL is only a Launch Services lookup key. No web request or Apple Event is sent.
SCAN = """
ObjC.import("AppKit");
const ws = $.NSWorkspace.sharedWorkspace;
const apps = ws.URLsForApplicationsToOpenURL($.NSURL.URLWithString("https://example.org/"));
const ids = [];
for (let i=0; i<apps.count; i++) {
  const app = apps.objectAtIndex(i);
  const bundle = $.NSBundle.bundleWithURL(app);
  if (bundle && $.NSFileManager.defaultManager.isExecutableFileAtPath(bundle.executablePath)) {
    const id = ObjC.unwrap(bundle.bundleIdentifier);
    if (id && ids.indexOf(id) === -1) ids.push(id);
  }
}
JSON.stringify(ids);
"""


def discover():
    if sys.platform == "win32":
        from win_support import browsers

        found = set(browsers())
        return found, "" if found else "未检测到支持的浏览器。可以继续使用系统默认浏览器。"
    if sys.platform != "darwin":
        return set(), "指定浏览器支持 Windows 和 macOS。可以继续用当前浏览器打开网站。"
    try:
        raw = subprocess.run(
            ["/usr/bin/osascript", "-l", "JavaScript", "-e", SCAN],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout
        ids = json.loads(raw)
        if not isinstance(ids, list) or not all(isinstance(item, str) for item in ids):
            raise ValueError
    except (OSError, ValueError, subprocess.SubprocessError):
        return set(), "无法读取系统浏览器列表，请重新检测或使用当前浏览器。"
    installed = {key for key, (_, bundle) in BROWSERS.items() if bundle in ids}
    return installed, "" if installed else "未检测到支持的浏览器。可以继续使用当前浏览器。"


def load_settings(path):
    """Embedding and institutional entry points belong to the local installation."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    port = data.get("embed_port")
    parent = f"http://127.0.0.1:{port}" if type(port) is int and 1024 <= port <= 65535 else ""
    settings = dict(parent=parent)
    for key in ("example", "institution"):
        if isinstance(data.get(key), str):
            settings[key] = data[key]
    for key in ("library", "campus", "vpn"):
        if data.get(key):
            try:
                settings[key] = shelf.public_entry(data[key])
            except ValueError:
                continue
    return settings


def prepare(db):
    signals.prepare(db)
    db.execute("CREATE TABLE IF NOT EXISTS disabled_browsers (browser TEXT PRIMARY KEY)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS access_sites (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, url TEXT UNIQUE)"
    )
    db.execute("CREATE TABLE IF NOT EXISTS network (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS access_checks (
        site TEXT, browser TEXT, url TEXT, account TEXT, rights TEXT, checked INTEGER, revision INTEGER,
        PRIMARY KEY(site, browser))""")


def change_network(db):
    db.execute("INSERT INTO network VALUES(1,1) ON CONFLICT(id) DO UPDATE SET revision=revision+1")


def revision(db):
    row = db.execute("SELECT revision FROM network WHERE id=1").fetchone()
    return row[0] if row else 0


def sites(db, settings):
    entries = []
    for key, label in (
        ("library", settings.get("institution") or "图书馆"),
        ("campus", "校外访问"),
        ("vpn", "WebVPN"),
    ):
        if settings.get(key):
            entries.append((key, label, "school", settings[key]))
    entries.extend(SITES)
    for number, label, url in db.execute("SELECT id,name,url FROM access_sites ORDER BY id"):
        entries.append((f"custom-{number}", label, "custom", url))
    return {key: dict(id=key, name=label, group=group, url=url) for key, label, group, url in entries}


def edit_site(db, entries, data):
    key = data.get("site", "")
    if key and entries[key]["group"] != "custom":
        raise ValueError("只能修改自己添加的网站。")
    if data["op"] == "remove":
        if not key:
            raise ValueError("请选择要移除的网站。")
        db.execute("DELETE FROM access_sites WHERE id=?", (key[7:],))
        db.execute("DELETE FROM access_checks WHERE site=?", (key,))
        return
    url = shelf.public_entry(data["url"].strip())
    name = data["name"].strip()
    if not 1 <= len(name) <= 48 or not name.isprintable():
        raise ValueError("请填写 1 至 48 个字符的网站名称。")
    if any(x["url"].rstrip("/") == url.rstrip("/") and x["id"] != key for x in entries.values()):
        raise ValueError("这个网址已经在平台列表中。")
    if key:
        db.execute("UPDATE access_sites SET name=?,url=? WHERE id=?", (name, url, key[7:]))
        db.execute("DELETE FROM access_checks WHERE site=? AND url<>?", (key, url))
    else:
        db.execute("INSERT INTO access_sites (name,url) VALUES (?,?)", (name, url))


def target(db, entries, data, port):
    # Never accept an application name or a free-form URL from a launch request.
    kind = data["kind"]
    if kind == "desk" and port:
        return f"http://127.0.0.1:{port}/#access"
    if kind == "site":
        return shelf.public_entry(entries[data["site"]]["url"])
    if kind == "journal":
        row = db.execute("SELECT url FROM journals WHERE manuscript=?", (data["journal"],)).fetchone()
        if row:
            return shelf.public_entry(row[0])
    if kind == "doi":
        code = doi(data["doi"])
        if code and len(code) <= 450 and code.isprintable():
            return "https://doi.org/" + quote(code, safe="/:()")
    raise ValueError("没有可用的公开入口，请核对 DOI 或期刊绑定。")


def launch(browser, url):
    if sys.platform == "win32" and browser != "default":
        from win_support import browsers

        path = browsers().get(browser)
        if not path:
            raise ValueError("该浏览器已不可用，请重新检测。")
        try:
            subprocess.Popen([str(path), url], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as error:
            raise ValueError("系统未能打开该浏览器，请重新检测或改用默认浏览器。") from error
        return
    if sys.platform != "darwin":
        if browser == "default" and webbrowser.open_new_tab(url):
            return
        raise ValueError("请在当前浏览器打开入口。")
    command = ["/usr/bin/open"]
    if browser != "default":
        command += ["-b", BROWSERS[browser][1]]
    try:
        subprocess.run([*command, url], capture_output=True, check=True, timeout=8)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError("系统未能打开该浏览器，请重新检测或改用当前浏览器。") from error


def confirm(db, entry, data, version, now):
    if data["revision"] != version:
        raise ValueError("网络状态已变化，请重新打开此格并核对。")
    if data["url"] != entry["url"]:
        raise ValueError("平台入口已变化，请刷新后重新核对。")
    account, rights = data["account"], data["rights"]
    if account not in ("", "in", "login") or rights not in ("", "allowed", "denied"):
        raise ValueError("请分别确认个人账号和机构访问。")
    if rights and entry["group"] == "author":
        raise ValueError("投稿平台只记录账号状态。")
    pair = (entry["id"], data["browser"])
    if not account and not rights:
        db.execute("DELETE FROM access_checks WHERE site=? AND browser=?", pair)
    else:
        db.execute(
            "INSERT OR REPLACE INTO access_checks VALUES (?,?,?,?,?,?,?)",
            (*pair, entry["url"], account, rights, now, version),
        )


def checks(db, entries, version):
    result = {}
    for key, browser, url, account, rights, checked, rev in db.execute("SELECT * FROM access_checks"):
        if key not in entries or entries[key]["url"] != url:
            continue
        stale = "network" if rights and rev != version else ""
        result.setdefault(key, {})[browser] = dict(
            account=account,
            rights=rights,
            checked=checked,
            stale=stale,
        )
    return result


def handle(data, settings, port=None):
    op = data.get("op", "list")
    fast = op in ("revision", "reset", "status") or (op == "open" and data.get("browser") == "default")
    installed, warning = (set(), "") if fast else discover()
    with closing(shelf.database()) as db, db:
        prepare(db)
        if op != "revision":
            # Serialize changes and their returned snapshot across local browser windows.
            db.execute("BEGIN" if op in ("list", "open", "status") else "BEGIN IMMEDIATE")
        if op == "reset":
            change_network(db)
        version = revision(db)
        if op in ("revision", "reset"):
            return dict(revision=version)
        disabled = {row[0] for row in db.execute("SELECT browser FROM disabled_browsers")}
        if op == "status":
            code = doi(data.get("doi") or "")
            if data.get("doi") and not code:
                raise ValueError("请核对 DOI。")
            return signals.read(db, version, "chrome" in disabled, code)
        entries = sites(db, settings)
        browser = data.get("browser")
        now = int(time.time())
        if op == "enable":
            if browser not in installed or not isinstance(data["enabled"], bool):
                raise ValueError("请先检测已安装的浏览器。")
            if data["enabled"]:
                db.execute("DELETE FROM disabled_browsers WHERE browser=?", (browser,))
                disabled.discard(browser)
            else:
                db.execute("INSERT OR IGNORE INTO disabled_browsers VALUES (?)", (browser,))
                disabled.add(browser)
        elif op == "clear-signal":
            signals.clear(db)
        elif op in ("open", "confirm"):
            if not (browser == "default" and op == "open") and (
                browser not in installed or browser in disabled
            ):
                raise ValueError("该浏览器未安装或已停用，请重新检测。")
            if op == "open":
                url = target(db, entries, data, port)
                db.commit()
                launch(browser, url)
                return dict(opened=True, browser=browser)
            confirm(db, entries[data["site"]], data, version, now)
        elif op in ("site", "remove"):
            edit_site(db, entries, data)
            entries = sites(db, settings)
        elif op != "list":
            raise ValueError("未知的访问操作。")
        browsers = [
            dict(
                id=key,
                name=label,
                installed=key in installed,
                enabled=key in installed and key not in disabled,
            )
            for key, (label, _) in BROWSERS.items()
        ]
        return dict(
            revision=version,
            browsers=browsers,
            sites=list(entries.values()),
            warning=warning,
            checks=checks(db, entries, version),
            pilot=signals.read(db, version, "chrome" in disabled),
        )


def main():
    parser = argparse.ArgumentParser(description="列出本机浏览器和平台，或打开一个指定的公开入口。")
    parser.add_argument(
        "--status", action="store_true", help="只读 Chrome · ScienceDirect 最近观测。可加 --doi 匹配单篇。"
    )
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--list", action="store_true")
    choice.add_argument("--site", metavar="ID")
    choice.add_argument("--doi")
    parser.add_argument("--browser", choices=["default", *BROWSERS], default="default")
    args = parser.parse_args()
    if args.status and (args.site or args.list or args.browser not in ("default", "chrome")):
        parser.error("--status 只适用于 Chrome · ScienceDirect，可单独使用或附带 --doi。")
    if not (args.status or args.site or args.list or args.doi):
        parser.error("请指定 --list、--status、--site 或 --doi。")
    settings = load_settings(shelf.HOME / "desk.json")
    try:
        if args.status:
            result = handle(dict(op="status", doi=args.doi), settings)
        elif args.list:
            result = handle({}, settings)
            result = {key: result[key] for key in ("browsers", "sites", "warning")}
        else:
            kind = "site" if args.site is not None else "doi"
            result = handle(
                dict(op="open", kind=kind, browser=args.browser, **{kind: getattr(args, kind)}), settings
            )
    except (ValueError, KeyError, sqlite3.Error, OSError) as error:
        parser.error(str(error) if isinstance(error, ValueError) else "请核对平台编号和本机数据库。")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
