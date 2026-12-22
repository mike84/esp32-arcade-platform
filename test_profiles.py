import argparse
import json
from pathlib import Path
import tempfile
import unittest

import arcade


class Profiles(unittest.TestCase):
    def test_profiles(self):
        for name in ("generic", "freenove"):
            p = arcade.board(argparse.Namespace(board=name, pins=None))
            self.assertEqual(p["codec"], name == "freenove")
            self.assertNotIn("ARCADE_", arcade.panel(p))
            self.assertIn(hex(p["madctl"]), arcade.panel(p))
            self.assertIn("0x21,0" if p["invert"] else "0x20,0", arcade.panel(p))
            self.assertEqual(len(p["buttons"]), 11)

    def test_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pins.json"
            args = argparse.Namespace(board="generic", pins=path)
            for bad in ({"dc": 11}, {"backlight": 35}, {"dout": 42},
                        {"codec": True}, {"buttons": [1]}, {"clock": 80000000}):
                path.write_text(json.dumps(bad))
                with self.assertRaises(SystemExit):
                    arcade.board(args)
            path.write_text('{"backlight": 41, "spi_hz": 20000000}')
            self.assertEqual(arcade.board(args)["backlight"], 41)
