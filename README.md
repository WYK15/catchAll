# catchAll

在 Mac 上调试 iPhone 发出的 HTTP 和 HTTPS 请求。iPhone 通过 WireGuard 把流量发到 Mac，在本机浏览器里查看请求、设置断点、编辑或原样放行。普通 iPhone 即可使用，无需越狱或配置 Wi-Fi HTTP 代理。

## 快速开始

准备一台 Mac 和一台装有 WireGuard 的 iPhone。手机需要能访问 Mac 的局域网地址，两者通常连接同一个 Wi-Fi。在 Mac 上安装 Node.js 20 或更高版本和 uv。首次启动时，uv 按仓库内的锁文件安装 Python 依赖。[WireGuard 客户端](https://www.wireguard.com/install/) · [Node.js](https://nodejs.org/) · [uv](https://docs.astral.sh/uv/getting-started/installation/)

普通 iPhone 可从 App Store 安装 WireGuard。仓库另附一份供 TrollStore 设备使用的 WireGuard 1.0.16（构建 27）安装包，已移除 App Store 个人授权记录。此副本尚未做真机安装验证。[下载 .tipa 安装包](https://github.com/WYK15/catchAll/raw/refs/heads/main/assets/WireGuard-1.0.16.tipa) · [WireGuard 许可证](assets/WireGuard-LICENSE.txt)

```sh
git clone https://github.com/WYK15/catchAll.git
cd catchAll
./run1-启动关键词服务.command
```

1. Mac 会打开配置页。在「iPhone 配对」中查看二维码，用 iPhone 的 WireGuard 扫码，保存并开启隧道。二维码包含客户端私钥，请只在测试设备上使用。当前配置供一台设备在线，换手机前先关闭原设备的隧道。
2. 回到 Mac 的「HTTPS Proxy」，保持关键词为空，点「打开抓包窗口」。在 iPhone 的 Safari 打开 `http://192.0.2.1/`，发送默认消息。这是 catchAll 在隧道内提供的 HTTP 演示页，可直接验证配对和断点。
3. 在抓包窗口选中暂停的 `POST /echo`，点 **Resume**。手机会收到含有 `message=before` 的响应。要试编辑，再发送一次，在 **Request → Edit** 中改正文，点 **Done → Resume**，查看手机收到的结果。

使用期间保持启动终端开启。关闭浏览器后，可从 `~/Library/Application Support/MacPacketLab/关键词配置.html` 重新打开配置页。结束时在终端按 Control-C，并关闭手机隧道。

## 查看 HTTPS 请求

开启隧道后，在 iPhone 的 Safari 打开 `http://192.0.2.1/ca.cer`，下载并安装本机抓包证书。前往「设置 → 通用 → 关于本机 → 证书信任设置」，对该根证书开启完全信任。每台设备需要单独配置。启用证书固定的 App 可能拒绝连接。[Apple 的证书信任说明](https://support.apple.com/zh-cn/102390) · [mitmproxy 的证书说明](https://docs.mitmproxy.org/stable/concepts/certificates/)

回到「HTTPS Proxy」填写域名关键词。可先填 `192.0.2.1`，在 iPhone 访问 `https://192.0.2.1/` 来验证证书。修改关键词后，对新建立的 HTTPS 连接生效。

| 关键词 | Mac 如何处理新的 HTTPS 连接 |
| --- | --- |
| 留空 | 全部透传。 |
| `example` | 对域名或目标 IPv4 地址中含有该文字的连接尝试解密，忽略大小写。其余透传。 |
| `*` | 尝试解密全部经过隧道的新 HTTPS 连接。 |

关键词服务生成的隧道将 IPv4 路由设为 `0.0.0.0/0`。改关键词只需在 Mac 上操作，iPhone 无需重新扫码。IPv6 沿用原网络。换用新的 Mac 端点或从分流模式切换到全 IPv4 模式时，需要重新导入配置。

## 设置断点

在「HTTPS Proxy → 断点规则」点「添加断点」。勾选「请求」或「响应」，按需填写 Method、Protocol、Host、Port、Path、Query。字段留空表示任意。Host、Path、Query 中的 `*` 匹配任意长度的文字。两种阶段都勾选时，一笔请求可分别暂停两次。HTTPS 断点要求连接已成功解密。规则保存在本次会话中，重启会恢复默认演示断点。

## 其他启动方式

先退出正在运行的实例。下面的独立抓包台启动方式会打开配对页，并提供「在 Mac 上试发请求」入口，可以先在 Mac 上验证断点。

| 命令 | 隧道路由 |
| --- | --- |
| `./run2-启动抓包台.command` | 仅演示地址 `192.0.2.1`。 |
| `./run2-启动抓包台.command --host api.dev.example.com` | 演示地址和启动时解析出的目标 IPv4。多个域名可重复传入 `--host`。 |
| `./run2-启动抓包台.command --all` | 全部 IPv4，并对经过隧道的新 HTTPS 连接尝试解密。 |

两种启动命令都可用 `--endpoint` 指定手机能够访问的 Mac IPv4 地址，用 `--state-dir` 指定独立的配对和证书目录。分流模式下，手机若解析到其他 IP，连接会沿用原网络。

## 排查连接

- **手机打不开演示页**。先确认隧道已启用，Mac 服务仍在运行，手机可通过 UDP 51820 访问配对页显示的端点。访客 Wi-Fi 的设备隔离可能阻止手机访问 Mac。
- **HTTP 正常，HTTPS 看不到正文**。先用上面的 `https://192.0.2.1/` 验证关键词和证书，再检查目标域名、是否建立了新连接，以及 App 是否接受抓包证书。
- **启动提示端口占用**。两种启动方式共用本机抓包窗口 18765、演示入口 18766 和 UDP 51820。关键词服务另外使用本机端口 18767。先退出已有实例。
- **本机文件**。WireGuard 密钥和抓包 CA 保存在当前用户的 `~/Library/Application Support/MacPacketLab/`。抓包记录保存在当前会话中，可在退出前从 mitmweb 导出。

## 运行测试

在装有 Google Chrome 的 macOS 上先退出抓包服务，再执行下面的命令。测试通过正常启动入口运行一个使用临时密钥和证书的实例，驱动浏览器检查关键词、配对页面和断点放行。GitHub Actions 使用相同的测试。

```sh
uv lock --check --script desk.py
uv run --no-project --script tests/smoke.py
```

抓包引擎使用 mitmproxy，二维码由 Segno 生成。catchAll 自身代码采用 MIT 许可证。[mitmproxy](https://github.com/mitmproxy/mitmproxy) · [Segno](https://github.com/heuer/segno) · [LICENSE](LICENSE)
