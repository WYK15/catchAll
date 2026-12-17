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

1. Mac 会打开「iPhone 配对」页。用 iPhone 的 WireGuard 扫码，保存并开启隧道。二维码包含客户端私钥，请只在测试设备上使用。当前配置供一台设备在线，换手机前先关闭原设备的隧道。
2. 在配对页点「打开抓包窗口」。在 iPhone 的 Safari 打开 `http://192.0.2.1/`，发送默认消息。这是 catchAll 在隧道内提供的 HTTP 演示页，可直接验证配对和断点。
3. 在抓包窗口选中暂停的 `POST /echo`，点 **Resume**。手机会收到含有 `message=before` 的响应。要试编辑，再发送一次，在 **Request → Edit** 中改正文，点 **Done → Resume**，查看手机收到的结果。

使用期间保持启动终端开启。关闭浏览器后，可从 `~/Library/Application Support/MacPacketLab/关键词配置.html` 重新打开配对页。结束时在终端按 Control-C，并关闭手机隧道。

## Tools 菜单

实时抓包窗口顶部的 Tools 可打开 SSL Proxying、Breakpoints、Block List、Find in Session、关注列表和 iPhone 证书。规则旁显示启用条数或暂停状态。窗口宽度超过 850 像素时，顶部还提供 Breakpoints 快捷入口。

聚焦 Tools 后按 ↓ 展开菜单，用 ↑ 或 ↓ 选择，按 Enter 打开，按 Esc 关闭。

## 查看连接和搜索

用 `run1` 启动后，抓包窗口默认显示隧道内全部明文 HTTP 请求和 HTTPS 连接。修改 SSL 规则时，只有需要在解密和透传之间切换的连接会断开，正在传输的请求可能中断。App 重连后按新规则处理。已有记录、窗口搜索和断点规则保持不变。

| 功能 | 无启用规则 | 按关键词启用 `example` 和 `api.test` | 启用 `*` |
| --- | --- | --- | --- |
| 明文 HTTP 请求 | 全部 | 全部 | 全部 |
| HTTPS 连接记录 | 全部 | 全部 | 全部 |
| 尝试解密 HTTPS | 关闭 | 域名或目标 IPv4 包含任一关键词，忽略大小写 | 全部 |
| 窗口 Search | 独立过滤 | 独立过滤 | 独立过滤 |

每条加密连接占一行，同一连接上的多次请求可共用这一行。列表左侧以 `HTTPS 透传 · 域名` 标识目标端口为 443 的 TLS 或 QUIC 透传连接，协议按端口推定。其他端口保留 TLS 或 QUIC 标识。域名取自 SNI，缺失时显示目标 IP。`Path` 显示两端地址和端口。`Size` 是客户端双向传输的总字节数，包含握手。`Start time` 和 `Time` 分别显示开始时间和耗时。选中连接后，可在 `Connection` 和 `Timing` 查看详情。

透传时只记录连接信息和流量大小，路径、请求头和正文保持加密。解密成功后，每个 HTTP 请求会另列一行。在 `Flow List → Search` 输入 `example` 可同时查找请求和连接，也可以输入目标 IP。清空搜索即可恢复全部记录。点「待处理」可单独查看被断点暂停的请求和响应，包括被搜索条件隐藏的记录。

实时窗口默认按 Sequence 展示。切到 Structure 可按域名和路径逐层展开，点击具体请求打开详情。右键请求或域名选 Focus，关注的域名排在前面，其余收进 Other Hosts。勾选 Focused 只显示关注项，在「关注列表」中可取消关注。关注列表保存在本机浏览器。Save filtered 使用 Search 条件。

## Find in Session

在实时请求列表或只读历史页点「Find in Session…」，也可在输入框外按 `⌘F` 或 `Ctrl+F`。输入关键词后按回车开始查找。

