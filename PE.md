# CMCLauncher PE · Android

插件源地址 / Store URL — https://plugin.cmclauncher.org/pe

在 PE 插件商店保存地址后刷新。默认根域名也提供同一份列表。官方仓库也不保证插件安全，请仅运行可信的插件。

Save the URL in the PE plugin store and refresh. The default root URL serves the same catalog. Only run plugins you trust.

## 发布 / Publish

1. 审查 Android 插件源码和 ZIP，将 ZIP 原样保存到 `docs/pe/api/plugins/<id>/download`，文件名不加扩展名。压缩包根目录须含 `manifest.json` 和 `plugin.dex`。桌面版 DLL 不兼容。
2. 清单中的 id 与目录名一致，使用 2–64 位小写字母、数字、点、下划线或连字符，以字母或数字开头。填写 name、entryClass、author、description、version 和整数 versionCode。
3. 在仓库根目录运行以下命令，提交两个 API 目录的差异。下架时移除对应的 PE 包并重新生成。静态站点不统计下载次数，download_count 固定为 0。

    python scripts/pe_catalog.py
    python scripts/pe_catalog.py --check

Place the reviewed Android ZIP at `docs/pe/api/plugins/<id>/download` with manifest.json and plugin.dex at its root. Match the manifest ID to the directory. Run both commands above and submit both API directories. To delist, remove the PE package and regenerate.

GitHub Pages redirects GET /pe/api/plugins to /pe/api/plugins/ and serves JSON from index.html. PE follows the redirect and parses the body. GET /pe/api/plugins/<id>/download returns the original ZIP. The root /api/plugins alias is generated automatically.
