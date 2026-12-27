# catchAll

在 Mac 上查看和调试 iPhone 的网络请求。手机通过 WireGuard 把流量发到 Mac，你可以在浏览器里搜索请求、按域名解密 HTTPS、设置断点、修改并放行请求，或将会话保存为 `.mitm` 文件。无需越狱或配置 Wi-Fi HTTP 代理。

已有 `.mitm` 文件可直接[下载 CLI](#下载安装)，离线分析或接入 [MCP](docs/mcp.md)。要从 iPhone 抓取新流量，请按[快速开始](#快速开始)启动 macOS 抓包台。

当前开发版可[自行构建单文件程序](docs/releases.md#本地构建)。运行 `./dist/catchall start --confirm --browser` 启动完整抓包台，加 `--standalone` 启动独立模式。Windows 用 `./dist/catchall.exe`。下方 rc.1 下载版不含启动功能。

## 下载安装

在 [v0.1.0-rc.1 预览版](https://github.com/WYK15/catchAll/releases/tag/v0.1.0-rc.1) 的 **Assets** 下载对应程序和 `SHA256SUMS`。单文件程序内含 CLI 和只读 MCP 服务，无需安装 Python、uv 或 Node.js。它可以分析本地文件，在 Mac 上还可查询已运行的抓包台。

| 系统 | 下载文件 |
| --- | --- |
| macOS · Apple Silicon | [catchall-0.1.0-rc.1-macos-arm64](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.1/catchall-0.1.0-rc.1-macos-arm64) |
| Linux · x86-64 | [catchall-0.1.0-rc.1-linux-x64](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.1/catchall-0.1.0-rc.1-linux-x64) |
| Linux · ARM64 | [catchall-0.1.0-rc.1-linux-arm64](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.1/catchall-0.1.0-rc.1-linux-arm64) |
| Windows · x64 | [catchall-0.1.0-rc.1-windows-x64.exe](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.1/catchall-0.1.0-rc.1-windows-x64.exe) |

在下载目录[核对 SHA-256](docs/releases.md#校验与升级)，将程序放进空目录，重命名为 `catchall`（Windows 用 `catchall.exe`）。macOS 和 Linux 执行 `chmod +x ./catchall`，再运行 `./catchall --version`。Windows 在 PowerShell 中运行 `./catchall.exe --version`。显示 `catchall 0.1.0-rc.1` 即可使用。

macOS 预览版未经 Developer ID 签名和公证，系统可能阻止打开。可改用下面的源码入口。请保留仓库里的同名启动脚本。

## 快速开始

Mac 安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，iPhone 安装 [WireGuard](https://www.wireguard.com/install/)。让手机和 Mac 连到可互访的同一网络。

```sh
git clone https://github.com/WYK15/catchAll.git
cd catchAll
./start.command
```

以后可直接双击 `start.command`。如只想转发指定地址，参见[独立模式](docs/desk.md#其他启动方式)。

1. 保持终端开启。在 iPhone 的 WireGuard 中扫描 Mac 配对页的二维码，保存并开启隧道。二维码含私钥，请勿分享。
2. 在 Mac 配对页点「打开抓包窗口」。用 iPhone Safari 访问 `http://192.0.2.1/`，发送默认消息。
3. 在抓包窗口选中暂停的 `POST /echo`，点 **Resume**。手机收到含 `message=before` 的响应，说明抓包和断点已生效。

默认只显示 HTTPS 连接信息。[查看 HTTPS 正文](docs/desk.md#解密-https-请求)需要安装证书并选择解密目标。结束时关闭手机隧道，在终端按 Control-C。

## 离线分析

在程序所在目录运行以下命令，把 `sample.mitm` 换成自己的文件。Windows 使用 `./catchall.exe`。macOS 也可直接在源码目录运行，首次执行由 uv 安装依赖。

```sh
./catchall session info ./sample.mitm
./catchall analyze errors --file ./sample.mitm
```

第一条返回记录数和时间范围，第二条列出失败的请求与连接。CLI 输出 JSON。

## 使用指南

| 任务 | 文档 |
| --- | --- |
| 搜索、解密、阻断、重放、保存会话或排查配对问题 | [抓包台](docs/desk.md) |
| 查询实时流量、对比文件、授权录制或修改规则 | [CLI](docs/cli.md) |
| 让 Agent 根据自然语言任务调用 CLI | [安装 catchall-mitm Skill](docs/cli.md#在-agent-中使用) |
| 给客户端开放只读查询，限制可读取的文件 | [配置 MCP](docs/mcp.md) |
| 了解源码结构、搭建开发环境或运行回归测试 | [架构](docs/architecture.md) · [开发与测试](docs/development.md) |
| 构建单文件程序、验收平台兼容性或发布版本 | [构建与发布](docs/releases.md) |

仅分析获准访问的流量。抓包文件和查询结果可能包含敏感信息，分享前请复核。

[MIT License](LICENSE) · 抓包引擎 [mitmproxy](https://github.com/mitmproxy/mitmproxy) · 二维码 [Segno](https://github.com/heuer/segno)
