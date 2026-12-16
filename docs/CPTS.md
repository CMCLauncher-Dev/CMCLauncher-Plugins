# CPTS v1 发布手册

## 信任边界

根密钥只在断网签名机使用。启动器 CMCLauncher.Core/Plugins/Cpts.cs 的 Root 常量只接收审核过的 SPKI 公钥。开发版初始公钥没有可用私钥，首次生产发布必须替换并重建两个前端。不要从网络、插件目录、命令行或环境变量覆盖生产根。更换根必须通过可信启动器更新。插件签名只证明来源和完整性。插件与宿主拥有同等权限，AssemblyLoadContext 只负责依赖和生命周期。即使是官方插件仓库中的插件，CMCLauncher 也不保证其安全性。认证标识仅说明来源。插件拥有与启动器相同的权限。仅 official 和 verified 两种标识。无签名、验签失败或取消授权只会移除标识，仍可安装和加载。

## 编码

所有签名对象均为 JSON 信封，字段为 key、body、signature。key 是小写字母数字用短横线分段的 ID。body 是原始 UTF-8 JSON 字节的标准带填充 Base64。签名输入是 ASCII 字符串 CPTS1/{kind}/{key}/{body}，无换行。使用 RSA ≥3072 位、PKCS#1 v1.5、SHA-256，signature 为签名字节的标准 Base64。公钥是 DER SubjectPublicKeyInfo 的标准 Base64。签名工具用 UTF-8 无 BOM、键按 Unicode 码点排序、紧凑分隔符、无 ASCII 转义、无 NaN、无尾换行。验证器直接验证信封中的 body，不再序列化。禁止大小写不敏感的重复属性。直连 info.json 和 index.json 按仓库的 Git 属性在签名前统一为 LF，客户端使用快照内原始字节。ZIP 内文件按原始字节签名。

根分别签 keys、publishers、revocations。Registry 仅用 registry- 前缀的密钥签 index。其他密钥只签 plugin，同一密钥不得跨发布者或等级。所有委托密钥必须独立。索引内容为 epoch、sequence、documents（相对路径到原文件 Base64，包括 index.json 和各详情）、packages（直连插件 ID 到 plugin 信封）。四个信封一起放在索引同目录的 cpts.json，客户端优先使用已验证的快照；无可用快照时读取原始索引和详情，不显示认证标识。图标、外部说明等展示资源不作为身份凭据。

plugin 签名体包含 id、version、files。files 精确列出除根目录 plugin.sig 外的全部普通文件，含 plugin.json，值为小写 SHA-256 十六进制。路径使用 /，各段只用 ASCII 字母数字、点、下划线和短横线，禁止设备名、点结尾、重复路径、链接和路径穿越。直连模式把 info.json 原始字节作为 plugin.json，另包含一个 DLL。src 和仓库文档不进入直连安装目录。ZIP 直接使用包内 plugin.json。用户设置通过 IPluginConfiguration.ConfigurationFilePath 读写，保存于 PluginData/<id>/config.json。旧版未签名插件必须更新或重装，更新时迁移旧配置。

## 使用 CPTS Manager

准备 Python 3.12+、Tk 和 cryptography。在线开发机运行以下命令。Windows 也可在安装依赖后双击 CPTS-Manager.pyw。程序只操作本地文件，不连接 GitHub。

    python -m pip install -r scripts/requirements.txt
    python scripts/cpts_manager.py

离线根机只需经过审核的 scripts/cpts_manager.py、scripts/cpts_trust.py、scripts/cpts.py 和 trust/。请使用单独的可信副本，日常仅转移公开数据，不在持有根私钥的环境中运行外部 PR 的代码。提前用与离线设备同平台、同版本的 Python 下载并独立核验依赖，再在断网设备安装。

    python -m pip download --only-binary=:all: -d wheels cryptography==50.0.2
    python -m pip install --no-index --find-links wheels cryptography==50.0.2

### 首次初始化

1. 在断网设备打开管理器，选择「创建离线根密钥」。工具将 RSA-4096 加密 PKCS#8 私钥写到所选的仓库外路径，禁止覆盖。将私钥保存在加密离线介质并做离线备份。软件不会自动断网。只有 trust/root.pub 可带回联网设备。
2. 将 root.pub 的完整 Base64 值写入启动器 Cpts.Root 并重建。独立记录管理器显示的根指纹，即 SPKI DER 字节的 SHA-256 小写十六进制。GitHub Environment 使用该指纹，不要把公钥文本直接当作指纹。
3. 在各自独立的环境生成 Registry 密钥和官方发布密钥。下例在 Bash 下运行两次，每次使用不同的文件路径和 ID。通过 public 命令提取公钥，核对归属后带到离线机。

       umask 077
       openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -aes-256-cbc -out /secure/registry-1.pem
       openssl pkey -in /secure/registry-1.pem | python scripts/cpts.py public registry-1

