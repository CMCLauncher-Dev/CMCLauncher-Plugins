"""Publish verified assets and reconcile a published release into Registry."""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from package import filename, integrity, verify
from update_registry import apply, now
from validate import (ROOT, channel, decode, manifests, read, registry, release,
                      require, version, write)


def gh(repo, *args):
    return subprocess.check_output(["gh", *args, "--repo", repo], text=True, encoding="utf-8")


def tag_manifest(tag, source=ROOT):
    parts = tag.split("/")
    require(len(parts) == 3 and parts[0] == "plugin" and parts[2].startswith("v"),
            "Expected plugin/<id>/v<SemVer>")
    pid, number = parts[1], parts[2][1:]
    version(number)
    root, data = manifests(source)[pid]
    require(data["version"] == number, "Tag version does not match manifest")
    channel(number)
    return root, data


def view(repo, tag):
    return decode(gh(repo, "release", "view", tag, "--json",
                     "assets,isDraft,isPrerelease,publishedAt,tagName"))


def verify_assets(repo, tag, data, folder, metadata, timestamp):
    entries = data["entryPoints"]
    zip_names = [filename(data, e["uiFramework"]) for e in entries]
    expected = set(zip_names + [name + ".sha256" for name in zip_names])
    if metadata:
        expected.add("release.json")
    assets = {a["name"]: a for a in metadata_assets(repo, tag)}
    require(set(assets) == expected, "Release asset list differs from expected files")
    gh(repo, "release", "download", tag, "--dir", str(folder))
    packages = []
    icon = changelog = None
    downloaded = read(folder / "release.json") if metadata else None
    for entry, name in zip(entries, zip_names):
        path = folder / name
        digest = integrity(path)
        require(assets[name]["size"] == digest["size"], f"Remote asset size mismatch: {name}")
        if assets[name].get("digest"):
            require(assets[name]["digest"] == f'sha256:{digest["sha256"]}',
                    f"Remote asset digest mismatch: {name}")
        require((folder / (name + ".sha256")).read_text(encoding="ascii")
                == f'{digest["sha256"]}  {name}\n', f"Invalid checksum: {name}")
        found_icon, found_changelog = verify(path, data, entry)
        require(icon is None or (icon, changelog) == (found_icon, found_changelog),
                "Packages disagree on icon or changelog")
        icon, changelog = found_icon, found_changelog
        packages.append({**{k: entry[k] for k in ("uiFramework", "platforms", "architectures")},
                         **digest, "url": assets[name]["url"]})
    record = {key: data[key] for key in ("version", "apiVersion", "minLauncherVersion",
                                        "maxLauncherVersion", "dependencies", "preview")
              if key in data}
    record.update(channel=channel(data["version"]), publishedAt=(
        downloaded["publishedAt"] if metadata else timestamp
    ), deprecated=False, blocked=False, changelog=changelog, packages=packages)
    release(record)
    if metadata:
        require(downloaded == record, "release.json differs from verified download")
    return record, icon


def metadata_assets(repo, tag):
    assets = view(repo, tag)["assets"]
    require(all(a["state"] == "uploaded" for a in assets), "Release has incomplete assets")
    return assets


def verify_public_downloads(record):
    for package in record["packages"]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "asset"
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                            "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                            "--max-time", "120", "--output", str(path), package["url"]], check=True)
            require(integrity(path) == {k: package[k] for k in ("size", "sha256")},
                    "Public HTTPS download failed integrity verification")


def existing_release(repo, tag):
    result = subprocess.run(["gh", "release", "view", tag, "--repo", repo,
                             "--json", "tagName"], capture_output=True, text=True)
    if result.returncode == 0:
        return view(repo, tag)
    require("release not found" in result.stderr.lower(), result.stderr.strip())
    return None


def publish(repo, tag, source, data, artifacts):
    lane = channel(data["version"])
    existing = existing_release(repo, tag)
    if existing and not existing["isDraft"]:
        print("Release was already published. Registry reconciliation will verify it.")
        return
    files = []
    for entry in data["entryPoints"]:
        name = filename(data, entry["uiFramework"])
        for asset in (name, name + ".sha256"):
            matches = list(artifacts.rglob(asset))
            require(len(matches) == 1, f"Expected one artifact named {asset}")
            files.append(str(matches[0]))
    if existing is None:
        args = ["release", "create", tag, "--verify-tag", "--draft", "--latest=false",
                "--title", f'{data["name"]} {data["version"]}',
                "--notes-file", str(source / "CHANGELOG.md")]
        if lane != "stable":
            args.append("--prerelease")
        gh(repo, *args)
    else:
        require(existing["isPrerelease"] == (lane != "stable"), "Draft channel mismatch")
        # Refresh only this tag's draft, including leftovers from a failed upload.
        for asset in existing["assets"]:
            gh(repo, "release", "delete-asset", tag, asset["name"], "--yes")
    gh(repo, "release", "upload", tag, *files)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        record, _ = verify_assets(repo, tag, data, folder, False, now())
        write(folder / "release.json", record)
        gh(repo, "release", "upload", tag, str(folder / "release.json"))
    gh(repo, "release", "edit", tag, "--draft=false", "--latest=false")


def reconcile(repo, tag, data, target, repair=False):
    info = view(repo, tag)
    require(not info["isDraft"] and info["publishedAt"] and info["tagName"] == tag,
            "A published Release is required")
    require(info["isPrerelease"] == (channel(data["version"]) != "stable"),
            "Published prerelease flag differs from tag")
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        record, icon = verify_assets(repo, tag, data, folder / "assets", True, None)
        verify_public_downloads(record)
        staged = folder / "registry"
        shutil.copytree(target, staged)
        # Registry timestamps use the actual GitHub publication time.
        record["publishedAt"] = info["publishedAt"]
        apply(staged, data, record, icon, repair=repair)
        registry(staged)
        shutil.copytree(staged, target, dirs_exist_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "publish", "reconcile", "audit"))
    parser.add_argument("--tag")
    parser.add_argument("--repo", default=os.getenv("GITHUB_REPOSITORY"))
    parser.add_argument("--artifacts", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--repair", action="store_true")
    parser.add_argument("--registry", type=Path, default=ROOT / "registry")
    args = parser.parse_args()
    if args.command == "audit":
        details = registry(args.registry.resolve())
        if args.tag:
            pid, number = args.tag.split("/")[1:]
            records = [r for r in details[pid]["versions"] if r["version"] == number.removeprefix("v")]
            require(len(records) == 1, "Published version is missing from the final Registry")
        else:
            records = [r for data in details.values() if not data["delisted"]
                       for r in data["versions"] if not r["blocked"]]
        for record in records:
            verify_public_downloads(record)
        print(f"Verified public asset downloads for {len(records)} Registry versions")
        return

    if not args.tag:
        parser.error("--tag is required for this command")
    root, data = tag_manifest(args.tag, args.source.resolve())
    if args.command == "plan":
        from ci_matrix import emit
        emit({data["id"]: (root, data)}, release=True)
    elif args.command == "publish":
        publish(args.repo, args.tag, root, data, args.artifacts.resolve())
    else:
        reconcile(args.repo, args.tag, data, args.registry.resolve(), repair=args.repair)


if __name__ == "__main__":
    main()
