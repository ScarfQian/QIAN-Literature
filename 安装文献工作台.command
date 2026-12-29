#!/bin/zsh
# The Codex entry is opt-in. Installation never registers a browser extension.
set -eu
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ -L .venv ]]; then
  echo "请使用新的解压目录，保留原有环境。"
  exit 1
elif [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python -B -X utf8 install.py "$@"
elif command -v uv >/dev/null; then
  exec uv run --no-project --python 3.12 python -B -X utf8 install.py "$@"
elif command -v python3.12 >/dev/null; then
  exec python3.12 -B -X utf8 install.py "$@"
else
  echo "请先安装 uv 或 Python 3.12，详见 README。"
  exit 1
fi
