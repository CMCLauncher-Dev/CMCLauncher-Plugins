"""CPTS v1 signing CLI. Private keys are read from stdin only."""
import base64
import hashlib
import json
import sys
from zipfile import ZipFile, ZipInfo
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


def encode(data):
    return base64.b64encode(data).decode("ascii")


def serialize(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def public(key):
    return encode(key.public_key().public_bytes(serialization.Encoding.DER,
                                               serialization.PublicFormat.SubjectPublicKeyInfo))


def sign(key, kid, kind, obj):
    body = encode(serialize(obj))
    msg = f"CPTS1/{kind}/{kid}/{body}".encode("ascii")
    return dict(key=kid, body=body, signature=encode(key.sign(msg, padding.PKCS1v15(), hashes.SHA256())))


def unique_pairs(pairs):
    if len({k.casefold() for k, _ in pairs}) != len(pairs):
        raise ValueError("duplicate JSON property")
    return dict(pairs)


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_pairs)


def registry_bytes(path):
    # Match the Git clean filter for *.json text eol=lf, even in an older CRLF checkout.
    return path.read_bytes().replace(b"\r\n", b"\n")


def inventory(folder):
    direct = (folder / "info.json").exists()
    manifest = folder / ("info.json" if direct else "plugin.json")
    info = load(manifest)
    if direct:
        name = info["download"]["path"]
        if "/" in name or "\\" in name or ":" in name or not name.lower().endswith(".dll"):
            raise ValueError(name)
        files = [manifest, folder / name]
    else:
        files = list(folder.rglob("*"))
    digests = {}
    for path in files:
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError(path)
        if path.is_dir() or path == folder / "plugin.sig":
            continue
        name = "plugin.json" if path == manifest else path.relative_to(folder).as_posix()
        if name.lower() in {x.lower() for x in digests}:
            raise ValueError(name)
        raw = registry_bytes(path) if direct and path == manifest else path.read_bytes()
        digests[name] = hashlib.sha256(raw).hexdigest()
    if direct and digests[info["download"]["path"]] != info["download"]["sha256"].lower():
        raise ValueError("stale DLL hash")
    return dict(id=info["id"], version=info["version"], files=digests)


def publish(folder, policy, sequence, key, kid):
    if folder.resolve().name == "plugins":
        raise ValueError("Use scripts/cpts_trust.py publish for the direct market")
    docs = {"index.json": encode(registry_bytes(folder / "index.json"))}
    packages = {}
    for item in load(folder / "index.json")["plugins"]:
        path = item["metadata"]
        if ".." in path or ":" in path or "\\" in path or path.startswith("/"):
            raise ValueError(path)
        file = folder / path
        docs[path] = encode(registry_bytes(file))
        if file.name == "info.json":
            sig = load(file.parent / "plugin.sig")
            if base64.b64decode(sig["body"]) != serialize(inventory(file.parent)):
                raise ValueError("stale signature: " + path)
            packages[item["id"]] = sig
    envelope = load(policy)
    keys = json.loads(base64.b64decode(envelope["keys"]["body"]))
    if not kid.startswith("registry-") or keys["public"][kid] != public(key):
        raise ValueError("unauthorized registry key")
    index = dict(epoch=keys["epoch"], sequence=int(sequence), documents=docs, packages=packages)
    envelope["index"] = sign(key, kid, "index", index)
    (folder / "cpts.json").write_bytes(serialize(envelope))


def sign_zip(path, key, kid):
    with ZipFile(path, "a") as archive:
        names = archive.namelist()
        if "plugin.sig" in names or len(set(x.lower() for x in names)) != len(names):
            raise ValueError("duplicate file or signature")
        metadata = json.loads(archive.read("plugin.json"))
        files = {n: hashlib.sha256(archive.read(n)).hexdigest() for n in names}
        inv = dict(id=metadata["id"], version=metadata["version"], files=files)
        entry = ZipInfo("plugin.sig")
        entry.external_attr = 0o100644 << 16
        archive.writestr(entry, serialize(sign(key, kid, "plugin", inv)))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".zip.sha256").write_bytes(f"{digest}  {path.name}\n".encode("ascii"))


def main(command, kid, *args):
    key = serialization.load_pem_private_key(sys.stdin.buffer.read(), password=None)
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 3072:
        raise ValueError("RSA >= 3072 required")
    if command == "public":
        print(public(key))
    elif command == "policy":
        policy = load(Path(args[0]))
        if len({item["epoch"] for item in policy.values()}) != 1:
            raise ValueError("mixed epochs")
        Path(args[1]).write_bytes(serialize({k: sign(key, kid, k, policy[k])
                                            for k in ("keys", "publishers", "revocations")}))
    elif command == "plugin":
        folder = Path(args[0])
        (folder / "plugin.sig").write_bytes(serialize(sign(key, kid, "plugin", inventory(folder))))
    elif command == "zip":
        for path in args:
            sign_zip(Path(path), key, kid)
    elif command == "index":
        publish(Path(args[0]), Path(args[1]), args[2], key, kid)
    else:
        raise ValueError(command)


if __name__ == "__main__":
    main(*sys.argv[1:])
