"""Exercise release and Registry reconciliation using built ZIPs and a local GitHub CLI double."""
import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import release
from package import filename, integrity
from validate import ROOT, channel, manifests, registry, require, write

REPOSITORY = "CMCLauncher-Dev/CMCLauncher-Plugins"
_, MANIFEST = manifests()["example-plugin"]
TAG = f'plugin/{MANIFEST["id"]}/v{MANIFEST["version"]}'
CHANNEL = channel(MANIFEST["version"])


class LocalRelease:
    def __init__(self, folder):
        self.folder = folder
        self.draft = True
        self.created = False

    def run(self, repo, *args):
        require(repo == REPOSITORY and args[0] == "release" and args[2] == TAG,
                "Unexpected GitHub CLI call")
        match args[1]:
            case "create":
                require("--draft" in args and ("--prerelease" in args) == (CHANNEL != "stable"),
                        "Expected a draft in the manifest channel")
                self.created = True
            case "view":
                return json.dumps({
                    "assets": [{
                        "url": f"https://github.com/{repo}/releases/download/{TAG}/{p.name}",
                        "state": "uploaded", "name": p.name, "size": p.stat().st_size,
                        "digest": f'sha256:{integrity(p)["sha256"]}',
                    } for p in self.folder.iterdir()],
                    "tagName": TAG, "isDraft": self.draft, "isPrerelease": CHANNEL != "stable",
                    "publishedAt": None if self.draft else "2026-12-01T00:00:00Z",
                })
            case "upload":
                require(self.created and self.draft, "Upload must be to a draft")
                for asset in args[3:]:
                    shutil.copy2(asset, self.folder)
            case "download":
                output = Path(args[args.index("--dir") + 1])
                shutil.copytree(self.folder, output, dirs_exist_ok=True)
            case "edit":
                require("--draft=false" in args and (self.folder / "release.json").exists(),
                        "Expected finalized metadata before publishing")
                self.draft = False
            case _:
                raise AssertionError(args)

    def public_download(self, record):
        require(not self.draft, "Public asset requested before publication")
        for package in record["packages"]:
            path = self.folder / package["url"].rsplit("/", 1)[1]
            require(integrity(path) == {k: package[k] for k in ("sha256", "size")},
                    "Incorrect integrity metadata")


def main():
    source, data = release.tag_manifest(TAG)
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        target = folder / "registry"
        write(target / "index.json", {
            "schemaVersion": 1, "updatedAt": "2026-12-01T00:00:00Z", "plugins": [],
        })
        remote = folder / "remote"
        remote.mkdir()
        cli = LocalRelease(remote)
        with (patch.object(release, "gh", cli.run),
              patch.object(release, "existing_release", return_value=None),
              patch.object(release, "verify_public_downloads", cli.public_download)):
            release.publish(REPOSITORY, TAG, source, data, ROOT / "artifacts")
            release.reconcile(REPOSITORY, TAG, data, target)
            snapshot = {p: p.read_bytes() for p in target.rglob("*") if p.is_file()}
            release.reconcile(REPOSITORY, TAG, data, target)
            require(registry(target)[data["id"]]["latest"][CHANNEL] == data["version"],
                    "Version was not indexed in its channel")
            corrupt = remote / filename(data, "avalonia")
            corrupt.write_bytes(corrupt.read_bytes() + b"!")
            try:
                release.reconcile(REPOSITORY, TAG, data, target)
            except ValueError as error:
                require("Invalid checksum" in str(error), str(error))
            else:
                raise AssertionError("Corrupted upload was accepted")
            require(snapshot == {p: p.read_bytes() for p in snapshot},
                    "Repeated or invalid reconciliation altered the Registry")
    print("Local draft/upload/publication/Registry replay passed using built ZIPs")


if __name__ == "__main__":
    main()
