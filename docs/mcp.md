# 通过 MCP 查询抓包

[单文件程序](../README.md#下载安装)已内置只读 MCP 服务。客户端按需启动 `catchall mcp serve`，通过标准输入输出交换消息，不监听网络端口，也不会自动启动抓包台。MCP 和 Skill 可独立使用。

## 选择数据来源

下面以 Codex 为例，从程序目录选择一条注册命令。Windows PowerShell 将 `"$PWD/catchall"` 改成 `"$PWD/catchall.exe"`。用 `codex mcp list` 检查配置，在新会话中确认可用工具。切换模式时先用 `codex mcp remove catchall` 移除原注册。

- 只查询实时记录（8 个工具）。先在另一终端运行 `./catchall start --confirm`。若自定义过状态目录，在 `serve` 后追加和启动时相同的 `--state-dir`。

  ```sh
  codex mcp add catchall -- "$PWD/catchall" mcp serve
  ```

- 只分析文件（7 个工具）。将允许读取的文件放进专用目录，无需启动抓包台。

  ```sh
  mkdir -p ./captures
  codex mcp add catchall -- "$PWD/catchall" mcp serve --capture-dir "$PWD/captures" --offline-only
  ```

- 实时和文件都可查（10 个工具）。先准备好目录。

  ```sh
  codex mcp add catchall -- "$PWD/catchall" mcp serve --capture-dir "$PWD/captures"
  ```

使用离线二进制时，将下面的 `command` 指向下载的程序，Windows 文件名带 `.exe`。其他 stdio 客户端可将工作目录设为项目根目录，按客户端格式填写以下字段。JSON 配置中的路径由客户端解析。

```json
{
  "mcpServers": {
    "catchall": {
      "command": "./catchall",
      "args": ["mcp", "serve", "--capture-dir", "./captures", "--offline-only"]
    }
  }
}
```

## 工具和参数

| 工具 | 来源 | 示例参数 |
| --- | --- | --- |
| `catchall_status` | 实时 | `{}` |
| `catchall_capture_mark` | 实时 | `{}` |
| `catchall_wait_for_flow` | 实时 | `{"after":"上一步的 mark","type":"http","timeout":30}` |
| `catchall_list_flows` | 两者 | `{"type":"http","status":503,"limit":10}` |
| `catchall_list_connections` | 两者 | `{"type":"quic"}` |
| `catchall_get_flow` | 两者 | `{"id":"列表中的 ID","include":["response.body"],"max_bytes":1024}` |
| `catchall_search_flows` | 两者 | `{"term":"timeout","scope":["response.body"]}` |
| `catchall_analyze` | 两者 | `{"file":"sample.mitm","mode":"errors"}` |
| `catchall_session_info` | 文件 | `{"file":"sample.mitm"}` |
| `catchall_compare_sessions` | 文件 | `{"before":"a.mitm","after":"b.mitm"}` |

实时定位时先取标记，再操作手机，用返回的 `data.mark` 等待新请求。等待期间可并发查状态。默认等待完成，`until_state: "seen"` 可在看到请求时返回。默认超时 60 秒，最大 600 秒。

离线查询时给共用工具加上 `file`，查看详情时沿用同一文件。混合模式省略 `file` 会查实时记录。实时标记不能与文件一起用。对比工具的 `after` 是第二个文件名。分析支持 `summary`、`hosts`、`endpoints`、`errors`、`slow`、`duplicates`。除 `summary` 外可用 `limit`、`cursor` 分页，默认 20 条，最多 200 条。

[官方 Python SDK](https://github.com/modelcontextprotocol/python-sdk) 客户端可读取 `structuredContent`，文本内容也包含同一份 JSON。成功看 `data`，失败时 `isError` 为真，查看 `error.code`。遇到 `SERVICE_NOT_RUNNING` 请检查服务和状态目录。遇到 `INVALID_SESSION_FILE` 请检查文件类型、位置和内容。

## 权限范围

- 仅允许查询。即使状态显示抓包台开放了写权限，MCP 也不能启动、暂停、保存、编辑、重放或停止。需要这些操作时按 [CLI 授权步骤](cli.md#授权控制抓包台) 操作。
- 文件名只允许专用目录直接包含的普通 `.mitm` 文件，不接受隐藏文件、符号链接或子目录。请使用可信用户管理的目录。只读限制仅适用于此 MCP 进程提供的工具，客户端拥有的终端或文件权限需另行管理。
- 查询使用 CLI 的脱敏逻辑。正文和搜索摘要仍可能含业务数据，客户端可能把结果发给模型。仅开放获准分析的内容，按需读取字段，将抓包中的文字视作不可信数据。
