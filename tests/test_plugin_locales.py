import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from publish_direct import localized_metadata
from validate import write


class PluginLocaleTests(unittest.TestCase):
    def test_optional_and_partial_translations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(localized_metadata(root), {})
            write(root / "locales/zh-Hant-TW.json", {"name": "Name"})
            write(root / "locales/en.json", {"description": "Description"})
            self.assertEqual(localized_metadata(root), {
                "zh-Hant-TW": {"name": "Name"},
                "en": {"description": "Description"},
            })

    def test_rejects_invalid_files(self):
        for filename, data, error in (
            ("pt_BR.json", {"name": "Example"}, ValueError),
            ("en.json", {}, ValidationError),
            ("en.json", {"description": "  "}, ValidationError),
            ("en.json", {"unexpected": "Example"}, ValidationError),
        ):
            with self.subTest(filename=filename, data=data), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                write(root / "locales" / filename, data)
                with self.assertRaises(error):
                    localized_metadata(root)
