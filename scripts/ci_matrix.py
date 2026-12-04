"""Build a GitHub Actions matrix from declared plugin targets."""
import json
import os

from validate import manifests, read


def emit(plugins, release=False):
    rows = []
    for pid, (root, data) in plugins.items():
        for entry in data["entryPoints"]:
            ui = entry["uiFramework"]
            if not release and read(root / "build.json")[ui].get("directOnly", False):
                continue
            runners = {"windows": "windows-2022", "linux": "ubuntu-24.04", "macos": "macos-15"}
            platforms = [entry["platforms"][0]] if release else entry["platforms"]
            for platform in platforms:
                rows.append({"plugin": pid, "ui": ui, "os": runners[platform]})
    rows = rows or [{"plugin": "", "ui": "", "os": "ubuntu-24.04"}]
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        stream.write(f"matrix={json.dumps({'include': rows}, separators=(',', ':'))}\n")


if __name__ == "__main__":
    emit(manifests())
