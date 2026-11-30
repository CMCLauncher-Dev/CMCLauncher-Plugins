# 插件开发、发布与 Registry 维护

## 环境与示例

安装 .NET 8 SDK 和 Python 3.12 或更新版本。WinUI 构建在 Windows x64 上运行，Avalonia 构建可在 Windows、Linux 和 macOS 上运行。

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/validate.py
python -m unittest discover -s tests -v
dotnet run --project tests/ExamplePlugin.Tests -c Release
dotnet run --project tests/ExamplePlugin.Avalonia.Tests -c Release
python scripts/package.py example-plugin avalonia
python scripts/package.py example-plugin winui
python tests/check_delivery.py
```

完整解决方案可在 Windows 上执行 `dotnet build CMCLauncher.Plugins.sln -c Release`。也可用 `bash scripts/build.sh example-plugin avalonia` 或 `./scripts/build.ps1 example-plugin winui` 独立构建。输出位于 `artifacts/`，每个 ZIP 有同名的 `.sha256` 文件，构建日志同时显示字节数。发布流程将校验值和大小写入 `release.json`。打包清单只包含当前 UI 的入口。

在 IDE 调试对应测试项目，可以在 `CreatePage`、`EnterAsync`、配置读写和取消逻辑设置断点。Avalonia 测试通过可回收的 `AssemblyLoadContext` 加载 DLL，嵌入测试宿主内容区。预览页面显示名称与版本，支持输入、保存、启动异步任务及取消。测试程序使用临时数据目录。WinUI 页面需要初始化过 Windows App SDK 的 Windows 宿主才能运行。

## 创建插件

```bash
python scripts/new_plugin.py Avalonia my-plugin MyPlugin --name "My Plugin" --author "Your Name"
python scripts/new_plugin.py WinUI my-winui MyWinUI --name "My WinUI Plugin" --author "Your Name"
```

模板在 `src/` 下创建独立项目。更新 `plugin.json` 中的 ID、名称、版本、作者、说明、分类、兼容性、平台、架构、许可证和依赖，替换图标并维护 `CHANGELOG.md`。在 `build.json` 中为每个 UI 声明项目及包内文件。当前打包器支持每种 UI 一个托管 DLL 包，同一包可以覆盖多个平台与 CPU 架构。项目引用只指向本插件的 Core，Core 不引用 UI 或启动器私有程序集。

Avalonia 页面返回原生 `Avalonia.Controls.Control`，WinUI 页面返回原生 `Microsoft.UI.Xaml.Controls.Control`。两者均可用宿主主题资源，窗口与根导航由宿主管理。后台工作支持取消。页面离开时等待 `LeaveAsync`，销毁时等待 `DisposeAsync`。配置目录由宿主或测试适配器提供，程序文件与用户数据分开保存。增加事件、定时器或后台任务时，退出页面或禁用插件时要解除订阅、取消并等待任务退出。

目前模板使用预览适配器。本地宿主草稿的可选兼容编译方式见 [宿主集成清单](host-integration.md)。正式 API 发布后，由插件项目引用官方共享合同程序集，按宿主约定实现初始化、启用、创建页面、进入、离开、禁用和释放。构建时使用宿主支持的 API 及 UI 版本，将宿主提供的程序集排除在 ZIP 外。宿主实现需要的功能见 [宿主集成清单](host-integration.md)。

## 独立发布

1. 确认待发布提交中的 `plugin.json` 版本和更新日志，先运行 CI 与本地打包。
2. 获得发布授权后创建并推送对应 Tag。例如 `git tag -a plugin/example-plugin/v0.1.0-alpha.1 -m "Example Plugin preview"`，然后 `git push origin refs/tags/plugin/example-plugin/v0.1.0-alpha.1`。
3. 工作流按 Tag 只构建指定插件。稳定版使用正式 Release，`-beta.*` 与 `-alpha.*` 使用预发布。预览适配器仅允许 Alpha。
4. 发布任务先上传草稿的 ZIP、校验文件，再从 GitHub 回读资产、验证内容并上传 `release.json`。更新日志作为 Release 正文，也随 ZIP 分发。验证通过后发布草稿。重新运行可以重试该 Tag 的草稿，已经公开的 Release 进入校验与索引对账流程。

建议用 GitHub Tag 规则保护 `plugin/**`，并启用不可变 Releases。Registry 记录依赖 Tag 指向发布时的源码。打包和测试不需要发布权限，发布任务需要 `contents: write`。

## Registry 格式与查询

Registry 是静态 HTTPS JSON，入口为 [GitHub Raw 索引](https://raw.githubusercontent.com/CMCLauncher-Dev/CMCLauncher-Plugins/main/registry/index.json)。系统也支持保留目录布局的 HTTPS 镜像。全局 `index.json` 列出搜索信息、分类、图标和详情入口。`plugins/<id>.json` 保留历史版本、渠道指针、依赖、兼容性、下载 URL、SHA256、大小、更新日志与维护状态。索引及详情中所有相对位置均相对于全局 `index.json` 的 URL，且仅使用 Registry 内的路径。包 URL 是绝对 HTTPS 地址。Schema 位于 `schemas/`。

宿主应先过滤 UI 框架、操作系统、CPU、API 和启动器版本范围，再用 SemVer 选择所需渠道的合适版本。启动器与依赖的最大、最小版本均包含边界。渠道指针采用各渠道中未禁用且未废弃的最高 SemVer。详情中的历史版本可提供回滚信息。禁用版本应排除，废弃版本应在显式选择时提示，预览条目需要显式启用预览模式。下架后保留详情和历史资产，列表中隐藏。仓库验证保守地检查所有历史记录的插件依赖图，避免可能的插件级依赖环。

## 自动更新与维护

发布成功后，Registry 工作流从 Tag 读取清单，重新下载 Release 实际资产，核对 GitHub 元数据、校验文件和 `release.json`，再从公共下载地址核对内容与大小。按实际发布时间更新版本详情，重新生成渠道指针及全局索引。相同版本与资产重复执行时保持幂等。

默认 `REGISTRY_MODE=auto` 查询默认分支保护状态。允许时用非强制快进推送，遇到并发提交时从最新 HEAD 重跑，保护规则存在或拒绝推送时走 `registry/pending` 自动 PR。PR 路径合并待索引 Tag 并用 Git lease 防止旧提交覆盖较新的更新。如果分支保护要求审核、检查或合并队列，需按仓库规则完成。启用 Actions 创建 PR，若要求自动触发 PR 检查，可配置仅限本仓库内容与 PR 权限的 GitHub App 安装令牌或细粒度凭据 `REGISTRY_TOKEN`。主分支推送后及 PR 合并后分别审计索引中的公共下载地址。发布工作流只由插件 Tag 触发。

如果 Release 已发布而索引失败，运行 **Reconcile published plugin** 并填入原 Tag。无需重新编译。若 Registry 的版本元数据与已校验 Release 不一致，可勾选 `repair` 恢复元数据并保留维护标记。缺失或损坏的 Release 资产必须先恢复并验证。新增插件通过第一次成功发布完成。

```bash
python scripts/update_registry.py rebuild
python scripts/update_registry.py edit example-plugin --category utilities --description "Example preview"
python scripts/update_registry.py edit example-plugin --deprecated --delisted
python scripts/update_registry.py edit example-plugin --no-deprecated --no-delisted
python scripts/update_registry.py edit example-plugin --version 0.1.0-alpha.1 --block "维护原因"
python scripts/update_registry.py edit example-plugin --version 0.1.0-alpha.1 --restore
```

对默认分支最新内容执行本地维护并通过普通 PR 提交。`--version-deprecated` 和 `--no-version-deprecated` 可维护指定版本的废弃状态。下架、禁用和更新均保留历史 Release 与用户数据。

## 安全

DLL 继承宿主进程权限。程序集加载上下文提供依赖隔离，安全边界由发布信任和宿主策略提供。禁止访问账户凭据、令牌及无关用户数据，禁止擅自上传数据、修改启动器程序、执行外部程序或下载并执行未验证代码。安装前校验 ZIP 的大小、SHA256、路径及入口。SHA256 仅验证完整性，确认发布者需要独立的信任链。Registry 包记录支持可选签名地址与密钥标识，当前打包流程生成 SHA256。
