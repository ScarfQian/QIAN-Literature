"""Register the one-shot native host with Google Chrome on macOS or Windows. No browser profile access."""

import argparse
import json
from pathlib import Path
import shlex
import sys
import tempfile

import shelf
import signals

ROOT = Path(__file__).resolve().parents[3]
FILES = ("manifest.json", "worker.js", "detect.js", "content.js")
MARKER = "# QIAN Literature / Chrome native messaging"


def write(path, data, mode=0o600):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data.encode("utf-8"))
    stage = Path(temp.name)
    stage.chmod(mode)
    stage.replace(path)


def configure(action):
    windows = sys.platform == "win32"
    if not windows and sys.platform != "darwin":
        raise ValueError("支持 Windows 和 macOS 的 Google Chrome。")
    folder = shelf.HOME / "connector"
    extension = folder / "chrome"
    if windows:
        from win_support import registration

        chrome = folder
        host = ROOT / "extension/native-host.cmd"
    else:
        host = folder / "native-host"
        chrome = Path.home() / "Library/Application Support/Google/Chrome/NativeMessagingHosts"
    manifest = chrome / (signals.HOST + ".json")
    spec = dict(
        name=signals.HOST,
        description="QIAN Literature · ScienceDirect",
        path=str(host),
        type="stdio",
        allowed_origins=[signals.ORIGIN],
    )
    command = shlex.join(
        [sys.executable, "-E", "-s", "-B", str(Path(__file__).resolve().with_name("native.py"))]
    )
    script = "#!/bin/sh\n" + MARKER + "\nexec " + command + ' "$@"\n'
    if any(p.is_symlink() or p.is_junction() for p in (folder, extension, manifest, host)):
        raise ValueError("请检查本机接收程序路径。")
    present = registration(signals.HOST, manifest, "status") if windows else True
    if manifest.exists():
        old = json.loads(manifest.read_text(encoding="utf-8"))
        if windows and isinstance(old, dict) and action == "install":
            # An app update can change the path of this edition's packaged launcher.
            previous = Path(old.get("path") or "")
            if previous.name == host.name and previous.parent.name == "extension":
                old["path"] = spec["path"]
        if old != spec:
            raise ValueError("已有其他程序使用此登记项，原文件未更改。")
    if not windows and host.exists() and MARKER not in host.read_text(encoding="utf-8").splitlines()[:2]:
        raise ValueError("此位置已有其他程序，原文件未更改。")
    if action == "remove":
        if windows:
            registration(signals.HOST, manifest, "remove")
        else:
            host.unlink(missing_ok=True)
        manifest.unlink(missing_ok=True)
        return {
            "registered": False,
            "info": "请在 Chrome 扩展程序页移除 QIAN 扩展。保留本机记录与扩展源文件。",
        }
    package = {name: (ROOT / "extension/chrome" / name).read_text(encoding="utf-8") for name in FILES}
    if action == "install":
        if windows and not (host.is_file() and (ROOT / ".venv/Scripts/python.exe").is_file()):
            raise ValueError("请先在版本目录运行 install.cmd。")
        local = extension / "manifest.json"
        if extension.exists() and (
            not local.is_file()
            or json.loads(local.read_text(encoding="utf-8")).get("key") != json.loads(package["manifest.json"])["key"]
        ):
            raise ValueError("本机目录已有其他扩展，未覆盖。")
        for name, source in package.items():
            write(extension / name, source)
        if not windows:
            write(host, script, 0o700)
        write(manifest, json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
        if windows:
            present = registration(signals.HOST, manifest, "install")
    registered = present and manifest.exists() and host.is_file()
    if windows:
        registered = registered and (ROOT / ".venv/Scripts/python.exe").is_file()
    else:
        registered = registered and host.read_text(encoding="utf-8") == script and bool(host.stat().st_mode & 0o100)
    current = all(
        (extension / name).is_file() and (extension / name).read_text(encoding="utf-8") == source
        for name, source in package.items()
    )
    return dict(registered=registered, current=current, directory=str(extension), origin=signals.ORIGIN)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "status", "remove"))
    try:
        print(json.dumps(configure(parser.parse_args().action), ensure_ascii=False))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
