"""Generate disposable interop vectors using actual direct-market DLLs."""
import shutil
import sys
import time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import rsa
from cpts import inventory, load, public, serialize, sign
from cpts_trust import fingerprint, release, sign_policy


def generate(output):
    folder = output / "plugins"
    folder.mkdir(parents=True)
    shutil.copyfile("plugins/index.json", folder / "index.json")
    root, registry, official = [rsa.generate_private_key(65537, 3072) for _ in range(3)]
    (output / "anchor.txt").write_text(public(root), encoding="ascii")
    publishers = {}
    for entry in load(folder / "index.json")["plugins"]:
        src = Path("plugins") / entry["metadata"]
        dest = (folder / entry["metadata"]).parent
        dest.mkdir()
        dll = load(src)["download"]["path"]
        shutil.copyfile(src, dest / "info.json")
        shutil.copyfile(src.parent / dll, dest / dll)
        inv = inventory(dest)
        publishers[inv["id"]] = dict(name="Interop", tier="official", keys=["official-test"])
        (dest / "plugin.sig").write_bytes(serialize(sign(official, "official-test", "plugin", inv)))
    trust = output / "trust"
    trust.mkdir()
    (trust / "root.pub").write_text(public(root), encoding="ascii")
    for epoch, revoked in [(1, []), (2, ["Interop"])]:
        data = dict(keys=dict(epoch=epoch, expires=int(time.time())+3600,
                              public={"registry-test": public(registry), "official-test": public(official)}),
                    publishers=dict(epoch=epoch, plugins=publishers),
                    revocations=dict(epoch=epoch, keys=[], publishers=revoked, plugins=[]))
        sign_policy(trust, data, root)
        release(output, fingerprint(public(root)), "registry-test", registry)
        shutil.copyfile(folder / "cpts.json", output / f"{epoch}.json")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
