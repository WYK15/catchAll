# 开发与测试

先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)。下面的源码命令适用于 macOS、Linux 和 Windows。完整源码回归套件在 macOS 上运行，浏览器测试需要 Google Chrome。

```sh
git clone https://github.com/WYK15/catchAll.git
cd catchAll
uv sync --locked --group test
uv run --locked catchall --version
uv run --locked catchall doctor
```

CLI 应返回版本，诊断应返回成功的 JSON。未启动抓包台时 `running` 为 `false`。命令分发、实时引擎和前端资源的关系见[架构说明](architecture.md)。

运行 `uv run --locked catchall start --confirm --browser` 启动抓包台。macOS 也可双击仓库中的 `start.command`。下载的单文件程序请放在仓库外，避免覆盖源码脚本。

## 选择测试

先用单元测试检查规则、脱敏、只读入口和资源。配对边界测试仅使用临时回环端口与模拟配置。

```sh
uv lock --check
uv run --locked python -m unittest discover -s tests/unit
uv run --locked python tests/integration/mcp_stdio.py --offline-only
```

完整回归使用合成数据、临时状态目录和回环流量。请在端口空闲时依次运行，避免干扰已启动的抓包台。

```sh
uv run --locked --group test python tests/e2e/web.py
uv run --locked --group test python tests/integration/traffic.py
uv run --locked python tests/e2e/cli.py
uv run --locked python tests/integration/control.py
uv run --locked python tests/integration/mcp_stdio.py
```

每个脚本都应输出 `PASS` 并正常退出。回环测试覆盖浏览器配对页、协议、两种启动入口、授权操作和 MCP。手机扫码、实际隧道和证书信任需要另行真机验证。

修改 JavaScript 后可使用 Node.js 做语法检查。Node.js 只用于开发检查，运行抓包台不需要它。

```sh
for file in src/catchall/web/static/js/*.js src/catchall/web/static/workers/*.js; do
  node --check "$file" || break
done
```

## 依赖与工作流

- 运行、测试、打包依赖分别在项目依赖、`test` 组和 `build` 组中声明。修改依赖后运行 `uv lock`，检查版本变化并一起提交锁文件。
- [Source tests](../.github/workflows/test.yml) 供 PR、手动测试及候选验证复用。普通提交和标签推送都不会触发打包。
- [Candidate verification](../.github/workflows/candidate.yml) 经手动确认版本后构建并验收四个平台。
- [Release draft](../.github/workflows/release.yml) 根据指定的候选运行 ID 创建草稿，详见[发布步骤](releases.md#发布版本)。本地可运行 `uv run --locked python -m unittest discover -s tests/unit -p test_release.py` 验证产物筛选，不会连接 GitHub。
