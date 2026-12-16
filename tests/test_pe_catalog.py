import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from scripts.pe_catalog import build


class PeCatalogTest(unittest.TestCase):
    def test_publish_check_and_delist(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            package = docs / "pe/api/plugins/test.id/download"
            package.parent.mkdir(parents=True)
            with ZipFile(package, "w") as archive:
                archive.writestr("manifest.json", json.dumps(dict(
                    id="test.id", name="Demo", entryClass="test.Entry", versionCode=12)))
                archive.writestr("plugin.dex", b"dex\n035\0")
            build(docs)
            build(docs, check=True)
            for base in (docs, docs / "pe"):
                folder = base / "api/plugins"
                item, = json.loads((folder / "index.html").read_bytes())["plugins"]
                self.assertEqual(item["version_code"], 12)
                self.assertEqual(item["file_size"], package.stat().st_size)
                self.assertEqual((folder / item["slug"] / "download").read_bytes(), package.read_bytes())
            package.unlink()
            with self.assertRaises(ValueError):
                build(docs, check=True)
            build(docs)
            self.assertFalse((docs / "api/plugins/test.id/download").exists())
            self.assertEqual(json.loads((docs / "api/plugins/index.html").read_bytes()), {"plugins": []})
