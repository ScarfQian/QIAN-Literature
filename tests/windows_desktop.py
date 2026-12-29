"""Manual release verification only, on a disposable hosted Windows runner."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener


def codex_skill(root):
    client = Path(os.environ["NODE_PATH"]) / "@openai/codex/bin/codex.js"
    with subprocess.Popen(
        ["node", client, "app-server", "--listen", "stdio://"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ) as proc:

        def send(**msg):
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

        def receive(key):
            for line in proc.stdout:
                reply = json.loads(line)
                if reply.get("id") == key:
                    return reply["result"]
            raise RuntimeError("Codex did not return a result")

        send(
            id=0,
            method="initialize",
            params={"clientInfo": {"name": "literature_check", "version": "1.0.0"}},
        )
        receive(0)
        send(method="initialized", params={})
        send(id=1, method="skills/list", params=dict(cwds=[str(root)], forceReload=True))
        enabled = [
            item
            for item in receive(1)["data"][0]["skills"]
            if item["name"] == "qian-literature" and item["enabled"]
        ]
        assert len(enabled) == 1
        proc.stdin.close()
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            proc.terminate()
    print("Codex discovered exactly one enabled user skill")


def desktop(root):
    installed = Path.home() / ".agents/skills/qian-literature/installation.txt"
    assert Path(installed.read_text(encoding="utf-8").strip()).samefile(root)
    scripts = root / "skills/qian-literature/scripts"
    sys.path.insert(0, str(scripts))
    import access
    import connector
    import desk
    import signals
    import win_support

    assert "中文" in str(root) and " " in str(root)
    installed, _ = access.discover()
    assert "chrome" in installed and "edge" in installed
    print("Windows browser detection OK:", sorted(installed))
    # Install only the test runner's host. Never load the extension or sign into any site.
    assert not connector.configure("status")["registered"]
    manifest = desk.HOME / "connector" / (signals.HOST + ".json")
    try:
        assert connector.configure("install")["current"]
        assert connector.configure("status")["registered"]
        assert win_support.registration(signals.HOST, manifest, "status")
    finally:
        connector.configure("remove")
    assert not manifest.exists() and not win_support.registration(signals.HOST, manifest, "status")
    print("Per-user registration, independent origin and removal OK")
    opener = build_opener(ProxyHandler({}))
    proc = subprocess.Popen([os.environ["COMSPEC"], "/d", "/c", "start.cmd"], cwd=root)
    try:
        for _ in range(50):
            if proc.poll() is not None:
                raise RuntimeError("Launcher exited early")
            try:
                with opener.open("http://127.0.0.1:8770/health", timeout=2) as response:
                    info = json.load(response)
                break
            except OSError:
                time.sleep(0.3)
        else:
            raise RuntimeError("No loopback HTTP response")
        assert info == {"app": "qian-literature", "version": desk.VERSION, "parent": ""}
        print("start.cmd loopback service OK", info["version"])
    finally:
        if proc.poll() is None:
            subprocess.run(
                ["taskkill", "/pid", str(proc.pid), "/T", "/F"], check=True, stdout=subprocess.DEVNULL
            )


if __name__ == "__main__":
    if (
        os.name != "nt"
        or os.getenv("GITHUB_ACTIONS") != "true"
        or os.getenv("RUNNER_ENVIRONMENT") != "github-hosted"
    ):
        raise SystemExit("Use only on an ephemeral GitHub hosted Windows runner")
    app = Path(__file__).resolve().parents[1]
    codex_skill(app)
    desktop(app)
