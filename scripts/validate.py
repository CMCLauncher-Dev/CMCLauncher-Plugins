"""Validate plugin manifests, registry metadata and compatibility."""
import argparse
import json
import re
import struct
import zlib
from pathlib import Path
from urllib.parse import urlsplit

import jsonschema
import semver
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = ("stable", "beta", "alpha")
IDENTITY = ("id", "name", "author", "description", "category")
SCHEMAS = {}
for path in (ROOT / "schemas").glob("*.schema.json"):
    schema = json.loads(path.read_text(encoding="utf-8"))
    SCHEMAS[path.name.split(".")[0]] = schema
SCHEMA_REGISTRY = Registry().with_resources(
    (schema["$id"], Resource.from_contents(schema)) for schema in SCHEMAS.values()
)
FORMATS = jsonschema.FormatChecker()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON member: {key}")
        result[key] = value
    return result


def decode(data):
    return json.loads(data, object_pairs_hook=unique_pairs)


def read(path):
    return decode(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def version(value):
    return semver.Version.parse(value)


@FORMATS.checks("semver", raises=ValueError)
def valid_version(value):
    if isinstance(value, str):
        version(value)
    return True


@FORMATS.checks("local-path")
def safe_path(value):
    return not isinstance(value, str) or all(
        re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part)
        and not part.endswith(".")
        and part.split(".")[0].upper() not in {
            "CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
        }
        for part in value.split("/")
    )


@FORMATS.checks("https", raises=ValueError)
def secure_url(value):
    if not isinstance(value, str):
        return True
    url = urlsplit(value)
    return (url.scheme == "https" and bool(url.hostname) and not url.username
            and not url.password and not url.fragment and not url.query
            and not re.search(r"[\s\\]", value))


def check(schema, data):
    jsonschema.Draft202012Validator(
        SCHEMAS[schema], registry=SCHEMA_REGISTRY, format_checker=FORMATS
    ).validate(data)


def channel(value):
    pre = version(value).prerelease
    if pre is None:
        return "stable"
    lane = pre.split(".")[0]
    require(lane in ("alpha", "beta"), f"Unsupported prerelease channel: {pre}")
    return lane


def compatibility(data):
    if "maxLauncherVersion" in data:
        require(version(data["minLauncherVersion"]) <= version(data["maxLauncherVersion"]),
                "Inverted launcher version range")
    seen = set()
    for dependency in data["dependencies"]:
        dep_id = dependency["id"]
        require(dep_id not in seen, f"Duplicate dependency: {dep_id}")
        seen.add(dep_id)
        if "maxVersion" in dependency:
            require(version(dependency["minVersion"]) <= version(dependency["maxVersion"]),
                    f"Inverted dependency range: {dep_id}")


def targets(entries):
    seen = set()
    for entry in entries:
        require(entry["uiFramework"] != "winui" or entry["platforms"] == ["windows"],
                "WinUI is Windows-only")
        for platform in entry["platforms"]:
            for arch in entry["architectures"]:
                target = (entry["uiFramework"], platform, arch)
                require(target not in seen, f"Duplicate target: {target}")
                seen.add(target)


def manifest(data):
    check("plugin", data)
    compatibility(data)
    entries = data["entryPoints"]
    targets(entries)
    require(len(entries) == len({e["uiFramework"] for e in entries}),
            "Declare one managed payload per UI framework")
    channel(data["version"])
    require(not data["preview"] or channel(data["version"]) == "alpha",
            "Preview adapters can only be distributed through the alpha channel")


def source_file(root, name):
    require(safe_path(name), f"Unsafe path: {name}")
    path = root / name
    require(path.is_file() and path.resolve().is_relative_to(root.resolve()),
            f"Missing or escaped file: {path}")
    return path


def validate_png_logo(data):
    header = bytes.fromhex("89504e470d0a1a0a0000000d49484452")
    require(data.startswith(header) and len(data) >= 33, "Logo must be a PNG")
    require(struct.unpack_from(">II", data, 16) == (32, 32), "PNG logo must be exactly 32×32")
    offset = 8
    has_image = False
    while offset + 12 <= len(data):
        size = struct.unpack_from(">I", data, offset)[0]
        start = offset + 4
        end = start + 4 + size
        require(end + 4 <= len(data), "Truncated PNG logo")
        kind = data[start:start + 4]
        require(zlib.crc32(data[start:end]) == struct.unpack_from(">I", data, end)[0],
                "Invalid PNG logo checksum")
        if kind == b"IDAT":
            has_image = has_image or size > 0
        if kind == b"IEND":
            require(size == 0 and end + 4 == len(data) and has_image, "Invalid PNG logo data")
            return
        offset = end + 4
    raise ValueError("PNG logo is missing its end marker")


