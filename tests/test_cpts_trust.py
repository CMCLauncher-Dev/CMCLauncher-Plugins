import copy
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cpts import inventory, load, public, serialize, sign
from cpts_trust import (ROOT, fingerprint, new_root, release, save,
                        sign_policy, verify, verified_policy, validate)


class TrustTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.registry, cls.publisher = (rsa.generate_private_key(65537, 3072) for _ in range(3))
        cls.pin = fingerprint(public(cls.root))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.trust = self.repo / "trust"
        self.trust.mkdir()
        (self.trust / "root.pub").write_text(public(self.root), encoding="ascii")
        folder = self.repo / "plugins"
        self.snapshot = folder / "cpts.json"
        item = load(ROOT / "plugins/index.json")["plugins"][0]
        self.pid = item["id"]
        src = ROOT / "plugins" / item["metadata"]
        self.plugin = (folder / item["metadata"]).parent
        self.plugin.mkdir(parents=True)
        self.dll = load(src)["download"]["path"]
        for path in (src, src.parent / self.dll):
            shutil.copy(path, self.plugin)
        (folder / "index.json").write_bytes(serialize(dict(schemaVersion=1, plugins=[item])))
        self.signature = self.plugin / "plugin.sig"
        self.signature.write_bytes(serialize(sign(self.publisher, "alice-1", "plugin", inventory(self.plugin))))
        self.data = dict(
            keys=dict(epoch=1, expires=int(time.time()) + 3600,
                      public={"registry-1": public(self.registry), "alice-1": public(self.publisher)}),
            publishers=dict(epoch=1, plugins={self.pid: dict(name="Alice", tier="verified", keys=["alice-1"])}),
            revocations=dict(epoch=1, keys=[], publishers=[], plugins=[]))
        sign_policy(self.trust, self.data, self.root)

    def publish(self):
        return release(self.repo, self.pin, "registry-1", self.registry)

    def test_publish_idempotence_and_sequence(self):
        self.assertTrue(self.publish())
        self.assertFalse(self.publish())
        path = self.snapshot.parent / "index.json"
        path.write_bytes(path.read_bytes() + b"\n")
        self.assertTrue(self.publish())
        index = verify(load(self.snapshot)["index"], "index", public(self.registry))
        self.assertEqual((index["epoch"], index["sequence"]), (1, 2))

    def test_git_line_endings(self):
        metadata = self.plugin / "info.json"
        lf = metadata.read_bytes().replace(b"\r\n", b"\n")
        metadata.write_bytes(lf.replace(b"\n", b"\r\n"))
        self.assertTrue(self.publish())
        metadata.write_bytes(lf)
        self.assertFalse(self.publish())

    def test_unsigned_edits_and_wrong_pin(self):
        with self.assertRaises(ValueError):
            verified_policy(self.trust, "bad")
        self.data["publishers"]["plugins"][self.pid]["tier"] = "official"
        save(self.trust, self.data)
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.snapshot.exists())

    def test_bad_policy_signature(self):
        path = self.trust / "policy.signed.json"
        envelope = load(path)
        envelope["publishers"]["signature"] = envelope["keys"]["signature"]
        path.write_bytes(serialize(envelope))
        with self.assertRaises(ValueError):
            self.publish()

    def test_wrong_registry_and_plugin(self):
        with self.assertRaises(ValueError):
            release(self.repo, self.pin, "registry-1", self.publisher)
        self.signature.write_bytes(serialize(sign(self.registry, "alice-1", "plugin", inventory(self.plugin))))
        self.publish()
        self.assertEqual(verify(load(self.snapshot)["index"], "index", public(self.registry))["packages"], {})

    def test_unsigned_plugin_stays_in_catalog(self):
        self.signature.unlink()
        self.publish()
        index = verify(load(self.snapshot)["index"], "index", public(self.registry))
        self.assertFalse(index["packages"])
        self.assertIn("index.json", index["documents"])

    def test_tamper_preserves_last_good_snapshot(self):
        self.publish()
        old = self.snapshot.read_bytes()
        (self.plugin / self.dll).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.publish()
        self.assertEqual(old, self.snapshot.read_bytes())

    def test_expired_roles_and_reuse(self):
        for mutation in ("expired", "registry", "root", "reused"):
            data = copy.deepcopy(self.data)
            if mutation == "expired":
                data["keys"]["expires"] = 1
            if mutation == "registry":
                data["publishers"]["plugins"][self.pid]["keys"] = ["registry-1"]
            if mutation in ("root", "reused"):
                data["keys"]["public"]["another"] = public(self.root if mutation == "root" else self.registry)
            with self.assertRaises(ValueError):
                validate(data, public(self.root))

    def test_revocations_and_rollback(self):
        self.publish()
        old = self.repo / "previous"
        shutil.copytree(self.trust, old)
        with self.assertRaises(ValueError):
            sign_policy(self.trust, self.data, self.root)
        for part in self.data.values():
            part["epoch"] += 1
        self.data["revocations"]["publishers"].append("Alice")
        sign_policy(self.trust, self.data, self.root)
        self.assertTrue(self.publish())
        self.assertEqual(verify(load(self.snapshot)["revocations"], "revocations", public(self.root))["publishers"], ["Alice"])
        shutil.copytree(old, self.trust, dirs_exist_ok=True)
        with self.assertRaises(ValueError):
            self.publish()

    def test_offline_private_key(self):
        path = self.repo / "offline.pem"
        password = "temporary-password"
        anchor = new_root(path, password)
        with self.assertRaises(TypeError):
            serialization.load_pem_private_key(path.read_bytes(), None)
        self.assertEqual(anchor, public(serialization.load_pem_private_key(path.read_bytes(), password.encode())))
        with self.assertRaises(ValueError):
            new_root(ROOT / "trust" / "invalid.pem", password)
        self.assertFalse(any(b"PRIVATE KEY" in p.read_bytes() for p in self.trust.iterdir()))
