# catchAll

在 macOS、Linux 或 Windows 上查看和调试 iPhone 的网络请求。手机通过 WireGuard 转发流量，你可以在浏览器里搜索请求、按域名解密 HTTPS、设置断点、修改并放行请求，或保存为 `.mitm` 文件。

已有抓包文件可直接[离线分析](#离线分析)。AI Agent 可以通过 [Skill](docs/cli.md#在-agent-中使用) 调用 CLI，也可以通过 [MCP](docs/mcp.md) 只读查询。

## 下载安装

在 [v0.1.0-rc.2 预览版](https://github.com/WYK15/catchAll/releases/tag/v0.1.0-rc.2) 下载对应系统的单文件程序和 [SHA256SUMS](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.2/SHA256SUMS)。程序内含抓包台、CLI 和只读 MCP 服务，无需安装 Python、uv 或 Node.js。

| 系统 | 下载文件 |
| --- | --- |
| macOS · Apple Silicon | [catchall-0.1.0-rc.2-macos-arm64](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.2/catchall-0.1.0-rc.2-macos-arm64) |
| Linux · x86-64 | [catchall-0.1.0-rc.2-linux-x64](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.2/catchall-0.1.0-rc.2-linux-x64) |
| Linux · ARM64 | [catchall-0.1.0-rc.2-linux-arm64](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.2/catchall-0.1.0-rc.2-linux-arm64) |
| Windows · x64 | [catchall-0.1.0-rc.2-windows-x64.exe](https://github.com/WYK15/catchAll/releases/download/v0.1.0-rc.2/catchall-0.1.0-rc.2-windows-x64.exe) |

在下载目录[核对 SHA-256](docs/releases.md#校验与升级)，将程序放进空目录，重命名为 `catchall`（Windows 用 `catchall.exe`）。macOS 和 Linux 执行 `chmod +x ./catchall`，再运行 `./catchall --version`。Windows 在 PowerShell 中运行 `./catchall.exe --version`。显示 `catchall 0.1.0-rc.2` 即可使用。

预览版未做 macOS Developer ID 签名和公证，也未做 Windows 代码签名。系统可能阻止运行，可改用[源码入口](docs/development.md)。从 rc.1 升级时先关闭旧实例和 MCP 客户端，保留原状态目录。

## 快速开始

在程序所在目录运行以下命令。Windows PowerShell 将 `./catchall` 换成 `./catchall.exe`。

```sh
./catchall start --confirm --browser
```

默认启动完整抓包台，手机开启隧道后会转发全部 IPv4 流量。只想试用演示地址时，在命令末尾加 `--standalone`，进入[独立模式](docs/desk.md#其他启动方式)。在另一个终端运行 `./catchall status` 可查看当前模式和录制状态。

在 iPhone 安装 [WireGuard](https://www.wireguard.com/install/)，让手机和电脑连接到可互访的同一网络。

1. 保持终端开启。在 iPhone 的 WireGuard 中扫描电脑配对页的二维码，保存并开启隧道。二维码含私钥，请勿分享。
2. 在电脑配对页点「打开抓包窗口」。用 iPhone Safari 访问 `http://192.0.2.1/`，发送默认消息。
3. 在抓包窗口选中暂停的 `POST /echo`，点 **Resume**。手机收到含 `message=before` 的响应，说明抓包和断点已生效。

默认只显示 HTTPS 连接信息。[查看 HTTPS 正文](docs/desk.md#解密-https-请求)需要安装证书并选择解密目标。结束时关闭手机隧道，在终端按 Control-C。

四个平台均通过本机回环测试。本次验收未覆盖 iPhone 真机配对，详见[平台范围](docs/releases.md#选择平台)。

## 离线分析

在程序所在目录运行以下命令，把 `sample.mitm` 换成自己的文件。Windows 使用 `./catchall.exe`。无需启动抓包台。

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