- Scope 选择 Session 可查整个会话，包括列表筛选隐藏的记录。Selected 查打开窗口时选中的 HTTP 请求。Path 按完整路径匹配，例如 `/api/*`，忽略查询串。
- Include 可单独选择请求 URL、请求头、请求正文、响应头和响应正文。HTTPS 透传记录缺少这些内容。
- 默认忽略大小写。`*` 匹配任意长度，`?` 匹配一个字符，用反斜线转义。Regular expression 使用 JavaScript 正则，Case sensitive 区分大小写，Whole words 匹配完整单词。
- Previous 和 Next 在高亮片段间切换。单击选中结果，双击或在结果上按 Enter 跳转。查找窗口保留关键词、列表和选中项，可拖动标题栏移动，点「关闭」退出。实时窗口会进入 Flow List 的 Sequence 视图，定位并高亮对应请求，展开命中的请求或响应详情。跳转时退出 Focused 和待处理视图，若目标被 Search 隐藏则清空搜索条件。每次最多显示 1000 项，查找期间可点「停止」。最近 10 个查找词保留到当前页面关闭或刷新。

## Block List

右键请求选 Block Host 屏蔽整个主机，或选 Block URL 预填协议、域名、端口和路径，默认忽略查询参数。检查范围后点「保存」。在顶部「Tools → Block List → 添加规则」也能手动输入，Host 支持每行一个域名或 IPv4，其他字段可留空。整组规则共用一个阻断方式和总开关。双击规则文字可编辑。

- `api.example.com` 匹配该主机，`*.example.com` 匹配子域名。`*` 匹配任意长度，`?` 匹配单个字符。Path 和 Query 区分大小写，Query 填问号后面的内容。
- 默认断开连接。透传 HTTPS 可按可见的 SNI 或目标 IP 和端口阻断。按路径或查询参数匹配、返回 HTTP 403 需要可读的 HTTP 请求。选择 403 时，命中主机级规则的透传连接会断开。
- Block List 优先于表单断点，暂停抓取时仍生效。录制时命中项的 Comment 显示 Blocked。Options 中手写的 mitmproxy `block_list` 独立生效。

在 Request 详情中，上下拖动请求头和正文之间的分隔条可调整高度，双击分隔条可恢复默认高度。两个区域可以独立滚动。

Request 正文选择 `View → Auto` 时，即使缺少 Content-Type 或标为纯文本、表单，完整的 JSON 对象和数组也会自动缩进显示。选择 `Raw` 可查看原文。显示格式不会改变发送的请求体。

## 暂停、保存和打开抓包

`run1` 默认开始抓取。点击顶部「暂停抓取」，手机流量继续转发，SSL 规则保持生效，停止记录新请求和新连接，也不触发新断点。已记录的请求仍可收到响应，已暂停的断点仍需点 Resume 放行。点「开始抓取」继续记录，暂停期间的请求不会补录。所有实时窗口共用同一个开关。

- 点击 Capture 右侧的 `Clear` 或 Flow 工具栏的 `Delete All` 会立即清空当前服务的全部记录和事件日志，包括被搜索隐藏的记录。已保存的文件不受影响。
- `File → Save` 保存当前全部记录，文件名按 Mac 本地时间生成，例如 `20261214_153020.mitm`。
- `File → Save filtered` 只保存当前搜索匹配的记录。
- `File → Open...` 在新的浏览器标签页中只读查看历史文件。可以打开多个文件，各自搜索、查看请求和响应，实时窗口继续抓取。

`.mitm` 是 mitmproxy 原生格式。文件可能包含已解密的正文和身份信息，请妥善保管。退出服务前请手动保存需要保留的记录。

## 重放请求

在 `run1` 抓取期间选中已完成的 HTTP 或已解密的 HTTPS 请求，点击 `Flow → Replay`。每次重放都会实际发送请求，并按新的请求时间单独列出，原请求和响应保留。搜索条件和排序仍然生效。重放提交类请求可能重复执行操作。

## 解密 HTTPS 请求

从 Tools 打开 SSL Proxying 或 Cert 会显示独立弹窗。点「关闭」或按 Esc 返回当前抓包视图。

