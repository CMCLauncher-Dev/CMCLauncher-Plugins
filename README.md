# CMCLauncher Plugins

插件直接从 GitHub 仓库分发。每个 `plugins/<插件名>/` 包含 `src/`、入口 DLL 和 `info.json`。更新插件时一起提交源码、DLL、配置和索引，推送到 `main` 即可。

- [插件目录](plugins/)
- [直发索引](https://raw.githubusercontent.com/CMCLauncher-Dev/CMCLauncher-Plugins/main/plugins/index.json)
- [中文开发与维护指南](docs/guide.zh.md)
- [English guide](docs/guide.en.md)
- [宿主集成清单](docs/host-integration.md)

仓库包含 Avalonia 示例、WinUI 示例和独立 Avalonia 测试插件。直接加载 DLL 需要实现对应 Plugin API 的宿主。
