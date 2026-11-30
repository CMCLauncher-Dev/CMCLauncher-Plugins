# CMCLauncher Plugins

Official repository for separately built and distributed CMCLauncher DLL plugins. This repository holds plugin sources, build and release workflows, and the static Registry.

- [开发、发布与维护指南（中文）](docs/guide.zh.md)
- [Development, release and maintenance guide (English)](docs/guide.en.md)
- [宿主集成清单 / Host integration checklist](docs/host-integration.md)

The example is an alpha development preview. Its Avalonia and WinUI pages are class libraries, and its repository-local adapter is intended for testing. Launcher installation and runtime integration require a public host Plugin API.

The default Registry endpoint will become available when the implementation reaches the repository's `main` branch. The checked-in initial index has no published versions. [GitHub Raw Registry](https://raw.githubusercontent.com/CMCLauncher-Dev/CMCLauncher-Plugins/main/registry/index.json)
