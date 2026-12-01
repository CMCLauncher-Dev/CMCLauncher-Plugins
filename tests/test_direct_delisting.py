import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jsonschema import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import publish_direct
from validate import ROOT, manifests, read, write


class DirectDelistingTests(unittest.TestCase):
    def test_delist_and_restore_with_existing_dll(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            plugins = repo / "plugins"
            plugin = plugins / "ExamplePlugin"
            shutil.copytree(ROOT / "plugins" / "ExamplePlugin", plugin,
                            ignore=shutil.ignore_patterns("bin", "obj"))
            source = plugin / "src" / "plugin.json"
            detail = plugin / "info.json"
            metadata = read(detail)
            metadata.pop("delisted")
            write(detail, metadata)
            dll = plugin / metadata["download"]["path"]
            original_dll = dll.read_bytes()

            with patch.object(publish_direct, "PLUGINS", plugins):
                for state in (None, True, False):
                    data = read(source)
                    if state is None:
                        data.pop("delisted", None)
                    else:
                        data["delisted"] = state
                    write(source, data)
                    publish_direct.index(manifests(repo), verify=False, refresh_metadata=True)
                    publish_direct.index(manifests(repo), verify=True)
                    entry = read(plugins / "index.json")["plugins"][0]
                    self.assertIs(entry["delisted"], bool(state))
                    self.assertIs(read(detail)["delisted"], bool(state))
                    self.assertEqual(read(detail)["download"], metadata["download"])
                    self.assertEqual(dll.read_bytes(), original_dll)

            data["delisted"] = "true"
            write(source, data)
            with self.assertRaises(ValidationError):
                manifests(repo)
