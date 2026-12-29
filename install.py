"""Install this release into its own Python environment and optionally register a Codex skill."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parent
NAME = "qian-literature"
SKILL = ROOT / "skills" / NAME
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ENTRY = ("SKILL.md", "agents/openai.yaml", "references/zoteus.md")
MARKER = "installation.txt"


def linked(path):
    return path.is_symlink() or path.is_junction()


def bundle(root):
    data = {name: (root / "skills" / NAME / name).read_bytes() for name in ENTRY}
    data[MARKER] = (str(root) + "\n").encode("utf-8")
    return data


def skill_location():
    home = Path.home()
    target = home / ".agents/skills" / NAME
    # Avoid a second copy of the same Skill, including a previous symlink installation.
    old = {home / ".codex/skills", Path(os.getenv("CODEX_HOME") or home / ".codex") / "skills"}
    for parent in old:
        other = parent / NAME
        if other.parent.resolve() != target.parent.resolve() and (other.exists() or linked(other)):
            raise ValueError(f"已有同名 Skill，保留原入口。请先核对 {other}")
    return target


def registration(target, check=False):
    expected = bundle(ROOT)
    if linked(target):
        raise ValueError("已有同名链接，未更改。请先核对原有安装。")
    if target.exists():
        files = list(target.rglob("*"))
        if not target.is_dir() or any(linked(p) for p in files):
            raise ValueError("已有同名文件或链接，未更改。")
        actual = {p.relative_to(target).as_posix() for p in files if p.is_file()}
        if actual != set(expected) or any(
            p.is_dir() and p.name not in {"agents", "references"} for p in files
        ):
            raise ValueError("同名入口内有其他内容，保留原有文件。")
        current = {name: (target / name).read_bytes() for name in expected}
        if current == expected:
            return "verified"
        old = Path(current[MARKER].decode("utf-8").strip())
        if check or not old.is_absolute() or not old.is_dir() or current != bundle(old):
            raise ValueError("已有入口经过修改或版本目录不可用，保留原有文件。")
    elif check:
        raise ValueError("尚未安装 Codex 入口。请使用 --codex 安装。")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Swap only the generated entry, never the user's data or settings.
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "new"
        backup = Path(tmp) / "previous"
        for name, content in expected.items():
            f = stage / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(content)
        if target.exists():
            target.rename(backup)
        try:
            stage.rename(target)
        except OSError:
            if backup.exists():
                backup.rename(target)
            raise
    return registration(target, check=True)


def prepare():
    if linked(ENV) or (ENV.exists() and not (ENV / "pyvenv.cfg").is_file()):
        raise ValueError("请在新解压的版本目录安装，保留已有环境。")
    uv = shutil.which("uv")
    if not PYTHON.is_file():
        create = (
            [uv, "venv", "--no-project", "--python", sys.executable, str(ENV)]
            if uv
            else [sys.executable, "-m", "venv", str(ENV)]
        )
        subprocess.run(create, check=True, cwd=ROOT)
    ready = ENV / ".qian-installed"
    requirements = (ROOT / "requirements.txt").read_bytes()
    if not ready.is_file() or ready.read_bytes() != requirements:
        pip = (
            [uv, "pip", "install", "--python", str(PYTHON)]
            if uv
            else [str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check"]
        )
        subprocess.run([*pip, "--no-deps", "-r", "requirements.txt"], check=True, cwd=ROOT)
        ready.write_bytes(requirements)


def probe():
    """Serve the real front page once on an ephemeral loopback port, without opening a browser."""
    sys.path.insert(0, str(SKILL / "scripts"))
    import desk

    opener = build_opener(ProxyHandler({}))
    with desk.ThreadingHTTPServer(("127.0.0.1", 0), desk.Handler) as server:
        worker = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with opener.open(base + "/health", timeout=5) as response:
                health = json.load(response)
            with opener.open(base + "/", timeout=5) as response:
                page = response.read().decode("utf-8")
            if health["app"] != NAME or health["version"] != desk.VERSION or desk.VERSION not in page:
                raise ValueError("工作台的版本检查未通过。")
        finally:
            server.shutdown()
            worker.join()
    print(
        f"QIAN Literature {desk.VERSION} | HTTP OK | Zotero backup: "
        + ("available" if desk.BACKUP.is_file() else "optional, not found")
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", action="store_true", help="Set up the current user's Codex skill")
    parser.add_argument(
        "--check", action="store_true", help="Test an existing installation without updating it"
    )
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        parser.error("Use Python 3.12 or uv.")
    try:
        target = skill_location() if args.codex else None
        if not args.check:
            prepare()
        if not PYTHON.is_file() or linked(ENV):
            raise ValueError("没有本版本的 Python 环境，请先执行安装。")
        command = [str(PYTHON), "-B", "-X", "utf8"]
        try:
            subprocess.run(
                [*command, "-m", "unittest", "discover", "-s", "tests"], check=True, cwd=ROOT
            )
            subprocess.run([*command, "-c", "import install; install.probe()"], check=True, cwd=ROOT)
        except subprocess.CalledProcessError:
            if not args.check:
                (ENV / ".qian-installed").unlink(missing_ok=True)
            raise
        if target:
            print("Codex skill files:", registration(target, args.check), target)
        print("Start:", ROOT / ("start.cmd" if os.name == "nt" else "打开文献工作台.command"))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
