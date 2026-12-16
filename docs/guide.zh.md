# 仓库文件直发

[插件开发者 Wiki](Developer-Wiki.zh.md) · 申请认证开发者（Verified Publisher）必须发邮件至 [support@acmcdev.top](mailto:support@acmcdev.top)。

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

## 多语言名称和描述

在插件的 `src/locales/` 下按语言新增 JSON。比如 `zh-CN.json` 可写成：

```json
{
  "name": "插件名称",
  "description": "插件的本地化说明。"
}
```

语言标签可用 `en`、`ja-JP`、`zh-Hant-TW` 等格式。每个文件可只提供一个字段，值须为非空文本。`src/plugin.json` 的名称和描述仍为必填默认值。客户端可逐字段按精确标签、父级标签、默认值的顺序回退，匹配时忽略大小写。

只修改名称或描述时，运行 `python scripts/publish_direct.py --refresh-metadata`，即可将 `localizations` 同步至 `info.json` 和 `plugins/index.json`，无需重新编译 DLL 或提升版本。提交时一起提交翻译源文件和生成的 JSON。


## 插件标志

在 `src/plugin.json` 中选择一种可选的 `logo` 配置。

- 字体图标使用 `"logo": {"kind": "font", "glyph": "★"}`。可添加 `fontFamily` 指定宿主已有的字体。省略时由宿主使用默认字体。
- PNG 使用 `"logo": {"kind": "png", "path": "assets/logo.png"}`。将 32×32 像素文件放入插件的 `src/assets/`。校验脚本会检查 PNG 格式、尺寸和数据块校验值。

继续保留原有的 `icon`，供旧客户端或无法显示标志时回退。直发索引和 `info.json` 都会包含 `logo`，其中 PNG 路径相对于 `info.json`。只修改标志时，运行 `python scripts/publish_direct.py --refresh-metadata` 即可更新元数据，无需重新编译 DLL。

## 临时下架与恢复

在 `src/plugin.json` 中设置 `"delisted": true`，运行 `python scripts/publish_direct.py --refresh-metadata` 和 `python scripts/publish_direct.py --check`，然后提交源码清单、`info.json` 和 `plugins/index.json`。恢复时设为 `false`。省略源码字段时默认上架。

已下架的条目仍可通过 ID 查询。启动器应将其从可安装列表隐藏，并在安装或更新前从同一 Git 提交检查详情中的 `delisted`。读取历史索引或详情时，缺少此字段可按 `false` 处理。该状态不删除仓库 DLL，也不自动禁用已安装副本或删除用户数据。
