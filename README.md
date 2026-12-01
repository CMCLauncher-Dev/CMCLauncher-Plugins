# CMCLauncher Plugins Repo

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
