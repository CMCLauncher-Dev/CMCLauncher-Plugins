"""Build and verify plugins distributed as single DLLs from Git."""
import argparse
import os
import re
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


LOCALE_TAG = r"[A-Za-z]{2,3}(?:-[A-Za-z]{4})?(?:-(?:[A-Za-z]{2}|[0-9]{3}))?"


def localized_metadata(root):
    result = {}
    seen = set()
    for path in sorted((root / "locales").glob("*.json")):
        tag = path.stem
        require(re.fullmatch(LOCALE_TAG, tag), f"Invalid locale tag: {path}")
        require(tag.lower() not in seen, f"Duplicate locale tag: {path}")
        seen.add(tag.lower())
        translation = read(source_file(root, f"locales/{path.name}"))
        check("plugin-locale", translation)
        result[tag] = translation
    return result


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
        "delisted": manifest.get("delisted", False),
        "download": {"kind": "dll", "path": entry["assembly"], **integrity(payload)},
    }
    if result.get("logo", {}).get("kind") == "png":
        result["logo"] = {**result["logo"], "path": f'src/{result["logo"]["path"]}'}
    translations = localized_metadata(root)
    if translations:
        result["localizations"] = translations
    check("direct-info", result)
    return result


def index(all_plugins, verify, refresh_metadata=False):
    rows = []
    refreshed = {}
    dependencies = {}
    for pid, (root, manifest) in sorted(all_plugins.items()):
        folder, entry = layout(root, manifest)
        package = source_file(folder, entry["assembly"])
        require(sorted(folder.glob("*.dll")) == [package], f"{folder} must contain exactly one DLL")
        expected = info(root, manifest, package)
        metadata_path = folder / "info.json"
        actual = read(metadata_path)
        if refresh_metadata:
            unchanged = set(expected) | set(actual)
            unchanged.difference_update(("name", "description", "localizations", "logo", "delisted"))
            require(all(actual.get(key) == expected.get(key) for key in unchanged),
                    f"Only display metadata and delisting can be refreshed without building: {pid}")
            if actual != expected:
                refreshed[metadata_path] = expected
        else:
            require(actual == expected, f"Stale info.json for {pid}")
        rows.append({"id": pid, "name": manifest["name"], "category": manifest["category"],
                     "description": manifest["description"], "version": manifest["version"],
                     "delisted": expected["delisted"],
                     "metadata": f"{folder.name}/info.json"})
        for field in ("localizations", "logo"):
            if field in expected:
                rows[-1][field] = expected[field]
        dependencies[pid] = {dep["id"] for dep in manifest["dependencies"]}
    graph(dependencies)
    expected = {"schemaVersion": 1, "plugins": rows}
    path = PLUGINS / "index.json"
    if verify:
        require(read(path) == expected, "Stale plugins/index.json")
    else:
        for metadata_path, data in refreshed.items():
            write(metadata_path, data)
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Verify committed files without building")
    mode.add_argument("--refresh-metadata", action="store_true",
                      help="Update display metadata and delisting without rebuilding DLLs")
    args = parser.parse_args()
    all_plugins = manifests()
    if args.check or args.refresh_metadata:
        if args.plugin or args.api:
            parser.error("Metadata modes take no plugin or --api")
        index(all_plugins, verify=args.check, refresh_metadata=args.refresh_metadata)
        action = "Verified" if args.check else "Refreshed metadata for"
        print(f"{action} {len(all_plugins)} direct plugins")
        return
    if not args.plugin or not args.api or not args.api.is_file():
        parser.error("Provide a plugin ID (or all) and a built Plugin API DLL via --api")
    selected = all_plugins.values() if args.plugin == "all" else [all_plugins[args.plugin]]
    for root, manifest in selected:
        build(root, manifest, args.api.resolve())
    index(all_plugins, verify=False)


if __name__ == "__main__":
    main()