开启 WireGuard 隧道后，点「Tools → Cert · iPhone 证书」。用 iPhone 相机扫描证书二维码，在 Safari 中允许下载。8 分钟内打开「设置 → 已下载描述文件」，点「安装」并按提示确认。

也可在 Safari 手动打开 `http://192.0.2.1/ca.cer` 下载。安装后前往「设置 → 通用 → 关于本机 → 证书信任设置」，对该根证书开启完全信任。每台设备需要单独配置。启用证书固定的 App 可能拒绝连接。[Apple 的证书信任说明](https://support.apple.com/zh-cn/102390) · [mitmproxy 的证书说明](https://docs.mitmproxy.org/stable/concepts/certificates/)

在「Tools → SSL Proxying」的 Include 添加解密目标，在 Exclude 添加始终透传的例外。排除优先，关闭总开关后全部透传。新规则默认完整匹配 Host，支持 `*` 和 `?`，Port 留空匹配任意端口。选「包含关键词」可按域名或目标 IPv4 的部分文字匹配。旧版规则继续按关键词匹配。右键列表中的域名或请求可预填规则。

验证证书时，添加并启用 `192.0.2.1`，在 iPhone 访问 `https://192.0.2.1/`。

关键词服务生成的隧道将 IPv4 路由设为 `0.0.0.0/0`。改关键词只需在 Mac 上操作，iPhone 无需重新扫码。IPv6 沿用原网络。换用新的 Mac 端点或从分流模式切换到全 IPv4 模式时，需要重新导入配置。

## 设置断点

点「Tools → Breakpoints」打开独立设置窗口。按方法、地址或暂停阶段筛选规则，双击规则文字即可编辑。关闭「启用断点」可暂停全部表单规则并保留各条勾选状态。

点「添加断点」，或右键请求选 Breakpoints 预填条件。勾选「请求」或「响应」，按需填写 Method、Protocol、Host、Port、Path、Query。字段留空表示任意。Host、Path、Query 中的 `*` 匹配任意长度的文字。两种阶段都勾选时，一笔请求可分别暂停两次。HTTPS 断点要求连接已成功解密。

`run1` 自动保存 SSL、Block List 和 Breakpoints 表单的最新规则，包含启停状态和断点阶段。默认存放在 `~/Library/Application Support/MacPacketLab/` 下的 `ssl-rules.json`、`block-list.json` 和 `breakpoints.json`。删除全部断点后，重启仍为空。手写的 Intercept 表达式不在保存范围内。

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
- **HTTP 正常，HTTPS 看不到正文**。检查 SSL 中是否勾选了匹配目标域名的规则，再用上面的 `https://192.0.2.1/` 验证证书，并确认 App 已重连且接受抓包证书。
- **启动提示端口占用**。两种启动方式共用本机抓包窗口 18765、演示入口 18766 和 UDP 51820。关键词服务另外使用本机端口 18767。先退出已有实例。
- **本机文件**。WireGuard 密钥和抓包 CA 保存在当前用户的 `~/Library/Application Support/MacPacketLab/`。抓包记录保存在当前会话中，可在退出前从 mitmweb 导出。

## 运行测试

在装有 Google Chrome 的 macOS 上先退出抓包服务，再执行下面的命令。`smoke.py` 通过正常启动入口检查关键词、配对页面和断点放行。`traffic.py` 使用本地回环流量和临时证书验证连接显示、解密范围和搜索，无需连接手机。GitHub Actions 使用相同的测试。

```sh
uv lock --check --script desk.py
node --check server.mjs && node --check breakpoint-editor.js && node --check ssl-tab.js && node --check block-list.js && node --check navigator.js && node --check history.js && node --check find-session.js && node --check find-worker.js
uv run --no-project --script tests/smoke.py
uv run --no-project --script tests/traffic.py
```

抓包引擎使用 mitmproxy，二维码由 Segno 生成。catchAll 自身代码采用 MIT 许可证。[mitmproxy](https://github.com/mitmproxy/mitmproxy) · [Segno](https://github.com/heuer/segno) · [LICENSE](LICENSE)
