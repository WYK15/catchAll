# 命令行与 Agent

在 macOS 上安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，从项目根目录使用 `./catchall`。命令复用抓包台的 uv 锁文件，默认返回 JSON。成功时读取 `data`，失败时查看 `error.code`。以下示例中提取 JSON 字段的小脚本需要 Python 3。

如需只读工具，可直接[配置 MCP](mcp.md)。使用[单文件程序](releases.md#本地构建)时，把示例中的 `./catchall` 换成可执行文件路径，跳过 uv 安装。已发布的 rc.1 不能启动抓包台。当前源码及其构建的单文件程序共用启动入口，Windows 使用 `./dist/catchall.exe`，也可用 `uv run --locked catchall` 调用源码。

| 想做的事 | 从这里开始 |
| --- | --- |
| 安装 Skill 或迁移旧版 | [在 Agent 中使用](#在-agent-中使用) |
| 查看已保存的抓包或对比两次操作 | [离线分析](#离线分析) |
| 找到刚才在手机上操作时发出的请求 | [实时分析](#实时分析) |
| 读懂筛选、分页、脱敏和耗时统计 | [如何读查询结果](#如何读查询结果) |
| 暂停录制、保存会话或停止服务 | [授权控制抓包台](#授权控制抓包台) |
| 调整规则、处理断点或重放请求 | [规则管理和单条请求操作](#规则管理和单条请求操作) |

## 在 Agent 中使用

1. 将完整的 [catchall-mitm](../skills/catchall-mitm/SKILL.md) 目录放入客户端的技能目录，保留 `agents/`、`references/` 和 `examples/`。这一项涵盖实时抓包和离线分析，无需配置 `AGENTS.md`。从旧版迁移时，在客户端停用旧的 `catchall` 和 `mitm-analysis`，将显式调用改为 `$catchall-mitm`。终端命令仍为 `./catchall`。
2. 让 Agent 在项目根目录执行 `./catchall doctor`。单独复制 Skill 不会安装 CLI。当 `data.offline` 为 `true` 时即可分析文件，`data.running` 为 `false` 表示在所选状态目录下未连接到实时服务。
3. 可以直接问“帮我分析 `./sample.mitm` 里失败的请求，列出状态码和记录 ID”，也可以用 `$catchall-mitm` 显式指定。把文件名换成已授权的抓包文件。实时任务请说明状态目录，无需提供配对二维码或网页访问地址。

用 `doctor` 可查看平台、架构、是否打包、通信方式和状态目录是否存在。它不创建目录或启动服务。`engine` 检查原生模块能否定位，`resources` 检查主要网页资源，实际运行需用 `start` 验证。Linux 无图形桌面时跳过自动打开浏览器，仍可用 CLI 控制。

## 离线分析

历史文件在本机逐条读取，无需启动服务，不会导入实时窗口。文件路径相对执行命令时的工作目录。先把示例文件名换成实际文件，再从列表中取出记录 ID 替换 `FLOW_ID`。用 `flows`、`connections` 或 `analyze` 查询历史文件时，每次都要带上 `--file`，省略它会查询实时会话。

```sh
./catchall session info ./sample.mitm
./catchall flows list --file ./sample.mitm --method POST --fields id,path,status,duration_ms
./catchall flows get FLOW_ID --file ./sample.mitm --include request.query,response.body --max-bytes 4096
./catchall flows search 'example' --in response.body --file ./sample.mitm
./catchall analyze endpoints --file ./sample.mitm
./catchall analyze hosts --file ./sample.mitm
./catchall analyze errors --file ./sample.mitm
./catchall analyze slow --file ./sample.mitm --min-duration 500
./catchall analyze duplicates --file ./sample.mitm
```

对比两份文件时，第一份是基准。结果列出新增、消失和统计发生变化的接口。即使统计相同，正文也可能不同。

```sh
./catchall session compare ./before.mitm ./after.mitm
```

## 如何读查询结果

以下说明同时适用于实时和离线查询。

- `flows list` 包含 HTTP 和连接记录，`connections list` 只列非 HTTP 记录。列表每页默认 20 项，最多 200 项。保持筛选不变，把 `data.next_cursor` 传给 `--cursor` 继续读取。实时结果可能随抓包变化。时间支持 ISO 8601 或相对命令执行时间（即使读取历史文件）的 `30s`、`5m`、`2h`、`1d`。主机和路径支持通配符。路径不含查询串。
- `flows search` 在脱敏结果中忽略大小写查找文字，每条记录每个字段返回第一个命中片段。可用字段为 `url`、`request.query`、`request.headers`、`request.body`、`response.headers`、`response.body`。详情使用 `--include` 指定后五种字段，或用 `request`、`response` 展开，`timing` 返回时间信息。每字段默认最多 8192 字节，上限 65536。
- 正文支持 UTF-8 JSON 对象和数组、表单、部分纯文本及 gzip、deflate 压缩。原始或解压数据超过 1 MiB、未收到响应、格式不支持时，查看 `unavailable` 或搜索的 `skipped_fields`。截断字段列在 `truncated` 中。脱敏按字段名和文本特征匹配，仍可能含业务隐私，请限制查询范围并在分享前复核。
- `errors` 包括引擎错误和 HTTP 状态码大于或等于 400 的响应。`slow` 按 HTTP 请求开始至响应结束的耗时倒序排列。`duplicates` 汇总同协议、主机、端口、方法和脱敏路径的重复调用，不判断参数或正文相同。`compare` 对比两份文件的 HTTP 接口增减、次数、状态码、错误数、响应字节和平均耗时。可根据 `sample_flow_ids` 回查各自文件。
- 失败时进程返回非零，读取 `error.code`。常见情况包括 `SERVICE_NOT_RUNNING`、`MARK_EXPIRED`、`WAIT_TIMEOUT`、`CONTENT_ENCRYPTED` 和 `INVALID_SESSION_FILE`。使用 `./catchall flows list --help` 等命令查看选项。

## 实时分析

使用 `./start.command` 启动后，在另一个终端执行 `./catchall status`。如果指定过 `--state-dir`，每条实时命令都要使用同一目录。命令通过本机 Unix socket 连接，不新增网络端口。`--standalone` 独立模式没有完整抓包台的 TLS/QUIC 连接摘要，可查看 `data.connection_summaries`。

**操作已经发生**时，按时间查找。以下示例只列出最近五分钟的 HTTP 请求。

```sh
./catchall flows list --since 5m --type http --limit 10
```

**准备在手机上操作**时，先确认 `data.recording` 为 `true`，再建立标记。标记不会清空已有记录。

```sh
mark=$(./catchall capture mark | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["mark"])')
```

操作完成后，在同一终端查询新增接口和请求。标记后的流量也可能来自其他应用，可结合域名、路径和时间进一步核实。

```sh
./catchall analyze endpoints --after "$mark"
./catchall flows list --after "$mark" --type http --limit 10
```

如果要等演示请求出现，建立标记后运行下面的命令，在 30 秒内从演示页发送消息。默认断点会暂停请求，`--until-state seen` 可以在放行前返回记录。

```sh
./catchall flows wait --after "$mark" --type http --method POST --path '/echo' --until-state seen --timeout 30
```

等待默认匹配第一条完成或失败的记录。省略 `--after` 时旧请求也能匹配。等待超时只说明在指定时间内未观察到匹配记录。服务重启、记录被删除或清空后，旧标记失效。

## 授权控制抓包台

`./catchall start --confirm` 默认运行完整模式，不自动打开浏览器。加 `--browser` 打开配对页。使用 `--standalone` 时可按[独立模式](desk.md#其他启动方式)指定 `--host` 或 `--all`。两种模式默认只开放 CLI 查询。需要控制时，先确定本次任务允许的操作，再从项目根目录启动完整抓包台。下面用独立状态目录演示，开放录制、保存和停止权限。首次使用这个目录时需重新配对手机。

```sh
./catchall start --state-dir ./desk-state --browser --allow capture --allow save --allow stop --confirm
```

启动后输出一行 JSON，服务在前台运行。加 `--browser` 可打开配对页。按 Control-C 退出，或在另一终端用已授权的 `stop`。同一台 Mac 上已有实例时不要重复启动。权限仅对当前进程生效，不能由后续命令追加。启动时的 `--allow` 对能访问该 socket 的同一系统用户下的所有客户端有效，`--confirm` 表示调用方已确认该操作，不验证用户身份。

第二个终端也从项目根目录执行命令。检查 `data.permissions` 和 `data.recording`，确认服务与预期一致。

```sh
./catchall status --state-dir ./desk-state
./catchall capture pause --state-dir ./desk-state --confirm
./catchall capture resume --state-dir ./desk-state --confirm
```

在手机上访问[演示页](../README.md#快速开始)后，可把演示主机的记录保存到新文件。保存结果中的 `data.file` 相对状态目录。用 `session info` 回读时要带上该目录，核对 `data.total` 与保存返回的 `data.count`。两者都是 0 表示没有保存到匹配记录。

```sh
./catchall session save sample.mitm --state-dir ./desk-state --host 192.0.2.1 --confirm
./catchall session info ./desk-state/captures/sample.mitm
```

确认需要保留的数据已保存后，才停止当前实例。用最新的 `data.session_id` 指定目标。

```sh
session=$(./catchall status --state-dir ./desk-state | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["session_id"])')
./catchall stop --state-dir ./desk-state --session "$session" --confirm
```

| 启动权限 | 可执行的操作 |
| --- | --- |
| `capture` | `capture pause`、`capture resume`，所有窗口共享录制开关，已暂停的断点仍需单独处理 |
| `save` | `session save NAME.mitm`，可按标记、主机、时间、方法等条件筛选 |
| `ssl`、`block`、`breakpoints` | 各自管理对应规则组，保存后重启仍生效 |
| `traffic` | 另需指定 `--traffic-host`，可重复传入完整主机名。允许编辑暂停的请求正文、单条放行、重放 |
| `clear` | `capture clear --session ID`，清空全部实时记录和事件日志，有暂停记录时拒绝执行 |
| `stop` | `stop --session ID`，停止当前实例，未保存的记录会丢失 |

保存的文件在状态目录的 `captures/` 内，权限为 `0600`，同名文件不会覆盖。保存的是未脱敏的原始 `.mitm` 文件，可能包含身份信息。状态目录的 `agent-operations.jsonl` 记录控制接口的操作时间、实例、动作和结果，不写入正文、主机或规则参数。网页操作和客户端本地参数错误不在该日志中。出现超时或 `RESULT_UNKNOWN` 时先核对实际状态，避免重复发送请求。

## 规则管理和单条请求操作

三组规则均支持 `list`、`add`、`update`、`remove`、`enable`、`disable`。查询无需写权限。写入必须传入当前组的 `--version` 和 `--confirm`。修改或删除使用列表中的 `--index`，序号从 1 开始。启用、停用时省略序号会影响整组。以下示例使用默认状态目录，要求启动时已明确授予 `--allow breakpoints`。自定义目录请给每条命令加相同的 `--state-dir`。

```sh
version=$(./catchall breakpoints list | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["version"])')
./catchall breakpoints add --host demo.test --path '/items/*' --method GET --stage response --version "$version" --confirm
./catchall breakpoints list
```

- 规则版本随写入更新，服务重启后旧版本也失效。收到 `VERSION_CONFLICT` 后请重新查询并核对目标，手写 Intercept 生效时不能用 CLI 覆盖。已打开的规则窗口可关闭后重新打开查看变化。
- SSL 默认按完整主机名匹配，可指定 `--match keyword` 或 `--exclude`。SSL 或阻断策略变化可能中断已有连接。阻断组用 `block mode 403` 或 `block mode drop` 统一切换方式。
- 断点可选 `--stage request|response|both`，默认暂停请求。使用 `flows pending` 查找暂停记录。放行使用 `flows resume ID --host HOST --stage request --confirm`，响应阶段指定 `response`。编辑用 `flows edit ID --host HOST --stage request --body-stdin --confirm` 从标准输入读取最多 8192 字节 UTF-8 正文，编辑后仍暂停。
- `flows replay ID --host HOST --confirm` 会实际发送已完成的请求，可能重复提交。返回的 `replay_id` 用于查询新请求，不代表已收到响应。编辑、放行和重放均要求启动时授权的主机名与命令及记录一致。
