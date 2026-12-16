"""Build PE's two static API routes from reviewed Android plugin ZIPs."""
import argparse
import json
import re
from pathlib import Path
from zipfile import ZipFile

DOCS = Path(__file__).resolve().parents[1] / "docs"


def build(docs, check=False):
    source = docs / "pe/api/plugins"
    alias = docs / "api/plugins"
    entries = []
    outputs = {}
    for package in sorted(source.glob("*/download")):
        slug = package.parent.name
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,63}", slug) or package.is_symlink():
            raise ValueError(package)
        with ZipFile(package) as archive:
            names = archive.namelist()
            if len(set(names)) != len(names) or any(
                "\\" in n or ":" in n or n.startswith("/") or ".." in n.split("/")
                or (archive.getinfo(n).external_attr >> 16) & 0o170000 == 0o120000
                for n in names
            ):
                raise ValueError(package)
            if archive.getinfo("manifest.json").file_size > 1048576:
                raise ValueError(package)
            manifest = json.loads(archive.read("manifest.json"))
            with archive.open("plugin.dex") as dex:
                if dex.read(4) != b"dex\n":
                    raise ValueError(package)
        code = manifest.get("versionCode", 1)
        if (manifest["id"] != slug or type(code) is not int or not 1 <= code <= 2147483647
                or not all(isinstance(manifest[k], str) and manifest[k].strip()
                           for k in ("name", "entryClass"))):
            raise ValueError(package)
        entries.append(dict(slug=slug, name=manifest["name"], summary=manifest.get("description", ""),
                            author=manifest.get("author", ""), version_name=manifest.get("version", "1.0.0"),
                            version_code=code, file_size=package.stat().st_size, download_count=0))
        outputs[alias / slug / "download"] = package.read_bytes()
    # Pages redirects extensionless directory requests to their index document.
    data = (json.dumps({"plugins": entries}, ensure_ascii=False, indent=2) + "\n").encode()
    for folder in (source, alias):
        outputs[folder / "index.html"] = data
    for stale in set(alias.glob("*/download")) - outputs.keys():
        if check:
            raise ValueError(f"Stale alias {stale}")
        stale.unlink()
    for path, content in outputs.items():
        if check:
            if path.read_bytes() != content:
                raise ValueError(f"Stale PE catalog file {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    print(f"PE plugins: {len(entries)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    build(DOCS, parser.parse_args().check)
