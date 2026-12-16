"""CPTS trust store, offline signing and release validation. No network dependencies."""
import base64
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization as pem
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from cpts import encode, inventory, load, public, serialize, sign, unique_pairs, registry_bytes

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("keys", "publishers", "revocations")
TIERS = ("official", "verified")
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def drafts(folder):
    return {k: load(folder / f"{k}.json") for k in KINDS}


def save(folder, data):
    for name in KINDS:
        atomic(folder / f"{name}.json", (json.dumps(data[name], ensure_ascii=False, indent=2,
                                                    sort_keys=True) + "\n").encode())


def new_root(path, password):
    path = path.resolve()
    require(not path.is_relative_to(ROOT) and not any((p / ".git").exists() for p in path.parents),
            "请将根私钥保存到 Git 仓库以外的离线加密介质")
    require(len(password) >= 12, "请使用至少 12 个字符的密码")
    key = rsa.generate_private_key(65537, 4096)
    encrypted = key.private_bytes(pem.Encoding.PEM, pem.PrivateFormat.PKCS8,
                                  pem.BestAvailableEncryption(password.encode()))
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
        f.write(encrypted)
    return public(key)


def read_public(text):
    raw = base64.b64decode(text, validate=True)
    key = pem.load_der_public_key(raw)
    require(isinstance(key, rsa.RSAPublicKey) and key.key_size >= 3072 and
            encode(key.public_bytes(pem.Encoding.DER, pem.PublicFormat.SubjectPublicKeyInfo)) == text,
            "需要 RSA ≥ 3072 位 SPKI 公钥")
    return key


def fingerprint(text):
    return hashlib.sha256(base64.b64decode(text, validate=True)).hexdigest()


