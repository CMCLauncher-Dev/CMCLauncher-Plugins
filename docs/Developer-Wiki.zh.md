# CMCLauncher 插件开发者 Wiki

**申请认证开发者（Verified Publisher）必须发送邮件至 [support@acmcdev.top](mailto:support@acmcdev.top)。** 提交 GitHub Issue、Pull Request 或发布插件均不能代替邮件申请。发送邮件后仍需等待审核，认证不会自动生效。

如果你已有签名密钥，可以直接使用下方模板。第一次签名请先阅读[生成密钥与导出公钥](#生成密钥与导出公钥)。

## 认证申请邮件模板

[打开邮件客户端申请认证](mailto:support@acmcdev.top?subject=%5BCPTS%5D%20Verified%20Publisher%20Application)

建议在邮件中提供以下信息，方便维护者核对你的身份和插件归属。请将尖括号中的内容替换为实际信息。

~~~text
收件人：support@acmcdev.top
主题：[CPTS] 认证开发者申请 — <开发者或团队名称>

你好，我希望申请 CMCLauncher 认证开发者（Verified Publisher）。

开发者或团队展示名称：<名称>
GitHub 账号或组织：<主页链接>
插件名称：<名称>
插件 ID：<逐项列出，包括不同前端的独立 ID>
源码仓库：<仓库链接>
插件用途：<简述功能、联网行为和访问的本地数据>
签名密钥 ID：<例如 alice-1>
签名公钥（SPKI Base64）：<粘贴 public 命令输出的完整一行>
补充说明：<如有，可提供已签名版本或 PR 链接>
~~~

**只发送公钥。** 不要通过邮件、Issue、PR 或仓库发送私钥文件、私钥密码、Token 或其他凭据。如果输出中出现 PRIVATE KEY，请停止发送并重新导出公钥。

## 认证如何生效

1. 你通过邮件提交申请。维护者可能会请你证明账号、仓库或签名密钥的归属。
2. 审核通过后，维护者把你的发布者名称、公钥和获授权的插件 ID 写入信任策略，由离线根密钥签署。
3. 你使用自己的私钥签名插件，维护者发布包含授权信息的已签名市场快照。
4. 启动器刷新市场并验证授权和签名后，显示 **Verified Publisher** 和发布者名称。

授权按插件 ID 生效。例如，已认证的 my-plugin 不会自动覆盖 my-plugin-winui。申请时可在同一封邮件列出两个 ID。以后新增插件，请邮件联系维护者补充授权。

| 认证标识 | 含义 |
| --- | --- |
| 官方插件（Official Plugin） | 通过官方插件密钥及对应授权验证 |
| 已认证开发者（Verified Publisher） | 第三方发布者已通过身份审核，插件签名与授权匹配 |

> 即使是官方插件仓库中的插件，CMCLauncher 也不保证其安全性。认证标识仅说明来源。插件拥有与启动器相同的权限。

未签名、签名无效或认证被撤销时，插件不显示认证标识，仍可安装和加载。文件完整性和兼容性检查仍然适用。自行修改 author、tier 等字段无法获得认证。

详见 [CMCLauncher-Dev 插件下架原则](https://github.com/CMCLauncher-Dev/CMCLauncher-Plugins/wiki/Incident-and-Delisting)。取消认证只移除标识，下架会停止市场分发，两者都不会自动删除本地副本。

## 生成密钥与导出公钥

以下命令在 CMCLauncher-Plugins 仓库根目录使用 Bash 或 Git Bash 执行。准备 Python 3.12 或更高版本和 OpenSSL。已有合适的 RSA 密钥时可跳过生成步骤，避免覆盖已有密钥。

~~~bash
python -m pip install cryptography
umask 077
mkdir -p ~/.cpts
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -aes-256-cbc -out ~/.cpts/alice-1.pem
~~~

按提示设置密码，将私钥加密备份到仓库以外的位置。示例密钥 ID 为 alice-1，请换成自己的 ID。使用小写英文字母和数字，可用短横线分段。registry- 前缀保留给市场索引签名密钥。

导出可随申请邮件发送的公钥：

~~~bash
openssl pkey -in ~/.cpts/alice-1.pem | python scripts/cpts.py public alice-1
~~~

复制输出的整行 Base64 文本。后续签名使用同一把私钥和申请时登记的密钥 ID。

## 构建、签名与更新

以下签名步骤用于获取或保留认证标识。

先按[创建和更新插件](guide.zh.md#创建和更新)完成构建。以下示例假设插件 ID 为 my-plugin，仓库目录为 plugins/MyPlugin。签名命令使用目录路径。

~~~bash
python scripts/publish_direct.py --check
openssl pkey -in ~/.cpts/alice-1.pem | python scripts/cpts.py plugin alice-1 plugins/MyPlugin
~~~

确认插件目录已生成 plugin.sig。提交 PR 时一并提交源码、DLL、info.json、plugin.sig 和更新后的 plugins/index.json。直连模式使用 info.json 的原始字节作为安装包内的 plugin.json。修改 DLL 或 info.json 后，即使只改了描述或换行，也要重新签名。

对于旧版 ZIP 分发，在最终打包后运行：

~~~bash
openssl pkey -in ~/.cpts/alice-1.pem | python scripts/cpts.py zip alice-1 artifacts/MyPlugin.zip
~~~

工具会写入 plugin.sig 并更新 ZIP 校验文件。请使用尚未签名的 ZIP，避免重复签名。已授权插件正常更新时，只要插件 ID、密钥和授权保持有效，就无需每次重新申请认证。

## 换钥、泄露与验签失败

- **计划换钥**：生成新密钥，用新 ID 和公钥发邮件申请轮换。确认新授权生效后再切换签名，并协调撤销旧密钥。
- **密钥丢失或疑似泄露**：立即停止使用，发邮件至 [support@acmcdev.top](mailto:support@acmcdev.top)，主题注明「CPTS 紧急撤销」，列出发布者名称、密钥 ID、受影响的插件 ID 和版本。不要附私钥。
- **未显示认证**：检查申请的插件 ID 和密钥 ID 是否与发布版本一致，确认维护者已发布新的市场快照，然后刷新市场。
- **验签失败**：确认签名后没有修改文件，检查 DLL 摘要、文件清单及密钥授权。已撤销的密钥需要更换并重新授权。

协议细节和市场维护者操作见 [CPTS 发布手册](CPTS.md)。