4. 在「公钥」登记 registry-1、official-1 和已审核的第三方公钥。每个 ID 对应一把独立密钥。进入「发布者授权」为需要认证的插件 ID 登记名称、等级及允许的密钥。名称是撤销时精确匹配的稳定标识。认证申请必须发邮件至 support@acmcdev.top。
5. 初次策略版本为 1。界面默认到期日为 90 天后 UTC 零点，可调整。保存草稿后，在离线设备选择「离线签署」，检查完整策略、授权和密钥指纹，选取加密根私钥并输入密码。签署时自动自检，选择「核验策略」可再次验签。仅将 trust/ 中三份 JSON 列表、root.pub 和 policy.signed.json 带回联网设备，核对根指纹。
6. 在独立的发布者环境构建并检查插件，签署每个直连插件。第三方自行提交 plugin.sig。保留标识需要在 DLL 或 info.json 修改后重新签名。旧 ZIP 分发可以用 zip 子命令签署并更新校验文件。

       openssl pkey -in /secure/official-1.pem | python scripts/cpts.py plugin official-1 plugins/ExamplePlugin
       openssl pkey -in /secure/official-1.pem | python scripts/cpts.py zip official-1 artifacts/example.zip

### GitHub Actions 部署

在仓库 Settings → Environments 中创建 cpts-registry，仅允许 main，限制可更改工作流、依赖和签名脚本的人员。保护 main 及 plugins/cpts.json，允许发布机器人正常提交。仓库若要求 PR 且不允许机器人写入 main，自动推送会失败。环境可设置人工审核，有审核时作业会等批准。配置以下三个值。

| 类型 | 名称 | 内容 |
| --- | --- | --- |
| Variable | CPTS_ROOT_SHA256 | 独立记录的根指纹，64 位小写十六进制 |
| Variable | CPTS_REGISTRY_ID | 登记的市场密钥 ID，如 registry-1 |
| Secret | CPTS_REGISTRY_PEM | 仅 Registry 的可直接读取的多行 PEM 私钥 |

可在 Registry 专用设备上用已登录的 GitHub CLI 把解密结果通过管道直接写入 Secret。不要导出明文文件，严禁使用根私钥执行此步骤。

    openssl pkey -in /secure/registry-1.pem | gh secret set CPTS_REGISTRY_PEM --env cpts-registry

旧 ZIP 的 release.yml 单独使用 cpts-official 环境，限制为审核后的发布标签，配置 CPTS_OFFICIAL_ID 和 CPTS_OFFICIAL_PEM。直连发布不需要上传官方私钥。根私钥和密码始终不得进入 CI。

- PR 只运行无生产密钥的测试。跨仓库测试需要启动器默认分支包含 CPTS 测试入口。
- main 上 trust/、plugins/、签名脚本和工作流的变动触发 cpts.yml。也可选 Actions → CPTS → Run workflow，在 main 上重试。未初始化时只报告跳过，不会生成测试快照。
- 生产作业验证根指纹、三份根签名、草稿一致性、到期时间、签名密钥归属、DLL、插件签名及旧快照。只有验证通过才由 Registry 签署。相同 epoch 内自动递增 sequence，提升 epoch 后从 1 开始。输入相同不产生重复提交。机器人只提交 plugins/cpts.json，不强推。并发导致推送拒绝时，针对最新 main 重跑。
- 可在联网机设置上述两个非敏感环境变量后运行 python scripts/cpts_trust.py check，预检不需要 Registry 私钥。首次上线应先确认快照已提交且启动器验证通过，再分发支持认证标识的客户端。

### 日常维护与撤销

使用最新 trust/。更新授权时点「下一版本」，每个 epoch 仅签发一次。登记新密钥、重新授权、延期和撤销都要求重新离线签署。只有普通的插件更新可以沿用已签策略。轮换时先并列授权新旧密钥，再让发布者用新密钥签署文件，最后撤销旧密钥。

在撤销页录入密钥 ID、发布者名称、插件 ID 或 id@version，签发新策略。被撤销插件可以保留有效的历史签名和公钥，客户端仅移除认证标识。删除授权、缺失签名或签名验证失败时，发布流程仍收录文件完整的插件，不授予标识。若需要移除损坏的条目，应从市场索引移除并发布撤销。Registry 密钥泄露时使用已授权的新密钥并更新 Environment。

离线客户端需要未过期且验签成功的缓存，恢复联网刷新前无法接收新撤销。不要删除客户端的 plugins/registry-cache/cpts.floor 或手工回退市场快照。到期前提前签署下一版本。

### 本地联调

在插件仓库根目录运行。测试只输出临时公钥、签名与测试插件，不生成生产授权。

    python -m unittest discover -s tests -v
    export CPTS_VECTORS=$(mktemp -d)
    python scripts/test_cpts.py "$CPTS_VECTORS"
    cd ../CMCLauncher
    dotnet run --project CMCLauncher.Tests/Core -- --plugins-only
