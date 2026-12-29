#!/bin/zsh
# Install in the unpacked folder. Leave account, browser and Codex settings untouched.
set -eu
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ -L .venv || ( -e .venv && ! -f .venv/pyvenv.cfg ) ]]; then
  echo "请解压到一个新目录，再运行安装。"
  exit 1
fi
if command -v uv >/dev/null; then
  if [[ ! -x .venv/bin/python ]]; then
    uv venv --no-project --python 3.12 .venv
  fi
  uv pip install --python .venv/bin/python --no-deps -r requirements.txt
elif command -v python3.12 >/dev/null; then
  if [[ ! -x .venv/bin/python ]]; then
    python3.12 -m venv .venv
  fi
  .venv/bin/python -m pip install --no-deps -r requirements.txt
else
  echo "请先安装 uv 或 Python 3.12，详见 README。"
  exit 1
fi
.venv/bin/python -B -m unittest discover -s tests
echo "安装和测试已通过。请运行同一目录的「打开文献工作台.command」。"
