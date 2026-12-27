#!/bin/zsh
set -eu
root=${0:A:h}
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"

case ${1:-} in
  --help|-h)
    cat <<'HELP'
用法：./start.command [--standalone] [选项]
  默认             完整抓包台，转发全部 IPv4，按 SSL 规则解密 HTTPS
  --standalone     独立模式，仅转发演示地址，无需 Node.js
    --host 域名    额外转发指定目标，可多次指定
    --all          转发全部 IPv4 并尝试解密 HTTPS，与 --host 互斥
  --endpoint IPv4  手机可访问的 Mac 地址
  --state-dir 目录  配对、证书和配置目录
  --no-browser     启动后不自动打开配对页
HELP
    exit 0 ;;
  --standalone)
    shift
    exec "$root/scripts/run-engine.sh" "$@" ;;
esac

for arg in "$@"; do
  case $arg in
    --host|--host=*|--all|--standalone)
      print -u2 "独立模式请把 --standalone 放在第一个参数，例如 ./start.command --standalone --host demo.test"
      exit 2 ;;
  esac
done

fail() {
  print -u2 -- "$1"
  if [[ ${2:-} == --cli ]]; then
    print -r -- '{"ok":false,"error":{"code":"START_FAILED","message":"请检查 Node.js 和 uv 安装。"}}'
  fi
  exit 1
}
command -v uv >/dev/null || fail "请先安装 uv，例如运行 brew install uv。" "${1:-}"
if ! command -v node >/dev/null || ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 20 ? 0 : 1)'; then
  fail "完整抓包台需要 Node.js 20 或更高版本。仅使用独立模式可指定 --standalone。" "${1:-}"
fi
exec node "$root/src/catchall/web/server.mjs" "$@"
