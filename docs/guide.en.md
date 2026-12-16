# Distribute plugins from Git

To apply for **Verified Publisher** status, you must email [support@acmcdev.top](mailto:support@acmcdev.top). See the [Developer Wiki in Chinese](Developer-Wiki.zh.md) for the application template and signing instructions.

Each `plugins/<name>/` directory contains one entry DLL and `info.json` beside `src/`. The source tree holds projects, the source manifest, icon, license and changelog. The publishing build compiles plugin-owned Core into the entry DLL. The host supplies its own Plugin API and UI assemblies.

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/new_plugin.py Avalonia my-plugin MyPlugin --name "My Plugin" --author "Your Name"
python scripts/publish_direct.py my-plugin --api "C:/path/CMCLauncher.Plugin.Abstractions.dll"
python scripts/publish_direct.py --check
```

Use the WinUI template on x64 Windows. Use a .NET 8 SDK and the host's matching Plugin API assembly. Plugins targeting both UI frameworks use separate IDs and DLLs. For updates, bump `src/plugin.json`, update the changelog and rebuild. Commit the source changes, DLL, `info.json` and `plugins/index.json` together. Pushing the commit makes the files available for direct download. The ZIP commands and Release Registry remain available for older consumers.

Resolve a branch to one Git commit SHA for an entire install or update. Read the [direct index](https://raw.githubusercontent.com/CMCLauncher-Dev/CMCLauncher-Plugins/main/plugins/index.json), resolve detail references relative to that index, and resolve DLL and resource paths relative to each detail. Match UI, platform, architecture, API, launcher version and dependencies. Verify the downloaded DLL's size and SHA256 before installation. The hash verifies integrity. Publisher trust comes from repository and host policy.

The launcher marketplace needs a direct-index reader and single-DLL installation path to use this distribution channel. Keep plugin data outside the install directory and defer replacing a DLL to restart when it remains loaded. [Host integration checklist](host-integration.md)

## Localized names and descriptions

Add one JSON file per language under `src/locales/`. For example, `zh-CN.json` can contain `{"name": "插件名称", "description": "插件的本地化说明。"}`. A file can translate just one field. Use language tags such as `en`, `ja-JP` or `zh-Hant-TW` and non-blank text. Keep both defaults in `src/plugin.json`. Clients can match tags case-insensitively and fall back per field from the exact tag to its parent tags and then the default.

For display-only changes, run `python scripts/publish_direct.py --refresh-metadata`. This refreshes the optional `localizations` map in `info.json` and `plugins/index.json` without rebuilding the DLL or incrementing the version. Commit the translation source and the generated JSON files together.


## Plugin logos

Use the optional `logo` field in `src/plugin.json`.

- For a font icon, use `"logo": {"kind": "font", "glyph": "★"}`. Add `fontFamily` when the glyph requires a font available in the host. Otherwise the host uses its default font.
- For a PNG, use `"logo": {"kind": "png", "path": "assets/logo.png"}`. Put the 32×32 pixel file under `src/assets/`. Validation checks the PNG signature, dimensions and chunk checksums.

Keep `icon` as the fallback for older clients or an unavailable logo. The direct index and `info.json` both include the optional logo. Resolve PNG paths relative to `info.json`. Run `python scripts/publish_direct.py --refresh-metadata` for logo-only changes.

## Temporarily delist or restore a plugin

Set `"delisted": true` in `src/plugin.json`, run `python scripts/publish_direct.py --refresh-metadata` followed by `python scripts/publish_direct.py --check`, and commit the source manifest, `info.json`, and `plugins/index.json`. Set the field to `false` to restore the listing. The source default is `false`.

Delisted entries remain addressable by ID. Hide them from the installable list and check the detail's status before installation or upgrade, using files from the same Git commit. For older index or detail files, clients can treat a missing field as `false`. This flag preserves repository downloads, installed copies and user data.
