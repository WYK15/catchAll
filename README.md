# catchAll

在 Mac 上查看和调试 iPhone 的网络请求。手机通过 WireGuard 把流量发到 Mac，你可以在浏览器里搜索请求、按域名解密 HTTPS、设置断点、修改并放行请求，或将会话保存为 `.mitm` 文件。无需越狱或配置 Wi-Fi HTTP 代理。

已有抓包文件？直接用 [CLI 离线分析](#离线分析) 或 [MCP](docs/mcp.md)，无需连接手机或启动抓包台。

## 快速开始

Mac 安装 [Node.js 20+](https://nodejs.org/) 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)，iPhone 安装 [WireGuard](https://www.wireguard.com/install/)。让手机和 Mac 连到可互访的同一网络。

```sh
git clone https://github.com/WYK15/catchAll.git
cd catchAll
./启动抓包台.command
```

以后可直接双击 `启动抓包台.command`。如只想转发指定地址，参见[独立模式](docs/desk.md#其他启动方式)。

1. 保持终端开启。在 iPhone 的 WireGuard 中扫描 Mac 配对页的二维码，保存并开启隧道。二维码含私钥，请勿分享。
2. 在 Mac 配对页点「打开抓包窗口」。用 iPhone Safari 访问 `http://192.0.2.1/`，发送默认消息。
3. 在抓包窗口选中暂停的 `POST /echo`，点 **Resume**。手机收到含 `message=before` 的响应，说明抓包和断点已生效。

默认只显示 HTTPS 连接信息。[查看 HTTPS 正文](docs/desk.md#解密-https-请求)需要安装证书并选择解密目标。结束时关闭手机隧道，在终端按 Control-C。

## 离线分析

在 macOS 项目目录下，把 `sample.mitm` 换成自己的抓包文件。首次执行时 uv 会安装依赖。

```sh
./catchall session info ./sample.mitm
./catchall analyze errors --file ./sample.mitm
```

第一条返回记录数和时间范围，第二条列出失败的请求与连接。CLI 输出 JSON。使用单文件程序时，将 `./catchall` 换成对应程序路径。

## 使用指南

| 任务 | 文档 |
| --- | --- |
| 搜索、解密、阻断、重放、保存会话或排查配对问题 | [抓包台](docs/desk.md) |
| 查询实时流量、对比文件、授权录制或修改规则 | [CLI](docs/cli.md) |
| 让 Agent 根据自然语言任务调用 CLI | [安装 catchall-mitm Skill](docs/cli.md#在-agent-中使用) |
| 给客户端开放只读查询，限制可读取的文件 | [配置 MCP](docs/mcp.md) |
| 构建单文件程序、验收平台兼容性或发布版本 | [构建与发布](docs/releases.md) |

仅分析获准访问的流量。抓包文件和查询结果可能包含敏感信息，分享前请复核。

[MIT License](LICENSE) · 抓包引擎 [mitmproxy](https://github.com/mitmproxy/mitmproxy) · 二维码 [Segno](https://github.com/heuer/segno)
