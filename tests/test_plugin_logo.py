import struct
import sys
import unittest
import zlib
from pathlib import Path

from jsonschema import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from validate import check, logo_asset, validate_png_logo


def png(width, height):
    def chunk(kind, data):
        payload = kind + data
        return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload))

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    pixels = bytes(height * (1 + width * 4))
    return (bytes.fromhex("89504e470d0a1a0a") + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


class PluginLogoTests(unittest.TestCase):
    def test_font_and_png_schema(self):
        check("plugin-logo", {"kind": "font", "glyph": "★", "fontFamily": "Segoe UI Symbol"})
        check("plugin-logo", {"kind": "png", "path": "assets/logo.png"})
        with self.assertRaises(ValidationError):
            check("plugin-logo", {"kind": "png", "path": "assets/../logo.png"})
        with self.assertRaises(ValidationError):
            check("plugin-logo", {"kind": "font", "glyph": ""})
        with self.assertRaises(ValueError):
            logo_asset({"logo": {"kind": "png", "path": "src/assets/logo.png"}})

    def test_png_size_and_integrity(self):
        image = png(32, 32)
        validate_png_logo(image)
        with self.assertRaisesRegex(ValueError, "32×32"):
            validate_png_logo(png(16, 32))
        with self.assertRaisesRegex(ValueError, "checksum"):
            validate_png_logo(image[:-1] + bytes([image[-1] ^ 1]))
        with self.assertRaises(ValueError):
            validate_png_logo(b"not a PNG")
