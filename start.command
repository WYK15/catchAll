#!/bin/zsh
set -eu
unset VIRTUAL_ENV
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"
if ! command -v uv >/dev/null; then
  print -u2 "请先安装 uv，例如运行 brew install uv。"
  exit 1
fi
exec uv run --locked --project "${0:A:h}" python -m catchall.cli.launch "$@"
