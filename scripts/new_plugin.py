"""Scaffold a standalone plugin project from a selected native UI template."""
import argparse
import re
import shutil
import tempfile
from pathlib import Path

from validate import ROOT, manifest, manifests, read, require, write


def scaffold(template, pid, namespace, name, author, output):
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", pid), "Invalid plugin ID")
    require(re.fullmatch(r"[A-Z][A-Za-z0-9]*", namespace), "Use a PascalCase C# project name")
    known = manifests()
    require(pid not in known, f"Plugin already exists: {pid}")
    destination = output / namespace
    require(not destination.exists(), f"Destination exists: {destination}")
    source, example = known["example-plugin" if template == "Avalonia" else "example-plugin-winui"]
    seed = source.parent.name
    config = read(ROOT / "templates" / template / "template.json")
    ui = config["uiFramework"]
    suffix = config["projectSuffix"]
    release_version = "0.1.0-alpha.1"
    data = {
        **example, "id": pid, "name": name, "version": release_version, "author": author,
        "description": f"{name} embedded plugin preview",
        "entryPoints": [{
            "uiFramework": ui, "platforms": config["platforms"],
            "architectures": config["architectures"], "assembly": f"{namespace}.{suffix}.dll",
            "type": f"{namespace}.{suffix}.Plugin",
        }],
    }
    manifest(data)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        staged = Path(temporary) / namespace
        source_target = staged / "src"
        source_target.mkdir(parents=True)
        for project in ("Core", suffix):
            template_project = source / f"{seed}.{project}"
            target = source_target / f"{namespace}.{project}"
            target.mkdir()
            for file in (*template_project.glob("*.cs"), *template_project.glob("*.csproj")):
                code = file.read_text(encoding="utf-8").replace(seed, namespace)
                if file.suffix == ".csproj" and project == suffix:
                    require(f'<TargetFramework>{config["targetFramework"]}</TargetFramework>' in code,
                            f"{template} template target framework does not match the seed project")
                # C# string literals use the restricted namespace as a seed display name.
                code = code.replace("Example Plugin", namespace)
                (target / file.name.replace(seed, namespace)).write_text(code, encoding="utf-8")
        shutil.copytree(source / "assets", source_target / "assets")
        for file in ("LICENSE", "THIRD-PARTY-NOTICES.md"):
            shutil.copyfile(source / file, source_target / file)
        (source_target / "CHANGELOG.md").write_text(
            f"# Changelog\n\n## {release_version}\n\nInitial embedded-page preview.\n", encoding="utf-8")
        build = read(source / "build.json")[ui]
        build["project"] = build["project"].replace(seed, namespace)
        build["files"] = [name.replace(seed, namespace) for name in build["files"]]
        write(source_target / "build.json", {ui: build})
        write(source_target / "plugin.json", data)
        staged.rename(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", choices=("Avalonia", "WinUI"))
    parser.add_argument("id")
    parser.add_argument("namespace")
    parser.add_argument("--name", required=True)
    parser.add_argument("--author", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "plugins")
    args = parser.parse_args()
    print(scaffold(args.template, args.id, args.namespace, args.name, args.author, args.output))


if __name__ == "__main__":
    main()
