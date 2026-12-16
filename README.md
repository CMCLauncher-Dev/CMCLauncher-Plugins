# CMCLauncher Plugins Repo

[插件开发者 Wiki](docs/Developer-Wiki.zh.md) · 申请认证开发者（Verified Publisher）必须发邮件至 [support@acmcdev.top](mailto:support@acmcdev.top)。

CMCLauncher 插件从本仓库直接分发。浏览 [插件目录](plugins/) 或读取 [GitHub Raw 直发索引](https://raw.githubusercontent.com/CMCLauncher-Dev/CMCLauncher-Plugins/main/plugins/index.json)。从索引找到插件的 `info.json`，再按其中的 `download.path` 下载同目录下的入口 DLL。

```text
plugins/
├── index.json
└── <插件名>/
    ├── src/
    ├── info.json
    └── <入口程序集>.dll
```

`info.json` 声明入口类型、UI 框架、操作系统、CPU 架构、Plugin API 版本、启动器版本要求、文件大小和 SHA256。安装时请从同一个 Git 提交读取索引、配置和 DLL，并校验大小及 SHA256。加载 DLL 需要支持对应 Plugin API 和 UI 框架的宿主。

## CPTS 信任管理

> 即使是官方插件仓库中的插件，CMCLauncher 也不保证其安全性。认证标识仅说明来源。插件拥有与启动器相同的权限。

维护者使用 [CPTS Manager](docs/CPTS.md) 编辑[公开信任列表](trust/)，断网签发授权。Windows 双击 `CPTS-Manager.pyw`，其他系统执行 `python scripts/cpts_manager.py`。首次运行请按手册安装依赖。若要显示认证标识，每次构建或刷新元数据都需要重新签署受影响的插件，随 DLL 提交 `plugin.sig`。已配置的 GitHub Actions 会在 main 上验证并发布签名快照。

## 插件中心网站

直接用浏览器打开 [docs/index.html](docs/index.html) 即可本地预览，无需构建。页面在线读取 GitHub 上 main 分支的插件，未推送的本地改动不会显示。若无法通过 GitHub API 确定提交，页面仍尝试读取 main 分支供浏览，并暂停下载。

发布到 GitHub Pages 时，在仓库 Settings → Pages 中选择 Deploy from a branch，使用 main 分支的 /docs 目录。该目录中的其他文档也会一并发布。

## 本地化与标志

- 在 `src/locales/` 中按语言添加 JSON，例如 `zh-CN.json`。可只填写 `name` 或 `description`。缺少翻译时回退到 `src/plugin.json` 的默认值。
- 在 `src/plugin.json` 中配置可选的 `logo`。字体图标使用 `{"kind": "font", "glyph": "★"}`，可选填 `fontFamily`。图片使用 `{"kind": "png", "path": "assets/logo.png"}`，文件放在 `src/assets/` 且尺寸必须为 32×32 像素。保留 `icon` 作为回退。

运行 `python scripts/publish_direct.py --refresh-metadata` 可同步名称、描述和标志到 `info.json` 与直发索引，无需重编 DLL。客户端需支持相应字段才能显示翻译和标志。

## 更新插件

1. 更新对应插件的 `src/plugin.json` 版本和更新日志。
2. 运行 `python scripts/publish_direct.py <插件ID> --api <宿主API程序集路径>`，生成 DLL，刷新 `info.json` 和索引。
3. 运行 `python scripts/publish_direct.py --check`，将源码及生成文件一并提交并推送到 `main`。直发无需创建 Tag 或 Release。
   
## Release发行

- 本仓库的Release随着CMCLauncher的发版进行
- 发版不会直接/间接影响插件的更新/发布/删除
- 发版仅为了统计新增/更新/移除的插件数量/情况
- 发版中**不会**包含插件的dll文件

[中文开发指南](docs/guide.zh.md) · [English guide](docs/guide.en.md) · [宿主集成清单](docs/host-integration.md)

## 临时下架插件

维护者可在插件的 `src/plugin.json` 中设置 `"delisted": true`，再运行 `python scripts/publish_direct.py --refresh-metadata`。将源码清单、`info.json` 和 `plugins/index.json` 一起提交。恢复上架时将该字段改为 `false`，重复同一流程。无需重编 DLL。
