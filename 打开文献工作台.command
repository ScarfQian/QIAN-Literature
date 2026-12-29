#!/bin/zsh
set -eu
root="${0:A:h}"
skill="$root/skills/qian-literature"
python="$root/.venv/bin/python"
if [[ ! -x "$python" || ! -r "$skill/scripts/desk.py" ]]; then
  echo "请先按 README 在当前版本目录安装依赖。"
  exit 1
fi
# Reuse an existing instance. Keep the server attached to this window until idle.
exec "$python" -B "$skill/scripts/desk.py" --open
