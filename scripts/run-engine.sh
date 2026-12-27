#!/bin/zsh
set -eu
unset VIRTUAL_ENV
root=${0:A:h:h}
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"
if ! command -v uv >/dev/null; then
  print -u2 "请先安装 uv，例如运行 brew install uv，然后重新启动。"
  exit 1
fi
exec uv run --project "$root" --locked python -m catchall.engine.runtime "$@"
