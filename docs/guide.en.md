# Plugin development, releases and Registry maintenance

## Setup and example

Install the .NET 8 SDK and Python 3.12 or newer. Build WinUI on x64 Windows. Build Avalonia on Windows, Linux or macOS.

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/validate.py
python -m unittest discover -s tests -v
dotnet run --project tests/ExamplePlugin.Tests -c Release
dotnet run --project tests/ExamplePlugin.Avalonia.Tests -c Release
python scripts/package.py example-plugin avalonia
python scripts/package.py example-plugin winui
python tests/check_delivery.py
```

Build the full solution on Windows with `dotnet build CMCLauncher.Plugins.sln -c Release`. You can also use `bash scripts/build.sh example-plugin avalonia` or `./scripts/build.ps1 example-plugin winui`. Each ZIP in `artifacts/` has a matching SHA256 file. The build log prints the byte count, and release metadata records the size and hash. Each ZIP manifest declares the UI entry included in that package.

Debug the test projects in your IDE. Set breakpoints in `CreatePage`, `EnterAsync`, configuration handling and cancellation. The Avalonia test loads the DLL in a collectible `AssemblyLoadContext` and embeds it in the test host content control. The example shows the plugin name and version, accepts and saves text, and starts and cancels an asynchronous operation. Tests use temporary data directories. The WinUI page requires a Windows host with an initialized Windows App SDK.

## Create a plugin

```bash
python scripts/new_plugin.py Avalonia my-plugin MyPlugin --name "My Plugin" --author "Your Name"
python scripts/new_plugin.py WinUI my-winui MyWinUI --name "My WinUI Plugin" --author "Your Name"
```

The templates create independent projects under `src/`. Set the ID, name, version, author, description, category, compatibility, platforms, architectures, license and dependencies in `plugin.json`. Replace the icon and maintain `CHANGELOG.md`. Declare each UI project and the files it ships in `build.json`. The packager currently supports one managed payload per UI, which may cover multiple platforms and CPU architectures. Each UI references its own plugin's Core. Core stays independent of the UI and of private launcher code.

Return an `Avalonia.Controls.Control` for Avalonia or a `Microsoft.UI.Xaml.Controls.Control` for WinUI. Use the host's theme resources and let the host own root navigation and windows. Run background work asynchronously and honor cancellation. Await `LeaveAsync` on navigation away and `DisposeAsync` on teardown. Store data in the directory supplied by the host or test adapter. Dispose subscriptions, timers and other resources and drain canceled work during teardown.

The templates currently use a preview adapter. The [host integration checklist](host-integration.md) describes optional compilation against the local contract draft. Once the public Plugin API is released, reference the shared contract assembly and implement initialization, enable, page creation, enter, leave, disable and disposal according to that contract. Compile against supported API and UI versions and exclude host-supplied assemblies from the ZIP. See the [host integration checklist](host-integration.md).

## Release one plugin

1. Confirm the manifest version and changelog on the release commit. Run CI and build the packages locally.
2. Once authorized, create and push the plugin tag. For example, run `git tag -a plugin/example-plugin/v0.1.0-alpha.1 -m "Example Plugin preview"` and `git push origin refs/tags/plugin/example-plugin/v0.1.0-alpha.1`.
3. The tag workflow builds only that plugin. Stable releases are regular Releases and `-beta.*` and `-alpha.*` use GitHub prerelease status. Preview adapters use the alpha channel.
4. The publisher uploads the ZIPs and checksums to a draft, downloads and verifies them, uploads `release.json` and publishes the draft. The changelog appears in the release notes and in the ZIP. A rerun can recover the same tag's draft. Public releases are verified and reconciled on a rerun.

Protect `plugin/**` tags and enable immutable Releases where available. Registry reconciliation reads the source at the original tag. Build and test jobs use read access. Publishing requires `contents: write`.

## Registry format and selection

The [GitHub Raw index](https://raw.githubusercontent.com/CMCLauncher-Dev/CMCLauncher-Plugins/main/registry/index.json) is a static HTTPS endpoint. HTTPS mirrors can preserve the directory layout. The global `index.json` contains searchable fields, category, icon and the detail reference. The `plugins/<id>.json` detail includes history, channel pointers, dependencies, compatibility, download URLs, file sizes, SHA256, changelogs and moderation status. Resolve every relative reference, including those in details, against the global `index.json` URL. These references stay inside the Registry directory. Package URLs are absolute HTTPS URLs. Schemas are under `schemas/`.

Filter on the UI, OS, CPU, Plugin API and inclusive launcher version range before selecting the highest compatible SemVer in the chosen channel. Version pointers rank eligible versions per channel and skip blocked and deprecated releases. History supports rollback to an eligible version. Exclude blocked releases, flag explicitly selected deprecated versions and require opt-in to preview releases. Delisting removes an entry from discovery and retains its detail and assets. Dependency ranges are inclusive. Validation rejects potential plugin-level dependency cycles across all recorded versions.

## Registry automation and maintenance

After publication, reconciliation reads the manifest at the tag, downloads the real assets, validates GitHub metadata, the checksum files and `release.json`, and checks public download hashes and sizes. It generates history, channel pointers and the global index using the GitHub publication timestamp. Replaying an identical release preserves the existing version and moderation flags.

The default `REGISTRY_MODE=auto` queries default-branch protection. Where direct pushes are allowed, it attempts a non-forced fast-forward push and retries from the latest HEAD on contention. A protected branch or a rejected push uses a cumulative `registry/pending` PR. Contenders replay pending tags on the current base and use an explicit Git lease to avoid overwriting a newer proposal. Repository checks, reviews and merge queues still apply. Enable Actions to create PRs. If PR checks must start unattended, configure a narrowly scoped GitHub App installation token or fine-grained credential as `REGISTRY_TOKEN` with repository contents and pull request permissions. Direct pushes and the PR merge audit verify public downloads from the resulting Registry. The publication workflow only reacts to plugin tags.

If Registry reconciliation fails after publication, run **Reconcile published plugin** with the same tag. This does not rebuild the plugin. Enable the `repair` input to restore inconsistent version metadata from verified Release assets while retaining moderation flags. Restore missing or corrupt Release assets before reconciliation. A plugin is added to the Registry by its first verified release.

```bash
python scripts/update_registry.py rebuild
python scripts/update_registry.py edit example-plugin --category utilities --description "Example preview"
python scripts/update_registry.py edit example-plugin --deprecated --delisted
python scripts/update_registry.py edit example-plugin --no-deprecated --no-delisted
python scripts/update_registry.py edit example-plugin --version 0.1.0-alpha.1 --block "Reason for blocking"
python scripts/update_registry.py edit example-plugin --version 0.1.0-alpha.1 --restore
```

Apply corrections against the latest default branch and submit a regular PR. The `--version-deprecated` and `--no-version-deprecated` switches mark an individual version. Delisting, blocking and updates preserve Release history and user data.

## Security

DLLs run with the launcher's process permissions. An assembly load context isolates assembly resolution. Publisher trust and host policy establish the security boundary. Plugins may not access account credentials or tokens, read unrelated user data, upload data without consent, alter launcher binaries, run unauthorized external processes or download and execute unverified code. Verify ZIP size, SHA256, paths and entry assembly before installation. SHA256 verifies integrity. Publisher authentication requires separate trust and signature verification. Package records reserve optional signature URL and key ID fields. The current pipeline generates SHA256.
