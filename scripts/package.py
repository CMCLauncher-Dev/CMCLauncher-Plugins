"""Build and verify a plugin package for one UI framework."""
import argparse
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import dnfile

from validate import (ROOT, decode, manifest, manifests, read, require, safe_path,
                      logo_asset, source_file, validate_png_logo, write)

DOCS = ("LICENSE", "CHANGELOG.md", "THIRD-PARTY-NOTICES.md")


def filename(data, ui):
    return f'{data["id"]}-{data["version"]}-{ui}.zip'


def integrity(path):
    with path.open("rb") as stream:
        return {"sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
                "size": path.stat().st_size}


def shared_assembly(path):
    name = path.rsplit("/", 1)[-1].lower()
    return name.endswith(".dll") and (
        name.startswith(("avalonia", "microsoft.winui", "microsoft.windowsappsdk",
                         "microsoft.windows.sdk", "microsoft.interactiveexperiences",
                         "winrt.runtime", "cmclauncher.pluginapi", "cmclauncher.plugin.abstractions",
                         "system."))
        or name in {"system.dll", "netstandard.dll", "mscorlib.dll", "coreclr.dll",
                    "hostfxr.dll", "hostpolicy.dll"}
    )


def verify(path, data, entry):
    expected = {**data, "entryPoints": [entry]}
    with ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) == len({n.lower() for n in names}), "Duplicate ZIP paths")
        require(all(safe_path(n) and not n.lower().endswith(".exe") for n in names),
                "Unsafe ZIP member or EXE")
        require(all(info.external_attr >> 28 in (0, 8) for info in archive.infolist()),
                "ZIP members must be regular files")
        lowered = {name.lower() for name in names}
        require(not any(
            "/".join(name.split("/")[:i]) in lowered
            for name in lowered for i in range(1, len(name.split("/")))
        ), "ZIP file conflicts with a directory path")
        require(not any(shared_assembly(name) for name in names),
                "Package duplicates a host-provided assembly")
        require(archive.testzip() is None, "Corrupt ZIP")
        embedded = decode(archive.read("plugin.json"))
        manifest(embedded)
        require(embedded == expected, "Package manifest differs from source")
        deps_name = Path(entry["assembly"]).with_suffix(".deps.json").name
        require(all(n in names for n in (*DOCS, data["icon"], entry["assembly"], deps_name)),
                "Package is missing required files")
        if logo := logo_asset(data):
            require(logo in names, "Package is missing its PNG logo")
            validate_png_logo(archive.read(logo))
        deps = decode(archive.read(deps_name))
        runtime = deps["targets"][deps["runtimeTarget"]["name"]]
        for library, info in deps["libraries"].items():
            if info["type"] != "project":
                continue
            for dependency in runtime[library].get("runtime", {}):
                name = dependency.rsplit("/", 1)[-1]
                require(name in names or f"dependencies/{name}" in names,
                        f"Package lacks the project assembly {name}")
        for name in names:
            if name.lower().endswith(".dll"):
                managed_library(archive.read(name), name, entry["architectures"],
                                entry["type"] if name == entry["assembly"] else None)
        return archive.read(data["icon"]), archive.read("CHANGELOG.md").decode("utf-8")


def managed_library(data, name, architectures, entry_type):
    pe = dnfile.dnPE(data=data)
    try:
        require(pe.net and pe.net.mdtables and pe.net.mdtables.Assembly
                and pe.net.Flags.CLR_ILONLY and not pe.net.struct.EntryPointTokenOrRva,
                f"Expected a managed library: {name}")
        machine = pe.FILE_HEADER.Machine
        if machine == 0x014C:
            require(not pe.net.Flags.CLR_32BITREQUIRED, f"32-bit library: {name}")
        else:
            require({0x8664: ["x64"], 0xAA64: ["arm64"]}.get(machine) == architectures,
                    f"Library architecture differs from its manifest: {name}")
        if entry_type:
            rows = pe.net.mdtables.TypeDef.rows
            require(any(row.Flags.tdPublic and not row.Flags.tdAbstract
                        and f"{row.TypeNamespace}.{row.TypeName}" == entry_type for row in rows),
                    f"Entry type missing from {name}")
    finally:
        pe.close()


def build(root, data, ui, destination):
    entries = [e for e in data["entryPoints"] if e["uiFramework"] == ui]
    require(len(entries) == 1, f"Expected one entry for {ui}")
    entry = entries[0]
    config = read(root / "build.json")[ui]
    require(not config.get("directOnly", False),
            "This plugin uses direct DLL distribution. Use scripts/publish_direct.py with --api.")
    project = source_file(root, config["project"])
    require(project.suffix == ".csproj", "Build project must be a .csproj")
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / filename(data, ui)

    with tempfile.TemporaryDirectory(dir=destination) as scratch:
        scratch = Path(scratch)
        output = scratch / "build"
        subprocess.run(["dotnet", "build", str(project), "-c", "Release", "-o", str(output),
                        f'-p:Version={data["version"]}', "-p:PluginApiAssembly="],
                       cwd=ROOT, check=True)
        files = {name: source_file(output, name) for name in config["files"]}
        require(entry["assembly"] in files, "Entry assembly missing from build allowlist")
        assets = root / "assets"
        for asset in sorted(assets.rglob("*")):
            if asset.is_file():
                name = asset.relative_to(root).as_posix()
                files[name] = source_file(root, name)
        files.update((name, source_file(root, name)) for name in DOCS)
        embedded = scratch / "plugin.json"
        write(embedded, {**data, "entryPoints": [entry]})
        files["plugin.json"] = embedded
        temporary = scratch / path.name
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for name, file in sorted(files.items()):
                info = ZipInfo(name)
                info.external_attr = 0o100644 << 16
                archive.writestr(info, file.read_bytes(), compress_type=ZIP_DEFLATED)
        verify(temporary, data, entry)
        os.replace(temporary, path)

    metadata = integrity(path)
    path.with_suffix(".zip.sha256").write_text(
        f'{metadata["sha256"]}  {path.name}\n', encoding="ascii", newline="\n")
    print(f'{path.name}  {metadata["size"]} bytes  {metadata["sha256"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin")
    parser.add_argument("ui", choices=("avalonia", "winui"))
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts")
    args = parser.parse_args()
    root, data = manifests()[args.plugin]
    build(root, data, args.ui, args.output.resolve())


if __name__ == "__main__":
    main()
