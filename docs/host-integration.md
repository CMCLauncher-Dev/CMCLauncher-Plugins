# 宿主集成清单 / Host integration checklist

## 已核对的主仓库 / Upstream baseline

已检查 `CMCLauncher-Dev/CMCLauncher` 远端 `main` 的提交 `473b5c93a20e650826bb592bc80306afab7e5023`，对应项目版本 1.0.5。该提交尚未包含公共插件合同、插件加载器或 Registry 客户端。本地主仓库工作树另有未提交的 `CMCLauncher.Plugin.Abstractions` 及两套前端接入草稿。

The remote main branch at the inspected commit has no public plugin contract, loader or Registry client. The local launcher worktree includes an uncommitted contract and integration draft for both frontends.

| 前端 | 框架与依赖 | 现有内容容器 |
| --- | --- | --- |
| WinUI | `net8.0-windows10.0.19041.0` on x64, Windows App SDK WinUI `1.8.260803003` | `MainWindow.Navigation.cs` calls `PageFrame.Navigate` |
| Avalonia | `net8.0`, Avalonia `11.3.23` | `Views/MainWindow.cs` sets `TransitioningContentControl.Content` |

Avalonia 另有 Windows 8.1 专用 `net6.0-windows` 构建，当前预览 DLL 需要 .NET 8。常规 Windows 发行使用 WinUI。示例 Avalonia 的 Windows 目标用于 .NET 8 Avalonia 测试宿主。

Avalonia also has a legacy Windows 8.1 `net6.0-windows` build. Preview packages require .NET 8. Regular launcher releases for Windows use WinUI. The example's Windows Avalonia target is for a .NET 8 Avalonia host.

**预览 / Preview**　清单中的 `apiVersion: 0.1` 和 `preview: true` 是仓库测试标识。仓库私有 `PreviewContext` 只向示例传入数据目录、版本和日志回调。正式宿主需要发布独立的共享 API，并在支持对应合同前跳过预览版本。

The preview marker and adapter identify test-only compatibility. Before regular plugins can install and run, publish a shared API contract and make the host skip preview versions unless explicitly opted into a supported adapter.

具备本地草稿合同 DLL 时，可指定 `-p:PluginApiAssembly=<绝对路径>` 编译这两套页面。该模式实现草稿中的 `IPluginPageFactory<Control>`、`IPluginPage` 和生命周期入口，Avalonia 测试可在同一模式运行。合同由宿主共享，示例打包固定使用预览适配器。

For compatibility testing, pass `-p:PluginApiAssembly=<absolute path>` to the UI builds or Avalonia headless test using a built copy of the local draft contract. The optional mode implements the draft page factory, page and lifecycle interfaces. The legacy ZIP workflow builds the repository-local preview adapter. Direct DLLs are built against the host contract. The ZIP-based marketplace installer requires a direct-index reader and single-DLL installation path to consume the new catalog.

本地安装器草稿逐字比较包清单与 Registry 中的描述及分类。Registry 脚本支持独立维护这些展示字段。集成时宜以插件 ID、版本、许可证、兼容性及依赖校验安装身份，将描述和分类作为可独立更新的展示数据。

The local installer draft compares description and category against the package manifest. To support Registry-only editorial changes, the installer should validate identity and compatibility fields while treating description and category as mutable discovery metadata.

## 正式宿主接入清单 / Production host integration checklist

| 能力 | 主仓库工作 | Host work |
| --- | --- | --- |
| 公共合同 | 发布版本化共享合同程序集。规定框架、ABI、线程约定和生命周期顺序 | Ship a versioned shared contract. Specify framework, ABI, threading and lifecycle ordering |
| 原生页面 | 给 WinUI `Frame` 和 Avalonia 内容区注册插件路由，各自接收对应原生控件类型 | Register plugin routes in the WinUI frame and Avalonia content area, each accepting its own native control type |
| 生命周期 | 初始化、启用、创建页、进入、离开、禁用、释放。页面所有权、UI 调度与出错回收由宿主负责 | Define async initialize, enable, create, enter, leave, disable and disposal. Own page lifetime, UI dispatch and cleanup on failure |
| 受控服务 | 提供导航、返回、主题及语言的当前值和变更通知、日志、通知、对话框、任务取消、插件独立数据目录 | Supply navigation/back, theme and locale snapshots/events, logging, notifications, dialogs, cancellation and per-plugin data paths |
| 动态加载 | 每插件使用可回收的 `AssemblyLoadContext` 与 `AssemblyDependencyResolver`。明确共享合同和 UI 依赖走默认上下文，私有依赖走插件上下文 | Use a collectible ALC and an assembly resolver per plugin. Resolve the contract and UI types in the default context and private dependencies in the plugin context |
| Registry 客户端 | 支持可配置 HTTPS 源、缓存、Schema、SemVer、API、依赖、渠道、兼容性、历史及封禁策略。在存在兼容性冲突时保持当前版本 | Support configurable HTTPS sources, caching, schema validation, SemVer, API matching, dependencies, channels, compatibility, history and blocks. Keep the current version on conflicts |
| 安装和更新 | 校验大小、SHA256、ZIP 路径和入口。以临时目录解包并原子切换程序文件。保留用户数据，更新或卸载失败可回滚 | Check size, hash, archive paths and entries. Stage and atomically switch program files. Preserve user data and support rollback |
| 卸载与重启 | 撤销 UI、服务与事件引用，取消任务并等待退出。卸载失败时把更新延后到重启 | Release UI, service and event references and drain canceled tasks. Defer updates to restart if unloading fails |
| 插件来源 | 仅当作者为 CMCLauncher-Dev 且入口 DLL 的 SHA-512 匹配对应 ID 时显示官方插件 | Show Official Plugin only for CMCLauncher-Dev and a matching DLL SHA-512 under the same ID. Otherwise show Community Plugin. |

安装文件使用宿主控制的 `Plugins/<id>/`，可变数据使用 `PluginData/<id>/`。卸载仅移除程序文件，删除用户数据需要用户的单独操作。限制解压大小并拒绝符号链接、路径逃逸和名称冲突。

Use host-owned `Plugins/<id>/` and `PluginData/<id>/` roots. Keep data on uninstall until the user separately requests removal. Limit extracted bytes and reject symlinks, path escapes and filename collisions.
