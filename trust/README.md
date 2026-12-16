# CPTS 公开信任目录

在仓库根目录执行 `python scripts/cpts_manager.py` 启动本地窗口。Windows 安装 Python 及依赖后也可以双击仓库根目录的 `CPTS-Manager.pyw`。初次安装及发布流程见[维护者手册](../docs/CPTS.md)。

| 文件 | 权限和用途 |
| --- | --- |
| keys.json | 委托公钥、epoch 和 UTC 到期时间。registry- 前缀仅供市场签名 |
| publishers.json | 插件 ID 对应的发布者名称、信任等级、允许签名的密钥 ID |
| revocations.json | 撤销的密钥 ID、发布者名称、插件 ID 或 id@version |
| root.pub | 首次离线初始化后生成的根公钥。将公钥写入启动器，独立核对 SHA-256 |
| policy.signed.json | 根私钥分别签署三份策略后的公开信封 |

初始 epoch 和 expires 为 0，代表尚未部署。不要把私钥、密码、邮件申请内容或 Token 放进此目录。草稿不具备授权效力。签署后将五个公开文件一起提交。GitHub Actions 仅使用 Registry 密钥生成 plugins/cpts.json。

认证申请必须发邮件至 [support@acmcdev.top](mailto:support@acmcdev.top)。登记时核实申请者对公钥和插件的控制权。每个前端的插件 ID 需单独授权。换钥请使用新 ID，并在重叠期保留旧公钥。
