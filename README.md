# CMCLauncher Plugins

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

## 更新插件

1. 更新对应插件的 `src/plugin.json` 版本和更新日志。
2. 运行 `python scripts/publish_direct.py <插件ID> --api <宿主API程序集路径>`，生成 DLL，刷新 `info.json` 和索引。
3. 运行 `python scripts/publish_direct.py --check`，将源码及生成文件一并提交并推送到 `main`。直发无需创建 Tag 或 Release。

[中文开发指南](docs/guide.zh.md) · [English guide](docs/guide.en.md) · [宿主集成清单](docs/host-integration.md)
