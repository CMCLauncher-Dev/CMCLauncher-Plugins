# Distribute plugins from Git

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
