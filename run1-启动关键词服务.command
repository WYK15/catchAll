#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
if ! command -v node >/dev/null; then
  print -u2 "请先安装 Node.js 20 或更高版本，再重新启动。"
  exit 1
fi
exec node server.mjs "$@"
