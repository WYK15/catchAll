# 构建、验收与发布

v0.1.0-rc.2 的单文件程序内含 Python、抓包引擎、网页资源、CLI 和只读 MCP 服务。运行时无需另装 uv 或 Node.js。[Skill](cli.md#在-agent-中使用) 按目录单独安装。

## 选择平台

只有[候选验证](../.github/workflows/candidate.yml)会调用[四平台构建任务](../.github/workflows/binary.yml)。发布直接使用验收通过的文件。分支和标签推送不触发工作流，拉取请求只跑源码测试。表中列出的是验收范围。确认某个版本可用时，请检查该提交的对应任务和产物。

| 产物后缀 | 验收环境 | 本机通信 |
| --- | --- | --- |
| `macos-arm64` | macOS 15，Apple Silicon | Unix socket |
| `linux-x64` | Ubuntu 24.04，x86-64 | Unix socket |
| `linux-arm64` | Ubuntu 24.04，ARM64 | Unix socket |
| `windows-x64.exe` | Windows Server 2025，x86-64 | 命名管道 |

[rc.2 候选验证](https://github.com/WYK15/catchAll/actions/runs/52094672846)覆盖四个平台的单文件启动、完整和独立模式、回环请求、录制、导出回读、停服及 MCP 查询。未覆盖 iPhone 真机配对或 Windows 跨账户隔离。网页和 TLS、HTTP/3 的源码回归在 macOS 上运行。

Intel Mac 暂不在矩阵内。当前锁定的 `argon2-cffi-bindings` 和 `cryptography` 缺少 macOS x86-64 预编译包。Linux 验收仅覆盖表中系统，未验证旧版 glibc 或 Alpine。

## 本地构建

在目标系统安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，从项目根目录执行。构建使用临时 Python 3.12 环境，按 `uv.lock` 校验运行依赖，用 PyInstaller 生成当前系统和架构的程序。重新构建会替换同名文件。

```sh
uv run --no-project --python 3.12 scripts/build_cli.py
./dist/catchall --version
uv run --locked python tests/integration/mcp_stdio.py dist/catchall --offline-only
```

在 Windows PowerShell 中使用相同的构建命令，接着运行以下两条命令。

```powershell
./dist/catchall.exe --version
uv run --locked python tests/integration/mcp_stdio.py dist/catchall.exe --offline-only
```

## 验收

- **离线**。测试把程序复制到仓库外含中文和空格的目录，生成两份合成抓包。检查 2 条 HTTP、1 条 TLS、1 条 503 错误，核对中文搜索、脱敏、分页、文件对比、损坏文件和越界访问。成功输出 `PASS: MCP stdio, 7 offline tools`。测试客户端需要 uv，被测程序独立运行。
- **实时**。确认端口空闲，先运行 `uv run --locked python tests/e2e/binary.py dist/catchall`，再执行 `uv run --locked python tests/integration/mcp_stdio.py dist/catchall`。Windows 使用 `dist/catchall.exe`。前者将程序复制到独立目录，限制 PATH，验证完整和独立模式、实例锁、录制、规则、导出、停止和离线回读。后者用被测程序启动临时抓包台，通过回环请求验证 10 个工具及并发等待。此项不覆盖 iPhone 真机配对。
- **源码回归**。在安装 Google Chrome 的 Mac 上，按[工作流](../.github/workflows/test.yml) 的 `test` 任务依次执行。页面、网络协议、CLI、控制权限和 MCP 套件共用端口，不要与正在使用的抓包台并行运行。

只跑回归测试时，在 Actions 选择 **Source tests → Run workflow**。

## 验证候选版本

用户确认目标版本后，更新 `src/catchall/__init__.py` 中的版本号，按功能分批提交并推送验证分支。在 **Candidate verification** 选择该分支，填写完整版本，勾选 **Verify all four binaries**。也可用以下命令，先把 `tag` 和 `branch` 设为已确认的版本和分支。

```sh
gh workflow run candidate.yml --ref "$branch" -f release_tag="$tag" -f confirm_build=true
```

等源码测试、版本检查和四个平台全部通过。记下运行页面 URL 中 `actions/runs/` 后的数字，作为 `run_id`。它标识整次验收，不能用单个任务或产物的 ID 代替。此时不用打标签，也不会创建 Release。

## 发布版本

1. 确认用户授权的版本和验收记录。将通过的候选提交合入目标分支，保留提交历史。可以在之后更新 `README.md` 和 `docs/` 内的 Markdown。其他文件变化、压缩合并或变基导致候选提交不在标签历史中时，需重新验收。
2. 将匹配版本号的标签推到目标提交。在 [Release draft](../.github/workflows/release.yml) 选择该提交，填写 `release_tag`、`candidate_run_id`，勾选创建草稿。也可直接按标签运行，确保标签已包含本版工作流。

   ```sh
   gh workflow run release.yml --ref "$tag" -f release_tag="$tag" -f candidate_run_id="$run_id" -f confirm_draft=true
   ```

3. 发布只使用一个 Linux 任务。[校验脚本](../scripts/stage_release.py)核对标签、版本和同仓库手动验收记录，按唯一产物 ID 下载，逐个验证归档 SHA-256 和文件名。随后对原始程序生成 `SHA256SUMS` 并创建草稿。带 `-rc.N` 的版本标记为预发布。不会重新构建、重跑源码测试或自动公开。
4. 验收未通过、产物缺失、重名、过期或校验失败时停止。先检查运行 ID 和日志。网络中断可重试草稿任务。确需重新打包时，先确认目标版本，再手动运行候选验证。不要混用不同运行的产物。
5. 发布前核对许可、变更说明、平台范围、附件和校验值。预览版需说明签名限制并提供源码入口。正式发布 macOS 版前完成 Developer ID 签名和公证，验收签名后的最终文件。用户授权公开该版本后再发布草稿。

## 校验与升级

下载后在文件所在目录校验。macOS 用 `shasum -a 256 文件名`，Linux 用 `sha256sum 文件名`，PowerShell 用 `Get-FileHash 文件名 -Algorithm SHA256`。比对 `SHA256SUMS` 的同名行。升级时先退出 MCP 客户端，保留上一版程序，替换后核对版本和工具列表。回退时换回上一版。
