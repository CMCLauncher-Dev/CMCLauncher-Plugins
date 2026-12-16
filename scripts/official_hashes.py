"""Check the official DLL list or record one explicitly reviewed release."""
import argparse
import hashlib

from publish_direct import PLUGINS, layout
from validate import manifests, read, require, source_file, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin_id", nargs="?", help="Reviewed ID. Omit to check the list.")
    args = parser.parse_args()
    catalog = PLUGINS / "official-sha512.json"
    hashes = read(catalog)
    plugins = manifests()

    def digest(key):
        require(key in plugins, f"Unknown plugin {key}")
        root, manifest = plugins[key]
        folder, entry = layout(root, manifest)
        info = read(folder / "info.json")
        require(info["author"] == manifest["author"] == "CMCLauncher-Dev", f"Unexpected author for {key}")
        dll = source_file(folder, entry["assembly"])
        return hashlib.sha512(dll.read_bytes()).hexdigest()

    if args.plugin_id:
        hashes[args.plugin_id] = digest(args.plugin_id)
    for key, expected in hashes.items():
        require(digest(key) == expected, f"Official DLL mismatch for {key}")
    if args.plugin_id:
        write(catalog, dict(sorted(hashes.items())))
    print(f"Verified {len(hashes)} official DLLs")


if __name__ == "__main__":
    main()