def logo_asset(data):
    logo = data.get("logo")
    if logo and logo["kind"] == "png":
        path = logo["path"]
        require(path.startswith("assets/"), "Source logo must be under assets/")
        return path
    return None


def manifests(root=ROOT):
    found = {}
    standard = (root / "src").glob("*/plugin.json")
    direct = (root / "plugins").glob("*/src/plugin.json")
    for path in sorted((*standard, *direct)):
        data = read(path)
        manifest(data)
        pid = data["id"]
        require(pid not in found, f"Duplicate source ID: {pid}")
        source_file(path.parent, data["icon"])
        if logo := logo_asset(data):
            validate_png_logo(source_file(path.parent, logo).read_bytes())
        for name in ("CHANGELOG.md", "LICENSE", "build.json"):
            source_file(path.parent, name)
        found[pid] = (path.parent, data)
    return found


def graph(dependencies):
    active = set()
    checked = set()

    def visit(pid):
        require(pid not in active, f"Dependency cycle at {pid}")
        if pid in checked:
            return
        require(pid in dependencies, f"Unknown dependency: {pid}")
        active.add(pid)
        for dep in dependencies[pid]:
            visit(dep)
        active.remove(pid)
        checked.add(pid)

    for pid in dependencies:
        visit(pid)


def release(data):
    check("release", data)
    compatibility(data)
    targets(data["packages"])
    require(data["channel"] == channel(data["version"]), "Channel does not match SemVer")
    require(data["blocked"] == ("blockReason" in data), "Blocked releases require a reason")
    require(not data["preview"] or data["channel"] == "alpha", "Unexpected preview channel")


def latest(versions):
    return {
        lane: max(
            (r["version"] for r in versions if r["channel"] == lane and not r["blocked"]
             and not r["deprecated"]), key=version, default=None
        )
        for lane in CHANNELS
    }


def index_rows(details):
    return [
        {**{key: data[key] for key in IDENTITY}, "icon": data["icon"],
         "metadata": f"plugins/{pid}.json", "deprecated": data["deprecated"]}
        for pid, data in sorted(details.items()) if not data["delisted"]
    ]


def registry(root):
    details = {}
    dep_graph = {}
    for path in sorted((root / "plugins").glob("*.json")):
        data = read(path)
        check("registry-plugin", data)
        pid = data["id"]
        require(path.stem == pid, f"Detail filename does not match ID: {path}")
        require(data["icon"].startswith(f"icons/{pid}/"), f"Invalid icon location: {pid}")
        source_file(root, data["icon"])
        versions = set()
        dep_graph[pid] = set()
        for record in data["versions"]:
            release(record)
            parsed = str(version(record["version"]).replace(build=None))
            require(parsed not in versions, f"Duplicate release precedence: {pid} {parsed}")
            versions.add(parsed)
            dep_graph[pid].update(d["id"] for d in record["dependencies"])
        require(data["latest"] == latest(data["versions"]), f"Stale latest pointers: {pid}")
        details[pid] = data
    graph(dep_graph)
    for data in details.values():
        for record in data["versions"]:
            for dep in record["dependencies"]:
                require(any(in_range(candidate["version"], dep["minVersion"], dep.get("maxVersion"))
                            for candidate in details[dep["id"]]["versions"]),
                        f"No published dependency version satisfies {dep}")
    index = read(root / "index.json")
    check("registry", index)
    require(index["plugins"] == index_rows(details), "Global index is inconsistent")
    return details


def in_range(value, minimum, maximum=None):
    parsed = version(value)
    return parsed >= version(minimum) and (maximum is None or parsed <= version(maximum))


def compatible(record, *, launcher, api, framework, platform, architecture, preview=False):
    return (
        not record["blocked"] and (preview or not record["preview"]) and record["apiVersion"] == api
        and in_range(launcher, record["minLauncherVersion"], record.get("maxLauncherVersion"))
        and any(p["uiFramework"] == framework and platform in p["platforms"]
                and architecture in p["architectures"] for p in record["packages"])
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=ROOT / "registry")
    args = parser.parse_args()
    details = registry(args.registry)
    deps = {pid: set() for pid in details}
    for pid, (_, data) in manifests().items():
        deps[pid] = {d["id"] for d in data["dependencies"]}
    graph(deps)
    print("Validated plugin manifests and registry")


if __name__ == "__main__":
    main()
