"""Generate Registry records from verified release assets or moderate existing entries."""
import argparse
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from validate import (CHANNELS, IDENTITY, ROOT, channel, check, index_rows, latest,
                      read, registry, require, version, write)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def regenerate(root, timestamp=None):
    details = {path.stem: read(path) for path in (root / "plugins").glob("*.json")}
    for pid, data in details.items():
        data["versions"].sort(key=lambda r: version(r["version"]), reverse=True)
        data["latest"] = latest(data["versions"])
        write(root / "plugins" / f"{pid}.json", data)
    index = root / "index.json"
    rows = index_rows(details)
    if not index.exists() or timestamp or read(index)["plugins"] != rows:
        write(index, {"schemaVersion": 1, "updatedAt": timestamp or now(), "plugins": rows})
    registry(root)


def apply(root, manifest, record, icon, repair=False):
    pid = manifest["id"]
    path = root / "plugins" / f"{pid}.json"
    exists = path.exists()
    data = read(path) if exists else {
        "schemaVersion": 1, **{key: manifest[key] for key in IDENTITY},
        "license": manifest["license"], "deprecated": False, "delisted": False,
        "latest": dict.fromkeys(CHANNELS), "versions": [],
    }
    for previous in data["versions"]:
        if version(previous["version"]) == version(record["version"]):
            current = {k: v for k, v in previous.items()
                       if k not in ("blocked", "blockReason", "deprecated")}
            expected = {k: v for k, v in record.items() if k not in ("blocked", "deprecated")}
            if current == expected:
                return
            require(repair and previous["version"] == record["version"],
                    f"Published release changed: {pid} {record['version']}")
            moderation = {key: previous[key] for key in ("blocked", "blockReason", "deprecated")
                          if key in previous}
            previous.clear()
            previous.update(record, **moderation)
            write(path, data)
            regenerate(root, now())
            return
    if not exists:
        icon_path = f"icons/{pid}/{Path(manifest['icon']).name}"
        target = root / icon_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(icon)
        data["icon"] = icon_path
    data["versions"].append(record)
    write(path, data)
    regenerate(root, now())


def moderate(root, pid, args):
    details = registry(root)
    data = details[pid]
    for field in ("description", "category", "deprecated", "delisted"):
        value = getattr(args, field)
        if value is not None:
            data[field] = value
    if args.block is not None or args.restore or args.version_deprecated is not None:
        records = [r for r in data["versions"] if r["version"] == args.version]
        require(len(records) == 1, "Specify an existing --version")
        record = records[0]
        if args.block is not None:
            require(args.block.strip(), "A non-empty blocking reason is required")
            record.update(blocked=True, blockReason=args.block.strip())
        if args.restore:
            record["blocked"] = False
            record.pop("blockReason", None)
        if args.version_deprecated is not None:
            record["deprecated"] = args.version_deprecated
    check("registry-plugin", data)
    write(root / "plugins" / f"{pid}.json", data)
    regenerate(root, now())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=ROOT / "registry")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("rebuild")
    edit = sub.add_parser("edit")
    edit.add_argument("plugin")
    edit.add_argument("--description")
    edit.add_argument("--category")
    edit.add_argument("--delisted", action=argparse.BooleanOptionalAction)
    edit.add_argument("--deprecated", action=argparse.BooleanOptionalAction)
    edit.add_argument("--version")
    edit.add_argument("--version-deprecated", action=argparse.BooleanOptionalAction)
    status = edit.add_mutually_exclusive_group()
    status.add_argument("--block", metavar="REASON")
    status.add_argument("--restore", action="store_true")
    args = parser.parse_args()

    # Validate edits in a scratch tree before updating tracked files.
    import shutil
    with tempfile.TemporaryDirectory() as temporary:
        staged = Path(temporary) / "registry"
        shutil.copytree(args.registry, staged)
        if args.command == "rebuild":
            regenerate(staged)
        else:
            moderate(staged, args.plugin, args)
        shutil.copytree(staged, args.registry, dirs_exist_ok=True)


if __name__ == "__main__":
    main()
