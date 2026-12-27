# 构建、验收与发布

v0.1.0-rc.2 的单文件程序内含 Python、抓包引擎、网页资源、CLI 和只读 MCP 服务。运行时无需另装 uv 或 Node.js。[Skill](cli.md#在-agent-中使用) 按目录单独安装。

## 选择平台

[GitHub Actions 发布工作流](../.github/workflows/release.yml) 与手动候选验证共用[四平台构建任务](../.github/workflows/binary.yml)。分支和标签推送不触发工作流，拉取请求只跑源码测试。表中列出的是验收范围。确认某个版本可用时，请检查该提交的对应任务和产物。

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

用户确认目标版本后，在 [Candidate verification](../.github/workflows/candidate.yml) 手动选择验证分支，填写与源码一致的版本（含 `v`），勾选 **Verify all four binaries**。此入口只上传 Actions 产物，无需标签，也不会创建 Release。逐项核对提交、源码测试和四个平台的结果。未勾选时跳过验证。候选验证和发布各自只调用一次四平台构建，复用的源码测试不包含构建任务。

## 发布版本

1. 确认用户已授权构建具体版本。更新 `src/catchall/__init__.py` 中的 `__version__` 和下载说明，按功能分批提交。确认提交后，在同一提交推送匹配的版本标签。仅推送标签不会构建。
2. 在 Actions 的 **Release build** 中选择该提交所在的分支，填入完整标签（如 `v0.1.0-rc.2`），勾选 **Build all four targets and prepare the release draft**。也可以将已确认且包含新工作流的标签赋给 `tag`，直接指定标签，避免分支前移影响构建。

   ```sh
   gh workflow run release.yml --ref "$tag" -f release_tag="$tag" -f confirm_build=true
   ```

3. 工作流先校验标签、提交和版本号。每个平台验收成功后上传独立的 `cli-*` 产物。仅当源码测试和四个目标都通过时才生成 `SHA256SUMS` 和 [Release 草稿](https://cli.github.com/manual/gh_release_create)。候选版自动标记为预发布。
4. 发布前核对许可材料、平台范围和变更说明。工作流未配置开发者签名或公证。未签名的预览版需在下载页说明系统限制，并提供源码入口。正式发布 macOS 版前完成 Developer ID 签名、公证并验证下载后能启动。替换产物后重新验收，并用最终文件重新生成校验清单。确认草稿中的文件及校验值后再手动发布。

## 校验与升级

下载后在文件所在目录校验。macOS 用 `shasum -a 256 文件名`，Linux 用 `sha256sum 文件名`，PowerShell 用 `Get-FileHash 文件名 -Algorithm SHA256`。比对 `SHA256SUMS` 的同名行。升级时先退出 MCP 客户端，保留上一版程序，替换后核对版本和工具列表。回退时换回上一版。
