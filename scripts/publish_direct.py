"""Build and verify plugins distributed as single DLLs from Git."""
import argparse
import os
import subprocess
import tempfile
from pathlib import Path

import dnfile

from package import integrity, managed_library
from validate import ROOT, channel, check, graph, manifests, read, require, source_file, write

PLUGINS = ROOT / "plugins"


def layout(root, manifest):
    require(root.parent.parent == PLUGINS and root.name == "src",
            f'Expected plugins/<name>/src for {manifest["id"]}')
    require(len(manifest["entryPoints"]) == 1, "A direct plugin must use one UI framework")
    return root.parent, manifest["entryPoints"][0]


def info(root, manifest, payload):
    _, entry = layout(root, manifest)
    data = payload.read_bytes()
    managed_library(data, entry["assembly"], entry["architectures"], entry["type"])
    pe = dnfile.dnPE(data=data)
    try:
        names = {str(row.Name) for row in pe.net.mdtables.AssemblyRef.rows}
        require("CMCLauncher.Plugin.Abstractions" in names, "DLL must reference the host API")
        require(not any(n.endswith(".Core") and not n.startswith("Microsoft.") for n in names),
                "Compile plugin-owned Core into the single DLL")
    finally:
        pe.close()
    result = {
        **manifest, "icon": f'src/{manifest["icon"]}', "channel": channel(manifest["version"]),
        "changelog": "src/CHANGELOG.md", "licenseFile": "src/LICENSE",
        "download": {"kind": "dll", "path": entry["assembly"], **integrity(payload)},
    }
    check("direct-info", result)
    return result


def index(all_plugins, verify):
    rows = []
    dependencies = {}
    for pid, (root, manifest) in sorted(all_plugins.items()):
        folder, entry = layout(root, manifest)
        package = source_file(folder, entry["assembly"])
        require(sorted(folder.glob("*.dll")) == [package], f"{folder} must contain exactly one DLL")
        expected = info(root, manifest, package)
        require(read(folder / "info.json") == expected, f"Stale info.json for {pid}")
        rows.append({"id": pid, "name": manifest["name"], "category": manifest["category"],
                     "description": manifest["description"], "version": manifest["version"],
                     "metadata": f"{folder.name}/info.json"})
        dependencies[pid] = {dep["id"] for dep in manifest["dependencies"]}
    graph(dependencies)
    expected = {"schemaVersion": 1, "plugins": rows}
    path = PLUGINS / "index.json"
    if verify:
        require(read(path) == expected, "Stale plugins/index.json")
    else:
        write(path, expected)


def build(root, manifest, api_path):
    folder, entry = layout(root, manifest)
    config = read(root / "build.json")[entry["uiFramework"]]
    project = source_file(root, config["project"])
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        scratch = Path(scratch)
        subprocess.run(["dotnet", "build", str(project), "-c", "Release", "-o", str(scratch),
                        "-p:DirectPlugin=true", f"-p:PluginApiAssembly={api_path}",
                        f'-p:Version={manifest["version"]}', "-p:IncludeSourceRevisionInInformationalVersion=false",
                        "-p:DebugType=none"], cwd=ROOT, check=True)
        built = scratch / entry["assembly"]
        metadata = info(root, manifest, built)
        if (folder / "info.json").exists():
            previous = read(folder / "info.json")
            if previous["download"] != metadata["download"]:
                require(previous["version"] != metadata["version"], "Increment the version when a DLL changes")
        os.replace(built, folder / entry["assembly"])
        write(folder / "info.json", metadata)
        print(f'{manifest["id"]}: {metadata["download"]["size"]} bytes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin", nargs="?", help="Plugin ID, or 'all'")
    parser.add_argument("--api", type=Path, help="Path to the launcher Plugin API DLL")
    parser.add_argument("--check", action="store_true", help="Verify committed files without building")
    args = parser.parse_args()
    all_plugins = manifests()
    if args.check:
        if args.plugin or args.api:
            parser.error("--check takes no plugin or --api")
        index(all_plugins, verify=True)
        print(f"Verified {len(all_plugins)} direct plugins")
        return
    if not args.plugin or not args.api or not args.api.is_file():
        parser.error("Provide a plugin ID (or all) and a built Plugin API DLL via --api")
    selected = all_plugins.values() if args.plugin == "all" else [all_plugins[args.plugin]]
    for root, manifest in selected:
        build(root, manifest, args.api.resolve())
    index(all_plugins, verify=False)


if __name__ == "__main__":
    main()
