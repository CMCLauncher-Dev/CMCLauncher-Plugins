# 插件开发者指南

**官方仓库也不保证插件安全，请仅运行可信的插件。** 插件以启动器权限运行。

## 提交插件

按[中文开发指南](guide.zh.md)或[英文开发指南](guide.en.md)准备源码、入口 DLL 和元数据。作者填写实际发布者名称。提交 PR 前运行以下命令。

    python scripts/validate.py
    python scripts/publish_direct.py --check

## 官方插件与社区插件

仅当 info.json 的 author 严格等于 CMCLauncher-Dev，且入口 DLL 的 SHA-512 与[清单](../plugins/official-sha512.json)中该 ID 的值相符，才显示官方插件。其他情况均显示社区插件，包括清单不可用、旧版本哈希已被替换和作者不符。标识不决定运行权限。安装仍检查文件大小和 SHA-256。

## 维护清单

维护者审阅官方发布物后运行以下命令，将示例 ID 换为目标插件的 ID，再检查清单差异，将清单和对应版本一起提交审核。

    python scripts/official_hashes.py example-plugin

每个 ID 对应一个小写的 128 位十六进制摘要。更新 DLL 后需重新审核。移除条目即可取消官方标识，不会删除本地插件。常规构建不会自动授予标识。

[下架申诉](https://github.com/CMCLauncher-Dev/CMCLauncher-Plugins/issues/new/choose) · 未公开的安全问题请私下联系 support@acmcdev.top。
