# 仓库文件直发

插件存放在 `plugins/<插件名>/`。该目录下的 `src/` 包含源码项目、构建清单、插件清单、图标、许可证和更新日志。与 `src/` 同级的 `info.json` 声明入口类型、平台、架构、Plugin API 和启动器版本范围，以及 DLL 文件名、SHA256 和大小。每个目录包含一个入口 DLL，项目私有 Core 编译进同一 DLL。

## 创建和更新

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/new_plugin.py Avalonia my-plugin MyPlugin --name "My Plugin" --author "Your Name"
python scripts/publish_direct.py my-plugin --api "C:/path/CMCLauncher.Plugin.Abstractions.dll"
python scripts/publish_direct.py --check
```

WinUI 模板用 `WinUI`，构建需要 Windows x64。使用宿主提供的同版 Plugin API DLL 和 .NET 8 SDK。双前端使用两个插件 ID，分别生成原生页面和独立 DLL。新版本先更新 `src/plugin.json` 和更新日志，再运行构建脚本。脚本生成相邻的 DLL 和 `info.json`，以及 `plugins/index.json`。一次提交并推送这些文件即可更新。现有 ZIP 工具与 Release Registry 保留作旧客户端兼容渠道。

## 下载与加载

从 [直发索引](https://raw.githubusercontent.com/CMCLauncher-Dev/CMCLauncher-Plugins/main/plugins/index.json) 读取列表。处理一次安装或更新时，将分支解析到同一个 Git 提交 SHA，并从该提交获取索引、详情和 DLL，以免跨提交读取。详情路径相对于索引，DLL、图标、许可和更新日志路径相对于详情。客户端应检查 Plugin API、启动器版本、OS、CPU、UI 与依赖，下载到临时位置，经 SHA256 和大小校验后安装。SHA256 校验完整性，发布者信任由仓库及宿主策略决定。

直接下载不需要 Release。当前启动器安装器需接入此索引和单 DLL 安装流程，才能在插件市场内使用此渠道。宿主应独立保存插件数据，卸载时先释放页面和任务，必要时在重启后替换 DLL。[宿主集成清单](host-integration.md)
