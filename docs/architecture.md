# 项目结构

应用代码位于 [src/catchall](../src/catchall/)。根目录保留源码命令 `./catchall` 和 Mac 双击入口 `start.command`。两个入口都通过 uv 使用同一个 Python 项目。浏览器负责运行前端 JavaScript，抓包台运行时无需 Node.js。

## 启动与退出

```text
start.command ──→ cli.launch.desktop ───────┐
./catchall start ──→ cli.main ──────────────┴→ cli.launch.launch
                                                ↓
                                           engine.runtime
                                           ├─ WebMaster + WireGuard
                                           ├─ 本机控制服务
                                           └─ 完整模式配对服务
```

单文件和源码 CLI 均默认前台运行，需 `--confirm`，加 `--browser` 才自动打开浏览器。双击入口默认打开浏览器。两个入口都能用 `--standalone` 选择独立模式。单文件程序自 rc.2 起包含完整引擎，详见[平台范围](releases.md#选择平台)。

[运行时](../src/catchall/engine/runtime.py) 先锁定状态目录，配置抓包引擎与插件，再启动监听。CLI 等本机控制服务和配对页就绪后输出一行 JSON。Ctrl+C 或经授权的停服命令触发清理。配对入口和本机控制通道随进程退出清理，密钥、规则和用户保存的会话继续保留。

| 项目 | 完整模式 | 独立模式 |
| --- | --- | --- |
| 默认转发 | 全部 IPv4，按 SSL 规则解密 | 仅演示地址，可指定额外主机或全部 IPv4 |
| 配对 | 本机随机路径和临时入口 `关键词配置.html` | 本地生成 `连接设备.html` |
| 功能 | 连接摘要、录制控制、持久化规则 | 基础抓包、演示和查询 |

Web、演示、完整模式配对服务分别使用回环端口 18765、18766、18767。手机通过 UDP 51820 访问 WireGuard。两种模式共用端口，不能同时启动。状态目录隔离文件，不隔离端口。

## 修改功能时从哪里开始

| 任务 | 主要模块 | 需要一起核对 |
| --- | --- | --- |
| 新增命令或参数 | [命令语法](../src/catchall/protocol/) 和 [CLI](../src/catchall/cli/) | 控制服务只解析允许的调用，启动与 MCP 入口不能经控制通道递归调用 |
| 查询、统计与脱敏 | [共享查询入口](../src/catchall/operations.py)、[分析](../src/catchall/analysis/) | 离线读取走 [sessions](../src/catchall/sessions/)，实时查询由服务端执行同一分析逻辑 |
| 本机控制和写权限 | [control](../src/catchall/control/)、[平台相关代码](../src/catchall/platforms/) | 新写操作须同时验证启动授权、调用确认、目标范围与审计 |
| 转发、连接、配对和重放 | [engine](../src/catchall/engine/) | 连接和 HTTP 请求分开统计，暂停录制仍须转发与阻断 |
| 规则编辑与保存 | [rules](../src/catchall/rules/)、[抓包台设置](../src/catchall/engine/capture.py) | Web 和 CLI 共用规则更新逻辑，旧版本不能覆盖新配置 |
| 浏览器界面或接口 | [路由](../src/catchall/web/routes.py)、[处理器](../src/catchall/web/handlers/)、[前端资源](../src/catchall/web/static/) | 页面模板在 [templates](../src/catchall/web/templates/)，新增浏览器模块需登记到[资源清单](../src/catchall/web/resources.py) |
| Agent 接入 | [MCP](../src/catchall/mcp/)、[Skill](../skills/catchall-mitm/SKILL.md) | MCP 工具按来源开放，参数经过白名单与共享语法校验，不继承写权限 |

## 兼容约定

- 前端保留既有 URL。`/ssl-tab.js` 映射到 `js/app.js`，`/find-worker.js` 映射到 `workers/search-worker.js`。历史文件和实时窗口复用搜索逻辑。
- 完整模式配对服务由 Tornado 在引擎事件循环中运行。浏览器通过同源接口获取配对配置，写入时校验来源、请求类型和长度。带随机路径的 URL 不能出现在访问日志里。
- CLI、MCP 和离线文件读取不应在导入时加载实时引擎。保留旧的 `doctor` 环境字段，`node: false` 不影响抓包。
- 应用模板、脚本和样式随包分发。运行数据必须写入状态目录，不能写入安装目录。用户传入的相对路径以调用位置为准。

## 本机状态与实例锁

macOS 继续使用用户目录中的 `Library/Application Support/MacPacketLab`。Linux 使用 `$XDG_STATE_HOME/catchall`，变量为空或为相对路径时使用用户目录中的 `.local/state/catchall`。Windows 使用 `%LOCALAPPDATA%\catchAll`。CLI 和 MCP 的 `--state-dir` 指向同一目录。

优先让程序创建目录。已有目录在 Unix 上须归当前用户所有且组和其他人无权限，在 Windows 上须归当前用户所有，仅允许本人、系统和管理员访问。程序不会修改已有目录的 ACL。实例锁跟随进程持有的文件句柄，退出后可复用目录，无需删除锁文件。导出拒绝设备名、备用数据流和目录路径，同名文件不会被覆盖。

## 本机通信

macOS 和 Linux 根据用户 ID 和状态目录在系统临时目录下定位私有 Unix socket，检查目录属主与权限。MCP 客户端可能过滤环境变量，因此地址不依赖 `XDG_RUNTIME_DIR`。自定义 `XDG_STATE_HOME` 时请给 MCP 显式指定同一个 `--state-dir`。Windows 使用仅限当前用户的本机命名管道，拒绝远程客户端，连接方也会检查管道属主。Windows 适配依赖 CPython 3.12 的 Proactor 实现，升级 Python 时需重跑并发、大响应和退出测试。控制协议仍是每连接一条 JSON 请求和一条响应，控制服务不监听 TCP。
