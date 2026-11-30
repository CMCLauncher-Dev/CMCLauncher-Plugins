import copy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import release as delivery
from update_registry import apply, moderate
from validate import (ROOT, channel, compatible, graph, latest, manifest, manifests,
                      read, registry, safe_path, write)
from unittest.mock import patch


class ValidationTests(unittest.TestCase):
    def test_safe_paths(self):
        for unsafe in ("../evil", "assets/../../evil", "/abs", "C:/abs", "a\\b", "a/%2e%2e", "AUX.png"):
            self.assertFalse(safe_path(unsafe), unsafe)
        self.assertTrue(safe_path("assets/icon.svg"))

    def test_platform_and_channels(self):
        _, example = manifests()["example-plugin-winui"]
        broken = copy.deepcopy(example)
        broken["entryPoints"][0]["platforms"] = ["linux"]
        with self.assertRaises(ValueError):
            manifest(broken)
        self.assertEqual(channel("1.2.0-beta.10"), "beta")
        with self.assertRaises(ValueError):
            channel("1.02.0")
        with self.assertRaises(ValueError):
            channel("1.2.0-rc.1")

    def test_graph(self):
        graph({"a": {"b"}, "b": set()})
        for bad in ({"a": {"b"}}, {"a": {"b"}, "b": {"a"}}, {"a": {"a"}}):
            with self.assertRaises(ValueError):
                graph(bad)

    def test_duplicate_plugin_ids(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, _ = manifests()["example-plugin"]
            for name in ("one", "two"):
                shutil.copytree(source, root / "src" / name, ignore=shutil.ignore_patterns("bin", "obj"))
            with self.assertRaisesRegex(ValueError, "Duplicate source ID"):
                manifests(root)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name) / "registry"
        self.root.mkdir()
        write(self.root / "index.json", {
            "schemaVersion": 1, "updatedAt": "2026-12-01T00:00:00Z", "plugins": [],
        })
        _, self.data = manifests()["example-plugin"]

    def record(self, version):
        return {
            "version": version, "channel": channel(version), "minLauncherVersion": "1.0.5",
            "apiVersion": "1.0", "preview": False, "publishedAt": "2026-12-01T00:00:00Z",
            "deprecated": False, "blocked": False, "changelog": "Test release",
            "packages": [{"uiFramework": "avalonia", "platforms": ["linux"], "architectures": ["arm64"],
                          "url": "https://example.invalid/release.zip", "sha256": "a" * 64, "size": 99}],
            "dependencies": [],
        }

    def test_idempotent_registry_generation_and_two_plugins(self):
        first = self.record("1.2.0-beta.2")
        newest = self.record("1.2.0-beta.10")
        apply(self.root, self.data, first, b"test icon")
        apply(self.root, self.data, newest, b"test icon")
        apply(self.root, {**self.data, "id": "second-plugin"}, first, b"second icon")
        snapshot = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        apply(self.root, self.data, first, b"test icon")
        self.assertEqual(snapshot, {path: path.read_bytes() for path in snapshot})
        result = registry(self.root)
        self.assertEqual(set(result), {"example-plugin", "second-plugin"})
        self.assertEqual(result["example-plugin"]["latest"]["beta"], newest["version"])

    def test_blocked_version_rolls_back_and_is_filtered(self):
        first = self.record("1.9.0")
        newest = self.record("1.10.0")
        apply(self.root, self.data, first, b"test icon")
        apply(self.root, self.data, newest, b"test icon")
        newest.update(blocked=True, blockReason="Test block")
        self.assertEqual(latest([first, newest])["stable"], "1.9.0")
        args = dict(launcher="1.1.0", api="1.0", framework="avalonia", platform="linux", architecture="arm64")
        self.assertFalse(compatible(newest, **args))
        self.assertTrue(compatible(first, **args))
        self.assertFalse(compatible(first, **{**args, "api": "0.1"}))

    def test_moderation_and_repair_preserve_history(self):
        record = self.record("1.0.0")
        pid = self.data["id"]
        apply(self.root, self.data, record, b"test icon")
        settings = dict(description="Updated discovery", category="tools", deprecated=True,
                        delisted=True, block="  reason  ", restore=False,
                        version=record["version"], version_deprecated=None)
        moderate(self.root, pid, SimpleNamespace(**settings))
        details = registry(self.root)[pid]
        self.assertEqual(details["versions"][0]["blockReason"], "reason")
        self.assertEqual(details["description"], "Updated discovery")
        self.assertEqual(read(self.root / "index.json")["plugins"], [])

        path = self.root / "plugins" / f"{pid}.json"
        details["versions"][0]["packages"][0]["sha256"] = "f" * 64
        write(path, details)
        with self.assertRaisesRegex(ValueError, "Published release changed"):
            apply(self.root, self.data, record, b"test icon")
        apply(self.root, self.data, record, b"test icon", repair=True)
        fixed = registry(self.root)[pid]["versions"][0]
        self.assertEqual(fixed["packages"], record["packages"])
        self.assertEqual(fixed["blockReason"], "reason")
        moderate(self.root, pid, SimpleNamespace(**{**settings, "deprecated": False, "delisted": False,
                                                   "block": None, "restore": True}))
        self.assertEqual(registry(self.root)[pid]["latest"]["stable"], "1.0.0")

    def test_unpublished_or_unavailable_assets_leave_registry_unchanged(self):
        with patch.object(delivery, "view", return_value={"isDraft": True}):
            with self.assertRaisesRegex(ValueError, "published Release"):
                delivery.reconcile("owner/repo", "tag", self.data, self.root)
        published = {"isDraft": False, "publishedAt": "2026-12-01T00:00:00Z",
                     "tagName": "tag", "isPrerelease": True}
        with (patch.object(delivery, "view", return_value=published),
              patch.object(delivery, "verify_assets", return_value=(self.record("1.0.0"), b"icon")),
              patch.object(delivery, "verify_public_downloads", side_effect=RuntimeError("unavailable"))):
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                delivery.reconcile("owner/repo", "tag", self.data, self.root)
        self.assertEqual(registry(self.root), {})


if __name__ == "__main__":
    unittest.main()