def verify(envelope, kind, spki):
    require(set(envelope) == {"body", "key", "signature"} and ID.fullmatch(envelope["key"]), "签名格式错误")
    msg = f"CPTS1/{kind}/{envelope['key']}/{envelope['body']}".encode("ascii")
    try:
        read_public(spki).verify(base64.b64decode(envelope["signature"], validate=True), msg,
                                 padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature as exc:
        raise ValueError(f"{kind} 签名无效") from exc
    return json.loads(base64.b64decode(envelope["body"], validate=True), object_pairs_hook=unique_pairs)


def validate(data, anchor):
    read_public(anchor)
    keys = data["keys"]
    epoch = keys["epoch"]
    require(set(data) == set(KINDS) and set(keys) == {"epoch", "expires", "public"}
            and set(data["publishers"]) == {"epoch", "plugins"}
            and set(data["revocations"]) == {"epoch", "keys", "publishers", "plugins"}, "策略字段不匹配")
    require(type(epoch) is int and 0 < epoch < 2**63 and
            all(type(d["epoch"]) is int and d["epoch"] == epoch for d in data.values()),
            "三份列表的 epoch 必须一致且大于零")
    require(type(keys["expires"]) is int and time.time() < keys["expires"] < 2**63, "策略已过期或未设置有效期")
    public_keys = keys["public"]
    require(len(set(public_keys.values())) == len(public_keys) and anchor not in public_keys.values(),
            "禁止复用根密钥或其他身份的公钥")
    for kid, value in public_keys.items():
        require(ID.fullmatch(kid), "无效密钥 ID")
        read_public(value)
    revoked = data["revocations"]
    for field in ("keys", "publishers", "plugins"):
        items = revoked[field]
        require(isinstance(items, list) and all(isinstance(x, str) and x.strip() for x in items)
                and len(set(items)) == len(items), "撤销列表格式错误")
    require(any(k.startswith("registry-") and k not in revoked["keys"] for k in public_keys),
            "需要至少一个有效的 registry- 公钥")
    owners = {}
    for pid, p in data["publishers"]["plugins"].items():
        require(set(p) == {"name", "tier", "keys"} and ID.fullmatch(pid) and p["tier"] in TIERS and p["name"].strip() and p["name"].isprintable()
                and isinstance(p["keys"], list) and p["keys"], f"授权信息错误: {pid}")
        for kid in p["keys"]:
            require(kid in public_keys and not kid.startswith("registry-"), f"{pid} 的发布密钥不可用: {kid}")
            identity = (p["name"], p["tier"])
            require(owners.setdefault(kid, identity) == identity, f"密钥跨身份或等级复用: {kid}")


def unpack(bundle, anchor):
    return {k: verify(bundle[k], k, anchor) for k in KINDS}


def sign_policy(folder, data, key):
    anchor = (folder / "root.pub").read_text("ascii").strip()
    require(public(key) == anchor, "离线私钥与 root.pub 不匹配")
    validate(data, anchor)
    path = folder / "policy.signed.json"
    if path.exists():
        previous = unpack(load(path), anchor)
        require(previous["keys"]["epoch"] < data["keys"]["epoch"], "请递增 epoch")
    bundle = {k: sign(key, "root", k, data[k]) for k in KINDS}
    require(unpack(bundle, anchor) == data, "策略自检失败")
    save(folder, data)
    atomic(path, serialize(bundle))


def verified_policy(folder, pin):
    anchor = (folder / "root.pub").read_text("ascii").strip()
    require(fingerprint(anchor) == pin, "根公钥与独立固定的 SHA-256 指纹不符")
    bundle = load(folder / "policy.signed.json")
    require(set(bundle) == set(KINDS), "策略包含未知字段")
    data = unpack(bundle, anchor)
    validate(data, anchor)
    require(serialize(data) == serialize(drafts(folder)), "公开列表与签署版本不一致")
    return bundle, data, anchor


def packages(folder, data):
    entries = load(folder / "index.json")["plugins"]
    signatures = {}
    paths, ids = set(), set()
    revoked = data["revocations"]
    for item in entries:
        pid, path = item["id"], item["metadata"]
        require(ID.fullmatch(pid) and re.fullmatch(r"[A-Za-z0-9_-]+/info\.json", path)
                and path.lower() not in paths and pid not in ids, f"无效路径或重复 ID: {pid}")
        paths.add(path.lower())
        ids.add(pid)
        directory = (folder / path).parent
        require(directory.resolve() == directory and not (directory / "plugin.sig").is_symlink(), path)
        info = load(directory / "info.json")
        require(all(item[k] == info[k] for k in ("id", "name", "description", "category", "version")),
                f"索引不匹配: {pid}")
        inv = inventory(directory)
        require((directory / info["download"]["path"]).stat().st_size == info["download"]["size"], pid)
        owner = data["publishers"]["plugins"].get(pid)
        if not owner or not (directory / "plugin.sig").is_file():
            continue
        try:
            sig = load(directory / "plugin.sig")
            kid = sig["key"]
            require(kid in owner["keys"], "unknown signer")
            require(verify(sig, "plugin", data["keys"]["public"][kid]) == inv, "inventory mismatch")
        except (KeyError, TypeError, ValueError, AttributeError):
            print("Skipping badge for", pid)
            continue
        # Preserve the signed evidence. Revocation withdraws only the badge.
        if (kid in revoked["keys"] or owner["name"] in revoked["publishers"]
                or pid in revoked["plugins"] or pid + "@" + item["version"] in revoked["plugins"]):
            print("Revoked:", pid)
        signatures[pid] = sig
    return signatures


def release(repo, pin, kid, key=None):
    trust, folder = repo / "trust", (repo / "plugins").resolve()
    bundle, data, anchor = verified_policy(trust, pin)
    keys = data["keys"]["public"]
    require(kid.startswith("registry-") and kid in keys and kid not in data["revocations"]["keys"],
            "Registry 密钥未授权或已撤销")
    signatures = packages(folder, data)
    docs = {"index.json": encode(registry_bytes(folder / "index.json"))}
    for entry in load(folder / "index.json")["plugins"]:
        path = entry["metadata"]
        docs[path] = encode(registry_bytes(folder / path))
    dest = folder / "cpts.json"
    epoch, sequence = data["keys"]["epoch"], 1
    if key is not None:
        require(public(key) == keys[kid], "Registry 私钥不匹配")
    if dest.exists():
        old = load(dest)
        prior = unpack(old, anchor)
        signer = old["index"]["key"]
        require(signer.startswith("registry-") and signer not in prior["revocations"]["keys"], "旧索引签名者无效")
        index = verify(old["index"], "index", prior["keys"]["public"][signer])
        require(prior["keys"]["epoch"] == index["epoch"] <= epoch, "禁止回滚策略")
        if index["epoch"] == epoch:
            require(data == prior, "策略变化必须递增 epoch")
            sequence = index["sequence"] + 1
            if index["documents"] == docs and index["packages"] == signatures and signer == kid:
                return False
    if key is None:
        return True
    body = dict(epoch=epoch, sequence=sequence, documents=docs, packages=signatures)
    bundle["index"] = sign(key, kid, "index", body)
    require(verify(bundle["index"], "index", keys[kid]) == body, "快照签名自检失败")
    raw = serialize(bundle)
    require(len(raw) <= 4 * 1024 * 1024, "快照超过客户端上限")
    atomic(dest, raw)
    return True


if __name__ == "__main__":
    import sys
    private = None
    if sys.argv[1:] == ["publish"]:
        private = pem.load_pem_private_key(sys.stdin.buffer.read(), None)
    else:
        require(sys.argv[1:] == ["check"], "check | publish")
    changed = release(ROOT, os.environ["CPTS_ROOT_SHA256"], os.environ["CPTS_REGISTRY_ID"], private)
    print("CPTS OK", "changed" if changed else "unchanged")
